from __future__ import annotations

import sys
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))

from auth_helpers import PASSWORD, call, create_actor, install, make_database  # noqa: E402
from media_helpers import make_image, upload  # noqa: E402
from parakh_api.main import app  # noqa: E402
from parakh_api.persistence.models import (  # noqa: E402
    AccountDeletionModel, AuditEventModel, AuthSessionModel, Base, ExtractionRunModel, FieldRecordModel, ProductModel,
    ReviewEventModel, ScanModel, SourceReferenceModel, StoredObjectModel, UserModel, UserProductMarkModel,
)
from parakh_api.privacy import retention  # noqa: E402
from parakh_api.privacy.erasure import REDACTED_LOCATOR, REDACTED_REVIEWER  # noqa: E402
from sqlalchemy import select, text, update  # noqa: E402


class PrivacyTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.engine, self.factory = make_database()
        self.settings = install(self.factory)
        self.alice = create_actor(self.factory, "alice@example.test")
        self.bob = create_actor(self.factory, "bob@example.test")
        self.reviewer = create_actor(self.factory, "rev@example.test", role="reviewer")

    def tearDown(self) -> None:
        self.engine.dispose()

    @property
    def store(self):
        return app.state.object_store

    def files(self) -> list[str]:
        return [entry.key for entry in self.store.list_entries()]

    def seed(self, actor, *, seed: int = 1, product_id=None, with_run: bool = True) -> dict:
        scan_id = call("POST", "/scans", actor=actor, json={}).json()["id"]
        image = upload(call, scan_id, actor, data=make_image(seed=seed)).json()
        data = {"scan_id": scan_id, "source": {"kind": "label_image", "locator": f"parakh://private/{seed}"}, "engine": "rapidocr", "mode": "label", "status": "succeeded", "candidates": [{"field_name": "sugars_g", "value": 4}]}
        if product_id:
            data["product_id"] = str(product_id)
        run = call("POST", "/extraction-runs", actor=actor, json=data).json() if with_run else None
        call("PUT", f"/me/products/saved/{seed}", actor=actor, json={"snapshot": {"name": f"p{seed}"}})
        return {"scan_id": scan_id, "image": image, "run": run}

    def delete_account(self, actor, password: str = PASSWORD):
        return call("DELETE", "/me", actor=actor, json={"password": password})

    def make_product(self) -> UUID:
        with self.factory() as session:
            product = ProductModel(name="Shared Biscuit", barcode="8900000000011")
            session.add(product)
            session.commit()
            return product.id

    def dump_all(self) -> str:
        parts = []
        with self.factory() as session:
            for table in Base.metadata.sorted_tables:
                for row in session.execute(select(table)).all():
                    parts.append(f"{table.name}:{tuple(row)}")
        return "\n".join(parts)


class AccountDeletionTests(PrivacyTestCase):
    def test_wrong_password_deletes_nothing(self) -> None:
        self.seed(self.alice)
        self.assertEqual(self.delete_account(self.alice, "wrong password entirely").status_code, 403)
        self.assertEqual(call("GET", "/auth/me", actor=self.alice).status_code, 200)
        self.assertEqual(len(self.files()), 1)

    def test_deletion_requires_csrf_and_a_session(self) -> None:
        self.assertEqual(call("DELETE", "/me", json={"password": PASSWORD}).status_code, 401)
        self.assertEqual(call("DELETE", "/me", headers=self.alice.headers(csrf=False), json={"password": PASSWORD}).status_code, 403)
        self.assertEqual(call("GET", "/auth/me", actor=self.alice).status_code, 200)

    def test_full_deletion_removes_every_trace_of_the_user_and_keeps_everyone_else(self) -> None:
        product = self.make_product()
        alice = self.seed(self.alice, seed=1, product_id=product)
        bob = self.seed(self.bob, seed=2)
        self.assertEqual(len(self.files()), 2)
        response = self.delete_account(self.alice)
        self.assertEqual(response.status_code, 202, response.text)
        body = response.json()
        self.assertEqual(body["status"], "completed")
        self.assertIsNotNone(body["backup_purge_due_at"])
        # live data gone, including every file
        self.assertEqual(len(self.files()), 1)
        dump = self.dump_all()
        self.assertNotIn(str(self.alice.user_id), dump)
        self.assertNotIn("alice@example.test", dump)
        self.assertNotIn(alice["scan_id"], dump)
        with self.factory() as session:
            self.assertIsNone(session.get(UserModel, self.alice.user_id))
            self.assertEqual(session.scalars(select(AuthSessionModel).where(AuthSessionModel.user_id == self.alice.user_id)).all(), [])
            # shared catalogue untouched
            self.assertIsNotNone(session.get(ProductModel, product))
            # the other user's data is intact
            self.assertEqual(len(session.scalars(select(ScanModel).where(ScanModel.owner_user_id == self.bob.user_id)).all()), 1)
            self.assertEqual(len(session.scalars(select(UserProductMarkModel).where(UserProductMarkModel.user_id == self.bob.user_id)).all()), 1)
            record = session.get(AccountDeletionModel, UUID(body["id"]))
            self.assertIsNone(record.user_id)  # irreversible: the record no longer points at a person
            self.assertEqual(record.status, "completed")
            self.assertEqual(record.steps["runs_deleted"], 1)
            self.assertGreaterEqual(record.steps["files_removed"], 1)
        self.assertEqual(call("GET", f"/scans/{bob['scan_id']}/images/{bob['image']['id']}/content", actor=self.bob).status_code, 200)

    def test_sessions_and_logins_die_immediately(self) -> None:
        self.assertEqual(self.delete_account(self.alice).status_code, 202)
        self.assertEqual(call("GET", "/auth/me", actor=self.alice).status_code, 401)
        self.assertEqual(call("POST", "/auth/login", json={"email": "alice@example.test", "password": PASSWORD}, headers={"Origin": "http://localhost:5173"}).status_code, 401)
        self.assertEqual(call("DELETE", "/me", actor=self.alice, json={"password": PASSWORD}).status_code, 401)  # nothing left to delete twice

    def test_signed_urls_stop_working_after_deletion(self) -> None:
        seeded = self.seed(self.alice)
        url = call("GET", f"/scans/{seeded['scan_id']}/images/{seeded['image']['id']}/access-url", actor=self.alice).json()["url"]
        self.assertEqual(call("GET", url).status_code, 200)
        self.delete_account(self.alice)
        self.assertEqual(call("GET", url).status_code, 404)

    def test_status_endpoint_is_a_capability_and_reveals_no_identity(self) -> None:
        deletion_id = self.delete_account(self.alice).json()["id"]
        status = call("GET", f"/account/deletions/{deletion_id}")
        self.assertEqual(status.status_code, 200)
        self.assertEqual(status.json()["status"], "completed")
        self.assertNotIn("alice", status.text)
        self.assertNotIn(str(self.alice.user_id), status.text)
        self.assertIn("backup", status.json()["note"].lower())
        self.assertEqual(call("GET", "/account/deletions/00000000-0000-4000-8000-000000000000").status_code, 404)

    def test_audit_trail_survives_but_is_detached_from_the_person(self) -> None:
        self.seed(self.alice)
        self.delete_account(self.alice)
        with self.factory() as session:
            events = session.scalars(select(AuditEventModel)).all()
            self.assertTrue(any(event.event_type == "auth.register" for event in events))  # history retained...
            self.assertTrue(any(event.event_type == "account.deleted" for event in events))
            for event in events:
                self.assertNotEqual(event.actor_user_id, self.alice.user_id)
                self.assertNotEqual(event.target_id, str(self.alice.user_id))
                self.assertNotIn("alice", str(event.detail))

    def test_deletion_from_the_database_side_leaves_no_orphans_in_any_table(self) -> None:
        self.seed(self.alice, seed=1)
        self.seed(self.alice, seed=2)
        self.delete_account(self.alice)
        with self.factory() as session:
            for statement in (
                "SELECT count(*) FROM field_records WHERE extraction_run_id IS NOT NULL AND extraction_run_id NOT IN (SELECT id FROM extraction_runs)",
                "SELECT count(*) FROM extraction_runs WHERE source_id NOT IN (SELECT id FROM source_references)",
                "SELECT count(*) FROM stored_objects WHERE scan_id IS NOT NULL AND scan_id NOT IN (SELECT id FROM scans)",
                "SELECT count(*) FROM source_references WHERE kind = 'label_image'",
                "SELECT count(*) FROM stored_objects",
                "SELECT count(*) FROM scans",
            ):
                self.assertEqual(session.execute(text(statement)).scalar(), 0, statement)
        self.assertEqual(self.files(), [])


class RetainedSharedRecordTests(PrivacyTestCase):
    def test_reviewer_verified_product_linked_data_is_kept_but_fully_anonymised(self) -> None:
        product = self.make_product()
        seeded = self.seed(self.alice, product_id=product)
        field_id = seeded["run"]["candidates"][0]["id"]
        reviewed = call("POST", f"/extraction-runs/{seeded['run']['id']}/reviews", actor=self.reviewer, json={"original_field_id": field_id, "value": 5})
        self.assertEqual(reviewed.status_code, 201, reviewed.text)
        self.assertEqual(self.delete_account(self.alice).json()["status"], "completed")
        with self.factory() as session:
            run = session.get(ExtractionRunModel, UUID(seeded["run"]["id"]))
            self.assertIsNotNone(run, "independently verified shared data must survive")
            self.assertIsNone(run.owner_user_id)
            self.assertIsNone(run.scan_id)
            source = session.get(SourceReferenceModel, run.source_id)
            self.assertEqual((source.owner_user_id, source.locator, source.title), (None, REDACTED_LOCATOR, None))
            corrected = session.scalars(select(FieldRecordModel).where(FieldRecordModel.extraction_run_id == run.id, FieldRecordModel.state == "corrected")).one()
            self.assertEqual(corrected.value_json, 5)
            self.assertEqual(corrected.reviewer_user_id, self.reviewer.user_id)  # the reviewer's attribution is theirs, untouched
            self.assertEqual(corrected.product_id, product)
        self.assertNotIn(str(self.alice.user_id), self.dump_all())
        self.assertNotIn("parakh://private", self.dump_all())
        # retained runs are visible to reviewers only, exactly like legacy ownerless runs
        self.assertEqual(call("GET", f"/extraction-runs/{seeded['run']['id']}", actor=self.reviewer).status_code, 200)
        self.assertEqual(call("GET", f"/extraction-runs/{seeded['run']['id']}", actor=self.bob).status_code, 404)

    def test_self_reviewed_data_is_not_treated_as_independently_verified(self) -> None:
        product = self.make_product()
        seeded = self.seed(self.alice, product_id=product)
        call("POST", f"/extraction-runs/{seeded['run']['id']}/reviews", actor=self.alice, json={"original_field_id": seeded["run"]["candidates"][0]["id"], "value": 9})
        self.delete_account(self.alice)
        with self.factory() as session:
            self.assertIsNone(session.get(ExtractionRunModel, UUID(seeded["run"]["id"])))
            self.assertEqual(session.scalars(select(FieldRecordModel)).all(), [])
            self.assertEqual(session.scalars(select(ReviewEventModel)).all(), [])

    def test_runs_without_a_product_link_are_deleted_even_if_a_reviewer_touched_them(self) -> None:
        seeded = self.seed(self.alice)
        call("POST", f"/extraction-runs/{seeded['run']['id']}/reviews", actor=self.reviewer, json={"original_field_id": seeded["run"]["candidates"][0]["id"], "value": 5})
        self.delete_account(self.alice)
        with self.factory() as session:
            self.assertIsNone(session.get(ExtractionRunModel, UUID(seeded["run"]["id"])))

    def test_deleting_a_reviewer_anonymises_their_attributions_on_other_peoples_records(self) -> None:
        seeded = self.seed(self.alice)
        call("POST", f"/extraction-runs/{seeded['run']['id']}/reviews", actor=self.reviewer, json={"original_field_id": seeded["run"]["candidates"][0]["id"], "value": 5})
        self.assertEqual(self.delete_account(self.reviewer).json()["status"], "completed")
        with self.factory() as session:
            event = session.scalars(select(ReviewEventModel)).one()
            self.assertEqual((event.reviewer_id, event.reviewer_user_id, event.reviewer_role), (REDACTED_REVIEWER, None, "reviewer"))
            field = session.scalars(select(FieldRecordModel).where(FieldRecordModel.state == "corrected")).one()
            self.assertEqual((field.reviewer_id, field.reviewer_user_id), (REDACTED_REVIEWER, None))
            self.assertIsNotNone(session.get(ExtractionRunModel, UUID(seeded["run"]["id"])))  # Alice's run is hers, untouched
        self.assertNotIn(str(self.reviewer.user_id), self.dump_all())
        history = call("GET", f"/extraction-runs/{seeded['run']['id']}/reviews", actor=self.alice).json()["events"]
        self.assertEqual(history[0]["reviewer_id"], REDACTED_REVIEWER)

    def test_scan_deletion_by_the_user_also_honours_the_retention_rule(self) -> None:
        product = self.make_product()
        seeded = self.seed(self.alice, product_id=product)
        call("POST", f"/extraction-runs/{seeded['run']['id']}/reviews", actor=self.reviewer, json={"original_field_id": seeded["run"]["candidates"][0]["id"], "value": 5})
        self.assertEqual(call("DELETE", f"/scans/{seeded['scan_id']}", actor=self.alice).status_code, 204)
        with self.factory() as session:
            run = session.get(ExtractionRunModel, UUID(seeded["run"]["id"]))
            self.assertIsNotNone(run)
            self.assertIsNone(run.owner_user_id)
        self.assertEqual(self.files(), [])


class DeletionResilienceTests(PrivacyTestCase):
    def test_storage_failure_leaves_a_failed_record_then_retry_completes(self) -> None:
        seeded = self.seed(self.alice)
        original = self.store.delete
        self.store.delete = lambda key: (_ for _ in ()).throw(OSError("storage offline"))
        try:
            response = self.delete_account(self.alice)
        finally:
            self.store.delete = original
        self.assertEqual(response.status_code, 202)
        body = response.json()
        self.assertEqual(body["status"], "failed")
        self.assertEqual(call("GET", "/auth/me", actor=self.alice).status_code, 401)  # locked out regardless
        with self.factory() as session:
            user = session.get(UserModel, self.alice.user_id)
            self.assertIsNotNone(user)
            self.assertFalse(user.is_active)
            self.assertEqual(session.get(AccountDeletionModel, UUID(body["id"])).last_error, "OSError")
        self.assertEqual(len(self.files()), 1)  # nothing half-deleted
        report = retention.run_maintenance(self.factory, self.store, self.settings)
        self.assertEqual(report["deletions_completed"], 1)
        self.assertEqual(self.files(), [])
        self.assertEqual(call("GET", f"/account/deletions/{body['id']}").json()["status"], "completed")
        self.assertNotIn(str(self.alice.user_id), self.dump_all())
        self.assertNotIn(seeded["scan_id"], self.dump_all())

    def test_database_failure_midway_rolls_back_everything_and_is_retryable(self) -> None:
        self.seed(self.alice)
        with patch("parakh_api.privacy.deletion.erase_sources", side_effect=RuntimeError("boom")):
            body = self.delete_account(self.alice).json()
        self.assertEqual(body["status"], "failed")
        with self.factory() as session:  # the transaction rolled back as a unit: no partial row loss
            self.assertEqual(len(session.scalars(select(ExtractionRunModel)).all()), 1)
            self.assertEqual(len(session.scalars(select(ScanModel)).all()), 1)
            self.assertEqual(len(session.scalars(select(UserProductMarkModel)).all()), 1)
        retention.run_maintenance(self.factory, self.store, self.settings)
        with self.factory() as session:
            self.assertEqual(session.get(AccountDeletionModel, UUID(body["id"])).status, "completed")
            self.assertEqual(session.scalars(select(ScanModel)).all(), [])
        self.assertEqual(self.files(), [])

    def test_processing_a_completed_deletion_again_changes_nothing(self) -> None:
        body = self.delete_account(self.alice).json()
        from parakh_api.privacy.deletion import process_deletion
        with self.factory() as session:
            before = session.get(AccountDeletionModel, UUID(body["id"])).attempts
            process_deletion(session, self.store, UUID(body["id"]), self.settings)
            self.assertEqual(session.get(AccountDeletionModel, UUID(body["id"])).attempts, before)

    def test_requesting_deletion_twice_reuses_the_same_record(self) -> None:
        from parakh_api.privacy.deletion import request_account_deletion
        with self.factory() as session:
            user = session.get(UserModel, self.alice.user_id)
            first = request_account_deletion(session, user)
            second = request_account_deletion(session, user)
            self.assertEqual(first.id, second.id)
            self.assertEqual(len(session.scalars(select(AccountDeletionModel)).all()), 1)

    def test_a_crashed_in_progress_deletion_is_picked_up_after_the_retry_window(self) -> None:
        from parakh_api.privacy.deletion import request_account_deletion
        with self.factory() as session:
            record = request_account_deletion(session, session.get(UserModel, self.alice.user_id))
            record.status = "in_progress"
            record.updated_at = datetime.now(UTC) - timedelta(minutes=30)
            session.commit()
        report = retention.run_maintenance(self.factory, self.store, self.settings)
        self.assertEqual(report["deletions_completed"], 1)


class RetentionJobTests(PrivacyTestCase):
    def backdate(self, object_id, days: float) -> None:
        with self.factory() as session:
            session.execute(update(StoredObjectModel).where(StoredObjectModel.id == UUID(object_id)).values(created_at=datetime.now(UTC) - timedelta(days=days)))
            session.commit()

    def test_expired_originals_are_deleted_and_tombstoned_but_young_ones_stay(self) -> None:
        old, young = self.seed(self.alice, seed=1), self.seed(self.alice, seed=2)
        self.backdate(old["image"]["id"], 91)
        self.backdate(young["image"]["id"], 89)
        report = retention.run_maintenance(self.factory, self.store, self.settings)
        self.assertEqual(report["images_expired"], 1)
        self.assertEqual(len(self.files()), 1)
        detail = call("GET", f"/scans/{old['scan_id']}", actor=self.alice).json()
        self.assertEqual((detail["images"][0]["status"], detail["images"][0]["deletion_reason"]), ("deleted", "retention"))
        self.assertEqual(detail["extraction_runs"][0]["id"], old["run"]["id"])  # OCR text and corrections are kept
        self.assertEqual(call("GET", f"/scans/{old['scan_id']}/images/{old['image']['id']}/content", actor=self.alice).status_code, 410)
        self.assertEqual(call("GET", f"/scans/{young['scan_id']}/images/{young['image']['id']}/content", actor=self.alice).status_code, 200)

    def test_retention_periods_are_configurable_not_hardcoded(self) -> None:
        seeded = self.seed(self.alice)
        self.backdate(seeded["image"]["id"], 10)
        self.assertEqual(retention.run_maintenance(self.factory, self.store, self.settings)["images_expired"], 0)
        shorter = install(self.factory, retention_original_image_days=7)
        self.assertEqual(retention.run_maintenance(self.factory, app.state.object_store, shorter)["images_expired"], 1)

    def test_derived_crops_and_temp_files_follow_their_own_rules_and_parents(self) -> None:
        seeded = self.seed(self.alice)
        parent_id = UUID(seeded["image"]["id"])
        from parakh_api.storage import new_object_key
        keys = {kind: new_object_key(kind) for kind in ("derived", "temp")}
        for key in keys.values():
            self.store.put(key, b"x")
        with self.factory() as session:
            parent = session.get(StoredObjectModel, parent_id)
            now = datetime.now(UTC)
            session.add(StoredObjectModel(owner_user_id=parent.owner_user_id, scan_id=parent.scan_id, parent_object_id=parent.id, kind="derived", panel="nutrition", storage_key=keys["derived"], content_type="image/jpeg", size_bytes=1, sha256="0" * 64, created_at=now))
            session.add(StoredObjectModel(owner_user_id=parent.owner_user_id, scan_id=None, kind="temp", storage_key=keys["temp"], content_type="image/jpeg", size_bytes=1, sha256="1" * 64, created_at=now - timedelta(hours=25)))
            session.commit()
        retention.run_maintenance(self.factory, self.store, self.settings)
        self.assertNotIn(keys["temp"], self.files())  # temporary files: 24 h
        self.assertIn(keys["derived"], self.files())  # a fresh derived crop whose parent is still within retention
        self.backdate(seeded["image"]["id"], 91)
        retention.run_maintenance(self.factory, self.store, self.settings)
        self.assertEqual(self.files(), [])  # parent expired, and its derived crop went with it
        with self.factory() as session:
            self.assertEqual({row.status for row in session.scalars(select(StoredObjectModel))}, {"deleted"})

    def test_abandoned_scans_are_removed_but_scans_with_runs_are_kept(self) -> None:
        abandoned = self.seed(self.alice, seed=1, with_run=False)
        used = self.seed(self.alice, seed=2)
        recent = self.seed(self.bob, seed=3, with_run=False)
        with self.factory() as session:
            session.execute(update(ScanModel).where(ScanModel.id.in_([UUID(abandoned["scan_id"]), UUID(used["scan_id"])])).values(created_at=datetime.now(UTC) - timedelta(hours=30)))
            session.commit()
        report = retention.run_maintenance(self.factory, self.store, self.settings)
        self.assertEqual(report["abandoned_scans_removed"], 1)
        self.assertEqual(call("GET", f"/scans/{abandoned['scan_id']}", actor=self.alice).status_code, 404)
        self.assertEqual(call("GET", f"/scans/{used['scan_id']}", actor=self.alice).status_code, 200)
        self.assertEqual(call("GET", f"/scans/{recent['scan_id']}", actor=self.bob).status_code, 200)
        self.assertEqual(len(self.files()), 2)

    def test_orphan_files_missing_files_and_foreign_files(self) -> None:
        seeded = self.seed(self.alice)
        from parakh_api.storage import new_object_key
        old_orphan, young_orphan = new_object_key("original"), new_object_key("original")
        self.store.put(old_orphan, b"leak")
        self.store.put(young_orphan, b"in-flight upload")
        long_ago = (datetime.now(UTC) - timedelta(hours=5)).timestamp()
        import os
        os.utime(self.store.root / old_orphan, (long_ago, long_ago))
        foreign = self.store.root / "README.txt"
        foreign.write_text("operator note")
        # a row whose file vanished behind our back
        row_key = next(key for key in self.files() if key not in (old_orphan, young_orphan))
        self.store.delete(row_key)
        report = retention.run_maintenance(self.factory, self.store, self.settings)
        self.assertEqual(report["storage"], {"orphan_files_removed": 1, "missing_files_tombstoned": 1})
        self.assertNotIn(old_orphan, self.files())
        self.assertIn(young_orphan, self.files())  # inside the grace window: could be an upload still committing
        self.assertTrue(foreign.exists())  # never delete what we did not create
        self.assertEqual(call("GET", f"/scans/{seeded['scan_id']}", actor=self.alice).json()["images"][0]["deletion_reason"], "file_missing")

    def test_sessions_audit_and_old_deletion_records_are_purged_by_age(self) -> None:
        now = datetime.now(UTC)
        with self.factory() as session:
            session.add(AuditEventModel(event_type="old.event", created_at=now - timedelta(days=400)))
            session.add(AuditEventModel(event_type="new.event", created_at=now - timedelta(days=10)))
            session.add(AccountDeletionModel(status="completed", requested_at=now - timedelta(days=200), updated_at=now, completed_at=now - timedelta(days=100)))
            session.add(AccountDeletionModel(status="completed", requested_at=now, updated_at=now, completed_at=now - timedelta(days=5)))
            session.execute(update(AuthSessionModel).where(AuthSessionModel.user_id == self.bob.user_id).values(expires_at=now - timedelta(days=60), revoked_at=now - timedelta(days=60)))
            session.commit()
        report = retention.run_maintenance(self.factory, self.store, self.settings)["records"]
        self.assertEqual((report["audit_events_purged"], report["deletion_records_purged"], report["sessions_purged"]), (1, 1, 1))
        with self.factory() as session:
            types = {event.event_type for event in session.scalars(select(AuditEventModel))}
            self.assertIn("new.event", types)
            self.assertNotIn("old.event", types)
        self.assertEqual(call("GET", "/auth/me", actor=self.alice).status_code, 200)  # live sessions untouched

    def test_one_failing_step_does_not_stop_the_others(self) -> None:
        seeded = self.seed(self.alice)
        self.backdate(seeded["image"]["id"], 91)
        with patch("parakh_api.privacy.retention.reconcile_storage", side_effect=RuntimeError("boom")):
            report = retention.run_maintenance(self.factory, self.store, self.settings)
        self.assertEqual(report["storage"], "failed")
        self.assertEqual(report["failures"], 1)
        self.assertEqual(report["images_expired"], 1)
        self.assertIn("records", report)

    def test_maintenance_is_idempotent(self) -> None:
        seeded = self.seed(self.alice)
        self.backdate(seeded["image"]["id"], 91)
        retention.run_maintenance(self.factory, self.store, self.settings)
        second = retention.run_maintenance(self.factory, self.store, self.settings)
        self.assertEqual((second["images_expired"], second["abandoned_scans_removed"]), (0, 0))
        self.assertEqual(second["failures"], 0)


if __name__ == "__main__":
    unittest.main()
