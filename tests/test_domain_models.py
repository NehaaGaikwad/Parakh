from __future__ import annotations

import sys
import unittest
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "packages" / "domain"))

from parakh_domain import (  # noqa: E402
    AnalysisKind,
    CategorySet,
    FieldRecord,
    FieldState,
    SourceKind,
    SourceReference,
)


class DomainModelTests(unittest.TestCase):
    def setUp(self) -> None:
        self.source = SourceReference(
            kind=SourceKind.LABEL_IMAGE,
            locator="storage://private/image-1",
            retrieved_at=datetime.now(UTC),
        )

    def test_unknown_and_zero_are_distinct(self) -> None:
        unknown = FieldRecord(
            field_name="sodium_mg",
            state=FieldState.UNKNOWN,
            analysis_kind=AnalysisKind.LABEL_STATEMENT,
            source=self.source,
        )
        zero = FieldRecord(
            field_name="sodium_mg",
            state=FieldState.OBSERVED,
            analysis_kind=AnalysisKind.LABEL_STATEMENT,
            source=self.source,
            value=0,
        )
        self.assertIsNone(unknown.value)
        self.assertEqual(zero.value, 0)

    def test_extracted_field_requires_run_and_candidate_kind(self) -> None:
        with self.assertRaisesRegex(ValueError, "extraction run"):
            FieldRecord(
                field_name="ingredients",
                state=FieldState.EXTRACTED,
                analysis_kind=AnalysisKind.EXTRACTION_CANDIDATE,
                source=self.source,
                value="sugar",
            )

    def test_correction_keeps_link_to_original_field(self) -> None:
        with self.assertRaisesRegex(ValueError, "retain the field"):
            FieldRecord(
                field_name="energy_kcal",
                state=FieldState.CORRECTED,
                analysis_kind=AnalysisKind.LABEL_STATEMENT,
                source=self.source,
                value=120,
                reviewer_id="reviewer-1",
            )

        correction = FieldRecord(
            field_name="energy_kcal",
            state=FieldState.CORRECTED,
            analysis_kind=AnalysisKind.LABEL_STATEMENT,
            source=self.source,
            value=120,
            reviewer_id="reviewer-1",
            replaces_field_id=uuid4(),
        )
        self.assertIsNotNone(correction.replaces_field_id)

    def test_unreviewed_legal_category_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "legal category"):
            CategorySet(
                fssai_legal_category="2.1",
                fssai_mapping_state=FieldState.NOT_EVALUATED,
            )


if __name__ == "__main__":
    unittest.main()
