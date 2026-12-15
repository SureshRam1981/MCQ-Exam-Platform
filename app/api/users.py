"""Administrator-only user management."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.core.config import get_settings
from app.core.errors import ApiError
from app.core.security import hash_password
from app.db.session import get_db
from app.models.entities import UserProfile
from app.services import auth as svc

router = APIRouter(prefix="/admin/users", tags=["admin"], dependencies=[Depends(require_admin)])


class UserIn(BaseModel):
    email: str
    password: str = Field(max_length=256)
    display_name: str = Field(default="", max_length=120)
    role: str = "CANDIDATE"


class UserPatch(BaseModel):
    role: str | None = None
    is_active: bool | None = None
    password: str | None = Field(default=None, max_length=256)


def _view(u: UserProfile) -> dict:
    return {"id": u.id, "email": u.email, "display_name": u.display_name, "role": u.role,
            "is_active": u.is_active,
            "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None}


@router.get("")
def list_users(db: Session = Depends(get_db)):
    return [_view(u) for u in db.scalars(
        select(UserProfile).where(UserProfile.email.is_not(None)).order_by(UserProfile.email))]


@router.post("", status_code=201)
def create(body: UserIn, db: Session = Depends(get_db)):
    return _view(svc.create_user(db, get_settings(), body.email, body.password,
                                 body.display_name, body.role))


@router.patch("/{user_id}")
def patch(user_id: str, body: UserPatch, admin: UserProfile = Depends(require_admin),
          db: Session = Depends(get_db)):
    user = db.get(UserProfile, user_id)
    if not user or not user.email:
        raise ApiError(404, "USER_NOT_FOUND", "Unknown user.")
    if user.id == admin.id and (body.is_active is False or (body.role and body.role != "ADMIN")):
        raise ApiError(409, "CANNOT_DEMOTE_SELF", "You cannot deactivate or demote yourself.")
    if body.role is not None:
        if body.role not in svc.ROLES:
            raise ApiError(422, "INVALID_ROLE", "Role must be ADMIN or CANDIDATE.")
        user.role = body.role
    if body.is_active is not None:
        user.is_active = body.is_active
    if body.password:
        svc.check_password_strength(get_settings(), body.password)
        user.password_hash = hash_password(body.password)
        user.failed_logins, user.locked_until = 0, None
    user.session_version += 1  # any change signs the user out everywhere
    db.commit()
    return _view(user)
