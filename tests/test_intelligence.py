from __future__ import annotations

import sys
import unittest
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))

from parakh_api.intelligence.adi import (  # noqa: E402
    AdiReference, AdiStatus, Authority, Concentration, ConcentrationKind, compute_scenario,
)
from parakh_api.intelligence.allergens import (  # noqa: E402
    AllergenStatus, DeclarationType, allergen_status, interpret_allergen_text,
)
from parakh_api.intelligence.ingredients import parse_ingredient_statement  # noqa: E402


def adi(status=AdiStatus.NUMERIC, value="10", authority=Authority.JECFA, group=None):
    return AdiReference("Sunset Yellow FCF", authority, 2016, status, "JECFA report (test fixture)", Decimal(value) if value is not None else None, group)


class AdiScenarioTests(unittest.TestCase):
    def test_formula_matches_hand_calculation(self):
        # A=10 mg/kg bw/day, W=55 kg -> 550 mg/day; C=100 mg/kg -> 5.5 kg = 5500 g/day
        result = compute_scenario(adi(), Concentration(ConcentrationKind.ASSUMED, Decimal("100")))
        self.assertTrue(result.calculated)
        self.assertEqual(result.allowance_mg_per_day, Decimal("550"))
        self.assertEqual(result.food_g_per_day, Decimal("5500"))

    def test_decimal_arithmetic_has_no_float_error(self):
        result = compute_scenario(adi(value="0.1"), Concentration(ConcentrationKind.MEASURED, Decimal("0.3")), Decimal("3"))
        self.assertEqual(result.allowance_mg_per_day, Decimal("0.3"))
        self.assertEqual(result.food_g_per_day, Decimal("1000"))

    def test_legal_maximum_is_labelled_hypothetical(self):
        result = compute_scenario(adi(), Concentration(ConcentrationKind.LEGAL_MAXIMUM, Decimal("100")))
        self.assertIn("Hypothetical scenario at the legal maximum", result.label)
        self.assertIn("not a measured product concentration", result.label)

    def test_body_weight_is_disclosed_as_illustrative(self):
        result = compute_scenario(adi(), Concentration(ConcentrationKind.ASSUMED, Decimal("100")))
        self.assertTrue(any("illustrative" in line for line in result.assumptions))

    def test_unknown_gmp_and_missing_concentration_never_calculate(self):
        for concentration in (Concentration(ConcentrationKind.UNKNOWN), Concentration(ConcentrationKind.GMP_QUANTUM_SATIS), Concentration(ConcentrationKind.MEASURED, None)):
            result = compute_scenario(adi(), concentration)
            self.assertFalse(result.calculated)
            self.assertIsNone(result.food_g_per_day)

    def test_gmp_with_a_stray_number_still_does_not_calculate(self):
        self.assertFalse(compute_scenario(adi(), Concentration(ConcentrationKind.GMP_QUANTUM_SATIS, Decimal("100"))).calculated)

    def test_non_numeric_adi_statuses_never_calculate(self):
        for status in (AdiStatus.NOT_SPECIFIED, AdiStatus.NO_ADI_ALLOCATED, AdiStatus.WITHDRAWN, AdiStatus.NOT_EVALUATED, AdiStatus.OTHER):
            result = compute_scenario(adi(status, None), Concentration(ConcentrationKind.ASSUMED, Decimal("100")))
            self.assertFalse(result.calculated, status)

    def test_group_adi_is_not_applied_to_a_single_substance(self):
        result = compute_scenario(adi(AdiStatus.GROUP, "10", group="Sulphites"), Concentration(ConcentrationKind.ASSUMED, Decimal("100")))
        self.assertFalse(result.calculated)
        self.assertIn("Sulphites", result.reason)

    def test_temporary_adi_calculates_and_says_so(self):
        result = compute_scenario(adi(AdiStatus.TEMPORARY), Concentration(ConcentrationKind.ASSUMED, Decimal("100")))
        self.assertTrue(result.calculated)
        self.assertTrue(any("temporary" in line for line in result.assumptions))

    def test_invalid_inputs_are_rejected_not_computed(self):
        ok = Concentration(ConcentrationKind.ASSUMED, Decimal("100"))
        for concentration in (Concentration(ConcentrationKind.ASSUMED, Decimal("0")), Concentration(ConcentrationKind.ASSUMED, Decimal("-5")), Concentration(ConcentrationKind.ASSUMED, Decimal("NaN")), Concentration(ConcentrationKind.ASSUMED, Decimal("Infinity"))):
            self.assertFalse(compute_scenario(adi(), concentration).calculated)
        for weight in (Decimal("0"), Decimal("-1"), Decimal("NaN")):
            self.assertFalse(compute_scenario(adi(), ok, weight).calculated)

    def test_reference_records_enforce_status_value_consistency(self):
        with self.assertRaises(ValueError):
            adi(AdiStatus.NOT_SPECIFIED, "5")
        with self.assertRaises(ValueError):
            adi(AdiStatus.NUMERIC, None)
        with self.assertRaises(ValueError):
            adi(AdiStatus.NUMERIC, "0")
        with self.assertRaises(ValueError):
            adi(AdiStatus.GROUP, "10")  # group ADI must name its group

    def test_jecfa_and_efsa_records_stay_distinct(self):
        jecfa, efsa = adi(authority=Authority.JECFA, value="4"), adi(authority=Authority.EFSA, value="1")
        self.assertNotEqual(jecfa, efsa)
        c = Concentration(ConcentrationKind.ASSUMED, Decimal("100"))
        self.assertNotEqual(compute_scenario(jecfa, c).food_g_per_day, compute_scenario(efsa, c).food_g_per_day)


class IngredientParserTests(unittest.TestCase):
    def test_preserves_original_text_prefix_and_order(self):
        text = "INGREDIENTS: Wheat Flour, Sugar, Salt."
        parsed = parse_ingredient_statement(text)
        self.assertEqual(parsed.original, text)
        self.assertEqual(parsed.prefix, "INGREDIENTS: ")
        self.assertEqual([n.name for n in parsed.ingredients], ["Wheat Flour", "Sugar", "Salt"])
        self.assertEqual([n.position for n in parsed.ingredients], [0, 1, 2])
        self.assertTrue(parsed.is_clean)

    def test_commas_inside_brackets_do_not_split(self):
        parsed = parse_ingredient_statement("Edible Vegetable Oil (Palm Oil, Sunflower Oil), Salt")
        self.assertEqual(len(parsed.ingredients), 2)
        oil = parsed.ingredients[0]
        self.assertEqual(oil.name, "Edible Vegetable Oil")
        self.assertEqual([c.name for c in oil.children], ["Palm Oil", "Sunflower Oil"])

    def test_deep_nesting_with_mixed_brackets(self):
        parsed = parse_ingredient_statement("Chocolate [Sugar, Cocoa Solids (Cocoa Butter, Cocoa Mass), Emulsifier (Soya Lecithin)], Salt")
        chocolate = parsed.ingredients[0]
        self.assertEqual([c.name for c in chocolate.children], ["Sugar", "Cocoa Solids", "Emulsifier"])
        self.assertEqual([c.name for c in chocolate.children[1].children], ["Cocoa Butter", "Cocoa Mass"])
        self.assertEqual(chocolate.children[2].children[0].name, "Soya Lecithin")

    def test_declared_percentage_is_captured_not_treated_as_child(self):
        parsed = parse_ingredient_statement("Wheat Flour (45%), Sugar 12.5%, Milk Solids (min. 8 %)")
        flour, sugar, milk = parsed.ingredients
        self.assertEqual((flour.name, flour.percentage, flour.children), ("Wheat Flour", Decimal("45"), []))
        self.assertEqual((sugar.name, sugar.percentage, sugar.percentage_text), ("Sugar", Decimal("12.5"), "12.5%"))
        self.assertEqual(milk.percentage, Decimal("8"))
        self.assertEqual(flour.percentage_text, "45%")

    def test_percentage_and_children_together(self):
        parsed = parse_ingredient_statement("Cocoa Solids (Cocoa Butter, Cocoa Mass) 30%")
        node = parsed.ingredients[0]
        self.assertEqual(node.percentage, Decimal("30"))
        self.assertEqual([c.name for c in node.children], ["Cocoa Butter", "Cocoa Mass"])

    def test_spans_point_back_into_the_original_statement(self):
        text = "Sugar, Cocoa (Butter, Mass)"
        for node in parse_ingredient_statement(text).ingredients:
            self.assertEqual(text[node.start:node.end], node.raw)

    def test_unbalanced_brackets_warn_and_are_not_guessed(self):
        parsed = parse_ingredient_statement("Flour (wheat, Sugar, Salt")
        self.assertFalse(parsed.is_clean)
        self.assertTrue(any("bracket" in w.lower() for w in parsed.warnings))
        self.assertEqual(parsed.original, "Flour (wheat, Sugar, Salt")

    def test_stray_closing_bracket_warns(self):
        self.assertFalse(parse_ingredient_statement("Sugar), Salt").is_clean)

    def test_empty_slots_are_dropped_without_inventing_items(self):
        self.assertEqual([n.name for n in parse_ingredient_statement("Sugar, , Salt,").ingredients], ["Sugar", "Salt"])
        self.assertEqual(parse_ingredient_statement("").ingredients, [])

    def test_additive_codes_are_kept_as_written_without_interpretation(self):
        parsed = parse_ingredient_statement("Emulsifier (INS 322, 471), Colour (E102)")
        self.assertEqual([c.name for c in parsed.ingredients[0].children], ["INS 322", "471"])
        self.assertEqual(parsed.ingredients[1].children[0].name, "E102")


class AllergenTests(unittest.TestCase):
    def status(self, text, allergen):
        return allergen_status(interpret_allergen_text(text)[0], allergen)

    def test_missing_declaration_is_not_declared_never_free(self):
        self.assertEqual(self.status("", "milk"), AllergenStatus.NOT_DECLARED)
        self.assertEqual(self.status("Contains wheat", "peanuts"), AllergenStatus.NOT_DECLARED)
        self.assertNotIn("free", AllergenStatus.NOT_DECLARED.value)

    def test_basic_declaration_types(self):
        self.assertEqual(self.status("Contains: milk, soya", "soybeans"), AllergenStatus.CONTAINS)
        self.assertEqual(self.status("May contain traces of almonds", "tree_nuts"), AllergenStatus.MAY_CONTAIN)
        self.assertEqual(self.status("Manufactured in a facility that also processes peanuts", "peanuts"), AllergenStatus.CROSS_CONTACT)
        self.assertEqual(self.status("Free from gluten", "gluten_cereals"), AllergenStatus.FREE_FROM_CLAIM)

    def test_negation_is_never_read_as_a_positive_declaration(self):
        for text in ("Does not contain peanuts", "Doesn't contain peanuts", "Contains no peanuts", "Peanut-free", "Free of peanuts", "Without peanuts"):
            self.assertEqual(self.status(text, "peanuts"), AllergenStatus.FREE_FROM_CLAIM, text)

    def test_free_from_phrase_cannot_swallow_a_positive_declaration(self):
        # Critical false-negative pattern: one sentence, two meanings.
        text = "Contains milk, gluten free"
        self.assertEqual(self.status(text, "milk"), AllergenStatus.CONTAINS)
        self.assertEqual(self.status(text, "gluten_cereals"), AllergenStatus.FREE_FROM_CLAIM)

    def test_may_contain_is_not_upgraded_to_contains(self):
        self.assertEqual(self.status("Contains wheat. May contain milk", "milk"), AllergenStatus.MAY_CONTAIN)
        self.assertEqual(self.status("Contains wheat. May contain milk", "gluten_cereals"), AllergenStatus.CONTAINS)

    def test_contradiction_is_surfaced_for_review(self):
        self.assertEqual(self.status("Contains milk. Dairy free", "milk"), AllergenStatus.CONFLICT_REVIEW_REQUIRED)

    def test_statement_without_polarity_goes_to_unresolved_not_dropped(self):
        declarations, unresolved = interpret_allergen_text("Allergen: MILK")
        self.assertEqual(declarations, [])
        self.assertEqual(unresolved, ["Allergen: MILK"])

    def test_cue_with_unknown_allergen_is_kept_for_review(self):
        declarations, unresolved = interpret_allergen_text("Contains lupin")
        self.assertEqual(declarations, [])
        self.assertEqual(unresolved, ["Contains lupin"])

    def test_raw_label_text_is_preserved_on_each_declaration(self):
        declarations, _ = interpret_allergen_text("CONTAINS: MILK, SOYA")
        self.assertTrue(all(d.raw_text == "CONTAINS: MILK, SOYA" for d in declarations))
        self.assertEqual({d.declaration_type for d in declarations}, {DeclarationType.CONTAINS})


if __name__ == "__main__":
    unittest.main()
