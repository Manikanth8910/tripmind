from datetime import datetime, timedelta, timezone
import secrets
import threading
import time
from typing import Any, Optional
import bcrypt
from jose import JWTError, jwt
from app.core.config import get_settings

ALGORITHM = "HS256"

_OAUTH_STATE_LOCK = threading.Lock()
_CONSUMED_OAUTH_JTIS: dict[str, float] = {}


def hash_password(password: str) -> str:
    pwd_bytes = password.encode("utf-8")
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(pwd_bytes, salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"), hashed_password.encode("utf-8")
        )
    except Exception:
        return False


def create_access_token(subject: str | int, expires_delta: Optional[timedelta] = None) -> str:
    settings = get_settings()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    to_encode = {"sub": str(subject), "exp": expire}
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> Optional[str]:
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[ALGORITHM])
        sub = payload.get("sub")
        return str(sub) if sub is not None else None
    except JWTError:
        return None


def create_google_oauth_state(redirect_uri: str, expires_minutes: int = 10) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "purpose": "google_oauth_state",
        "redirect_uri": redirect_uri,
        "jti": secrets.token_urlsafe(16),
        "iat": int(now.timestamp()),
        "exp": now + timedelta(minutes=expires_minutes),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=ALGORITHM)


def verify_and_consume_google_oauth_state(state_token: str) -> Optional[dict[str, Any]]:
    settings = get_settings()
    try:
        payload = jwt.decode(state_token, settings.SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        return None

    if payload.get("purpose") != "google_oauth_state":
        return None
    jti = payload.get("jti")
    redirect_uri = payload.get("redirect_uri")
    exp = payload.get("exp")
    if not jti or not redirect_uri or exp is None:
        return None

    now_ts = time.time()
    with _OAUTH_STATE_LOCK:
        expired = [k for k, v in _CONSUMED_OAUTH_JTIS.items() if v < now_ts]
        for k in expired:
            _CONSUMED_OAUTH_JTIS.pop(k, None)
        if jti in _CONSUMED_OAUTH_JTIS:
            return None
        _CONSUMED_OAUTH_JTIS[str(jti)] = float(exp)
        if len(_CONSUMED_OAUTH_JTIS) > 5000:
            oldest_key = next(iter(_CONSUMED_OAUTH_JTIS))
            _CONSUMED_OAUTH_JTIS.pop(oldest_key, None)

    return payload
