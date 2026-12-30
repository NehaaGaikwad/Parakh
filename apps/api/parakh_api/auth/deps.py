"""FastAPI dependencies: session resolution, CSRF/Origin checks and role gates."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from ..config import Settings
from ..errors import ApiError
from ..persistence.database import database_session
from ..persistence.models import PRIVILEGED_ROLES, AuthSessionModel, UserModel
from . import security, service

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


@dataclass(frozen=True, slots=True)
class AuthContext:
    user: UserModel
    session: AuthSessionModel

    @property
    def is_privileged(self) -> bool:
        return self.user.role in PRIVILEGED_ROLES


def app_settings(request: Request) -> Settings:
    return request.app.state.settings


def verify_origin(request: Request) -> None:
    """Reject browser requests from origins we do not serve. Non-browser clients send no Origin."""
    origin = request.headers.get("origin")
    if origin is not None and origin.rstrip("/") not in request.app.state.settings.web_origins:
        raise ApiError(status_code=403, code="origin_not_allowed", message="This request origin is not allowed.")


def optional_auth(request: Request, db: Session = Depends(database_session)) -> AuthContext | None:
    settings = app_settings(request)
    token = request.cookies.get(settings.session_cookie_name)
    if not token:
        return None
    resolved = service.resolve_session(db, token, settings)
    if resolved is None:
        return None
    return AuthContext(user=resolved[1], session=resolved[0])


def require_auth(request: Request, context: AuthContext | None = Depends(optional_auth)) -> AuthContext:
    if context is None:
        raise ApiError(status_code=401, code="not_authenticated", message="Sign in to continue.")
    if request.method not in SAFE_METHODS:
        verify_origin(request)
        supplied = request.headers.get("x-csrf-token", "")
        if not supplied or not security.constant_time_equals(supplied, context.session.csrf_token):
            raise ApiError(status_code=403, code="csrf_failed", message="The request could not be verified. Refresh and try again.")
    return context


def require_roles(*roles: str) -> Callable[[AuthContext], AuthContext]:
    """Gate on the role stored in the database now, so demotion takes effect immediately."""

    def dependency(context: AuthContext = Depends(require_auth)) -> AuthContext:
        if context.user.role not in roles:
            raise ApiError(status_code=403, code="forbidden", message="You do not have permission to do this.")
        return context

    return dependency


require_reviewer = require_roles(*PRIVILEGED_ROLES)
require_admin = require_roles("admin")


def client_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def limit_auth_attempts(request: Request) -> None:
    settings = app_settings(request)
    if not request.app.state.rate_limiter.allow(f"auth:{client_key(request)}", limit=settings.auth_rate_limit):
        raise ApiError(status_code=429, code="rate_limited", message="Too many attempts. Wait a minute and try again.")
