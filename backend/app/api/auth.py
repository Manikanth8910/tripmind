from datetime import datetime, timezone
import logging
import secrets
import threading
import time
from typing import Optional
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, status
import httpx
from jose import jwt as jose_jwt
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.security import (
    create_access_token,
    create_google_oauth_state,
    hash_password,
    verify_and_consume_google_oauth_state,
    verify_password,
)
from app.models.db_models import TravelProfile, User
from app.schemas.schemas import (
    AuthResponse,
    GoogleAuthCallbackRequest,
    GoogleAuthStatusOut,
    GoogleAuthUrlOut,
    GoogleIdTokenRequest,
    LoginRequest,
    RegisterRequest,
    TravelProfileUpdate,
    UserOut,
)
from app.services.hindsight_service import hindsight_service

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Authentication & Profile"])

GOOGLE_AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_ENDPOINT = "https://openidconnect.googleapis.com/v1/userinfo"
GOOGLE_JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"

_GOOGLE_JWKS_LOCK = threading.Lock()
_GOOGLE_JWKS_CACHE: dict[str, object] = {"keys": [], "expires_at": 0.0}


def _create_default_profile(db: Session, user_id: int) -> TravelProfile:
    profile = TravelProfile(
        user_id=user_id,
        preferred_transportation="train",
        budget_preference="balanced",
        accommodation_preference="boutique_hotel",
        food_preferences=["South Indian", "Local Cuisine"],
        interests=["Nature", "Scenic", "Food"],
        comfort_preferences=["Clean private rooms", "Low transfer friction"],
        preferred_travel_pace="moderate",
        accessibility_requirements="",
    )
    db.add(profile)
    return profile


def _allowed_google_redirect_uris(settings: Settings) -> list[str]:
    uris: list[str] = []
    if settings.GOOGLE_REDIRECT_URI and settings.GOOGLE_REDIRECT_URI.strip():
        uris.append(settings.GOOGLE_REDIRECT_URI.strip().rstrip("/"))

    origins = list(settings.cors_origins)
    for known_origin in (
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "https://tripmind10.vercel.app",
        "https://tripmind-ashen.vercel.app",
    ):
        if known_origin not in origins:
            origins.append(known_origin)

    for origin in origins:
        base = origin.strip().rstrip("/")
        if not base:
            continue
        for suffix in ("/auth", "/auth/callback"):
            candidate = f"{base}{suffix}"
            if candidate not in uris:
                uris.append(candidate)
    return uris


def _resolve_google_redirect_uri(requested: Optional[str], settings: Settings) -> str:
    allowed = _allowed_google_redirect_uris(settings)
    if not requested:
        if settings.GOOGLE_REDIRECT_URI and settings.GOOGLE_REDIRECT_URI.strip():
            return settings.GOOGLE_REDIRECT_URI.strip().rstrip("/")
        frontend_base = (settings.FRONTEND_URL or "http://localhost:3000").strip().rstrip("/")
        return f"{frontend_base}/auth"

    normalized = requested.strip().rstrip("/")
    if normalized not in allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Untrusted redirect_uri for Google OAuth.",
        )
    return normalized


def _sanitize_avatar_url(raw_url: Optional[str]) -> Optional[str]:
    if not raw_url:
        return None
    cleaned = str(raw_url).strip()
    if cleaned.startswith("https://") and len(cleaned) <= 500:
        return cleaned
    return None


def _exchange_google_code_for_profile(
    code: str,
    redirect_uri: str,
    settings: Settings,
) -> dict[str, object]:
    client_id = (settings.GOOGLE_CLIENT_ID or "").strip()
    client_secret = (settings.GOOGLE_CLIENT_SECRET or "").strip()
    try:
        with httpx.Client(timeout=12.0) as client:
            token_resp = client.post(
                GOOGLE_TOKEN_ENDPOINT,
                data={
                    "code": code,
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "redirect_uri": redirect_uri,
                    "grant_type": "authorization_code",
                },
                headers={"Accept": "application/json"},
            )
            if token_resp.status_code != 200:
                logger.warning("Google OAuth token exchange failed with status %s", token_resp.status_code)
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Google authorization code is invalid or expired. Please try signing in again.",
                )

            token_data = token_resp.json()
            google_access_token = token_data.get("access_token")
            id_token = token_data.get("id_token")

            id_claims: dict = {}
            if id_token:
                try:
                    id_claims = jose_jwt.get_unverified_claims(id_token)
                except Exception as exc:
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail="Invalid Google ID token received.",
                    ) from exc

                if id_claims.get("aud") != client_id:
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail="Google ID token audience mismatch.",
                    )
                if id_claims.get("iss") not in ("https://accounts.google.com", "accounts.google.com"):
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail="Untrusted Google token issuer.",
                    )
                exp = id_claims.get("exp")
                if exp is not None and int(exp) < int(datetime.now(timezone.utc).timestamp()) - 30:
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail="Google ID token has expired.",
                    )

            userinfo: dict = {}
            if google_access_token:
                ui_resp = client.get(
                    GOOGLE_USERINFO_ENDPOINT,
                    headers={"Authorization": f"Bearer {google_access_token}"},
                )
                if ui_resp.status_code != 200:
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail="Failed to verify your Google account profile.",
                    )
                userinfo = ui_resp.json()
            elif id_claims:
                userinfo = id_claims
            else:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Google OAuth response did not include account identity claims.",
                )
    except HTTPException:
        raise
    except httpx.HTTPError as exc:
        logger.warning("Network error communicating with Google OAuth: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not reach Google authentication servers. Please try again.",
        ) from exc

    sub = str(userinfo.get("sub") or id_claims.get("sub") or "").strip()
    if not sub:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google account identifier missing.",
        )
    if id_claims.get("sub") and userinfo.get("sub") and str(id_claims["sub"]) != str(userinfo["sub"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google identity claim mismatch.",
        )

    email = str(userinfo.get("email") or id_claims.get("email") or "").strip().lower()
    raw_verified = userinfo.get("email_verified")
    if raw_verified is None:
        raw_verified = id_claims.get("email_verified")
    email_verified = raw_verified is True or str(raw_verified).lower() == "true"

    if not email or not email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your Google account email must be verified to sign in with Google.",
        )

    display_name = str(
        userinfo.get("name")
        or id_claims.get("name")
        or email.split("@")[0]
    ).strip()[:120]
    avatar_url = _sanitize_avatar_url(userinfo.get("picture") or id_claims.get("picture"))

    return {
        "sub": sub,
        "email": email,
        "name": display_name or "TripMind Traveller",
        "avatar_url": avatar_url,
    }


@router.post("/api/auth/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.email == payload.email.lower()).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An account with this email already exists.",
        )

    user = User(
        email=payload.email.lower(),
        name=payload.name.strip(),
        hashed_password=hash_password(payload.password),
        home_city=payload.home_city.strip() or "Hyderabad",
        auth_provider="local",
    )
    db.add(user)
    db.flush()

    profile = _create_default_profile(db, user.id)
    db.commit()
    db.refresh(user)

    profile.digital_twin_summary = hindsight_service.build_digital_twin(db, user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id)
    return {"access_token": token, "token_type": "bearer", "user": user}


@router.post("/api/auth/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        if user and user.auth_provider == "google":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="This account uses Google Sign-In. Please click 'Continue with Google'.",
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if user.profile:
        user.profile.digital_twin_summary = hindsight_service.build_digital_twin(db, user)
        db.commit()
        db.refresh(user)
    token = create_access_token(user.id)
    return {"access_token": token, "token_type": "bearer", "user": user}


def _fetch_google_jwks(force_refresh: bool = False) -> list[dict]:
    now = time.time()
    with _GOOGLE_JWKS_LOCK:
        cached_keys = _GOOGLE_JWKS_CACHE.get("keys") or []
        expires_at = float(_GOOGLE_JWKS_CACHE.get("expires_at") or 0.0)
        if not force_refresh and cached_keys and now < expires_at:
            return list(cached_keys)

    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.get(GOOGLE_JWKS_URL)
            if resp.status_code != 200:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail="Failed to fetch Google public verification keys.",
                )
            keys = list(resp.json().get("keys") or [])
    except HTTPException:
        raise
    except httpx.HTTPError as exc:
        logger.warning("Network error fetching Google JWKS: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not reach Google verification keys.",
        ) from exc

    with _GOOGLE_JWKS_LOCK:
        _GOOGLE_JWKS_CACHE["keys"] = keys
        _GOOGLE_JWKS_CACHE["expires_at"] = time.time() + 3600.0
    return keys


def _verify_google_id_token(credential: str, settings: Settings) -> dict[str, object]:
    client_id = (settings.GOOGLE_CLIENT_ID or "").strip()
    try:
        header = jose_jwt.get_unverified_header(credential)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed Google credential token.",
        ) from exc

    kid = header.get("kid")
    keys = _fetch_google_jwks(force_refresh=False)
    matching = next((k for k in keys if k.get("kid") == kid), None) if kid else None
    if not matching:
        keys = _fetch_google_jwks(force_refresh=True)
        matching = next((k for k in keys if k.get("kid") == kid), None) if kid else None
    if not matching:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google signing key not recognized.",
        )

    try:
        claims = jose_jwt.decode(
            credential,
            matching,
            algorithms=["RS256"],
            audience=client_id,
            options={"verify_iss": False},
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Google credential token.",
        ) from exc

    if claims.get("iss") not in ("https://accounts.google.com", "accounts.google.com"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Untrusted Google token issuer.",
        )

    sub = str(claims.get("sub") or "").strip()
    email = str(claims.get("email") or "").strip().lower()
    raw_verified = claims.get("email_verified")
    email_verified = raw_verified is True or str(raw_verified).lower() == "true"

    if not sub:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google account identifier missing.",
        )
    if not email or not email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your Google account email must be verified to sign in with Google.",
        )

    display_name = str(claims.get("name") or email.split("@")[0]).strip()[:120]
    avatar_url = _sanitize_avatar_url(claims.get("picture"))
    return {
        "sub": sub,
        "email": email,
        "name": display_name or "TripMind Traveller",
        "avatar_url": avatar_url,
    }


def _upsert_google_user(
    db: Session,
    *,
    google_sub: str,
    email: str,
    display_name: str,
    avatar_url: Optional[str],
) -> tuple[User, str]:
    avatar_str = str(avatar_url) if avatar_url else None
    user = db.query(User).filter(User.google_sub == google_sub).first()
    if not user:
        user = db.query(User).filter(User.email == email.lower()).first()

    if user:
        if user.google_sub and user.google_sub != google_sub:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This email is already linked to a different Google account.",
            )
        user.google_sub = google_sub
        if avatar_str:
            user.avatar_url = avatar_str
        if not user.name:
            user.name = display_name
        if not user.auth_provider or user.auth_provider == "local":
            user.auth_provider = "local+google"
        if not user.profile:
            _create_default_profile(db, user.id)
        db.flush()
    else:
        user = User(
            email=email.lower(),
            name=display_name,
            hashed_password=hash_password(secrets.token_urlsafe(32)),
            home_city="Hyderabad",
            auth_provider="google",
            google_sub=google_sub,
            avatar_url=avatar_str,
        )
        db.add(user)
        db.flush()
        _create_default_profile(db, user.id)
        db.flush()

    db.refresh(user)
    if user.profile:
        user.profile.digital_twin_summary = hindsight_service.build_digital_twin(db, user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id)
    return user, token


@router.get("/api/auth/google/status", response_model=GoogleAuthStatusOut)
def google_oauth_status():
    settings = get_settings()
    enabled = settings.google_oauth_enabled
    return {
        "enabled": enabled,
        "mode": settings.google_oauth_mode,
        "client_id": settings.GOOGLE_CLIENT_ID.strip() if enabled and settings.GOOGLE_CLIENT_ID else None,
        "redirect_uris": _allowed_google_redirect_uris(settings),
    }


@router.get("/api/auth/google/url", response_model=GoogleAuthUrlOut)
def google_oauth_authorization_url(
    redirect_uri: Optional[str] = Query(default=None),
):
    settings = get_settings()
    if not settings.google_oauth_code_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google OAuth code flow requires GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET on the server.",
        )

    resolved_redirect = _resolve_google_redirect_uri(redirect_uri, settings)
    state_token = create_google_oauth_state(resolved_redirect)
    params = {
        "client_id": (settings.GOOGLE_CLIENT_ID or "").strip(),
        "redirect_uri": resolved_redirect,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state_token,
        "access_type": "online",
        "prompt": "select_account",
    }
    authorization_url = f"{GOOGLE_AUTH_ENDPOINT}?{urlencode(params)}"
    return {
        "authorization_url": authorization_url,
        "state": state_token,
        "redirect_uri": resolved_redirect,
    }


@router.post("/api/auth/google/callback", response_model=AuthResponse)
def google_oauth_callback(
    payload: GoogleAuthCallbackRequest,
    db: Session = Depends(get_db),
):
    settings = get_settings()
    if not settings.google_oauth_code_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google OAuth code flow is not configured on the server.",
        )

    state_payload = verify_and_consume_google_oauth_state(payload.state)
    if not state_payload:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired Google OAuth state. Please try signing in again.",
        )

    state_redirect_uri = str(state_payload.get("redirect_uri") or "").strip().rstrip("/")
    allowed_uris = _allowed_google_redirect_uris(settings)
    if state_redirect_uri not in allowed_uris:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Untrusted OAuth state redirect URI.",
        )
    if payload.redirect_uri and payload.redirect_uri.strip().rstrip("/") != state_redirect_uri:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="OAuth redirect URI mismatch.",
        )

    profile_info = _exchange_google_code_for_profile(
        code=payload.code,
        redirect_uri=state_redirect_uri,
        settings=settings,
    )

    user, token = _upsert_google_user(
        db,
        google_sub=str(profile_info["sub"]),
        email=str(profile_info["email"]).lower(),
        display_name=str(profile_info["name"]),
        avatar_url=str(profile_info["avatar_url"]) if profile_info.get("avatar_url") else None,
    )
    return {"access_token": token, "token_type": "bearer", "user": user}


@router.post("/api/auth/google/token", response_model=AuthResponse)
def google_id_token_sign_in(
    payload: GoogleIdTokenRequest,
    db: Session = Depends(get_db),
):
    settings = get_settings()
    if not settings.google_client_id_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google Sign-In requires GOOGLE_CLIENT_ID on the server.",
        )

    profile_info = _verify_google_id_token(payload.credential, settings)
    user, token = _upsert_google_user(
        db,
        google_sub=str(profile_info["sub"]),
        email=str(profile_info["email"]).lower(),
        display_name=str(profile_info["name"]),
        avatar_url=str(profile_info["avatar_url"]) if profile_info.get("avatar_url") else None,
    )
    return {"access_token": token, "token_type": "bearer", "user": user}


@router.get("/api/users/me", response_model=UserOut)
def get_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.profile:
        current_user.profile.digital_twin_summary = hindsight_service.build_digital_twin(
            db, current_user
        )
        db.commit()
        db.refresh(current_user)
    return current_user


def _serialize_travel_preferences(current_user: User, db: Session) -> dict:
    twin = hindsight_service.build_digital_twin(db, current_user)
    profile = current_user.profile
    return {
        "user_id": current_user.id,
        "name": current_user.name,
        "email": current_user.email,
        "home_city": current_user.home_city,
        "auth_provider": current_user.auth_provider or "local",
        "avatar_url": current_user.avatar_url,
        "preferred_transportation": profile.preferred_transportation if profile else "train",
        "budget_preference": profile.budget_preference if profile else "balanced",
        "spending_preference": profile.budget_preference if profile else "balanced",
        "accommodation_preference": profile.accommodation_preference if profile else "boutique_hotel",
        "food_preferences": profile.food_preferences if profile else [],
        "interests": profile.interests if profile else [],
        "comfort_preferences": profile.comfort_preferences if profile else [],
        "preferred_travel_pace": profile.preferred_travel_pace if profile else "moderate",
        "accessibility_requirements": profile.accessibility_requirements if profile else "",
        "preferred_departure_time": (profile.preferred_departure_time or "any") if profile else "any",
        "preferred_train_class": (profile.preferred_train_class or "3A") if profile else "3A",
        "preferred_flight_cabin": (profile.preferred_flight_cabin or "economy") if profile else "economy",
        "preferred_airline": (profile.preferred_airline or "") if profile else "",
        "preferred_airlines": (profile.preferred_airlines or []) if profile else [],
        "max_journey_duration_hours": profile.max_journey_duration_hours if profile else None,
        "direct_journey_only": bool(profile.direct_journey_only) if profile else False,
        "travel_party_type": (profile.travel_party_type or "friends") if profile else "friends",
        "default_budget_inr": (profile.default_budget_inr or 15000.0) if profile else 15000.0,
        "max_trip_budget_inr": profile.max_trip_budget_inr if profile else None,
        "preferred_accommodation_budget_inr": profile.preferred_accommodation_budget_inr if profile else None,
        "preferred_trip_duration_days": (profile.preferred_trip_duration_days or 4) if profile else 4,
        "preferred_seasons": (profile.preferred_seasons or []) if profile else [],
        "personalization_enabled": (
            True if (not profile or profile.personalization_enabled is None) else bool(profile.personalization_enabled)
        ),
        "dismissed_inferred_traits": (profile.dismissed_inferred_traits or []) if profile else [],
        "corrected_inferred_traits": (profile.corrected_inferred_traits or {}) if profile else {},
        "digital_twin": twin,
    }


def _apply_travel_preferences_update(
    payload: TravelProfileUpdate,
    current_user: User,
    db: Session,
) -> dict:
    if payload.name is not None:
        current_user.name = payload.name.strip()
    if payload.home_city is not None:
        current_user.home_city = payload.home_city.strip()

    profile = current_user.profile
    if not profile:
        profile = TravelProfile(user_id=current_user.id)
        db.add(profile)

    if payload.spending_preference is not None and payload.budget_preference is None:
        sp = payload.spending_preference.strip().lower()
        profile.budget_preference = "balanced" if sp == "moderate" else sp

    for field in (
        "preferred_transportation",
        "budget_preference",
        "accommodation_preference",
        "food_preferences",
        "interests",
        "comfort_preferences",
        "preferred_travel_pace",
        "accessibility_requirements",
        "preferred_departure_time",
        "preferred_train_class",
        "preferred_flight_cabin",
        "preferred_airline",
        "preferred_airlines",
        "max_journey_duration_hours",
        "direct_journey_only",
        "travel_party_type",
        "default_budget_inr",
        "max_trip_budget_inr",
        "preferred_accommodation_budget_inr",
        "preferred_trip_duration_days",
        "preferred_seasons",
        "personalization_enabled",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(profile, field, val)

    db.flush()
    twin = hindsight_service.build_digital_twin(db, current_user)
    profile.digital_twin_summary = twin
    db.commit()
    db.refresh(current_user)

    return {
        "message": "Travel preferences & Digital Twin updated.",
        "user": {
            "id": current_user.id,
            "name": current_user.name,
            "email": current_user.email,
            "home_city": current_user.home_city,
            "auth_provider": current_user.auth_provider or "local",
            "avatar_url": current_user.avatar_url,
        },
        "preferences": _serialize_travel_preferences(current_user, db),
        "digital_twin": twin,
    }


@router.get("/api/users/me/preferences")
@router.get("/api/profile/travel-preferences")
def get_preferences(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _serialize_travel_preferences(current_user, db)


@router.put("/api/users/me/preferences")
@router.put("/api/profile/travel-preferences")
def update_preferences(
    payload: TravelProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _apply_travel_preferences_update(payload, current_user, db)
