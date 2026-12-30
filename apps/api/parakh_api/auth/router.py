"""HTTP surface for accounts, sessions and administrator role management."""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from ..errors import ApiError
from ..persistence.database import database_session
from ..persistence.models import UserModel
from . import security, service
from .deps import AuthContext, app_settings, limit_auth_attempts, optional_auth, require_admin, require_auth, verify_origin

router = APIRouter(tags=["auth"])


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(max_length=320)
    password: str = Field(max_length=1024)  # hard transport bound; policy limits are enforced in the service


class PasswordChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_password: str = Field(max_length=1024)
    new_password: str = Field(max_length=1024)


class RoleChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["user", "reviewer", "admin"]


def user_payload(user: UserModel) -> dict[str, Any]:
    return {"id": str(user.id), "email": user.email, "role": user.role}


def _start_session(request: Request, response: Response, db: Session, user: UserModel) -> dict[str, Any]:
    settings = app_settings(request)
    # Session fixation hygiene: a login from a browser that already holds a session retires that session.
    existing = optional_auth(request, db)
    if existing is not None:
        service.revoke_session(db, existing.session.id)
    token, row = service.create_session(db, user, settings, user_agent=request.headers.get("user-agent"))
    response.set_cookie(
        settings.session_cookie_name, token, max_age=settings.session_absolute_seconds,
        httponly=True, secure=settings.cookie_secure, samesite=settings.cookie_samesite, path="/",
    )
    return {"user": user_payload(user), "csrf_token": row.csrf_token}


@router.post("/auth/register", status_code=status.HTTP_201_CREATED)
def register(payload: Credentials, request: Request, response: Response, db: Session = Depends(database_session), _: None = Depends(limit_auth_attempts)) -> dict[str, Any]:
    verify_origin(request)
    try:
        user = service.register_user(db, email=payload.email, password=payload.password)
    except security.CredentialError as exc:
        raise ApiError(status_code=422, code="invalid_credentials_format", message=str(exc)) from None
    except service.EmailAlreadyRegistered:
        # Known trade-off: without email verification this reveals that the address is registered.
        raise ApiError(status_code=409, code="email_unavailable", message="That email address cannot be used. Try signing in instead.") from None
    return _start_session(request, response, db, user)


@router.post("/auth/login")
def login(payload: Credentials, request: Request, response: Response, db: Session = Depends(database_session), _: None = Depends(limit_auth_attempts)) -> dict[str, Any]:
    verify_origin(request)
    try:
        user = service.authenticate(db, email=payload.email, password=payload.password, settings=app_settings(request))
    except service.InvalidCredentials:
        raise ApiError(status_code=401, code="invalid_credentials", message="The email or password is incorrect, or the account is temporarily locked.") from None
    return _start_session(request, response, db, user)


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, db: Session = Depends(database_session), context: AuthContext | None = Depends(optional_auth)) -> Response:
    settings = app_settings(request)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    if context is not None:
        require_auth(request, context)  # CSRF/Origin: a cross-site page must not be able to sign users out
        service.revoke_session(db, context.session.id)
        service.record_audit(db, actor_id=context.user.id, event_type="auth.logout")
        db.commit()
    response.delete_cookie(settings.session_cookie_name, path="/", secure=settings.cookie_secure, httponly=True, samesite=settings.cookie_samesite)
    return response


@router.get("/auth/me")
def me(context: AuthContext = Depends(require_auth)) -> dict[str, Any]:
    return {"user": user_payload(context.user), "csrf_token": context.session.csrf_token}


@router.post("/auth/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(payload: PasswordChange, request: Request, db: Session = Depends(database_session), context: AuthContext = Depends(require_auth), _: None = Depends(limit_auth_attempts)) -> Response:
    try:
        service.change_password(db, context.user, current_password=payload.current_password, new_password=payload.new_password, keep_session_id=context.session.id, settings=app_settings(request))
    except service.InvalidCredentials:
        raise ApiError(status_code=403, code="invalid_credentials", message="The current password is incorrect.") from None
    except security.CredentialError as exc:
        raise ApiError(status_code=422, code="invalid_credentials_format", message=str(exc)) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/admin/users/{user_id}/role")
def change_role(user_id: UUID, payload: RoleChange, db: Session = Depends(database_session), context: AuthContext = Depends(require_admin)) -> dict[str, Any]:
    if user_id == context.user.id:
        raise ApiError(status_code=409, code="cannot_change_own_role", message="Administrators cannot change their own role; ask another administrator.")
    target = service.set_role(db, actor=context.user, target_id=user_id, role=payload.role)
    if target is None:
        raise ApiError(status_code=404, code="user_not_found", message="The user was not found.")
    return {"user": user_payload(target)}
