"""Unit tests for the voyage CO2 estimation maths (pure stdlib)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.emissions import estimate_voyage


class EstimateVoyageTests(unittest.TestCase):
    def test_basic_estimate(self):
        # 1,000 nm at 100 kg fuel/nm and 310 kg CO2/nm.
        result = estimate_voyage(1000, 100, 310)
        self.assertEqual(result["distance_nm"], 1000)
        self.assertEqual(result["fuel_tonnes"], 100)
        self.assertEqual(result["co2_tonnes"], 310)
        self.assertEqual(result["co2_kg"], 310_000)

    def test_uncertainty_range_brackets_estimate(self):
        result = estimate_voyage(500, 80, 250)
        self.assertLess(result["co2_tonnes_low"], result["co2_tonnes"])
        self.assertGreater(result["co2_tonnes_high"], result["co2_tonnes"])

    def test_method_and_vintage_are_stated(self):
        result = estimate_voyage(10, 10, 31)
        self.assertIn("Estimate only", result["method"])
        self.assertIn("annual-average", result["method"])
        self.assertTrue(result["data_vintage"])

    def test_zero_distance_is_zero_emissions(self):
        result = estimate_voyage(0, 100, 310)
        self.assertEqual(result["co2_tonnes"], 0)

    def test_invalid_inputs_raise(self):
        with self.assertRaises(ValueError):
            estimate_voyage(-1, 100, 310)
        with self.assertRaises(ValueError):
            estimate_voyage(100, 0, 310)
        with self.assertRaises(ValueError):
            estimate_voyage(100, 100, 0)
        with self.assertRaises(ValueError):
            estimate_voyage(None, 100, 310)


if __name__ == "__main__":
    unittest.main()
