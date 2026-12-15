"""Request authentication: signed cookie -> user, role checks, CSRF guard."""
from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ApiError
from app.core.security import read_token
from app.db.session import get_db
from app.models.entities import UserProfile

COOKIE_NAME = "gmep_session"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def csrf_guard(request: Request) -> None:
    """State-changing calls must carry a custom header. Browsers will not add it to
    cross-site form posts, and we expose no CORS, so forged requests are rejected."""
    if request.method not in SAFE_METHODS and request.headers.get("x-requested-with") != "gmep":
        raise ApiError(403, "CSRF_REJECTED", "Missing X-Requested-With header.")


def current_user(request: Request, db: Session = Depends(get_db)) -> UserProfile:
    csrf_guard(request)
    payload = read_token(get_settings().secret_key, request.cookies.get(COOKIE_NAME))
    user = db.get(UserProfile, payload["uid"]) if payload else None
    if (not user or not user.is_active or not user.email
            or user.session_version != payload.get("ver")):
        raise ApiError(401, "NOT_AUTHENTICATED", "Please sign in.")
    return user


def require_admin(user: UserProfile = Depends(current_user)) -> UserProfile:
    if user.role != "ADMIN":
        raise ApiError(403, "FORBIDDEN", "Administrator access required.")
    return user
