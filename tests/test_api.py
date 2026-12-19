from __future__ import annotations

import sys
import unittest
from asyncio import run
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import AsyncMock, patch

from httpx import ASGITransport, AsyncClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))

from parakh_api.main import app  # noqa: E402
from parakh_api.catalogue import CatalogueUnavailableError, DiscoveryProduct  # noqa: E402
from parakh_api.bundled_catalogue import load_bundled_catalogue  # noqa: E402


class FakeCatalogueProvider:
    async def search(self, query: str, *, limit: int = 8) -> list[DiscoveryProduct]:
        return [
            DiscoveryProduct(
                name=f"{query} noodles",
                barcode="890100000001",
                brand="Example Foods",
                source_category="Instant noodles",
                provider_product_id="890100000001",
                source_locator="https://example.test/product/890100000001",
                retrieved_at=datetime(2026, 12, 18, tzinfo=UTC),
            )
        ][:limit]

    async def find_by_barcode(self, barcode: str) -> DiscoveryProduct | None:
        if barcode == "000":
            return None
        return (await self.search("Example"))[0]


class UnavailableCatalogueProvider:
    async def search(self, query: str, *, limit: int = 8) -> list[DiscoveryProduct]:
        raise CatalogueUnavailableError("The catalogue provider is currently unavailable.")

    async def find_by_barcode(self, barcode: str) -> DiscoveryProduct | None:
        raise CatalogueUnavailableError("The catalogue provider is currently unavailable.")


class ApiSkeletonTests(unittest.TestCase):
    def setUp(self) -> None:
        app.state.catalogue_provider = FakeCatalogueProvider()

    def get(self, path: str, **kwargs):
        async def send_request():
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://testserver") as client:
                return await client.get(path, **kwargs)

        return run(send_request())

    def options(self, path: str, **kwargs):
        async def send_request():
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://testserver") as client:
                return await client.options(path, **kwargs)

        return run(send_request())

    def test_liveness_returns_service_details_and_request_id(self) -> None:
        response = self.get("/health", headers={"X-Request-ID": "test-request-1"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")
        self.assertEqual(response.json()["service"], "parakh-api")
        self.assertEqual(response.headers["X-Request-ID"], "test-request-1")

    def test_invalid_health_parameter_has_structured_error(self) -> None:
        response = self.get("/health?verbose=not-a-bool")
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["error"]["code"], "validation_error")
        self.assertTrue(response.json()["error"]["request_id"])

    def test_unknown_route_has_structured_error(self) -> None:
        response = self.get("/missing")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["error"]["code"], "not_found")

    def test_readiness_reports_unconfigured_database(self) -> None:
        response = self.get("/health/ready")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["error"]["code"], "database_not_configured")

    def test_product_search_keeps_catalogue_provenance(self) -> None:
        response = self.get("/products/search?q=noodles")
        self.assertEqual(response.status_code, 200)
        result = response.json()["results"][0]
        self.assertEqual(result["name"], "noodles noodles")
        self.assertEqual(result["review_state"], "not_evaluated")
        self.assertEqual(result["source"]["kind"], "catalogue_provider")
        self.assertEqual(result["source"]["retrieved_at"], "2026-12-18T00:00:00+00:00")

    def test_product_search_allows_local_web_origin(self) -> None:
        response = self.get("/products/search?q=noodles", headers={"Origin": "http://localhost:5173"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["access-control-allow-origin"], "http://localhost:5173")

    def test_ocr_upload_preflight_allows_local_web_origin(self) -> None:
        response = self.options(
            "/extractions/nutrition",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["access-control-allow-origin"], "http://localhost:5173")
        self.assertIn("POST", response.headers["access-control-allow-methods"])

    def test_barcode_not_found_is_structured(self) -> None:
        response = self.get("/products/barcode/000")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["error"]["code"], "product_not_found")

    def test_catalogue_timeout_or_provider_error_is_a_structured_503(self) -> None:
        app.state.catalogue_provider = UnavailableCatalogueProvider()
        self.assertEqual(self.get("/products/search?q=noodles").status_code, 503)
        barcode_response = self.get("/products/barcode/8901058017687")
        self.assertEqual(barcode_response.status_code, 503)
        self.assertEqual(barcode_response.json()["error"]["code"], "catalogue_unavailable")

    def test_empty_search_response_is_not_an_error(self) -> None:
        class EmptyCatalogueProvider(FakeCatalogueProvider):
            async def search(self, query: str, *, limit: int = 8) -> list[DiscoveryProduct]:
                return []
        app.state.catalogue_provider = EmptyCatalogueProvider()
        response = self.get("/products/search?q=missing")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["results"], [])

    def test_bundled_india_catalogue_finds_maggi(self) -> None:
        matches = run(load_bundled_catalogue().search("maggi"))
        self.assertTrue(matches)
        self.assertTrue(any(match.brand and "maggi" in match.brand.casefold() for match in matches))
        self.assertTrue(all(match.catalogue_tier == "bundled_india" for match in matches))

    def test_bundled_india_catalogue_preserves_unreviewed_label_fields(self) -> None:
        product = run(load_bundled_catalogue().find_by_barcode("8901058017687"))
        self.assertIsNotNone(product)
        assert product is not None
        self.assertTrue(product.ingredients)
        energy = next(observation for observation in product.nutrition if observation.nutrient_id == "energy")
        self.assertEqual(str(energy.value), "384")
        self.assertEqual(energy.basis.value, "per_100g")

    def test_bundled_india_catalogue_searches_ingredient_text(self) -> None:
        matches = run(load_bundled_catalogue().search("humectant"))
        self.assertTrue(matches)
        self.assertTrue(any(match.brand and "maggi" in match.brand.casefold() for match in matches))

    def test_ingredient_extraction_preserves_ocr_words(self) -> None:
        from fastapi import UploadFile
        from io import BytesIO
        from parakh_api.nutrition_ocr import extract_ingredient_text

        upload = UploadFile(filename="label.jpg", file=BytesIO(b"placeholder"), headers={"content-type": "image/jpeg"})
        worker_result = {"state": "extracted", "engine": "rapidocr", "words": [{"text": "Sugar"}, {"text": ", Salt"}]}
        with patch("parakh_api.nutrition_ocr.run_ocr", new=AsyncMock(return_value=worker_result)):
            result = run(extract_ingredient_text(upload))
        self.assertEqual(result["text"], "Sugar , Salt")
        self.assertEqual(result["tokens"], ["Sugar", "Salt"])

    def test_ocr_errors_distinguish_timeout_and_unreadable_text(self) -> None:
        from fastapi import UploadFile
        from io import BytesIO
        from parakh_api.nutrition_ocr import NutritionOcrError, extract_ingredient_text

        upload = UploadFile(filename="label.jpg", file=BytesIO(b"placeholder"), headers={"content-type": "image/jpeg"})
        with patch("parakh_api.nutrition_ocr.run_ocr", new=AsyncMock(return_value={"engine": "rapidocr", "words": []})):
            with self.assertRaisesRegex(NutritionOcrError, "No readable ingredient text") as empty:
                run(extract_ingredient_text(upload))
        self.assertEqual(empty.exception.code, "ocr_no_text")
