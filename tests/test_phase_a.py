from __future__ import annotations

import sys
import json
import unittest
from asyncio import run
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from parakh_api.barcodes import BarcodeValidationError, normalize_barcode
from parakh_api.catalogue import CatalogueUnavailableError, DiscoveryProduct, IndiaFirstCatalogueProvider, OpenFoodFactsProvider
from parakh_api.nutrition import MeasurementBasis, normalize_nutrition
from parakh_api.image_security import ImageValidationError, validate_image
from audit_india_catalogue import classify_barcode, nutrition_review_status, valid_gtin


class StaticProvider:
    def __init__(self, products): self.products = products
    async def search(self, query, *, limit=8): return self.products[:limit]
    async def find_by_barcode(self, barcode): return next((item for item in self.products if item.barcode == barcode), None)


class FailingProvider(StaticProvider):
    async def search(self, query, *, limit=8): raise CatalogueUnavailableError("offline")
    async def find_by_barcode(self, barcode): raise CatalogueUnavailableError("offline")


class PhaseATests(unittest.TestCase):
    def test_nutrition_preserves_zero_and_rejects_negative_or_missing(self):
        observations = normalize_nutrition({"salt100g": 0, "sugars100g": -1, "proteins100g": None}, provider="test", retrieved_at=datetime.now(UTC))
        # Sodium is derived from the supplied zero salt; negative and missing values stay absent.
        self.assertEqual([item.nutrient_id for item in observations], ["salt", "sodium"])
        self.assertIsNotNone(observations[1].derivation)
        self.assertEqual(str(observations[0].value), "0")

    def test_canonical_nutrition_has_explicit_basis(self):
        observation = normalize_nutrition({"energy-kcal_100g": 120}, provider="test", retrieved_at=datetime.now(UTC))[0]
        self.assertEqual(observation.unit, "kcal")
        self.assertEqual(observation.basis, MeasurementBasis.PER_100_G)

    def test_nutrition_normalizes_extended_comparison_fields_without_inventing_missing_values(self):
        observations = normalize_nutrition({"fat_100g": 4, "carbohydrates_100g": 18, "sodium_100g": 210, "added_sugars_100g": None}, provider="test", retrieved_at=datetime.now(UTC))
        self.assertEqual([(item.nutrient_id, item.unit) for item in observations], [("fat", "g"), ("carbohydrates", "g"), ("sodium", "mg"), ("salt", "g")])

    def test_barcode_validation_preserves_leading_zero_and_rejects_bad_check_digit(self):
        self.assertEqual(normalize_barcode("01234565"), "01234565")
        self.assertEqual(normalize_barcode("04210007"), "04210007")
        with self.assertRaises(BarcodeValidationError): normalize_barcode("8901058017688")
        self.assertEqual(normalize_barcode("LOCAL-abc_1"), "LOCALabc_1")

    def test_dataset_gtin_audit_accepts_supported_lengths_and_preserves_leading_zeroes(self):
        self.assertTrue(valid_gtin("01234565"))
        self.assertTrue(valid_gtin("00012345678905"))
        self.assertFalse(valid_gtin("8901058017688"))
        self.assertFalse(valid_gtin("not-a-barcode"))

    def test_audit_classifies_barcode_and_nutrition_review_states_without_correction(self):
        self.assertEqual(classify_barcode("01234565"), "valid_gtin_8")
        self.assertEqual(classify_barcode("123"), "invalid_length")
        self.assertEqual(classify_barcode("internal-1"), "non_gtin_internal_identifier")
        self.assertEqual(nutrition_review_status("salt100g", None), "missing")
        self.assertEqual(nutrition_review_status("salt100g", "unknown"), "structurally_invalid")
        self.assertEqual(nutrition_review_status("salt100g", 355942.5), "suspected_anomaly")
        self.assertEqual(nutrition_review_status("proteins100g", 75), "valid")

    def test_catalogue_merges_bundled_matches_before_remote_fallback(self):
        now = datetime.now(UTC)
        local = DiscoveryProduct("Local", "8901058017687", None, None, "l", "https://l", now)
        duplicate = DiscoveryProduct("Remote duplicate", "8901058017687", None, None, "r", "https://r", now)
        remote_only = DiscoveryProduct("Remote", "00012345678905", None, None, "r2", "https://r2", now)
        provider = IndiaFirstCatalogueProvider(StaticProvider([local]), StaticProvider([duplicate, remote_only]))
        results = run(provider.search("x"))
        self.assertEqual([item.name for item in results], ["Local", "Remote"])

    def test_catalogue_uses_remote_when_bundled_search_has_no_match(self):
        now = datetime.now(UTC)
        remote = DiscoveryProduct("Remote", "00012345678905", None, None, "r2", "https://r2", now)
        results = run(IndiaFirstCatalogueProvider(StaticProvider([]), StaticProvider([remote])).search("x"))
        self.assertEqual([item.name for item in results], ["Remote"])

    def test_local_barcode_can_be_enriched_with_provider_image_without_replacing_local_record(self):
        now = datetime.now(UTC)
        local = DiscoveryProduct("Local", "8901058017687", "Local brand", None, "local", "https://local", now)
        remote = DiscoveryProduct("Remote title", "8901058017687", "Remote brand", None, "remote", "https://remote", now, image_url="https://images.example/local.jpg")
        product = run(IndiaFirstCatalogueProvider(StaticProvider([local]), StaticProvider([remote])).find_by_barcode("8901058017687"))
        assert product is not None
        self.assertEqual(product.name, "Local")
        self.assertEqual(product.image_url, "https://images.example/local.jpg")

    def test_catalogue_deduplicates_remote_barcode_and_name_brand_identity(self):
        now = datetime.now(UTC)
        local = DiscoveryProduct("Tea", None, "Brand", None, "local", "https://local", now)
        duplicate_name = DiscoveryProduct(" tea ", None, " brand ", None, "remote-name", "https://remote-name", now)
        local_barcode = DiscoveryProduct("Local", "8901058017687", None, None, "local-b", "https://local-b", now)
        duplicate_barcode = DiscoveryProduct("Remote", "8901058017687", None, None, "remote-b", "https://remote-b", now)
        results = run(IndiaFirstCatalogueProvider(StaticProvider([local, local_barcode]), StaticProvider([duplicate_name, duplicate_barcode])).search("tea"))
        self.assertEqual([item.provider_product_id for item in results], ["local", "local-b"])

    def test_staging_auth_is_present_only_for_net_host_and_never_for_production(self):
        staging = OpenFoodFactsProvider(base_url="https://world.openfoodfacts.net", username="user", password="secret", user_agent="Parakh test")
        production = OpenFoodFactsProvider(base_url="https://world.openfoodfacts.org", username="user", password="secret")
        self.assertTrue(staging._headers()["Authorization"].startswith("Basic "))
        self.assertNotIn("Authorization", production._headers())
        self.assertEqual(staging._headers()["User-Agent"], "Parakh test")
        self.assertNotIn("secret", str(staging._headers()["Authorization"]))

    def test_provider_http_and_connection_failures_keep_public_contract(self):
        provider = OpenFoodFactsProvider()
        for failure in (HTTPError("https://example.test", 401, "unauthorized", {}, None), HTTPError("https://example.test", 429, "limited", {}, None), HTTPError("https://example.test", 502, "bad gateway", {}, None), URLError("offline"), TimeoutError("slow"), json.JSONDecodeError("bad json", "{", 0)):
            with patch.object(provider, "_request_json", side_effect=failure):
                with self.assertRaisesRegex(CatalogueUnavailableError, "currently unavailable"):
                    run(provider.search("tea"))

    def test_provider_404_barcode_is_unknown_not_unavailable(self):
        provider = OpenFoodFactsProvider()
        with patch.object(provider, "_request_json", side_effect=HTTPError("https://example.test", 404, "not found", {}, None)):
            self.assertIsNone(run(provider.find_by_barcode("8901058852356")))

    def test_provider_parses_external_product_metadata(self):
        provider = OpenFoodFactsProvider()
        raw = {"product_name": "External tea", "code": "8901052010325", "brands": "Tata", "ingredients_text": "Tea", "allergens_hierarchy": ["en:milk"], "image_front_url": "https://images.example/tea.jpg", "nutriments": {"energy-kcal_100g": 4}}
        product = provider._to_product(raw, datetime.now(UTC))
        assert product is not None
        self.assertEqual(product.name, "External tea")
        self.assertEqual(product.allergens, ("milk",))
        self.assertEqual(product.image_url, "https://images.example/tea.jpg")

    def test_provider_resolves_selected_front_image_and_rejects_unsafe_urls(self):
        provider = OpenFoodFactsProvider()
        self.assertEqual(provider._image_url({"selected_images": {"front": {"display": "https://images.example/front.jpg"}}}), "https://images.example/front.jpg")
        self.assertIsNone(provider._image_url({"image_front_url": "javascript:alert(1)", "selected_images": {"front": {"small": "blob:bad"}}}))

    def test_provider_preserves_allergen_tag_or_text_metadata(self):
        provider = OpenFoodFactsProvider()
        self.assertEqual(provider._allergens({"allergens_tags": ["en:milk", "en:tree-nuts"]}), ("milk", "tree nuts"))
        self.assertEqual(provider._allergens({"allergens": "Milk, Soy"}), ("Milk", "Soy"))

    def test_catalogue_keeps_local_results_when_remote_fails(self):
        now = datetime.now(UTC)
        local = DiscoveryProduct("Local", "8901058017687", None, None, "l", "https://l", now)
        results = run(IndiaFirstCatalogueProvider(StaticProvider([local]), FailingProvider([])).search("x"))
        self.assertEqual([item.name for item in results], ["Local"])

    def test_catalogue_surfaces_remote_failure_when_no_local_result_exists(self):
        with self.assertRaises(CatalogueUnavailableError):
            run(IndiaFirstCatalogueProvider(StaticProvider([]), FailingProvider([])).search("missing"))
        with self.assertRaises(CatalogueUnavailableError):
            run(IndiaFirstCatalogueProvider(StaticProvider([]), FailingProvider([])).find_by_barcode("8901058017687"))

    def test_invalid_image_content_is_rejected(self):
        with self.assertRaises(ImageValidationError): validate_image(b"not an image")

    def test_mislabeled_image_content_is_validated_by_bytes(self):
        # A JPEG header without a complete image is rejected despite any caller MIME type.
        with self.assertRaises(ImageValidationError): validate_image(b"\xff\xd8\xff\xe0" + b"x" * 20)
