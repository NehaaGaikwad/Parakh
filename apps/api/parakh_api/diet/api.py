"""Diet plan endpoints. Every record is read and written only for the signed-in user."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Path, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..auth.deps import AuthContext, require_admin, require_auth
from ..errors import ApiError
from ..persistence.database import database_session
from ..persistence.models import (
    DietEventModel, DietMealModel, DietProfileModel, DietReminderModel, DietReminderSettingsModel, DietTemplateModel, PushSubscriptionModel,
)
from ..swaps import ALLERGENS
from . import evidence, planner, push, reminders
from .requirements import targets
from .safety import CONDITIONS, screen

router = APIRouter(prefix="/diet", tags=["diet"])
TIME = r"^([01]\d|2[0-3]):[0-5]\d$"
Slot = Literal["early_morning", "breakfast", "mid_morning", "lunch", "evening_snack", "dinner", "bedtime"]


class ProfileIn(BaseModel):
    age: int = Field(ge=5, le=100)
    sex: Literal["female", "male", "unspecified"] = "unspecified"
    height_cm: float = Field(ge=90, le=230)
    weight_kg: float = Field(ge=20, le=250)
    activity: Literal["sedentary", "moderate", "heavy"] = "sedentary"
    goal: Literal["healthy", "weight_loss", "weight_gain", "muscle", "balance", "consistency"] = "healthy"
    diet: Literal["any", "vegetarian", "vegan", "eggetarian", "nonvegetarian"] = "vegetarian"
    allergies: list[str] = Field(default_factory=list, max_length=10)
    dislikes: list[str] = Field(default_factory=list, max_length=30)
    favourites: list[str] = Field(default_factory=list, max_length=30)
    cuisines: list[Literal["north", "south", "west", "east"]] = Field(default_factory=list)
    conditions: list[str] = Field(default_factory=list, max_length=12)
    trimester: Literal[1, 2, 3] = 1
    baby_months: int = Field(default=0, ge=0, le=36)
    meals: dict[Slot, str] = Field(default_factory=lambda: {key: planner.DEFAULT_TIMES[key] for key in ("breakfast", "lunch", "evening_snack", "dinner")})
    wake_time: str | None = Field(default=None, pattern=TIME)
    sleep_time: str | None = Field(default=None, pattern=TIME)
    exercise_time: str | None = Field(default=None, pattern=TIME)
    cooking: Literal["self", "family", "mess"] = "self"
    kitchen: Literal["full", "basic", "none"] = "full"
    max_prep_minutes: int | None = Field(default=None, ge=0, le=240)
    timezone: str = Field(default="Asia/Kolkata", max_length=64)
    consent: bool

    @field_validator("meals")
    @classmethod
    def meal_times(cls, value: dict[str, str]) -> dict[str, str]:
        import re

        if not value or not all(re.match(TIME, entry) for entry in value.values()):
            raise ValueError("Choose at least one meal, each with a time like 08:30.")
        return value

    @field_validator("allergies", "conditions")
    @classmethod
    def known(cls, value: list[str], info) -> list[str]:
        options = ALLERGENS if info.field_name == "allergies" else CONDITIONS
        if any(item not in options for item in value):
            raise ValueError(f"Unknown value in {info.field_name}.")
        return value

    @field_validator("dislikes", "favourites")
    @classmethod
    def short(cls, value: list[str]) -> list[str]:
        return [item.strip()[:60] for item in value if item.strip()]


class PlanIn(BaseModel):
    start: date
    days: Literal[1, 7] = 7
    replace: bool = False


class MealUpdate(BaseModel):
    status: Literal["planned", "completed", "skipped"] | None = None
    time: str | None = Field(default=None, pattern=TIME)


class CustomMeal(BaseModel):
    day: date
    slot: Slot
    time: str = Field(pattern=TIME)
    title: str = Field(min_length=2, max_length=200)


class SwapItem(BaseModel):
    food_id: str = Field(max_length=60)


class Snooze(BaseModel):
    minutes: int = Field(ge=5, le=240)


class WaterSettings(BaseModel):
    enabled: bool
    every_minutes: int = Field(ge=30, le=480)
    start: str = Field(pattern=TIME)
    end: str = Field(pattern=TIME)


class MealReminderSettings(BaseModel):
    enabled: bool
    disabled_slots: list[Slot] = Field(default_factory=list)


class PreparationSettings(BaseModel):
    enabled: bool
    minutes_before: int = Field(ge=5, le=240)


class OverviewSettings(BaseModel):
    enabled: bool
    time: str = Field(pattern=TIME)


class WeeklySettings(BaseModel):
    enabled: bool
    day: int = Field(ge=0, le=6)
    time: str = Field(pattern=TIME)
    grocery: bool = False


class QuietSettings(BaseModel):
    enabled: bool
    start: str = Field(pattern=TIME)
    end: str = Field(pattern=TIME)


class ReminderSettings(BaseModel):
    meals: MealReminderSettings
    preparation: PreparationSettings
    water: WaterSettings
    overview: OverviewSettings
    weekly: WeeklySettings
    quiet: QuietSettings
    paused_until: datetime | None = None


class SubscriptionKeys(BaseModel):
    p256dh: str = Field(min_length=20, max_length=200)
    auth: str = Field(min_length=8, max_length=100)


class Subscription(BaseModel):
    endpoint: str = Field(max_length=1000)
    keys: SubscriptionKeys | None = None


class TemplateIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    content: str = Field(min_length=20, max_length=20000)
    professional_name: str = Field(min_length=3, max_length=200)
    qualifications: str = Field(min_length=2, max_length=300)
    registration: str | None = Field(default=None, max_length=200)
    expertise: str = Field(min_length=2, max_length=200)
    organisation: str | None = Field(default=None, max_length=300)
    source: str = Field(min_length=5, max_length=500)
    reuse_permission: str = Field(min_length=5, max_length=300)
    reviewed_on: date | None = None
    review_status: Literal["unverified", "verified", "withdrawn"] = "unverified"


def _profile(db: Session, context: AuthContext) -> dict:
    row = db.get(DietProfileModel, context.user.id)
    if not row:
        raise ApiError(status_code=404, code="no_diet_profile", message="Set up your diet profile first.")
    return row.data


def _meal(db: Session, context: AuthContext, meal_id: UUID) -> DietMealModel:
    row = db.get(DietMealModel, meal_id)
    if not row or row.user_id != context.user.id:  # another user's meal looks the same as a missing one
        raise ApiError(status_code=404, code="meal_not_found", message="That meal was not found.")
    return row


def _view(meal: DietMealModel) -> dict[str, object]:
    items = [planner.describe(item) for item in meal.items]
    return {
        "id": str(meal.id), "day": meal.day, "slot": meal.slot, "slot_name": planner.SLOT_NAMES[meal.slot], "time": meal.time,
        "status": meal.status, "substituted": meal.substituted, "title": meal.title, "items": items,
        "nutrition": planner.totals(items) if items else None,
    }


def _event(db: Session, user_id: UUID, kind: str) -> None:
    db.add(DietEventModel(user_id=user_id, kind=kind, created_at=datetime.now(UTC)))


def _profile_view(data: dict) -> dict[str, object]:
    screening = screen(data)
    return {"profile": data, "screening": screening, "targets": targets(data) if screening["allowed"] else None,
            "review_notice": evidence.REVIEW_NOTICE}


@router.get("/evidence")
def sources() -> dict[str, object]:
    return {"sources": evidence.SOURCES, "review_notice": evidence.REVIEW_NOTICE, "professionally_reviewed_templates": 0}


@router.get("/profile")
def read_profile(context: AuthContext = Depends(require_auth), db: Session = Depends(database_session)) -> dict[str, object]:
    row = db.get(DietProfileModel, context.user.id)
    return _profile_view(row.data) if row else {"profile": None, "screening": None, "targets": None, "review_notice": evidence.REVIEW_NOTICE}


_SHAPES_PLAN = ("age", "sex", "height_cm", "weight_kg", "activity", "goal", "diet", "allergies", "dislikes", "favourites", "cuisines",
                "conditions", "trimester", "baby_months", "meals", "cooking", "kitchen", "max_prep_minutes", "exercise_time")


@router.put("/profile")
def save_profile(body: ProfileIn, context: AuthContext = Depends(require_auth), db: Session = Depends(database_session)) -> dict[str, object]:
    if not body.consent:
        raise ApiError(status_code=422, code="consent_required", message="Please agree to us storing these details before saving them.")
    now, data = datetime.now(UTC), body.model_dump(mode="json")
    row = db.get(DietProfileModel, context.user.id)
    changed = bool(row) and any(row.data.get(key) != data.get(key) for key in _SHAPES_PLAN)
    if row:
        row.data, row.updated_at = data, now
    else:
        db.add(DietProfileModel(user_id=context.user.id, data=data, consent_at=now, updated_at=now))
    if changed or not screen(data)["allowed"]:
        # Meals built for the old details must not stay on the plan. Done, skipped and own meals are kept.
        db.execute(delete(DietMealModel).where(DietMealModel.user_id == context.user.id, DietMealModel.title.is_(None), DietMealModel.status == "planned"))
    db.commit()
    reminders.refresh(db, context.user.id)
    return _profile_view(data)


@router.delete("/profile", status_code=204)
def erase(context: AuthContext = Depends(require_auth), db: Session = Depends(database_session)) -> None:
    """Delete every diet record this user has."""
    for model in (DietEventModel, DietReminderModel, DietMealModel, PushSubscriptionModel, DietReminderSettingsModel, DietProfileModel):
        db.execute(delete(model).where(model.user_id == context.user.id))
    db.commit()


@router.post("/plan", status_code=201)
def generate(body: PlanIn, context: AuthContext = Depends(require_auth), db: Session = Depends(database_session)) -> dict[str, object]:
    profile = _profile(db, context)
    screening = screen(profile)
    if not screening["allowed"]:
        raise ApiError(status_code=409, code="needs_professional", message=" ".join(screening["reasons"]))
    target = targets(profile)
    days = [str(body.start + timedelta(days=index)) for index in range(body.days)]
    existing = list(db.scalars(select(DietMealModel).where(DietMealModel.user_id == context.user.id, DietMealModel.day.in_(days))).all())
    # Meals already eaten or skipped, and the user's own meals, are never overwritten.
    keep = {(row.day, row.slot) for row in existing if row.status != "planned" or row.title or not body.replace}
    for row in existing:
        if (row.day, row.slot) not in keep:
            db.delete(row)
    db.flush()
    # What was planned in the week before counts against repeating it.
    earlier = [str(body.start - timedelta(days=index)) for index in range(1, 8)]
    recent: dict[str, float] = {}
    for row in db.scalars(select(DietMealModel).where(DietMealModel.user_id == context.user.id, DietMealModel.day.in_(earlier))).all():
        for item in row.items:
            recent[item["food_id"]] = recent.get(item["food_id"], 0) + 0.3
    notes: set[str] = set(screening["notes"])
    salt = datetime.now(UTC).timestamp() if body.replace else ""
    for day in days:
        meals, day_notes = planner.build_day(profile, target, f"{context.user.id}:{day}:{salt}", recent)
        notes.update(day_notes)
        for meal in meals:
            if (day, meal["slot"]) not in keep:
                db.add(DietMealModel(user_id=context.user.id, day=day, status="planned", substituted=False, **meal))
        # Older repeats matter less each day.
        recent = {key: count * 0.8 for key, count in recent.items() if count > 0.2}
    db.commit()
    reminders.refresh(db, context.user.id)
    return {**read_plan(body.start, body.days, context, db), "notes": sorted(notes)}


@router.get("/plan")
def read_plan(start: date, days: int = Query(default=7, ge=1, le=31), context: AuthContext = Depends(require_auth), db: Session = Depends(database_session)) -> dict[str, object]:
    wanted = [str(start + timedelta(days=index)) for index in range(days)]
    rows = db.scalars(select(DietMealModel).where(DietMealModel.user_id == context.user.id, DietMealModel.day.in_(wanted))).all()
    result = []
    for day in wanted:
        meals = [_view(row) for row in sorted((row for row in rows if row.day == day), key=lambda row: row.time)]
        result.append({"day": day, "meals": meals, "nutrition": planner.totals([item for meal in meals for item in meal["items"]])})
    return {"days": result, "review_notice": evidence.REVIEW_NOTICE, "notes": [],
            "estimate_note": "Estimates from USDA ingredient values. Your recipe, oil, salt and portions will change them."}


@router.post("/meals", status_code=201)
def add_meal(body: CustomMeal, context: AuthContext = Depends(require_auth), db: Session = Depends(database_session)) -> dict[str, object]:
    """A meal the user writes themselves, for example from their own dietitian's plan."""
    _profile(db, context)
    row = db.scalar(select(DietMealModel).where(DietMealModel.user_id == context.user.id, DietMealModel.day == str(body.day), DietMealModel.slot == body.slot))
    if row:
        row.title, row.time, row.items, row.status = body.title.strip(), body.time, [], "planned"
    else:
        row = DietMealModel(user_id=context.user.id, day=str(body.day), slot=body.slot, time=body.time, title=body.title.strip(), items=[], status="planned", substituted=False)
        db.add(row)
    db.commit()
    reminders.refresh(db, context.user.id)
    return _view(row)


@router.put("/meals/{meal_id}")
def update_meal(meal_id: UUID, body: MealUpdate, context: AuthContext = Depends(require_auth), db: Session = Depends(database_session)) -> dict[str, object]:
    meal = _meal(db, context, meal_id)
    if body.status == "completed" and meal.status != "completed":
        # Judged on the person's own clock, with the time being saved if it changes in this request.
        zone = ZoneInfo(_profile(db, context).get("timezone") or "Asia/Kolkata")
        if datetime.now(zone) < datetime.fromisoformat(f"{meal.day}T{body.time or meal.time}").replace(tzinfo=zone):
            raise ApiError(status_code=409, code="meal_not_due", message="You can mark this meal done once its time has come.")
    if body.status and body.status != meal.status:
        meal.status = body.status
        if body.status != "planned":
            _event(db, context.user.id, body.status)
    if body.time and body.time != meal.time:
        meal.time = body.time
        # A new time is a new reminder, even if the old one was already sent.
        db.execute(delete(DietReminderModel).where(DietReminderModel.user_id == context.user.id, DietReminderModel.key.in_((f"meal:{meal.day}:{meal.slot}", f"prep:{meal.day}:{meal.slot}"))))
    db.commit()
    reminders.refresh(db, context.user.id)
    return _view(meal)


@router.get("/meals/{meal_id}/alternatives")
def meal_alternatives(
    meal_id: UUID, item: int = Query(default=0, ge=0, le=10), have: str = Query(default="", max_length=200),
    skip: str = Query(default="", max_length=600, pattern=r"^[a-z0-9,-]*$"),
    context: AuthContext = Depends(require_auth), db: Session = Depends(database_session),
) -> dict[str, object]:
    profile, meal = _profile(db, context), _meal(db, context, meal_id)
    screening = screen(profile)
    if not screening["allowed"]:
        raise ApiError(status_code=409, code="needs_professional", message=" ".join(screening["reasons"]))
    if item >= len(meal.items):
        raise ApiError(status_code=404, code="item_not_found", message="That food is not part of this meal.")
    others = tuple(entry["food_id"] for entry in meal.items)
    options = planner.alternatives(profile, meal.slot, meal.items[item], f"{context.user.id}:{meal.day}", have=have, skip=(*others, *filter(None, skip.split(","))))
    return {"options": options}


@router.put("/meals/{meal_id}/items/{item}")
def replace_item(
    meal_id: UUID, body: SwapItem, item: int = Path(ge=0, le=10),
    context: AuthContext = Depends(require_auth), db: Session = Depends(database_session),
) -> dict[str, object]:
    profile, meal = _profile(db, context), _meal(db, context, meal_id)
    food = planner.library().get(body.food_id)
    if item >= len(meal.items) or not food or not screen(profile)["allowed"] or not planner.allowed(food, profile):
        raise ApiError(status_code=422, code="not_suitable", message="That food does not fit your profile.")
    current = planner.library().get(meal.items[item]["food_id"])
    energy = current["per_serving"]["energy"] * meal.items[item]["portion"] if current else food["per_serving"]["energy"]
    entries = list(meal.items)
    entries[item] = planner.entry(body.food_id, planner._fit(food, energy), profile)
    meal.items, meal.substituted = entries, True
    _event(db, context.user.id, "substituted")
    db.commit()
    reminders.refresh(db, context.user.id)
    return _view(meal)


@router.get("/progress")
def progress(today: date, days: int = Query(default=7, ge=1, le=90), context: AuthContext = Depends(require_auth), db: Session = Depends(database_session)) -> dict[str, object]:
    wanted = [str(today - timedelta(days=index)) for index in range(days - 1, -1, -1)]
    rows = list(db.scalars(select(DietMealModel).where(DietMealModel.user_id == context.user.id, DietMealModel.day.in_(wanted))).all())

    def count(group: list[DietMealModel]) -> dict[str, int]:
        return {"planned": len(group), "completed": sum(row.status == "completed" for row in group),
                "skipped": sum(row.status == "skipped" for row in group), "substituted": sum(row.substituted for row in group)}

    slots = {planner.SLOT_NAMES[slot]: count([row for row in rows if row.slot == slot]) for slot in planner.SLOTS if any(row.slot == slot for row in rows)}
    past = {name: value for name, value in slots.items() if value["completed"] + value["skipped"] >= 2}
    hardest = min(past, key=lambda name: past[name]["completed"] / (past[name]["completed"] + past[name]["skipped"]), default=None)
    if hardest and past[hardest]["skipped"] == 0:
        hardest = None
    events = db.scalars(select(DietEventModel.kind).where(DietEventModel.user_id == context.user.id, DietEventModel.created_at >= datetime.now(UTC) - timedelta(days=days))).all()
    return {"days": [{"day": day, **count([row for row in rows if row.day == day])} for day in wanted], "total": count(rows), "slots": slots,
            "hardest": hardest, "reminders": {"snoozed": events.count("snoozed"), "dismissed": events.count("dismissed")}}


@router.get("/reminders")
def list_reminders(context: AuthContext = Depends(require_auth), db: Session = Depends(database_session)) -> dict[str, object]:
    """Due and upcoming reminders, so the app can show them even without notifications."""
    reminders.refresh(db, context.user.id)
    reminders.deliver(db, reminders.claim_due(db, user_id=context.user.id))
    now = datetime.now(UTC)
    rows = db.scalars(select(DietReminderModel).where(
        DietReminderModel.user_id == context.user.id, DietReminderModel.due_at >= now - timedelta(hours=12),
        DietReminderModel.due_at <= now + timedelta(hours=24), DietReminderModel.status.in_(("pending", "sent"))).order_by(DietReminderModel.due_at)).all()
    return {"items": [{"id": str(row.id), "kind": row.kind, "title": row.title, "body": row.body, "status": row.status,
                       "due_at": reminders.aware(row.due_at).isoformat()} for row in rows]}


def _reminder(db: Session, context: AuthContext, reminder_id: UUID) -> DietReminderModel:
    row = db.get(DietReminderModel, reminder_id)
    if not row or row.user_id != context.user.id:
        raise ApiError(status_code=404, code="reminder_not_found", message="That reminder was not found.")
    return row


@router.post("/reminders/{reminder_id}/snooze", status_code=204)
def snooze(reminder_id: UUID, body: Snooze, context: AuthContext = Depends(require_auth), db: Session = Depends(database_session)) -> None:
    row = _reminder(db, context, reminder_id)
    row.due_at, row.status, row.snoozed = datetime.now(UTC) + timedelta(minutes=body.minutes), "pending", True
    _event(db, context.user.id, "snoozed")
    db.commit()


@router.post("/reminders/{reminder_id}/dismiss", status_code=204)
def dismiss(reminder_id: UUID, context: AuthContext = Depends(require_auth), db: Session = Depends(database_session)) -> None:
    _reminder(db, context, reminder_id).status = "dismissed"
    _event(db, context.user.id, "dismissed")
    db.commit()


@router.get("/reminder-settings")
def read_settings(context: AuthContext = Depends(require_auth), db: Session = Depends(database_session)) -> dict[str, object]:
    return reminders.settings_for(db, context.user.id)


@router.put("/reminder-settings")
def save_settings(body: ReminderSettings, context: AuthContext = Depends(require_auth), db: Session = Depends(database_session)) -> dict[str, object]:
    data = body.model_dump(mode="json")
    row = db.get(DietReminderSettingsModel, context.user.id)
    if row:
        row.data = data
    else:
        db.add(DietReminderSettingsModel(user_id=context.user.id, data=data))
    db.execute(delete(DietReminderModel).where(DietReminderModel.user_id == context.user.id, DietReminderModel.status.in_(("pending", "quiet"))))
    db.commit()
    reminders.refresh(db, context.user.id)
    return data


@router.get("/push/key")
def push_key() -> dict[str, object]:
    pair = push.keys()
    return {"public_key": pair[1] if pair else None}


@router.post("/push/subscribe", status_code=204)
def subscribe(body: Subscription, context: AuthContext = Depends(require_auth), db: Session = Depends(database_session)) -> None:
    if not body.keys or not push.allowed_endpoint(body.endpoint):
        raise ApiError(status_code=422, code="bad_subscription", message="This browser's notification service is not supported.")
    row = db.scalar(select(PushSubscriptionModel).where(PushSubscriptionModel.endpoint == body.endpoint))
    if row:  # the browser now belongs to whoever is signed in
        row.user_id, row.p256dh, row.auth = context.user.id, body.keys.p256dh, body.keys.auth
    else:
        db.add(PushSubscriptionModel(user_id=context.user.id, endpoint=body.endpoint, p256dh=body.keys.p256dh, auth=body.keys.auth))
    db.commit()


@router.post("/push/unsubscribe", status_code=204)
def unsubscribe(body: Subscription, context: AuthContext = Depends(require_auth), db: Session = Depends(database_session)) -> None:
    db.execute(delete(PushSubscriptionModel).where(PushSubscriptionModel.user_id == context.user.id, PushSubscriptionModel.endpoint == body.endpoint))
    db.commit()


def _template(row: DietTemplateModel) -> dict[str, object]:
    return {column.name: getattr(row, column.name) if column.name != "id" else str(row.id) for column in DietTemplateModel.__table__.columns}


@router.get("/templates")
def templates(db: Session = Depends(database_session)) -> dict[str, object]:
    """Only templates whose professional review has been verified."""
    rows = db.scalars(select(DietTemplateModel).where(DietTemplateModel.review_status == "verified")).all()
    return {"items": [_template(row) for row in rows]}


@router.post("/templates", status_code=201)
def add_template(body: TemplateIn, context: AuthContext = Depends(require_admin), db: Session = Depends(database_session)) -> dict[str, object]:
    if body.review_status == "verified" and not (body.registration and body.reviewed_on):
        raise ApiError(status_code=422, code="review_incomplete", message="A verified review needs the professional's registration and review date.")
    row = DietTemplateModel(**body.model_dump(exclude={"reviewed_on"}), reviewed_on=str(body.reviewed_on) if body.reviewed_on else None, updated_on=str(date.today()))
    db.add(row)
    db.commit()
    return _template(row)
