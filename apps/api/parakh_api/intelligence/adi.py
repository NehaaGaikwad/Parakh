"""ADI references and eligibility-checked exposure scenarios.

An ADI is a scientific reference value. It is not an Indian legal permission and
not a product safety verdict. JECFA and EFSA records are kept as separate
records; this module never picks one authority's value over another's.

Roadmap section 12.3:   allowance (mg/day) = A x W
                        food quantity (g/day) = (A x W / C) x 1000
with A in mg/kg bw/day, W in kg and C in mg/kg food. All arithmetic uses Decimal.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import StrEnum

# Illustrative reference adult only; never a universal or user-specific weight.
ILLUSTRATIVE_BODY_WEIGHT_KG = Decimal("55")


class Authority(StrEnum):
    JECFA = "jecfa"
    EFSA = "efsa"


class AdiStatus(StrEnum):
    NUMERIC = "numeric"
    GROUP = "group"
    TEMPORARY = "temporary"
    NOT_SPECIFIED = "not_specified"
    NO_ADI_ALLOCATED = "no_adi_allocated"
    WITHDRAWN = "withdrawn"
    NOT_EVALUATED = "not_evaluated"
    OTHER = "other"


class ConcentrationKind(StrEnum):
    MEASURED = "measured"  # analysed concentration in the actual product
    LEGAL_MAXIMUM = "legal_maximum"  # a regulatory ceiling, not what the product contains
    ASSUMED = "assumed"  # user/analyst supplied hypothetical value
    GMP_QUANTUM_SATIS = "gmp_quantum_satis"  # no numeric limit exists
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class AdiReference:
    substance: str
    authority: Authority
    year: int
    status: AdiStatus
    source_citation: str
    value_mg_per_kg_bw: Decimal | None = None
    group_name: str | None = None
    limitations: str | None = None

    def __post_init__(self) -> None:
        if not self.substance.strip() or not self.source_citation.strip():
            raise ValueError("An ADI record requires a substance and a source citation.")
        numeric_statuses = {AdiStatus.NUMERIC, AdiStatus.GROUP, AdiStatus.TEMPORARY}
        if self.status in numeric_statuses:
            if self.value_mg_per_kg_bw is None or self.value_mg_per_kg_bw <= 0:
                raise ValueError("Numeric, group and temporary ADI records need a positive value.")
        elif self.value_mg_per_kg_bw is not None:
            raise ValueError("A non-numeric ADI status cannot carry a numeric value.")
        if self.status is AdiStatus.GROUP and not (self.group_name and self.group_name.strip()):
            raise ValueError("A group ADI must name the group it applies to.")


@dataclass(frozen=True, slots=True)
class Concentration:
    kind: ConcentrationKind
    mg_per_kg: Decimal | None = None


@dataclass(frozen=True, slots=True)
class ScenarioResult:
    calculated: bool
    reason: str
    label: str | None = None
    allowance_mg_per_day: Decimal | None = None
    food_g_per_day: Decimal | None = None
    assumptions: tuple[str, ...] = ()


def _not_calculated(reason: str) -> ScenarioResult:
    return ScenarioResult(calculated=False, reason=reason)


def to_decimal(value: object) -> Decimal | None:
    """Strict numeric parsing; bools, NaN and infinities are not numbers here."""
    if isinstance(value, bool):
        return None
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return number if number.is_finite() else None


def compute_scenario(
    adi: AdiReference,
    concentration: Concentration,
    body_weight_kg: Decimal = ILLUSTRATIVE_BODY_WEIGHT_KG,
) -> ScenarioResult:
    """Return a numeric scenario only when every eligibility rule holds."""
    if adi.status is AdiStatus.GROUP:
        return _not_calculated(
            f"This ADI applies to the combined group '{adi.group_name}', not to one member alone; "
            "a single-substance scenario would misstate it."
        )
    if adi.status not in {AdiStatus.NUMERIC, AdiStatus.TEMPORARY}:
        return _not_calculated(f"No numeric scenario: the ADI status is '{adi.status.value}'.")
    if concentration.kind is ConcentrationKind.GMP_QUANTUM_SATIS:
        return _not_calculated("No numeric scenario: GMP/quantum satis provisions set no concentration.")
    if concentration.kind is ConcentrationKind.UNKNOWN or concentration.mg_per_kg is None:
        return _not_calculated("No numeric scenario: the concentration in the food is unknown.")
    concentration_value = to_decimal(concentration.mg_per_kg)
    if concentration_value is None or concentration_value <= 0:
        return _not_calculated("No numeric scenario: the concentration must be a positive number in mg/kg.")
    weight = to_decimal(body_weight_kg)
    if weight is None or weight <= 0:
        return _not_calculated("No numeric scenario: body weight must be a positive number of kilograms.")
    assert adi.value_mg_per_kg_bw is not None

    allowance = adi.value_mg_per_kg_bw * weight
    food_g = allowance / concentration_value * Decimal(1000)
    if concentration.kind is ConcentrationKind.LEGAL_MAXIMUM:
        label = "Hypothetical scenario at the legal maximum, not a measured product concentration"
    elif concentration.kind is ConcentrationKind.MEASURED:
        label = "Scenario at the stated measured concentration"
    else:
        label = "Scenario at an assumed concentration"
    assumptions = [
        f"{adi.authority.value.upper()} {adi.year} ADI of {adi.value_mg_per_kg_bw} mg/kg body weight/day",
        f"Body weight {weight} kg"
        + (" (illustrative reference adult, not a universal or personal value)" if weight == ILLUSTRATIVE_BODY_WEIGHT_KG else ""),
        f"Concentration {concentration_value} mg/kg food",
        "Actual exposure depends on how much is eaten and on other dietary sources of the substance",
        "An ADI is a scientific reference, not a legal permission or a product safety verdict",
    ]
    if adi.status is AdiStatus.TEMPORARY:
        assumptions.append("The ADI is temporary and may be revised")
    return ScenarioResult(True, "calculated", label, allowance, food_g, tuple(assumptions))
