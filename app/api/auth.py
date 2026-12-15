from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import COOKIE_NAME, csrf_guard, current_user
from app.core.config import get_settings
from app.core.errors import ApiError
from app.core.security import create_token, hash_password, verify_password
from app.db.session import get_db
from app.models.entities import UserProfile
from app.services import auth as svc

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginIn(BaseModel):
    email: str
    password: str = Field(max_length=256)


class RegisterIn(LoginIn):
    display_name: str = Field(default="", max_length=120)


class PasswordIn(BaseModel):
    current_password: str = Field(max_length=256)
    new_password: str = Field(max_length=256)


def user_view(u: UserProfile) -> dict:
    return {"id": u.id, "email": u.email, "display_name": u.display_name, "role": u.role}


def _set_cookie(response: Response, user: UserProfile) -> None:
    s = get_settings()
    ttl = s.session_ttl_minutes * 60
    response.set_cookie(COOKIE_NAME, create_token(s.secret_key, user.id, user.session_version, ttl),
                        max_age=ttl, httponly=True, samesite="strict", secure=s.cookie_secure,
                        path="/")


@router.get("/config")
def public_config():
    return {"self_registration": get_settings().allow_self_registration}


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    csrf_guard(request)
    user = svc.authenticate(db, get_settings(), body.email, body.password)
    _set_cookie(response, user)
    return user_view(user)


@router.post("/register", status_code=201)
def register(body: RegisterIn, request: Request, response: Response,
             db: Session = Depends(get_db)):
    csrf_guard(request)
    s = get_settings()
    if not s.allow_self_registration:
        raise ApiError(403, "REGISTRATION_DISABLED", "Ask an administrator to create your account.")
    user = svc.create_user(db, s, body.email, body.password, body.display_name, "CANDIDATE")
    _set_cookie(response, user)
    return user_view(user)


@router.post("/logout")
def logout(request: Request, response: Response):
    csrf_guard(request)
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"ok": True}


@router.get("/me")
def me(user: UserProfile = Depends(current_user)):
    return user_view(user)


@router.post("/password")
def change_password(body: PasswordIn, response: Response, user: UserProfile = Depends(current_user),
                    db: Session = Depends(get_db)):
    if not verify_password(body.current_password, user.password_hash):
        raise ApiError(403, "INVALID_CREDENTIALS", "Current password is incorrect.")
    svc.check_password_strength(get_settings(), body.new_password)
    user.password_hash = hash_password(body.new_password)
    user.session_version += 1  # signs out every other session
    db.commit()
    _set_cookie(response, user)
    return {"ok": True}
