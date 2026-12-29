"""Tests for CSV data loading (pure stdlib, real dataset files)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.data import boats_by_imo, load_boats, load_ports


class DataLoadingTests(unittest.TestCase):
    def test_boats_include_emission_factors(self):
        boats = load_boats()
        self.assertGreater(len(boats), 10_000)
        for boat in boats[:50]:
            self.assertTrue(boat["imo"])
            self.assertTrue(boat["name"])
            self.assertGreater(boat["fuel_kg_per_nm"], 0)
            self.assertGreater(boat["co2_kg_per_nm"], 0)

    def test_known_ship_lookup(self):
        galeotta = boats_by_imo()["9891749"]
        self.assertIn("A GALEOTTA", galeotta["name"])
        self.assertAlmostEqual(galeotta["co2_kg_per_nm"], 381.98)  # EU MRV 2025 v123

    def test_ports_have_numeric_coordinates(self):
        ports = load_ports()
        # 1,466 rows in the CSV, 54 without coordinates are filtered out.
        self.assertGreater(len(ports), 1_300)
        self.assertLess(len(ports), 1_466)
        for port in ports:
            self.assertIsInstance(port["lat"], float)
            self.assertIsInstance(port["lon"], float)
            self.assertTrue(-90 <= port["lat"] <= 90)
            self.assertTrue(-180 <= port["lon"] <= 180)

    def test_known_port_present(self):
        rotterdam = [p for p in load_ports() if p["locode"] == "NLRTM"]
        self.assertEqual(len(rotterdam), 1)
        self.assertAlmostEqual(rotterdam[0]["lat"], 51.9)


if __name__ == "__main__":
    unittest.main()
