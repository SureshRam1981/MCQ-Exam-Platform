"""Users, login (with lockout), registration, bootstrap admin."""
import re
from datetime import UTC, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ApiError
from app.core.security import hash_password, verify_password
from app.models.entities import UserProfile, utc_now


def _aware(dt):
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


ROLES = ("ADMIN", "CANDIDATE")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalise_email(email: str) -> str:
    email = (email or "").strip().lower()
    if not _EMAIL.match(email) or len(email) > 255:
        raise ApiError(422, "INVALID_EMAIL", "Enter a valid email address.")
    return email


def check_password_strength(settings: Settings, password: str) -> None:
    if len(password or "") < settings.min_password_length:
        raise ApiError(422, "WEAK_PASSWORD",
                       f"Password must be at least {settings.min_password_length} characters.")


def create_user(db: Session, settings: Settings, email: str, password: str, display_name: str,
                role: str = "CANDIDATE") -> UserProfile:
    if role not in ROLES:
        raise ApiError(422, "INVALID_ROLE", "Role must be ADMIN or CANDIDATE.")
    email = normalise_email(email)
    check_password_strength(settings, password)
    user = UserProfile(email=email, password_hash=hash_password(password), role=role,
                       display_name=(display_name or email.split("@")[0]).strip()[:120])
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(409, "EMAIL_TAKEN", "An account with this email already exists.") from exc
    return user


def authenticate(db: Session, settings: Settings, email: str, password: str) -> UserProfile:
    bad = ApiError(401, "INVALID_CREDENTIALS", "Incorrect email or password.")
    user = db.scalar(select(UserProfile).where(UserProfile.email == (email or "").strip().lower()))
    now = utc_now()
    if not user:
        verify_password(password, "scrypt$16384$8$1$AAAAAAAAAAAAAAAAAAAAAA==$AAAA")  # equalise timing
        raise bad
    if user.locked_until and _aware(user.locked_until) > now:
        raise ApiError(429, "ACCOUNT_LOCKED", "Too many failed sign-ins. Try again later.")
    if not user.is_active or not verify_password(password, user.password_hash):
        if user.is_active:
            user.failed_logins += 1
            if user.failed_logins >= settings.max_failed_logins:
                user.locked_until = now + timedelta(minutes=settings.lockout_minutes)
                user.failed_logins = 0
            db.commit()
        raise bad
    user.failed_logins, user.locked_until, user.last_login_at = 0, None, now
    db.commit()
    return user


def bootstrap_admin(db: Session, settings: Settings) -> UserProfile | None:
    """Create the first administrator from env. The legacy single local user (if any) is
    adopted so its attempt history is not orphaned."""
    if not (settings.bootstrap_admin_email and settings.bootstrap_admin_password):
        return None
    email = normalise_email(settings.bootstrap_admin_email)
    existing = db.scalar(select(UserProfile).where(UserProfile.email == email))
    if existing:
        return existing
    if db.scalar(select(UserProfile).where(UserProfile.role == "ADMIN",
                                           UserProfile.email.is_not(None))):
        return None  # an admin already exists; never create more implicitly
    legacy = db.scalar(select(UserProfile).where(UserProfile.email.is_(None))
                       .order_by(UserProfile.created_at))
    if legacy:
        check_password_strength(settings, settings.bootstrap_admin_password)
        legacy.email, legacy.role = email, "ADMIN"
        legacy.password_hash = hash_password(settings.bootstrap_admin_password)
        db.commit()
        return legacy
    return create_user(db, settings, email, settings.bootstrap_admin_password,
                       "Administrator", "ADMIN")
