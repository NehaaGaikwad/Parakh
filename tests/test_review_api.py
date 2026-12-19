from __future__ import annotations

import sys
import unittest
from asyncio import run
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))

from parakh_api.main import app  # noqa: E402
from parakh_api.persistence.models import Base, FieldRecordModel, SourceReferenceModel  # noqa: E402
from parakh_api.persistence.reviews import ReviewRepository  # noqa: E402


class PersistedReviewApiTests(unittest.TestCase):
    def setUp(self) -> None:
        engine = create_engine("sqlite+pysqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        event.listen(engine, "connect", lambda connection, _: connection.execute("PRAGMA foreign_keys=ON"))
        Base.metadata.create_all(engine)
        self.factory = sessionmaker(bind=engine, expire_on_commit=False)
        self.engine = engine
        app.state.session_factory = self.factory

    def tearDown(self) -> None:
        self.engine.dispose()

    def request(self, method: str, path: str, **kwargs):
        async def send_request():
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://testserver") as client:
                return await client.request(method, path, **kwargs)

        return run(send_request())

    def create_run(self) -> dict[str, object]:
        response = self.request("POST", "/extraction-runs", json={
            "source": {"kind": "label_image", "locator": "storage://private/label.jpg"},
            "engine": "rapidocr", "mode": "label", "status": "succeeded",
            "result": {"raw": "Sugar 12g"},
            "candidates": [{"field_name": "sugars_g", "value": 12, "confidence": 0.8}],
        })
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def test_create_and_retrieve_persisted_original_extraction(self) -> None:
        created = self.create_run()
        response = self.request("GET", f"/extraction-runs/{created['id']}")
        self.assertEqual(response.status_code, 200)
        retrieved = response.json()
        self.assertEqual(retrieved["result"], {"raw": "Sugar 12g"})
        self.assertEqual(retrieved["candidates"][0]["state"], "extracted")
        with self.factory() as session:
            self.assertEqual(session.query(FieldRecordModel).count(), 1)

    def test_empty_and_failed_runs_persist_without_candidates(self) -> None:
        for state in ("empty", "failed"):
            response = self.request("POST", "/extraction-runs", json={"source": {"kind": "label_image", "locator": f"storage://private/{state}.jpg"}, "engine": "rapidocr", "mode": "label", "status": state, "result": {"reason": state}})
            self.assertEqual(response.status_code, 201)
            self.assertEqual(response.json()["status"], state)
            self.assertEqual(response.json()["candidates"], [])

    def test_confirm_and_correct_preserve_history_and_predecessor_chain(self) -> None:
        created = self.create_run()
        candidate_id = created["candidates"][0]["id"]
        confirmed = self.request("POST", f"/extraction-runs/{created['id']}/reviews", json={"original_field_id": candidate_id, "value": 12})
        self.assertEqual(confirmed.status_code, 201, confirmed.text)
        self.assertEqual(confirmed.json()["field"]["state"], "reviewed")
        corrected = self.request("POST", f"/extraction-runs/{created['id']}/reviews", json={"original_field_id": confirmed.json()["field"]["id"], "value": 9})
        self.assertEqual(corrected.status_code, 201, corrected.text)
        self.assertEqual(corrected.json()["field"]["state"], "corrected")
        history = self.request("GET", f"/extraction-runs/{created['id']}/reviews").json()["events"]
        self.assertEqual(len(history), 2)
        retrieved = self.request("GET", f"/extraction-runs/{created['id']}").json()
        self.assertEqual(retrieved["candidates"][0]["value"], 12)
        self.assertEqual(retrieved["latest_reviewed_values"][0]["value"], 9)

    def test_batch_review_is_atomic_and_retry_is_idempotent(self) -> None:
        created = self.create_run()
        candidate = created["candidates"][0]
        invalid_batch = self.request("POST", f"/extraction-runs/{created['id']}/reviews/batch", json={"reviews": [
            {"original_field_id": candidate["id"], "value": 12, "idempotency_key": "11111111-1111-1111-1111-111111111111"},
            {"original_field_id": "00000000-0000-0000-0000-000000000001", "value": 2, "idempotency_key": "22222222-2222-2222-2222-222222222222"},
        ]})
        self.assertEqual(invalid_batch.status_code, 422)
        self.assertEqual(self.request("GET", f"/extraction-runs/{created['id']}/reviews").json()["events"], [])
        payload = {"reviews": [{"original_field_id": candidate["id"], "value": 12, "idempotency_key": "11111111-1111-1111-1111-111111111111"}]}
        first = self.request("POST", f"/extraction-runs/{created['id']}/reviews/batch", json=payload)
        self.assertEqual(first.status_code, 201)
        retry = self.request("POST", f"/extraction-runs/{created['id']}/reviews/batch", json=payload)
        self.assertEqual(retry.status_code, 201)
        self.assertTrue(retry.json()["idempotent_replay"])
        self.assertEqual(len(self.request("GET", f"/extraction-runs/{created['id']}/reviews").json()["events"]), 1)

    def test_invalid_duplicate_and_failed_review_requests_are_safe(self) -> None:
        created = self.create_run()
        candidate_id = created["candidates"][0]["id"]
        first = self.request("POST", f"/extraction-runs/{created['id']}/reviews", json={"original_field_id": candidate_id, "value": 12})
        self.assertEqual(first.status_code, 201)
        duplicate = self.request("POST", f"/extraction-runs/{created['id']}/reviews", json={"original_field_id": candidate_id, "value": 12})
        self.assertEqual(duplicate.status_code, 201)
        self.assertTrue(duplicate.json()["idempotent_replay"])
        branched = self.request("POST", f"/extraction-runs/{created['id']}/reviews", json={"original_field_id": candidate_id, "value": 9})
        self.assertEqual(branched.status_code, 409)
        wrong = self.request("POST", f"/extraction-runs/{created['id']}/reviews", json={"original_field_id": "00000000-0000-0000-0000-000000000001", "value": 12})
        self.assertEqual(wrong.status_code, 422)
        missing = self.request("GET", "/extraction-runs/00000000-0000-0000-0000-000000000001")
        self.assertEqual(missing.status_code, 404)
        bad = self.request("POST", "/extraction-runs", json={"source": {"kind": "label_image", "locator": "storage://private/bad.jpg"}, "engine": "rapidocr", "mode": "label", "status": "empty", "candidates": [{"field_name": "sugar", "value": 1}]})
        self.assertEqual(bad.status_code, 422)

    def test_conflicts_return_both_values_and_sources(self) -> None:
        created = self.create_run()
        with self.factory() as session:
            candidate = session.get(FieldRecordModel, UUID(created["candidates"][0]["id"]))
            assert candidate is not None
            other_source = SourceReferenceModel(kind="catalogue_provider", locator="https://example.test/product", retrieved_at=datetime.now(UTC))
            session.add(other_source)
            session.flush()
            other = FieldRecordModel(source_id=other_source.id, field_name="sugars_g", state="observed", analysis_kind="label_statement", value_json=15)
            session.add(other)
            session.flush()
            ReviewRepository(session).record_conflict(left=candidate, right=other, resolution_note="Needs package review")
            session.commit()
        response = self.request("GET", f"/extraction-runs/{created['id']}/conflicts")
        self.assertEqual(response.status_code, 200, response.text)
        conflict = response.json()["conflicts"][0]
        self.assertEqual(conflict["left"]["field"]["value"], 12)
        self.assertEqual(conflict["right"]["field"]["value"], 15)
        self.assertEqual(conflict["resolution_note"], "Needs package review")


if __name__ == "__main__":
    unittest.main()
