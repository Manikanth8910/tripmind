import base64
import os
import sys
from pathlib import Path
from unittest.mock import MagicMock

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))
os.environ.setdefault("DATABASE_URL", "sqlite:///./test_tripmind.db")

from jose import jwt as jose_jwt  # noqa: E402
import pytest  # noqa: E402
import rsa  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.database import engine, run_schema_migrations  # noqa: E402
from app.core.security import ALGORITHM  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    engine.dispose()
    db_file = Path("./test_tripmind.db")
    if db_file.exists():
        db_file.unlink()
    with TestClient(app) as c:
        run_schema_migrations()
        yield c
    engine.dispose()
    if db_file.exists():
        db_file.unlink()


def _enable_google_oauth(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "test-google-client-id.apps.googleusercontent.com")
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "test-google-client-secret-do-not-expose")
    monkeypatch.setattr(settings, "FRONTEND_URL", "http://localhost:3000")
    return settings


def _mock_google_httpx(
    monkeypatch,
    *,
    sub: str = "google-sub-12345",
    email: str = "oauth.traveller@gmail.com",
    name: str = "OAuth Traveller",
    picture: str = "https://lh3.googleusercontent.com/a/default-user",
    email_verified: bool = True,
    aud: str = "test-google-client-id.apps.googleusercontent.com",
    token_status: int = 200,
):
    id_token = jose_jwt.encode(
        {
            "iss": "https://accounts.google.com",
            "aud": aud,
            "sub": sub,
            "email": email,
            "email_verified": email_verified,
            "name": name,
            "picture": picture,
            "exp": 4102444800,
        },
        "google-signing-secret-mock",
        algorithm="HS256",
    )

    mock_token_resp = MagicMock()
    mock_token_resp.status_code = token_status
    mock_token_resp.json.return_value = {
        "access_token": "mock-google-access-token",
        "id_token": id_token,
        "token_type": "Bearer",
    }

    mock_userinfo_resp = MagicMock()
    mock_userinfo_resp.status_code = 200
    mock_userinfo_resp.json.return_value = {
        "sub": sub,
        "email": email,
        "email_verified": email_verified,
        "name": name,
        "picture": picture,
    }

    class _MockClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def post(self, url, **kwargs):
            return mock_token_resp

        def get(self, url, **kwargs):
            return mock_userinfo_resp

    monkeypatch.setattr("app.api.auth.httpx.Client", _MockClient)


def test_1_google_oauth_unconfigured_status_and_503_guard(client):
    status_resp = client.get("/api/auth/google/status")
    assert status_resp.status_code == 200
    data = status_resp.json()
    assert data["enabled"] is False
    assert data["client_id"] is None
    assert "http://localhost:3000/auth" in data["redirect_uris"]

    integ = client.get("/api/integrations/status")
    assert integ.status_code == 200
    assert integ.json()["google_auth_mode"] == "not_configured"

    url_resp = client.get("/api/auth/google/url")
    assert url_resp.status_code == 503


def test_2_google_oauth_url_generation_and_open_redirect_protection(client, monkeypatch):
    settings = _enable_google_oauth(monkeypatch)

    status_resp = client.get("/api/auth/google/status")
    assert status_resp.status_code == 200
    sdata = status_resp.json()
    assert sdata["enabled"] is True
    assert sdata["mode"] == "oauth_code"
    assert sdata["client_id"] == settings.GOOGLE_CLIENT_ID
    assert "test-google-client-secret" not in str(sdata)

    integ = client.get("/api/integrations/status")
    assert integ.status_code == 200
    assert integ.json()["google_auth_mode"] == "google_oauth_live"

    bad_redirect = client.get(
        "/api/auth/google/url",
        params={"redirect_uri": "https://evil-phishing.example.com/auth"},
    )
    assert bad_redirect.status_code == 400

    good = client.get(
        "/api/auth/google/url",
        params={"redirect_uri": "http://localhost:3000/auth"},
    )
    assert good.status_code == 200
    gdata = good.json()
    assert gdata["redirect_uri"] == "http://localhost:3000/auth"
    assert gdata["authorization_url"].startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    assert settings.GOOGLE_CLIENT_ID in gdata["authorization_url"]
    decoded_state = jose_jwt.decode(gdata["state"], settings.SECRET_KEY, algorithms=[ALGORITHM])
    assert decoded_state["purpose"] == "google_oauth_state"
    assert decoded_state["redirect_uri"] == "http://localhost:3000/auth"


def test_3_google_oauth_callback_creates_user_reuses_account_and_blocks_state_replay(client, monkeypatch):
    _enable_google_oauth(monkeypatch)
    _mock_google_httpx(monkeypatch)

    url_res = client.get(
        "/api/auth/google/url",
        params={"redirect_uri": "http://localhost:3000/auth"},
    )
    assert url_res.status_code == 200
    state = url_res.json()["state"]

    # Wrong redirect_uri fails before consuming or after state validation cleanly
    mismatch = client.post(
        "/api/auth/google/callback",
        json={
            "code": "google-auth-code-1",
            "state": state,
            "redirect_uri": "http://localhost:3000/auth/callback",
        },
    )
    assert mismatch.status_code == 400

    # First valid exchange creates new Google user + profile
    fresh_state = client.get("/api/auth/google/url", params={"redirect_uri": "http://localhost:3000/auth"}).json()["state"]
    cb = client.post(
        "/api/auth/google/callback",
        json={
            "code": "google-auth-code-2",
            "state": fresh_state,
            "redirect_uri": "http://localhost:3000/auth",
        },
    )
    assert cb.status_code == 200
    auth_data = cb.json()
    assert auth_data["access_token"]
    assert auth_data["user"]["email"] == "oauth.traveller@gmail.com"
    assert auth_data["user"]["auth_provider"] == "google"
    assert auth_data["user"]["avatar_url"] == "https://lh3.googleusercontent.com/a/default-user"
    assert auth_data["user"]["profile"] is not None

    # Authenticated /api/users/me works with the issued TripMind JWT
    me = client.get(
        "/api/users/me",
        headers={"Authorization": f"Bearer {auth_data['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["id"] == auth_data["user"]["id"]

    # Replay of same CSRF state token MUST be rejected
    replay = client.post(
        "/api/auth/google/callback",
        json={
            "code": "google-auth-code-2",
            "state": fresh_state,
            "redirect_uri": "http://localhost:3000/auth",
        },
    )
    assert replay.status_code == 400

    # Password login against Google-only account returns helpful error & cannot succeed
    pwd_login = client.post(
        "/api/auth/login",
        json={"email": "oauth.traveller@gmail.com", "password": "any-wrong-password"},
    )
    assert pwd_login.status_code == 401
    assert "Google Sign-In" in pwd_login.json()["detail"]

    # Second Google login returns same user_id without duplicating user
    state2 = client.get("/api/auth/google/url", params={"redirect_uri": "http://localhost:3000/auth"}).json()["state"]
    cb2 = client.post(
        "/api/auth/google/callback",
        json={
            "code": "google-auth-code-3",
            "state": state2,
            "redirect_uri": "http://localhost:3000/auth",
        },
    )
    assert cb2.status_code == 200
    assert cb2.json()["user"]["id"] == auth_data["user"]["id"]


def test_4_google_oauth_security_checks_and_local_account_linking(client, monkeypatch):
    _enable_google_oauth(monkeypatch)

    # Unverified Google email must be rejected with 403
    _mock_google_httpx(
        monkeypatch,
        sub="google-unverified-1",
        email="unverified@gmail.com",
        email_verified=False,
    )
    state_unv = client.get("/api/auth/google/url").json()["state"]
    unv_resp = client.post(
        "/api/auth/google/callback",
        json={"code": "code-unverified", "state": state_unv},
    )
    assert unv_resp.status_code == 403

    # Audience mismatch on ID token must be rejected with 401
    _mock_google_httpx(
        monkeypatch,
        sub="google-wrong-aud",
        email="wrongaud@gmail.com",
        aud="some-other-client-id.apps.googleusercontent.com",
    )
    state_aud = client.get("/api/auth/google/url").json()["state"]
    aud_resp = client.post(
        "/api/auth/google/callback",
        json={"code": "code-wrong-aud", "state": state_aud},
    )
    assert aud_resp.status_code == 401

    # Register local account first, then sign in with verified Google account for same email -> links account
    reg = client.post(
        "/api/auth/register",
        json={
            "email": "hybrid.user@gmail.com",
            "name": "Hybrid Traveller",
            "password": "LocalPassword123!",
            "home_city": "Bengaluru",
        },
    )
    assert reg.status_code == 201
    local_id = reg.json()["user"]["id"]

    _mock_google_httpx(
        monkeypatch,
        sub="google-sub-hybrid-99",
        email="hybrid.user@gmail.com",
        name="Google Hybrid Name",
        picture="https://lh3.googleusercontent.com/a/hybrid-avatar",
        email_verified=True,
    )
    state_hyb = client.get("/api/auth/google/url").json()["state"]
    hyb_resp = client.post(
        "/api/auth/google/callback",
        json={"code": "code-hybrid", "state": state_hyb},
    )
    assert hyb_resp.status_code == 200
    hyb_user = hyb_resp.json()["user"]
    assert hyb_user["id"] == local_id
    assert hyb_user["auth_provider"] == "local+google"
    assert hyb_user["name"] == "Hybrid Traveller"
    assert hyb_user["avatar_url"] == "https://lh3.googleusercontent.com/a/hybrid-avatar"


def test_5_legacy_users_table_migration_adds_oauth_columns(tmp_path, monkeypatch):
    legacy_db = tmp_path / "legacy_users.db"
    legacy_engine = create_engine(f"sqlite:///{legacy_db}", connect_args={"check_same_thread": False})
    with legacy_engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY,
                    email VARCHAR(255) NOT NULL UNIQUE,
                    name VARCHAR(255) NOT NULL,
                    hashed_password VARCHAR(255) NOT NULL,
                    home_city VARCHAR(120) DEFAULT 'Hyderabad',
                    created_at DATETIME
                )
                """
            )
        )
        conn.execute(
            text(
                "INSERT INTO users (email, name, hashed_password, home_city) VALUES ('legacy@tripmind.ai', 'Legacy User', 'hash', 'Chennai')"
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE trips (
                    id INTEGER PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    title VARCHAR(255) NOT NULL,
                    origin VARCHAR(150) NOT NULL,
                    destination VARCHAR(150) NOT NULL,
                    start_date VARCHAR(30) NOT NULL,
                    end_date VARCHAR(30) NOT NULL,
                    is_multi_destination BOOLEAN,
                    return_to_origin BOOLEAN
                )
                """
            )
        )
        conn.execute(
            text(
                "INSERT INTO trips (user_id, title, origin, destination, start_date, end_date) VALUES (1, 'T', 'Hyderabad', 'Ooty', '2027-01-10', '2027-01-14')"
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE travel_profiles (
                    id INTEGER PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    personalization_enabled BOOLEAN
                )
                """
            )
        )
        conn.execute(text("INSERT INTO travel_profiles (user_id) VALUES (1)"))

    import app.core.database as db_mod

    monkeypatch.setattr(db_mod, "engine", legacy_engine)
    db_mod.run_schema_migrations()

    with legacy_engine.connect() as conn:
        rows = conn.execute(text("PRAGMA table_info(users)")).fetchall()
        col_names = {row[1] for row in rows}
        assert {"auth_provider", "google_sub", "avatar_url"}.issubset(col_names)
        user_row = conn.execute(
            text("SELECT auth_provider, google_sub, avatar_url FROM users WHERE email='legacy@tripmind.ai'")
        ).fetchone()
        assert user_row[0] == "local"
        assert user_row[1] is None
        assert user_row[2] is None
        trip_row = conn.execute(text("SELECT is_multi_destination, return_to_origin FROM trips WHERE id=1")).fetchone()
        assert bool(trip_row[0]) is False
        assert bool(trip_row[1]) is True
        prof_row = conn.execute(text("SELECT personalization_enabled FROM travel_profiles WHERE user_id=1")).fetchone()
        assert bool(prof_row[0]) is True

    legacy_engine.dispose()


def test_6_google_id_token_client_id_only_flow_verifies_jwks_and_blocks_bad_audience(client, monkeypatch):
    settings = get_settings()
    cid = "client-id-only.apps.googleusercontent.com"
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", cid)
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", None)

    status_resp = client.get("/api/auth/google/status")
    assert status_resp.status_code == 200
    sdata = status_resp.json()
    assert sdata["enabled"] is True
    assert sdata["mode"] == "google_identity_services"
    assert sdata["client_id"] == cid

    pub_key, priv_key = rsa.newkeys(2048)

    def _b64uint(val: int) -> str:
        raw = val.to_bytes((val.bit_length() + 7) // 8, "big")
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")

    jwk = {
        "kty": "RSA",
        "kid": "test-rsa-key-1",
        "use": "sig",
        "alg": "RS256",
        "n": _b64uint(pub_key.n),
        "e": _b64uint(pub_key.e),
    }

    import app.api.auth as auth_mod

    monkeypatch.setattr(auth_mod, "_fetch_google_jwks", lambda force_refresh=False: [jwk])

    valid_jwt = jose_jwt.encode(
        {
            "iss": "https://accounts.google.com",
            "aud": cid,
            "sub": "gis-sub-777",
            "email": "gis.traveller@gmail.com",
            "email_verified": True,
            "name": "GIS Traveller",
            "picture": "https://lh3.googleusercontent.com/a/gis-user",
            "exp": 4102444800,
        },
        priv_key.save_pkcs1(),
        algorithm="RS256",
        headers={"kid": "test-rsa-key-1"},
    )

    resp = client.post("/api/auth/google/token", json={"credential": valid_jwt})
    assert resp.status_code == 200
    data = resp.json()
    assert data["access_token"]
    assert data["user"]["email"] == "gis.traveller@gmail.com"
    assert data["user"]["auth_provider"] == "google"

    wrong_aud_jwt = jose_jwt.encode(
        {
            "iss": "https://accounts.google.com",
            "aud": "attacker-other-client.apps.googleusercontent.com",
            "sub": "gis-sub-888",
            "email": "attacker@gmail.com",
            "email_verified": True,
            "exp": 4102444800,
        },
        priv_key.save_pkcs1(),
        algorithm="RS256",
        headers={"kid": "test-rsa-key-1"},
    )
    bad_resp = client.post("/api/auth/google/token", json={"credential": wrong_aud_jwt})
    assert bad_resp.status_code == 401

