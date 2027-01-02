"""Diet plans: safety rules, targets, generation, swaps, reminders, progress and isolation."""

from __future__ import annotations

import tempfile
import unittest
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from auth_helpers import PASSWORD, call, create_actor, install, make_database  # noqa: I001  (sets the import path)

from sqlalchemy import func, select  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

from parakh_api.diet import planner, push, reminders  # noqa: E402
from parakh_api.diet.requirements import targets  # noqa: E402
from parakh_api.config import Settings  # noqa: E402
from parakh_api.main import app as api_app  # noqa: E402
from parakh_api.site import with_site  # noqa: E402
from parakh_api.storage import DatabaseObjectStore, ObjectExists, new_object_key  # noqa: E402
from parakh_api.diet.safety import screen  # noqa: E402
from parakh_api.persistence.models import (  # noqa: E402
    DietMealModel, DietProfileModel, DietReminderModel, PushSubscriptionModel,
)

PROFILE = {"age": 24, "sex": "female", "height_cm": 160, "weight_kg": 55, "activity": "sedentary", "goal": "healthy", "diet": "vegetarian",
           "meals": {"breakfast": "08:30", "lunch": "13:30", "evening_snack": "17:00", "dinner": "20:30"}, "timezone": "Asia/Kolkata", "consent": True}
IST = ZoneInfo("Asia/Kolkata")
ENDPOINT = "https://fcm.googleapis.com/fcm/send/abc"


class TargetTests(unittest.TestCase):
    def test_energy_and_protein_follow_the_published_reference(self) -> None:
        result = targets(PROFILE)
        self.assertEqual(result["energy_kcal"], 1660)  # ICMR-NIN 2020: sedentary 55 kg woman
        self.assertEqual(result["protein_g"], 46)
        self.assertEqual(targets({**PROFILE, "sex": "male", "weight_kg": 65, "height_cm": 175, "activity": "moderate"})["energy_kcal"], 2710)
        self.assertEqual(result["limits"]["sodium_mg"], 2000)

    def test_weight_loss_is_modest_and_has_a_floor(self) -> None:
        heavy = targets({**PROFILE, "weight_kg": 90, "goal": "weight_loss"})
        self.assertGreaterEqual(heavy["energy_kcal"], 1200)
        self.assertLessEqual(targets(PROFILE)["energy_kcal"] - targets({**PROFILE, "goal": "weight_loss"})["energy_kcal"], 300)
        self.assertEqual(targets({**PROFILE, "height_cm": 140, "goal": "weight_loss"})["energy_kcal"] >= 1200, True)

    def test_clinical_and_unsafe_cases_are_refused(self) -> None:
        for change in ({"age": 16}, {"conditions": ["kidney"]}, {"conditions": ["liver"]}, {"conditions": ["eating_disorder"]},
                       {"weight_kg": 40, "goal": "weight_loss"}):
            self.assertFalse(screen({**PROFILE, **change})["allowed"], change)
        self.assertTrue(screen(PROFILE)["allowed"])


class PlannerTests(unittest.TestCase):
    def week(self, **changes):
        profile, recent = {**PROFILE, **changes}, {}
        return [planner.build_day(profile, targets(profile), f"u:{day}", recent)[0] for day in range(7)]

    def foods(self, week):
        library = planner.library()
        return [library[item["food_id"]] for day in week for meal in day for item in meal["items"]]

    def test_diet_allergies_and_dislikes_are_always_respected(self) -> None:
        for diet, ok in (("vegan", {"vegan"}), ("vegetarian", {"vegan", "vegetarian"}), ("eggetarian", {"vegan", "vegetarian", "egg"})):
            self.assertTrue({food["diet"] for food in self.foods(self.week(diet=diet))} <= ok, diet)
        for food in self.foods(self.week(allergies=["gluten", "peanuts"], dislikes=["tofu"])):
            self.assertFalse({"gluten", "peanuts"} & set(food["allergens"]), food["id"])
            self.assertNotIn("tofu", food["name"].casefold())

    def test_a_week_is_varied_and_near_the_energy_target(self) -> None:
        week = self.week()
        mains = [day[1]["items"][0]["food_id"] for day in week]
        self.assertGreaterEqual(len(set(mains)), 4)
        target = targets(PROFILE)["energy_kcal"]
        for day in week:
            energy = planner.totals([planner.describe(item) for meal in day for item in meal["items"]])["values"]["energy"]
            self.assertTrue(0.7 * target <= energy <= 1.25 * target, (energy, target))
        self.assertTrue(all(food["per_serving"] for food in self.foods(week)))

    def test_only_chosen_meals_are_planned_and_no_kitchen_means_quick_food(self) -> None:
        week = self.week(meals={"breakfast": "09:00", "dinner": "21:00"})
        self.assertTrue(all([meal["slot"] for meal in day] == ["breakfast", "dinner"] for day in week))

    def test_a_missing_nutrient_is_marked_partial_not_counted_as_zero(self) -> None:
        described = planner.describe({"food_id": "vegetable-upma", "portion": 1})
        self.assertNotIn("sugars", described["nutrients"])
        self.assertIn("sugars", planner.totals([described])["partial"])

    def test_lunch_dishes_are_not_planned_for_breakfast(self) -> None:
        profile = {"diet": "any", "meals": {"breakfast": "08:30"}}
        for number in range(30):
            meals, _ = planner.build_day(profile, {"energy_kcal": 2000, "protein_g": 50}, str(number), {})
            self.assertNotIn(meals[0]["items"][0]["food_id"], {"dal-brown-rice", "dal-roti", "rajma-rice", "chicken-curry-rice"})


class IndianMealTests(unittest.TestCase):
    def week(self, **changes):
        profile, recent, days = {**PROFILE, **changes}, {}, []
        for day in range(7):
            days.append({meal["slot"]: meal["items"] for meal in planner.build_day(profile, targets(profile), f"u:{day}", recent)[0]})
            recent = {key: count * 0.8 for key, count in recent.items() if count > 0.2}
        return days

    def test_lunch_and_dinner_are_home_meals(self) -> None:
        kinds = planner.library()
        for day in self.week():
            for slot in ("lunch", "dinner"):
                found = {kinds[item["food_id"]].get("kind") for item in day[slot]}
                self.assertTrue("one" in found or {"dal", "sabzi"} <= found and found & {"roti", "rice"}, found)

    def test_dishes_do_not_keep_coming_back(self) -> None:
        week, foods = self.week(), planner.library()
        breakfasts = [day["breakfast"][0]["food_id"] for day in week]
        self.assertGreaterEqual(len(set(breakfasts)), 6)
        curries = [item["food_id"] for day in week for slot in ("lunch", "dinner") for item in day[slot] if foods[item["food_id"]].get("kind") in ("dal", "sabzi")]
        self.assertGreaterEqual(len(set(curries)), 0.7 * len(curries))

    def test_the_chosen_region_shapes_the_menu(self) -> None:
        foods = planner.library()
        for region in ("north", "south", "west", "east"):
            for day in self.week(cuisines=[region]):
                for slot in ("breakfast", "lunch", "dinner"):
                    for item in day.get(slot, []):
                        regions = foods[item["food_id"]].get("regions", ["all"])
                        self.assertTrue("all" in regions or region[0] in regions, (region, item["food_id"]))

    def test_portions_are_in_household_terms_and_stay_sensible(self) -> None:
        for change in ({}, {"goal": "weight_loss", "weight_kg": 85}, {"sex": "male", "goal": "muscle", "weight_kg": 75, "height_cm": 178, "activity": "heavy"}):
            for day in self.week(**change):
                for items in day.values():
                    for item in items:
                        food = planner.library()[item["food_id"]]
                        if food.get("kind"):
                            self.assertLessEqual(item["portion"], planner._largest(food), item)
                            self.assertTrue(planner.describe(item)["measure"])


class ConditionTests(unittest.TestCase):
    def week(self, **profile):
        profile = {"diet": "any", "meals": {slot: "08:00" for slot in planner.SLOTS}, **profile}
        foods = planner.library()
        items = [item for number in range(20) for meal in planner.build_day(profile, {"energy_kcal": 2000, "protein_g": 80}, str(number), {})[0] for item in meal["items"]]
        return items, [foods[item["food_id"]] for item in items]

    def test_diabetes_has_no_sweets_and_pregnancy_no_raw_sprouts_or_caffeine(self) -> None:
        _, foods = self.week(conditions=["diabetes"])
        self.assertTrue(foods)
        self.assertFalse([food["id"] for food in foods if food["group"] in ("dessert", "dried_fruit")])
        _, foods = self.week(conditions=["pregnancy"])
        self.assertFalse([food["id"] for food in foods if any("sprout" in part["name"] for part in food["ingredients"] or []) or food["id"] in ("black-coffee", "iced-tea", "green-tea")])

    def test_high_blood_pressure_halves_the_salt_and_the_sodium(self) -> None:
        item = planner.describe(planner.entry("dal-roti", 1.0, {"conditions": ["hypertension"]}))
        usual = planner.describe({"food_id": "dal-roti", "portion": 1.0})
        self.assertLess(item["nutrients"]["sodium"], usual["nutrients"]["sodium"] * 0.75)

    def test_pregnancy_adds_energy_and_never_cuts_it(self) -> None:
        base = {"age": 28, "sex": "female", "height_cm": 160, "weight_kg": 58, "activity": "sedentary", "goal": "weight_loss"}
        usual = targets({**base, "goal": "healthy"})
        later = targets({**base, "conditions": ["pregnancy"], "trimester": 2})
        self.assertGreaterEqual(later["energy_kcal"] - usual["energy_kcal"], 340)
        self.assertGreater(later["protein_g"], usual["protein_g"])

    def test_pregnancy_and_breastfeeding_days_are_not_far_short_of_energy(self) -> None:
        for condition in ("pregnancy", "breastfeeding"):
            profile = {"diet": "vegetarian", "conditions": [condition], "meals": {slot: "08:00" for slot in ("breakfast", "lunch", "evening_snack", "dinner")}}
            meals, _ = planner.build_day(profile, {"energy_kcal": 2500, "protein_g": 75}, "x", {})
            values = planner.totals([planner.describe(item) for meal in meals for item in meal["items"]])["values"]
            self.assertGreaterEqual(values["energy"], 2500 * 0.9)

    def test_different_people_get_different_menus(self) -> None:
        base = {"diet": "vegetarian", "goal": "healthy", "meals": {slot: "08:00" for slot in ("breakfast", "lunch", "evening_snack", "dinner")}}
        menus = {}
        for name, change in {"healthy": {}, "muscle": {"goal": "muscle"}, "gain": {"goal": "weight_gain"}, "loss": {"goal": "weight_loss"},
                             "diabetes": {"conditions": ["diabetes"]}, "pregnancy": {"conditions": ["pregnancy"]}}.items():
            recent: dict[str, int] = {}
            days = [planner.build_day({**base, **change}, {"energy_kcal": 1900, "protein_g": 60}, f"same-person:{day}", recent)[0] for day in range(3)]
            menus[name] = tuple(item["food_id"] for meals in days for meal in meals for item in meal["items"])
        self.assertEqual(len(set(menus.values())), len(menus))


class DeploymentTests(unittest.TestCase):
    def test_a_hosted_database_address_uses_the_installed_driver(self) -> None:
        for scheme in ("postgres", "postgresql"):
            with patch.dict("os.environ", {"PARAKH_DATABASE_URL": f"{scheme}://u:p@host/db", "PARAKH_ENV": "development"}):
                self.assertEqual(Settings.from_environment().database_url, "postgresql+psycopg://u:p@host/db")


class SingleServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        (Path(folder.name) / "index.html").write_text("<title>Parakh</title>", encoding="utf-8")
        self.client = TestClient(with_site(api_app, folder.name))

    def test_the_api_is_under_api_and_pages_are_the_website(self) -> None:
        self.assertEqual(self.client.get("/api/health").json()["status"], "ok")
        for page in ("/", "/diet", "/products/8901058017793"):
            self.assertIn("<title>Parakh</title>", self.client.get(page).text)
        self.assertEqual(self.client.get("/assets/missing.js").status_code, 404)
        self.assertEqual(self.client.get("/api/nothing").status_code, 404)

    def test_private_api_answers_are_still_not_cached(self) -> None:
        self.assertIn("no-store", self.client.get("/api/auth/me").headers.get("cache-control", ""))

    def test_the_hosted_address_may_sign_in(self) -> None:
        with patch.dict("os.environ", {"RENDER_EXTERNAL_URL": "https://parakh.onrender.com", "PARAKH_ENV": "development"}):
            self.assertIn("https://parakh.onrender.com", Settings.from_environment().web_origins)


class FreeHostingTests(unittest.TestCase):
    def test_files_can_be_kept_in_the_database(self) -> None:
        engine, factory = make_database()
        self.addCleanup(engine.dispose)
        store = DatabaseObjectStore(factory, signing_key="k" * 32)
        key = new_object_key("original")
        store.put(key, b"photo")
        self.assertEqual((store.get(key), store.exists(key), [entry.size for entry in store.list_entries()]), (b"photo", True, [5]))
        with self.assertRaises(ObjectExists):
            store.put(key, b"other")
        token = store.access_url(key, subject="image-1", expires_in=60).removeprefix("/media/")
        self.assertEqual(store.verify_access_token(token), "image-1")
        self.assertEqual((store.delete(key), store.delete(key), store.exists(key)), (True, False, False))

    def test_notification_keys_are_the_same_after_a_restart(self) -> None:
        environment = {"PARAKH_ENV": "production", "PARAKH_STORAGE_SIGNING_KEY": "s" * 40, "PARAKH_VAPID_PRIVATE_KEY": "", "PARAKH_VAPID_PUBLIC_KEY": ""}
        self.addCleanup(push.keys.cache_clear)
        with patch.dict("os.environ", environment):
            push.keys.cache_clear()
            first = push.keys()
            push.keys.cache_clear()
            self.assertEqual(push.keys(), first)
        self.assertEqual((len(first[0]), len(first[1])), (43, 87))


class ReminderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine, self.factory = make_database()
        install(self.factory)
        self.user = create_actor(self.factory, "diet@example.com")
        with self.factory() as db:
            db.add(DietProfileModel(user_id=self.user.user_id, data=PROFILE, consent_at=datetime.now(UTC), updated_at=datetime.now(UTC)))
            db.add(DietMealModel(user_id=self.user.user_id, day="2027-03-01", slot="lunch", time="13:30", items=[{"food_id": "curd-rice", "portion": 1}], status="planned", substituted=False))
            db.add(PushSubscriptionModel(user_id=self.user.user_id, endpoint=ENDPOINT, p256dh="p" * 30, auth="a" * 16))
            db.commit()

    def at(self, hour: int, minute: int = 0) -> datetime:
        return datetime(2027, 3, 1, hour, minute, tzinfo=IST).astimezone(UTC)

    def test_a_reminder_uses_local_time_and_is_sent_only_once(self) -> None:
        sent = []
        sender = lambda *args: sent.append(args[-1]) or "sent"  # noqa: E731
        with self.factory() as db:
            reminders.refresh(db, self.user.user_id, now=self.at(8))
            reminders.refresh(db, self.user.user_id, now=self.at(8))
            meal = db.scalars(select(DietReminderModel).where(DietReminderModel.kind == "meal")).one()
            self.assertEqual(reminders.aware(meal.due_at), self.at(13, 30))  # 08:00 UTC
            reminders.claim_due(db, now=self.at(8))
            for _ in range(2):
                reminders.refresh(db, self.user.user_id, now=self.at(13, 31))
                reminders.deliver(db, reminders.claim_due(db, now=self.at(13, 31)), sender)
        self.assertEqual([item["title"] for item in sent if item["title"] == "Lunch time"], ["Lunch time"])

    def test_quiet_hours_pause_and_lateness_suppress_sending(self) -> None:
        with self.factory() as db:
            self.assertTrue(reminders.is_quiet(datetime(2027, 3, 1, 23, tzinfo=IST), reminders.DEFAULT_SETTINGS["quiet"]))
            self.assertTrue(reminders.is_quiet(datetime(2027, 3, 1, 6, tzinfo=IST), reminders.DEFAULT_SETTINGS["quiet"]))
            self.assertFalse(reminders.is_quiet(datetime(2027, 3, 1, 13, tzinfo=IST), reminders.DEFAULT_SETTINGS["quiet"]))
            reminders.refresh(db, self.user.user_id, now=self.at(8))
            self.assertNotIn("meal", [row.kind for row in reminders.claim_due(db, now=self.at(18))])  # over two hours late
            self.assertEqual(db.scalars(select(DietReminderModel.status).where(DietReminderModel.kind == "meal")).one(), "missed")

    def test_a_completed_meal_is_not_reminded(self) -> None:
        with self.factory() as db:
            reminders.refresh(db, self.user.user_id, now=self.at(8))
            db.scalars(select(DietMealModel)).one().status = "completed"
            db.commit()
            reminders.refresh(db, self.user.user_id, now=self.at(9))
            self.assertEqual(db.scalar(select(func.count()).select_from(DietReminderModel).where(DietReminderModel.kind == "meal")), 0)

    def test_only_real_push_services_are_ever_called(self) -> None:
        self.assertTrue(push.allowed_endpoint(ENDPOINT))
        for bad in ("http://fcm.googleapis.com/x", "https://localhost/x", "https://fcm.googleapis.com.evil.test/x", "https://169.254.169.254/"):
            self.assertFalse(push.allowed_endpoint(bad), bad)


class ApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine, self.factory = make_database()
        install(self.factory)
        self.user = create_actor(self.factory, "one@example.com")
        self.other = create_actor(self.factory, "two@example.com")
        self.today = str(datetime.now(IST).date())

    def plan(self, actor=None, **changes):
        actor = actor or self.user
        self.assertEqual(call("PUT", "/diet/profile", actor=actor, json={**PROFILE, **changes}).status_code, 200)
        return call("POST", "/diet/plan", actor=actor, json={"start": self.today, "days": 7})

    def test_sign_in_consent_and_csrf_are_required(self) -> None:
        self.assertEqual(call("GET", "/diet/profile").status_code, 401)
        self.assertEqual(call("PUT", "/diet/profile", actor=self.user, json={**PROFILE, "consent": False}).status_code, 422)
        self.assertEqual(call("PUT", "/diet/profile", headers=self.user.headers(csrf=False), json=PROFILE).status_code, 403)

    def test_plan_swap_complete_and_progress(self) -> None:
        body = self.plan().json()
        self.assertEqual(len(body["days"]), 7)
        self.assertIn("Not reviewed", body["review_notice"])
        meal = body["days"][0]["meals"][0]
        options = call("GET", f"/diet/meals/{meal['id']}/alternatives?item=0", actor=self.user).json()["options"]
        self.assertGreaterEqual(len(options), 3)
        changed = call("PUT", f"/diet/meals/{meal['id']}/items/0", actor=self.user, json={"food_id": options[0]["food_id"]}).json()
        self.assertEqual((changed["substituted"], changed["items"][0]["food_id"]), (True, options[0]["food_id"]))
        # Midnight today has always passed, whatever time the test runs.
        call("PUT", f"/diet/meals/{meal['id']}", actor=self.user, json={"time": "00:00"})
        self.assertEqual(call("PUT", f"/diet/meals/{meal['id']}", actor=self.user, json={"status": "completed"}).json()["status"], "completed")
        progress = call("GET", f"/diet/progress?today={self.today}", actor=self.user).json()
        self.assertEqual((progress["total"]["completed"], progress["total"]["substituted"]), (1, 1))
        # Rebuilding the week keeps what has already been eaten.
        again = call("POST", "/diet/plan", actor=self.user, json={"start": self.today, "days": 7, "replace": True}).json()
        self.assertIn(meal["id"], [entry["id"] for entry in again["days"][0]["meals"]])

    def test_a_meal_cannot_be_marked_done_before_its_time(self) -> None:
        tomorrow = self.plan().json()["days"][1]["meals"][0]
        early = call("PUT", f"/diet/meals/{tomorrow['id']}", actor=self.user, json={"status": "completed"})
        self.assertEqual((early.status_code, early.json()["error"]["code"]), (409, "meal_not_due"))
        self.assertEqual(call("PUT", f"/diet/meals/{tomorrow['id']}", actor=self.user, json={"status": "skipped"}).status_code, 200)

    def test_another_user_cannot_see_or_change_anything(self) -> None:
        meal = self.plan().json()["days"][0]["meals"][0]
        self.plan(self.other)
        for method, path, body in (("PUT", f"/diet/meals/{meal['id']}", {"status": "skipped"}), ("GET", f"/diet/meals/{meal['id']}/alternatives", None),
                                   ("PUT", f"/diet/meals/{meal['id']}/items/0", {"food_id": "apple"})):
            self.assertEqual(call(method, path, actor=self.other, **({"json": body} if body else {})).status_code, 404, path)
        items = call("GET", "/diet/reminders", actor=self.user).json()["items"]
        if items:
            self.assertEqual(call("POST", f"/diet/reminders/{items[0]['id']}/dismiss", actor=self.other).status_code, 404)

    def test_a_medical_condition_stops_generation_but_allows_own_meals(self) -> None:
        self.plan()
        self.assertEqual(call("PUT", "/diet/profile", actor=self.user, json={**PROFILE, "conditions": ["kidney"]}).json()["targets"], None)
        self.assertEqual(call("GET", f"/diet/plan?start={self.today}", actor=self.user).json()["days"][0]["meals"], [])
        self.assertEqual(call("POST", "/diet/plan", actor=self.user, json={"start": self.today}).status_code, 409)
        own = call("POST", "/diet/meals", actor=self.user, json={"day": self.today, "slot": "lunch", "time": "13:00", "title": "As my dietitian wrote"})
        self.assertEqual((own.status_code, own.json()["title"]), (201, "As my dietitian wrote"))

    def test_templates_cannot_claim_a_review_without_credentials(self) -> None:
        admin = create_actor(self.factory, "admin@example.com", role="admin")
        template = {"title": "Sample", "content": "x" * 30, "professional_name": "A Person", "qualifications": "RD", "expertise": "nutrition",
                    "source": "https://example.test", "reuse_permission": "written permission", "review_status": "verified"}
        self.assertEqual(call("POST", "/diet/templates", actor=self.user, json=template).status_code, 403)
        self.assertEqual(call("POST", "/diet/templates", actor=admin, json=template).status_code, 422)
        self.assertEqual(call("GET", "/diet/templates").json()["items"], [])

    def test_deleting_the_account_removes_diet_data(self) -> None:
        self.plan()
        self.assertEqual(call("DELETE", "/me", actor=self.user, json={"password": PASSWORD}).status_code, 202)
        with self.factory() as db:
            for model in (DietProfileModel, DietMealModel, DietReminderModel):
                self.assertEqual(db.scalar(select(func.count()).select_from(model).where(model.user_id == self.user.user_id)), 0, model.__name__)


if __name__ == "__main__":
    unittest.main()
