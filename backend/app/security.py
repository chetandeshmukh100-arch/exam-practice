"""Password hashing, login tokens and login throttling (standard library + PyJWT only)."""
import hashlib
import hmac
import os
import secrets
import time

import jwt

from .config import settings

_N, _R, _P = 2**14, 8, 1
AUDIENCE = "selective-practice"
_secret = settings.jwt_secret or secrets.token_urlsafe(48)


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    h = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    return f"scrypt${_N}${_R}${_P}${salt.hex()}${h.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt, expected = stored.split("$")
        if scheme != "scrypt":
            return False
        h = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r),
                           p=int(p), dklen=len(bytes.fromhex(expected)))
        return hmac.compare_digest(h, bytes.fromhex(expected))
    except (ValueError, TypeError):
        return False


# Verified against when the username does not exist, so timing does not reveal valid names.
DUMMY_HASH = hash_password("not-a-real-password")


def create_token(profile_id: int) -> str:
    now = int(time.time())
    return jwt.encode({"sub": str(profile_id), "aud": AUDIENCE, "iat": now,
                       "exp": now + settings.token_hours * 3600}, _secret, algorithm="HS256")


def decode_token(token: str) -> int | None:
    """Return the profile id, or None if the token is invalid or expired."""
    try:
        claims = jwt.decode(token, _secret, algorithms=["HS256"], audience=AUDIENCE,
                            options={"require": ["exp", "sub"]})
        return int(claims["sub"])
    except (jwt.PyJWTError, ValueError, KeyError):
        return None


# --- login throttle: too many recent failures for a username -> temporary block ---
_failures: dict[str, list[float]] = {}


def _clock() -> float:
    return time.time()


def throttled(username: str) -> int:
    """Seconds to wait before another try, or 0."""
    now = _clock()
    recent = [t for t in _failures.get(username, []) if now - t < settings.login_window_seconds]
    _failures[username] = recent
    if len(recent) >= settings.login_max_failures:
        return int(settings.login_window_seconds - (now - recent[0])) + 1
    return 0


def record_failure(username: str) -> None:
    _failures.setdefault(username, []).append(_clock())


def clear_failures(username: str) -> None:
    _failures.pop(username, None)
