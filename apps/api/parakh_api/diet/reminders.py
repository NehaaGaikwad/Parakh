"""Durable reminders: rows are created from the plan, claimed once when due, then delivered.

The unique (user, key) pair makes creation idempotent, and a reminder is sent only by the
process that moves it from pending to sent.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from ..persistence.models import DietMealModel, DietProfileModel, DietReminderModel, DietReminderSettingsModel, PushSubscriptionModel
from . import push
from .planner import SLOT_NAMES, describe

logger = logging.getLogger("parakh.diet.reminders")
LATE_LIMIT = timedelta(hours=2)  # older than this is recorded as missed rather than sent

DEFAULT_SETTINGS: dict = {
    "meals": {"enabled": True, "disabled_slots": []},
    "preparation": {"enabled": False, "minutes_before": 30},
    "water": {"enabled": False, "every_minutes": 120, "start": "09:00", "end": "19:00"},
    "overview": {"enabled": True, "time": "07:30"},
    "weekly": {"enabled": False, "day": 6, "time": "18:00", "grocery": False},
    "quiet": {"enabled": True, "start": "22:00", "end": "07:00"},
    "paused_until": None,
}


def zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("Asia/Kolkata")


def aware(value: datetime) -> datetime:
    """SQLite returns naive values; everything stored is UTC."""
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def settings_for(session: Session, user_id: UUID) -> dict:
    row = session.get(DietReminderSettingsModel, user_id)
    return {**DEFAULT_SETTINGS, **(row.data if row else {})}


def _minutes(value: str) -> int:
    hours, minutes = value.split(":")
    return int(hours) * 60 + int(minutes)


def is_quiet(local: datetime, quiet: dict) -> bool:
    if not quiet["enabled"]:
        return False
    now, start, end = local.hour * 60 + local.minute, _minutes(quiet["start"]), _minutes(quiet["end"])
    return start <= now < end if start <= end else now >= start or now < end


def _planned(settings: dict, meals: list[DietMealModel], day: date, tz: ZoneInfo) -> list[tuple[str, str, str, str, datetime]]:
    """(key, kind, title, body, local time) for one local day."""
    at = lambda value: datetime.combine(day, time.fromisoformat(value), tz)  # noqa: E731
    found = []
    for meal in meals:
        if meal.status != "planned" or meal.slot in settings["meals"]["disabled_slots"]:
            continue
        label = SLOT_NAMES.get(meal.slot, meal.slot.replace("_", " ").title())
        names = meal.title or ", ".join(describe(item)["name"] for item in meal.items)
        if settings["meals"]["enabled"]:
            found.append((f"meal:{day}:{meal.slot}", "meal", f"{label} time", names[:390], at(meal.time)))
        if settings["preparation"]["enabled"]:
            before = at(meal.time) - timedelta(minutes=settings["preparation"]["minutes_before"])
            found.append((f"prep:{day}:{meal.slot}", "preparation", f"Get ready for {label.lower()}", names[:390], before))
    if settings["water"]["enabled"]:
        moment, end = at(settings["water"]["start"]), at(settings["water"]["end"])
        while moment <= end:
            found.append((f"water:{day}:{moment:%H%M}", "water", "Water break", "Have some water if you are thirsty.", moment))
            moment += timedelta(minutes=max(30, settings["water"]["every_minutes"]))
    if settings["overview"]["enabled"] and meals:
        found.append((f"day:{day}", "overview", "Today's plan", f"{len(meals)} meals are planned for today.", at(settings["overview"]["time"])))
    weekly = settings["weekly"]
    if weekly["enabled"] and day.weekday() == weekly["day"]:
        body = "Plan next week and check your ingredients." if weekly["grocery"] else "Plan next week's meals."
        found.append((f"week:{day}", "weekly", "Weekly planning", body, at(weekly["time"])))
    return found


def refresh(session: Session, user_id: UUID, *, now: datetime | None = None) -> None:
    """Bring pending reminders for today and tomorrow into line with the plan and settings."""
    now = now or datetime.now(UTC)
    profile = session.get(DietProfileModel, user_id)
    tz = zone(profile.data.get("timezone", "") if profile else "")
    settings = settings_for(session, user_id)
    today = now.astimezone(tz).date()
    paused = datetime.fromisoformat(settings["paused_until"]) if settings.get("paused_until") else None
    for day in (today, today + timedelta(days=1)):
        meals = list(session.scalars(select(DietMealModel).where(DietMealModel.user_id == user_id, DietMealModel.day == str(day))).all())
        wanted = _planned(settings, meals, day, tz)
        existing = {row.key: row for row in session.scalars(select(DietReminderModel).where(
            DietReminderModel.user_id == user_id, DietReminderModel.key.like(f"%:{day}%"))).all()}
        for key, kind, title, body, local in wanted:
            due = local.astimezone(UTC)
            silent = is_quiet(local, settings["quiet"]) or (paused is not None and due < aware(paused))
            row = existing.pop(key, None)
            if row is None:
                if due < now - timedelta(minutes=1):
                    continue  # do not create reminders for times already past
                session.add(DietReminderModel(user_id=user_id, key=key, kind=kind, title=title, body=body, due_at=due, status="quiet" if silent else "pending"))
            elif row.status in ("pending", "quiet"):
                row.title, row.body = title, body
                if not row.snoozed:
                    row.due_at, row.status = due, "quiet" if silent else "pending"
        for row in existing.values():  # no longer wanted: meal done, removed or switched off
            if row.status in ("pending", "quiet"):
                session.delete(row)
    session.execute(delete(DietReminderModel).where(DietReminderModel.user_id == user_id, DietReminderModel.due_at < now - timedelta(days=14)))
    try:
        session.commit()
    except IntegrityError:  # another process created the same reminders first
        session.rollback()


def claim_due(session: Session, *, now: datetime | None = None, user_id: UUID | None = None) -> list[DietReminderModel]:
    """Mark due reminders as sent, returning only those this call claimed."""
    now = now or datetime.now(UTC)
    query = select(DietReminderModel).where(DietReminderModel.status == "pending", DietReminderModel.due_at <= now)
    if user_id:
        query = query.where(DietReminderModel.user_id == user_id)
    claimed = []
    for row in session.scalars(query.limit(500)).all():
        status = "missed" if now - aware(row.due_at) > LATE_LIMIT else "sent"
        won = session.execute(update(DietReminderModel).where(DietReminderModel.id == row.id, DietReminderModel.status == "pending").values(status=status)).rowcount
        if won and status == "sent":
            claimed.append(row)
    session.commit()
    return claimed


def deliver(session: Session, reminders: list[DietReminderModel], sender=push.send) -> int:
    sent = 0
    for reminder in reminders:
        for subscription in session.scalars(select(PushSubscriptionModel).where(PushSubscriptionModel.user_id == reminder.user_id)).all():
            result = sender(subscription.endpoint, subscription.p256dh, subscription.auth,
                            {"title": reminder.title, "body": reminder.body, "tag": reminder.key, "url": "/diet"})
            sent += result == "sent"
            if result == "gone":
                session.delete(subscription)
    session.commit()
    return sent


def run_due(factory: sessionmaker[Session], *, now: datetime | None = None) -> int:
    """One scheduler pass over every user with a profile."""
    with factory() as session:
        for user_id in session.scalars(select(DietProfileModel.user_id)).all():
            refresh(session, user_id, now=now)
        return deliver(session, claim_due(session, now=now))


async def run_scheduler(factory: sessionmaker[Session], seconds: int = 60) -> None:
    while True:
        try:
            await asyncio.to_thread(run_due, factory)
        except Exception:
            logger.exception("diet.scheduler.failed")
        await asyncio.sleep(seconds)
