"""Account and session operations. Commits its own security-critical writes."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import Settings
from ..persistence.models import USER_ROLES, AuditEventModel, AuthSessionModel, UserModel
from . import security

TOUCH_INTERVAL = timedelta(minutes=1)  # avoid a write on every request


class EmailAlreadyRegistered(Exception):
    pass


class InvalidCredentials(Exception):
    """Unknown account, wrong password, locked or deactivated: deliberately indistinguishable."""


def utcnow() -> datetime:
    return datetime.now(UTC)


def aware(value: datetime) -> datetime:
    """SQLite returns naive datetimes; treat every stored timestamp as UTC."""
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def record_audit(session: Session, *, actor_id: UUID | None, event_type: str, target_type: str | None = None, target_id: object | None = None, detail: dict | None = None) -> None:
    """Add an audit row to the current transaction. Never pass secrets in `detail`."""
    session.add(AuditEventModel(actor_user_id=actor_id, event_type=event_type, target_type=target_type, target_id=str(target_id) if target_id is not None else None, detail=detail))


def register_user(session: Session, *, email: str, password: str, role: str = "user") -> UserModel:
    if role not in USER_ROLES:
        raise ValueError("Unknown role.")
    normalised = security.normalize_email(email)
    security.validate_new_password(password, normalised)
    if session.scalar(select(UserModel.id).where(UserModel.email == normalised)) is not None:
        raise EmailAlreadyRegistered
    user = UserModel(email=normalised, password_hash=security.hash_password(password), role=role)
    session.add(user)
    try:
        session.flush()
    except IntegrityError:  # concurrent registration of the same email
        session.rollback()
        raise EmailAlreadyRegistered from None
    record_audit(session, actor_id=user.id, event_type="auth.register", target_type="user", target_id=user.id)
    session.commit()
    return user


def authenticate(session: Session, *, email: str, password: str, settings: Settings) -> UserModel:
    try:
        normalised = security.normalize_email(email)
    except security.CredentialError:
        security.dummy_verify(password)
        raise InvalidCredentials from None
    user = session.scalar(select(UserModel).where(UserModel.email == normalised))
    now = utcnow()
    if user is None:
        security.dummy_verify(password)
        record_audit(session, actor_id=None, event_type="auth.login_failed", detail={"reason": "unknown_account"})
        session.commit()
        raise InvalidCredentials
    locked = user.locked_until is not None and aware(user.locked_until) > now
    # Always verify, even when locked, so timing does not reveal lock state.
    password_ok = security.verify_password(user.password_hash, password)
    if locked or not user.is_active or not password_ok:
        if not locked and user.is_active and not password_ok:
            _register_failure(session, user, settings, now)
        record_audit(session, actor_id=user.id, event_type="auth.login_failed", detail={"reason": "locked" if locked else "inactive" if not user.is_active else "bad_password"})
        session.commit()
        raise InvalidCredentials
    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    if security.password_needs_rehash(user.password_hash):
        user.password_hash = security.hash_password(password)
    record_audit(session, actor_id=user.id, event_type="auth.login", target_type="user", target_id=user.id)
    session.commit()
    return user


def _register_failure(session: Session, user: UserModel, settings: Settings, now: datetime) -> None:
    user.failed_login_count += 1
    if user.failed_login_count >= settings.lockout_threshold:
        user.locked_until = now + timedelta(seconds=settings.lockout_seconds)
        user.failed_login_count = 0
        record_audit(session, actor_id=user.id, event_type="auth.account_locked", target_type="user", target_id=user.id)


def create_session(session: Session, user: UserModel, settings: Settings, *, user_agent: str | None) -> tuple[str, AuthSessionModel]:
    now = utcnow()
    token, token_hash = security.new_session_token()
    row = AuthSessionModel(
        user_id=user.id, token_hash=token_hash, csrf_token=security.new_csrf_token(),
        created_at=now, last_seen_at=now, expires_at=now + timedelta(seconds=settings.session_absolute_seconds),
        user_agent=(user_agent or "")[:300] or None,
    )
    session.add(row)
    session.commit()
    return token, row


def resolve_session(session: Session, token: str, settings: Settings) -> tuple[AuthSessionModel, UserModel] | None:
    row = session.scalar(select(AuthSessionModel).where(AuthSessionModel.token_hash == security.hash_token(token)))
    if row is None or row.revoked_at is not None:
        return None
    now = utcnow()
    idle_deadline = aware(row.last_seen_at) + timedelta(seconds=settings.session_idle_seconds)
    if aware(row.expires_at) <= now or idle_deadline <= now:
        return None
    user = session.get(UserModel, row.user_id)
    if user is None or not user.is_active:
        return None
    if now - aware(row.last_seen_at) > TOUCH_INTERVAL:
        row.last_seen_at = now
        session.commit()
    return row, user


def revoke_session(session: Session, session_id: UUID) -> None:
    session.execute(update(AuthSessionModel).where(AuthSessionModel.id == session_id, AuthSessionModel.revoked_at.is_(None)).values(revoked_at=utcnow()))
    session.commit()


def revoke_user_sessions(session: Session, user_id: UUID, *, except_session_id: UUID | None = None) -> None:
    stmt = update(AuthSessionModel).where(AuthSessionModel.user_id == user_id, AuthSessionModel.revoked_at.is_(None))
    if except_session_id is not None:
        stmt = stmt.where(AuthSessionModel.id != except_session_id)
    session.execute(stmt.values(revoked_at=utcnow()))
    session.commit()


def change_password(session: Session, user: UserModel, *, current_password: str, new_password: str, keep_session_id: UUID, settings: Settings) -> None:
    if not security.verify_password(user.password_hash, current_password):
        _register_failure(session, user, settings, utcnow())
        record_audit(session, actor_id=user.id, event_type="auth.password_change_failed")
        session.commit()
        raise InvalidCredentials
    security.validate_new_password(new_password, user.email)
    user.password_hash = security.hash_password(new_password)
    user.password_changed_at = utcnow()
    user.failed_login_count = 0
    record_audit(session, actor_id=user.id, event_type="auth.password_changed", target_type="user", target_id=user.id)
    session.commit()
    revoke_user_sessions(session, user.id, except_session_id=keep_session_id)


def reauthenticate(session: Session, user: UserModel, *, password: str, settings: Settings) -> None:
    """Confirm the signed-in user's password before a destructive action. Failures count toward lockout."""
    if not security.verify_password(user.password_hash, password):
        _register_failure(session, user, settings, utcnow())
        record_audit(session, actor_id=user.id, event_type="auth.reauthentication_failed")
        session.commit()
        raise InvalidCredentials


def set_role(session: Session, *, actor: UserModel, target_id: UUID, role: str) -> UserModel | None:
    if role not in USER_ROLES:
        raise ValueError("Unknown role.")
    target = session.get(UserModel, target_id)
    if target is None:
        return None
    previous = target.role
    target.role = role
    record_audit(session, actor_id=actor.id, event_type="admin.role_changed", target_type="user", target_id=target.id, detail={"from": previous, "to": role})
    session.commit()
    return target
