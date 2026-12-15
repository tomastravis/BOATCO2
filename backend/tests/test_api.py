"""API tests for the voyage estimate endpoint.

Requires the backend dependencies (fastapi, searoute, httpx for TestClient):
    pip install -r requirements.txt -r requirements-dev.txt
Skipped automatically when they are not installed.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    from fastapi.testclient import TestClient

    from app.main import app
except ImportError as exc:  # pragma: no cover
    raise unittest.SkipTest(f"backend dependencies not installed: {exc}")


class VoyageApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_get_boats_includes_emissions(self):
        response = self.client.get("/get_boats")
        self.assertEqual(response.status_code, 200)
        boat = response.json()[0]
        self.assertIn("co2_kg_per_nm", boat)
        self.assertIn("fuel_kg_per_nm", boat)
        self.assertIn("ship_type", boat)

    def test_search_boats_finds_astoria_and_limits_results(self):
        response = self.client.get("/search_boats", params={"q": "astoria"})
        self.assertEqual(response.status_code, 200)
        names = [boat["name"] for boat in response.json()]
        self.assertTrue(any(name.startswith("ASTORIA") for name in names))
        self.assertLessEqual(len(names), 20)

    def test_api_prefix_routes_work_for_vercel(self):
        self.assertEqual(self.client.get("/api/health").status_code, 200)
        response = self.client.get("/api/search_boats", params={"q": "5383304"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[0]["imo"], "5383304")

    def test_get_ports_numeric_coordinates(self):
        response = self.client.get("/get_ports")
        self.assertEqual(response.status_code, 200)
        port = response.json()[0]
        self.assertIsInstance(port["lat"], float)
        self.assertIsInstance(port["lon"], float)

    def test_estimate_voyage_algeciras_to_rotterdam(self):
        response = self.client.post(
            "/estimate_voyage",
            json={
                "imo": "5383304",
                "origin": {"port": "Algeciras", "country": "ES", "lat": 36.14, "lon": -5.43},
                "destination": {"port": "Rotterdam", "country": "NL", "lat": 51.9, "lon": 4.49},
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        # Schematic sea distance Algeciras -> Rotterdam is roughly 1,300 nm.
        self.assertGreater(body["distance_nm"], 800)
        self.assertLess(body["distance_nm"], 2000)
        self.assertGreater(body["co2_tonnes"], 0)
        self.assertLess(body["co2_tonnes_low"], body["co2_tonnes"])
        self.assertGreater(body["co2_tonnes_high"], body["co2_tonnes"])
        self.assertEqual(body["route_geojson"]["type"], "Feature")
        self.assertIn("Estimate only", body["method"])

    def test_estimate_voyage_unknown_ship_is_404(self):
        response = self.client.post(
            "/estimate_voyage",
            json={
                "imo": "0000000",
                "origin": {"port": "Algeciras", "lat": 36.14, "lon": -5.43},
                "destination": {"port": "Rotterdam", "lat": 51.9, "lon": 4.49},
            },
        )
        self.assertEqual(response.status_code, 404)


if __name__ == "__main__":
    unittest.main()
