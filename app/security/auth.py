"""Real authentication — bcrypt password hashing + JWT sessions.

This is intentionally local and simple (no OAuth, no external identity
provider). A login produces a signed JWT; subsequent API calls present it
as a `Bearer` token.

Security note — clearance changes take effect immediately:
the JWT carries only the user id, never the clearance level. Every request
re-loads the user row from SQLite, so an admin lowering someone's clearance
instantly restricts that user's retrieval access on their very next query.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt
import jwt
from fastapi import HTTPException, Request

from app import config
from app.storage.database import get_db

# bcrypt operates on at most 72 bytes; longer passwords are truncated.
_BCRYPT_MAX_BYTES = 72


# --- password hashing -----------------------------------------------------
def hash_password(password: str) -> str:
    """Hash a plaintext password with bcrypt; returns a UTF-8 string."""
    pw = password.encode("utf-8")[:_BCRYPT_MAX_BYTES]
    return bcrypt.hashpw(pw, bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Constant-time check of a plaintext password against a bcrypt hash."""
    try:
        pw = password.encode("utf-8")[:_BCRYPT_MAX_BYTES]
        return bcrypt.checkpw(pw, password_hash.encode("utf-8"))
    except (ValueError, TypeError):
        return False


# --- JWT session tokens ---------------------------------------------------
def create_access_token(user_id: int, username: str) -> str:
    """Issue a signed JWT for a logged-in user."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "username": username,
        "iat": now,
        "exp": now + timedelta(hours=config.JWT_EXPIRY_HOURS),
    }
    return jwt.encode(payload, config.JWT_SECRET_KEY,
                      algorithm=config.JWT_ALGORITHM)


def decode_token(token: str) -> dict:
    """Decode + verify a JWT. Raises jwt exceptions on invalid/expired tokens."""
    return jwt.decode(token, config.JWT_SECRET_KEY,
                      algorithms=[config.JWT_ALGORITHM])


# --- login ----------------------------------------------------------------
def authenticate(username: str, password: str) -> Optional[dict]:
    """Return the user row if credentials are valid, else None."""
    user = get_db().get_user_by_username(username.strip())
    if not user:
        return None
    if not verify_password(password, user["password_hash"]):
        return None
    return user


def public_user(user: dict) -> dict:
    """A user dict safe to return over the API (no password hash)."""
    return {
        "id": user["id"],
        "username": user["username"],
        "department": user["department"],
        "clearance_level": user["clearance_level"],
    }


# --- FastAPI dependencies -------------------------------------------------
def _extract_bearer(request: Request) -> Optional[str]:
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip() or None
    return None


def get_current_user_optional(request: Request) -> Optional[dict]:
    """Resolve the current user from a Bearer token, or None if absent/invalid.

    Used by endpoints that must keep working for legacy, unauthenticated
    callers (the original `role`-based flow).
    """
    token = _extract_bearer(request)
    if not token:
        return None
    try:
        payload = decode_token(token)
        user_id = int(payload["sub"])
    except Exception:
        return None
    # Re-load fresh so clearance/department changes apply immediately.
    return get_db().get_user_by_id(user_id)


def require_current_user(request: Request) -> dict:
    """Require a valid Bearer token; raises 401 otherwise."""
    user = get_current_user_optional(request)
    if user is None:
        raise HTTPException(status_code=401,
                            detail="Authentication required — please log in.")
    return user
