from __future__ import annotations

import sys
import unittest
from asyncio import run
from pathlib import Path

from httpx import ASGITransport, AsyncClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))

from parakh_api.main import app  # noqa: E402


class ApiSkeletonTests(unittest.TestCase):
    def get(self, path: str, **kwargs):
        async def send_request():
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://testserver") as client:
                return await client.get(path, **kwargs)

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
