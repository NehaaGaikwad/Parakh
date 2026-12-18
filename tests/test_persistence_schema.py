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
    FieldRecordModel,
    ProductModel,
    SourceReferenceModel,
)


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


if __name__ == "__main__":
    unittest.main()
