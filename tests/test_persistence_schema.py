from __future__ import annotations

import sys
import unittest
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))

from parakh_api.persistence.models import (  # noqa: E402
    Base,
    ExtractionRunModel,
    FieldConflictModel,
    FieldRecordModel,
    ReviewEventModel,
    ProductModel,
    SourceReferenceModel,
)
from parakh_api.persistence.reviews import ReviewRepository  # noqa: E402


class PersistenceSchemaTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        event.listen(
            self.engine,
            "connect",
            lambda connection, _: connection.execute("PRAGMA foreign_keys=ON"),
        )
        Base.metadata.create_all(self.engine)

    def tearDown(self) -> None:
        self.engine.dispose()

    def test_blank_product_name_is_rejected_by_database(self) -> None:
        with Session(self.engine) as session:
            session.add(ProductModel(name="   "))
            with self.assertRaises(IntegrityError):
                session.commit()

    def test_unreviewed_legal_category_is_rejected_by_database(self) -> None:
        with Session(self.engine) as session:
            session.add(
                ProductModel(
                    name="Example product",
                    fssai_legal_category="2.1",
                    fssai_mapping_state="not_evaluated",
                )
            )
            with self.assertRaises(IntegrityError):
                session.commit()

    def test_invalid_category_mapping_state_is_rejected_by_database(self) -> None:
        with Session(self.engine) as session:
            session.add(ProductModel(name="Example product", fssai_mapping_state="made_up"))
            with self.assertRaises(IntegrityError):
                session.commit()

    def test_extracted_field_requires_run_and_candidate_kind(self) -> None:
        with Session(self.engine) as session:
            source = SourceReferenceModel(
                kind="label_image",
                locator="storage://private/example-image",
                retrieved_at=datetime.now(UTC),
            )
            session.add(source)
            session.flush()
            session.add(
                FieldRecordModel(
                    source_id=source.id,
                    field_name="ingredients",
                    state="extracted",
                    analysis_kind="label_statement",
                    value_json="sugar",
                )
            )
            with self.assertRaises(IntegrityError):
                session.commit()

    def test_unknown_field_cannot_carry_value(self) -> None:
        with Session(self.engine) as session:
            source = SourceReferenceModel(
                kind="label_image",
                locator="storage://private/example-image",
                retrieved_at=datetime.now(UTC),
            )
            session.add(source)
            session.flush()
            session.add(
                FieldRecordModel(
                    source_id=source.id,
                    field_name="sodium_mg",
                    state="unknown",
                    analysis_kind="label_statement",
                    value_json=0,
                )
            )
            with self.assertRaises(IntegrityError):
                session.commit()

    def test_corrected_record_retains_original_reference(self) -> None:
        with Session(self.engine) as session:
            source = SourceReferenceModel(
                kind="label_image",
                locator="storage://private/example-image",
                retrieved_at=datetime.now(UTC),
            )
            session.add(source)
            session.flush()
            session.add(
                FieldRecordModel(
                    source_id=source.id,
                    field_name="energy_kcal",
                    state="corrected",
                    analysis_kind="label_statement",
                    value_json=120,
                    reviewer_id="reviewer-1",
                    replaces_field_id=uuid4(),
                )
            )
            with self.assertRaises(IntegrityError):
                session.commit()

    def test_review_repository_preserves_original_candidate_and_history(self) -> None:
        with Session(self.engine) as session:
            source = SourceReferenceModel(kind="label_image", locator="storage://private/example-image", retrieved_at=datetime.now(UTC))
            session.add(source)
            session.flush()
            extraction = ExtractionRunModel(source_id=source.id, engine="rapidocr", mode="ingredients", status="succeeded", result_json={})
            session.add(extraction)
            session.flush()
            candidate = FieldRecordModel(
                source_id=source.id, field_name="ingredients", state="extracted", analysis_kind="extraction_candidate",
                value_json="sugar, salt", extraction_run_id=extraction.id,
            )
            session.add(candidate)
            session.flush()
            result = ReviewRepository(session).confirm_field(original=candidate, value="sugar, iodised salt", reviewer_id="local-reviewer", idempotency_key="test-review-key")
            session.commit()
            self.assertEqual(candidate.value_json, "sugar, salt")
            self.assertEqual(result.state, "corrected")
            self.assertEqual(result.replaces_field_id, candidate.id)
            event = session.query(ReviewEventModel).one()
            self.assertEqual(event.original_field_id, candidate.id)
            self.assertEqual(event.resulting_field_id, result.id)

    def test_conflicting_source_fields_are_retained_as_a_reviewable_pair(self) -> None:
        with Session(self.engine) as session:
            first_source = SourceReferenceModel(kind="catalogue_provider", locator="https://example.test/one", retrieved_at=datetime.now(UTC))
            second_source = SourceReferenceModel(kind="label_image", locator="storage://private/two", retrieved_at=datetime.now(UTC))
            session.add_all([first_source, second_source])
            session.flush()
            left = FieldRecordModel(source_id=first_source.id, field_name="sugars_g", state="observed", analysis_kind="label_statement", value_json=12)
            right = FieldRecordModel(source_id=second_source.id, field_name="sugars_g", state="observed", analysis_kind="label_statement", value_json=9)
            session.add_all([left, right])
            session.flush()
            ReviewRepository(session).record_conflict(left=left, right=right)
            session.commit()
            conflict = session.query(FieldConflictModel).one()
            self.assertEqual(conflict.status, "conflict_detected")
            self.assertEqual(left.value_json, 12)
            self.assertEqual(right.value_json, 9)


if __name__ == "__main__":
    unittest.main()
