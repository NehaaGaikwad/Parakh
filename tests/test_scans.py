from __future__ import annotations

import dataclasses
import io
import sys
import unittest
from pathlib import Path
from uuid import UUID, uuid4

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))

from auth_helpers import ORIGIN, call, create_actor, install, make_database  # noqa: E402
from media_helpers import make_image, upload  # noqa: E402
from parakh_api.main import app  # noqa: E402
from parakh_api.persistence.models import AuditEventModel, ExtractionRunModel, ScanModel, StoredObjectModel  # noqa: E402
from sqlalchemy import select  # noqa: E402


class ScanTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.engine, self.factory = make_database()
        self.settings = install(self.factory)
        self.alice = create_actor(self.factory, "alice@example.test")
        self.bob = create_actor(self.factory, "bob@example.test")
        self.reviewer = create_actor(self.factory, "rev@example.test", role="reviewer")

    def tearDown(self) -> None:
        self.engine.dispose()

    def new_scan(self, actor=None, **body) -> str:
        response = call("POST", "/scans", actor=actor or self.alice, json=body)
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["id"]

    def new_image(self, scan_id, actor=None, **kw) -> dict:
        response = upload(call, scan_id, actor or self.alice, **kw)
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def files_in_store(self) -> list[str]:
        return [entry.key for entry in app.state.object_store.list_entries()]


class ScanAndImageTests(ScanTestCase):
    def test_every_endpoint_requires_sign_in(self) -> None:
        scan_id, image_id = str(uuid4()), str(uuid4())
        for method, path in [("POST", "/scans"), ("GET", "/scans"), ("GET", f"/scans/{scan_id}"), ("DELETE", f"/scans/{scan_id}"), ("POST", f"/scans/{scan_id}/images"),
                             ("GET", f"/scans/{scan_id}/images/{image_id}/content"), ("GET", f"/scans/{scan_id}/images/{image_id}/access-url"),
                             ("DELETE", f"/scans/{scan_id}/images/{image_id}"), ("GET", "/me/products?kind=saved"), ("PUT", "/me/products/saved/123"), ("DELETE", "/me")]:
            self.assertEqual(call(method, path, json={}).status_code, 401, f"{method} {path}")

    def test_upload_stores_normalised_image_and_exposes_no_storage_key(self) -> None:
        scan_id = self.new_scan(barcode="8901234567890")
        image = self.new_image(scan_id, data=make_image(80, 40, seed=3), panel="ingredients")
        self.assertEqual((image["panel"], image["kind"], image["status"], image["content_type"]), ("ingredients", "original", "active", "image/jpeg"))
        self.assertEqual((image["width"], image["height"]), (80, 40))
        self.assertIn("pipeline", image["processing"])
        self.assertNotIn("storage_key", image)
        self.assertNotIn("original/", str(image))
        self.assertEqual(len(self.files_in_store()), 1)
        detail = call("GET", f"/scans/{scan_id}", actor=self.alice).json()
        self.assertEqual(detail["image_count"], 1)
        self.assertNotIn("storage_key", str(detail))
        self.assertIsNotNone(detail["images"][0]["retention_expires_at"])

    def test_stored_copy_is_a_jpeg_with_exif_and_metadata_stripped_and_orientation_applied(self) -> None:
        scan_id = self.new_scan()
        image = self.new_image(scan_id, data=make_image(60, 30, seed=4, exif=True), name="p.jpg")
        self.assertEqual((image["width"], image["height"]), (30, 60))  # EXIF rotation applied
        body = call("GET", f"/scans/{scan_id}/images/{image['id']}/content", actor=self.alice)
        self.assertEqual(body.status_code, 200)
        self.assertEqual(body.headers["content-type"], "image/jpeg")
        self.assertIn("no-store", body.headers["cache-control"])
        self.assertEqual(body.headers["x-content-type-options"], "nosniff")
        self.assertNotIn(b"SECRET-DESCRIPTION-MARKER", body.content)
        stored = Image.open(io.BytesIO(body.content))
        self.assertEqual(stored.format, "JPEG")
        self.assertEqual(len(stored.getexif()), 0)

    def test_invalid_uploads_are_rejected_and_nothing_is_stored(self) -> None:
        scan_id = self.new_scan()
        for payload in (b"not an image", b"", b"GIF89a" + b"\x00" * 50, make_image()[:40]):
            self.assertEqual(upload(call, scan_id, self.alice, data=payload).status_code, 422)
        self.assertEqual(upload(call, scan_id, self.alice, panel="../../etc").status_code, 422)
        self.assertEqual(self.files_in_store(), [])

    def test_filenames_never_influence_storage(self) -> None:
        scan_id = self.new_scan()
        for index, name in enumerate(["../../evil.png", "..\\..\\evil.png", "a/b/c.png", "CON.png"]):
            self.new_image(scan_id, data=make_image(seed=10 + index), name=name)
        keys = self.files_in_store()
        self.assertEqual(len(keys), 4)
        self.assertTrue(all(key.startswith("original/") for key in keys))

    def test_reupload_of_same_image_is_idempotent(self) -> None:
        scan_id = self.new_scan()
        data = make_image(seed=5)
        first = self.new_image(scan_id, data=data)
        second = self.new_image(scan_id, data=data)
        self.assertEqual(first["id"], second["id"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(len(self.files_in_store()), 1)

    def test_image_count_and_quota_limits(self) -> None:
        install(self.factory, max_images_per_scan=2, user_storage_quota_bytes=10_000_000)
        scan_id = self.new_scan()
        self.new_image(scan_id, data=make_image(seed=1))
        self.new_image(scan_id, data=make_image(seed=2))
        self.assertEqual(upload(call, scan_id, self.alice, data=make_image(seed=3)).status_code, 409)
        install(self.factory, user_storage_quota_bytes=2000)
        other = self.new_scan()
        self.assertEqual(upload(call, other, self.alice, data=make_image(64, 48, seed=9)).status_code, 413)

    def test_upload_rate_limit(self) -> None:
        install(self.factory, upload_rate_limit=2)
        scan_id = self.new_scan()
        codes = [upload(call, scan_id, self.alice, data=make_image(seed=20 + i)).status_code for i in range(3)]
        self.assertEqual(codes, [201, 201, 429])

    def test_csrf_and_origin_are_enforced_on_mutations(self) -> None:
        scan_id = self.new_scan()
        image = self.new_image(scan_id)
        files = {"image": ("x.png", make_image(seed=77), "image/png")}
        no_csrf = dict(self.alice.headers(csrf=False))
        self.assertEqual(call("POST", f"/scans/{scan_id}/images", headers=no_csrf, files=files).status_code, 403)
        self.assertEqual(call("DELETE", f"/scans/{scan_id}/images/{image['id']}", headers=no_csrf).status_code, 403)
        self.assertEqual(call("DELETE", f"/scans/{scan_id}", headers=no_csrf).status_code, 403)
        evil = dict(self.alice.headers(origin="https://evil.example"))
        self.assertEqual(call("DELETE", f"/scans/{scan_id}", headers=evil).status_code, 403)
        self.assertEqual(call("GET", f"/scans/{scan_id}", actor=self.alice).status_code, 200)

    def test_list_scans_is_paginated_and_private(self) -> None:
        mine = [self.new_scan() for _ in range(3)]
        self.new_scan(self.bob)
        listing = call("GET", "/scans?limit=2", actor=self.alice).json()
        self.assertEqual((listing["total"], len(listing["scans"])), (3, 2))
        everything = call("GET", "/scans", actor=self.alice).json()
        self.assertEqual({scan["id"] for scan in everything["scans"]}, set(mine))
        self.assertEqual(call("GET", "/scans", actor=self.reviewer).json()["total"], 0)  # privileged users list only their own


class OwnershipTests(ScanTestCase):
    def test_another_user_cannot_read_modify_or_delete_anything(self) -> None:
        scan_id = self.new_scan()
        image = self.new_image(scan_id)
        base = f"/scans/{scan_id}"
        probes = [("GET", base), ("DELETE", base), ("GET", f"{base}/images/{image['id']}/content"), ("GET", f"{base}/images/{image['id']}/access-url"),
                  ("DELETE", f"{base}/images/{image['id']}")]
        for method, path in probes:
            self.assertEqual(call(method, path, actor=self.bob).status_code, 404, f"{method} {path}")
        self.assertEqual(upload(call, scan_id, self.bob, data=make_image(seed=55)).status_code, 404)
        self.assertEqual(call("POST", "/extraction-runs", actor=self.bob, json={"scan_id": scan_id, "source": {"kind": "label_image", "locator": "x"}, "engine": "e", "mode": "m", "status": "empty"}).status_code, 404)
        # nothing changed for the owner
        self.assertEqual(call("GET", f"{base}/images/{image['id']}/content", actor=self.alice).status_code, 200)
        self.assertEqual(len(self.files_in_store()), 1)

    def test_image_id_from_another_scan_is_not_reachable_through_my_scan(self) -> None:
        alice_scan = self.new_scan()
        bob_scan = self.new_scan(self.bob)
        bob_image = self.new_image(bob_scan, self.bob)
        self.assertEqual(call("GET", f"/scans/{alice_scan}/images/{bob_image['id']}/content", actor=self.alice).status_code, 404)
        self.assertEqual(call("DELETE", f"/scans/{alice_scan}/images/{bob_image['id']}", actor=self.alice).status_code, 404)
        self.assertEqual(call("GET", f"/scans/{bob_scan}/images/{bob_image['id']}/content", actor=self.bob).status_code, 200)

    def test_reviewer_may_read_but_not_write_and_access_is_audited(self) -> None:
        scan_id = self.new_scan()
        image = self.new_image(scan_id)
        self.assertEqual(call("GET", f"/scans/{scan_id}", actor=self.reviewer).status_code, 200)
        self.assertEqual(call("GET", f"/scans/{scan_id}/images/{image['id']}/content", actor=self.reviewer).status_code, 200)
        self.assertEqual(call("GET", f"/scans/{scan_id}/images/{image['id']}/access-url", actor=self.reviewer).status_code, 200)
        self.assertEqual(call("DELETE", f"/scans/{scan_id}/images/{image['id']}", actor=self.reviewer).status_code, 404)
        self.assertEqual(call("DELETE", f"/scans/{scan_id}", actor=self.reviewer).status_code, 404)
        self.assertEqual(upload(call, scan_id, self.reviewer, data=make_image(seed=66)).status_code, 404)
        with self.factory() as session:
            events = {event.event_type for event in session.scalars(select(AuditEventModel).where(AuditEventModel.actor_user_id == self.reviewer.user_id))}
        self.assertTrue({"scan.accessed", "image.accessed", "image.access_url_issued"} <= events)

    def test_a_user_cannot_promote_themselves_through_scan_endpoints(self) -> None:
        scan_id = self.new_scan(self.bob)
        self.assertEqual(call("GET", f"/scans/{scan_id}", actor=self.alice).status_code, 404)
        self.assertEqual(call("GET", "/reviewer/extraction-runs", actor=self.alice).status_code, 403)

    def test_link_a_run_to_my_scan_and_unknown_fields_are_rejected(self) -> None:
        scan_id = self.new_scan()
        created = call("POST", "/extraction-runs", actor=self.alice, json={"scan_id": scan_id, "source": {"kind": "label_image", "locator": "x"}, "engine": "e", "mode": "m", "status": "empty"})
        self.assertEqual(created.status_code, 201, created.text)
        self.assertEqual(created.json()["scan_id"], scan_id)
        self.assertEqual(call("GET", f"/scans/{scan_id}", actor=self.alice).json()["extraction_runs"][0]["id"], created.json()["id"])
        self.assertEqual(call("POST", "/extraction-runs", actor=self.alice, json={"scan_id": str(uuid4()), "source": {"kind": "label_image", "locator": "x"}, "engine": "e", "mode": "m", "status": "empty"}).status_code, 404)
        # a reviewer may not attach their run to someone else's scan either
        self.assertEqual(call("POST", "/extraction-runs", actor=self.reviewer, json={"scan_id": scan_id, "source": {"kind": "label_image", "locator": "x"}, "engine": "e", "mode": "m", "status": "empty"}).status_code, 404)


class SignedAccessTests(ScanTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.scan_id = self.new_scan()
        self.image = self.new_image(self.scan_id)

    def issue(self, actor=None) -> str:
        response = call("GET", f"/scans/{self.scan_id}/images/{self.image['id']}/access-url", actor=actor or self.alice)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["url"]

    def test_signed_url_works_without_a_session_and_is_not_cacheable(self) -> None:
        response = call("GET", self.issue())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"], "image/jpeg")
        self.assertIn("no-store", response.headers["cache-control"])

    def test_signed_url_expires(self) -> None:
        url = self.issue()
        store = app.state.object_store
        real = store._clock
        store._clock = lambda: real() + self.settings.signed_url_ttl_seconds + 5
        try:
            self.assertEqual(call("GET", url).status_code, 404)
        finally:
            store._clock = real
        self.assertEqual(call("GET", url).status_code, 200)

    def test_tampered_or_forged_urls_are_rejected(self) -> None:
        url = self.issue()
        self.assertEqual(call("GET", url[:-3] + "abc").status_code, 404)
        self.assertEqual(call("GET", "/media/not-a-token").status_code, 404)
        self.assertEqual(call("GET", "/media/e30.e30").status_code, 404)

    def test_url_stops_working_once_the_image_is_deleted(self) -> None:
        url = self.issue()
        self.assertEqual(call("DELETE", f"/scans/{self.scan_id}/images/{self.image['id']}", actor=self.alice).status_code, 204)
        self.assertEqual(call("GET", url).status_code, 404)
        self.assertEqual(call("GET", f"/scans/{self.scan_id}/images/{self.image['id']}/access-url", actor=self.alice).status_code, 410)

    def test_url_is_bound_to_one_image(self) -> None:
        other = self.new_image(self.scan_id, data=make_image(seed=31))
        url = self.issue()
        first = call("GET", url).content
        second_url = call("GET", f"/scans/{self.scan_id}/images/{other['id']}/access-url", actor=self.alice).json()["url"]
        self.assertNotEqual(first, call("GET", second_url).content)


class DeletionOfImagesAndScansTests(ScanTestCase):
    def test_deleting_an_image_removes_the_file_and_leaves_a_tombstone(self) -> None:
        scan_id = self.new_scan()
        image = self.new_image(scan_id)
        self.assertEqual(call("DELETE", f"/scans/{scan_id}/images/{image['id']}", actor=self.alice).status_code, 204)
        self.assertEqual(self.files_in_store(), [])
        detail = call("GET", f"/scans/{scan_id}", actor=self.alice).json()
        self.assertEqual(detail["image_count"], 0)
        self.assertEqual((detail["images"][0]["status"], detail["images"][0]["deletion_reason"]), ("deleted", "user_request"))
        self.assertEqual(call("GET", f"/scans/{scan_id}/images/{image['id']}/content", actor=self.alice).status_code, 410)
        self.assertEqual(call("DELETE", f"/scans/{scan_id}/images/{image['id']}", actor=self.alice).status_code, 204)  # idempotent

    def test_deleting_a_scan_removes_files_runs_and_rows_but_not_other_scans(self) -> None:
        keep = self.new_scan()
        keep_image = self.new_image(keep, data=make_image(seed=40))
        gone = self.new_scan()
        self.new_image(gone, data=make_image(seed=41))
        run = call("POST", "/extraction-runs", actor=self.alice, json={"scan_id": gone, "source": {"kind": "label_image", "locator": "browser-upload://x"}, "engine": "e", "mode": "m", "status": "succeeded", "candidates": [{"field_name": "sugars_g", "value": 3}]}).json()
        self.assertEqual(call("DELETE", f"/scans/{gone}", actor=self.alice).status_code, 204)
        self.assertEqual(call("GET", f"/scans/{gone}", actor=self.alice).status_code, 404)
        self.assertEqual(call("GET", f"/extraction-runs/{run['id']}", actor=self.alice).status_code, 404)
        self.assertEqual(len(self.files_in_store()), 1)
        self.assertEqual(call("GET", f"/scans/{keep}/images/{keep_image['id']}/content", actor=self.alice).status_code, 200)
        with self.factory() as session:
            self.assertEqual(session.scalar(select(ExtractionRunModel).where(ExtractionRunModel.id == UUID(run["id"]))), None)
            self.assertEqual(len(session.scalars(select(ScanModel)).all()), 1)

    def test_storage_failure_during_image_delete_keeps_the_row_active_for_retry(self) -> None:
        scan_id = self.new_scan()
        image = self.new_image(scan_id)
        store = app.state.object_store
        original = store.delete
        store.delete = lambda key: (_ for _ in ()).throw(OSError("device busy"))
        try:
            self.assertEqual(call("DELETE", f"/scans/{scan_id}/images/{image['id']}", actor=self.alice).status_code, 503)
        finally:
            store.delete = original
        self.assertEqual(call("GET", f"/scans/{scan_id}/images/{image['id']}/content", actor=self.alice).status_code, 200)
        self.assertEqual(call("DELETE", f"/scans/{scan_id}/images/{image['id']}", actor=self.alice).status_code, 204)
        self.assertEqual(self.files_in_store(), [])


class SavedProductsTests(ScanTestCase):
    def test_crud_and_isolation(self) -> None:
        snap = {"barcode": "8901", "name": "Biscuit", "nutrition": {"sugars_g": 0}}
        self.assertEqual(call("PUT", "/me/products/saved/8901", actor=self.alice, json={"snapshot": snap}).status_code, 200)
        self.assertEqual(call("PUT", "/me/products/history/8901", actor=self.alice, json={"snapshot": snap}).status_code, 200)
        saved = call("GET", "/me/products?kind=saved", actor=self.alice).json()["items"]
        self.assertEqual([item["barcode"] for item in saved], ["8901"])
        self.assertEqual(saved[0]["snapshot"]["nutrition"], {"sugars_g": 0})  # zero is preserved, not dropped
        self.assertEqual(call("GET", "/me/products?kind=saved", actor=self.bob).json()["items"], [])
        self.assertEqual(call("DELETE", "/me/products/saved/8901", actor=self.bob).status_code, 204)  # no effect on Alice
        self.assertEqual(len(call("GET", "/me/products?kind=saved", actor=self.alice).json()["items"]), 1)
        self.assertEqual(call("DELETE", "/me/products/saved/8901", actor=self.alice).status_code, 204)
        self.assertEqual(call("GET", "/me/products?kind=saved", actor=self.alice).json()["items"], [])

    def test_put_is_an_upsert_and_validates(self) -> None:
        for _ in range(2):
            self.assertEqual(call("PUT", "/me/products/saved/42", actor=self.alice, json={"snapshot": {"n": 1}}).status_code, 200)
        self.assertEqual(len(call("GET", "/me/products?kind=saved", actor=self.alice).json()["items"]), 1)
        self.assertEqual(call("PUT", "/me/products/other/42", actor=self.alice, json={}).status_code, 422)
        self.assertEqual(call("PUT", "/me/products/saved/42", actor=self.alice, json={"snapshot": {"blob": "x" * 40_000}}).status_code, 413)
        self.assertEqual(call("PUT", "/me/products/saved/42", actor=self.alice, json={"snapshot": {}, "extra": 1}).status_code, 422)
        self.assertEqual(call("PUT", "/me/products/saved/42", headers=self.alice.headers(csrf=False), json={}).status_code, 403)

    def test_history_is_a_rolling_window_and_saved_is_capped(self) -> None:
        from parakh_api import scans_api
        original = dict(scans_api.MARK_LIMITS)
        scans_api.MARK_LIMITS.update(history=3, saved=2)
        try:
            for code in ("a", "b", "c", "d", "e"):
                self.assertEqual(call("PUT", f"/me/products/history/{code}", actor=self.alice, json={"snapshot": {}}).status_code, 200)
            self.assertEqual({item["barcode"] for item in call("GET", "/me/products?kind=history", actor=self.alice).json()["items"]}, {"c", "d", "e"})
            call("PUT", "/me/products/saved/a", actor=self.alice, json={})
            call("PUT", "/me/products/saved/b", actor=self.alice, json={})
            self.assertEqual(call("PUT", "/me/products/saved/c", actor=self.alice, json={}).status_code, 409)
            self.assertEqual(len(call("GET", "/me/products?kind=saved", actor=self.alice).json()["items"]), 2)
        finally:
            scans_api.MARK_LIMITS.update(original)

    def test_import_adds_only_missing_valid_items_and_never_overwrites(self) -> None:
        call("PUT", "/me/products/saved/1", actor=self.alice, json={"snapshot": {"name": "server"}})
        result = call("POST", "/me/products/import", actor=self.alice, json={"kind": "saved", "items": [{"barcode": "1", "name": "browser"}, {"barcode": "2", "name": "two"}, {"name": "no barcode"}, {"barcode": "  "}]})
        self.assertEqual(result.json(), {"imported": 1})
        items = {item["barcode"]: item["snapshot"]["name"] for item in call("GET", "/me/products?kind=saved", actor=self.alice).json()["items"]}
        self.assertEqual(items, {"1": "server", "2": "two"})


class RetentionPolicyEndpointTests(ScanTestCase):
    def test_policy_is_public_and_marked_provisional(self) -> None:
        policy = call("GET", "/privacy/retention").json()
        self.assertEqual(policy["status"], "provisional_engineering_defaults_pending_legal_review")
        self.assertEqual(policy["original_images_days"], 90)
        install(self.factory, retention_original_image_days=30)
        self.assertEqual(call("GET", "/privacy/retention").json()["original_images_days"], 30)


if __name__ == "__main__":
    unittest.main()
