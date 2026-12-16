"""Routing precision tests: routes should stay at sea.

Requires backend dependencies (searoute); skipped automatically when not
installed. Land checks use the same Natural Earth mask the repair uses,
so these guard the repair logic and known-bad routes (Malaysia/Singapore
screenshot, 16 Dec 2026) rather than proving absolute geography.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    from app.services.landmask import (CANAL_BOXES, haversine_nm, is_land,
                                       segment_crosses_land,
                                       shortcut_approach_legs,
                                       unwrap_longitudes)
    from app.services.searoutes import calculate_maritime_route
except ImportError as exc:  # pragma: no cover
    raise unittest.SkipTest(f"backend dependencies not installed: {exc}")


def land_nm(coords, skip_ends_nm=30):
    """Approximate nm of polyline over land, ignoring port approaches."""
    total = sum(haversine_nm(a, b) for a, b in zip(coords, coords[1:]))
    on_land = 0.0
    travelled = 0.0
    for a, b in zip(coords, coords[1:]):
        dist = haversine_nm(a, b)
        steps = max(2, int(dist))
        for k in range(steps + 1):
            pos = travelled + dist * k / steps
            if pos < skip_ends_nm or pos > total - skip_ends_nm:
                continue
            lon = a[0] + (b[0] - a[0]) * k / steps
            lat = a[1] + (b[1] - a[1]) * k / steps
            # Canal boxes are exempt in the repair; mirror that here.
            if any(x0 <= lon <= x1 and y0 <= lat <= y1
                   for x0, y0, x1, y1 in CANAL_BOXES):
                continue
            if is_land(lon, lat):
                on_land += dist / steps
        travelled += dist
    return on_land


class LandMaskTests(unittest.TestCase):
    def test_known_land_and_sea(self):
        self.assertTrue(is_land(101.7, 3.1))    # Kuala Lumpur
        self.assertFalse(is_land(102.0, 2.0))   # Strait of Malacca
        self.assertFalse(is_land(-5.5, 36.0))   # Strait of Gibraltar

    def test_segment_crossing_malay_peninsula(self):
        self.assertTrue(segment_crosses_land((100.6, 3.2), (104.5, 1.3)))

    def test_shortcut_approach_legs_drops_zigzag_over_water(self):
        # Backtracking approach leg in open water collapses.
        coords = [(-5.43, 36.14), (-5.41, 36.17), (-5.35, 35.97),
                  (-5.75, 35.95), (-6.5, 36.0)]
        out = shortcut_approach_legs(coords)
        self.assertEqual(out[0], coords[0])
        self.assertEqual(out[-1], coords[-1])
        self.assertLess(len(out), len(coords))

    def test_unwrap_longitudes(self):
        coords = unwrap_longitudes([(170.0, 50.0), (-175.0, 51.0), (-160.0, 50.0)])
        self.assertEqual(coords, [(170.0, 50.0), (185.0, 51.0), (200.0, 50.0)])


class RouteTests(unittest.TestCase):
    def route(self, origin, destination):
        result = calculate_maritime_route(origin, destination)
        self.assertIsNotNone(result)
        coords = [tuple(c) for c in result["route_geojson"].geometry.coordinates]
        return result, coords

    def test_algeciras_rotterdam_reference(self):
        result, coords = self.route((-5.43, 36.14), (4.49, 51.9))
        # Was 1,426 nm with searoute port-snapping detour; ~1,413 nm now.
        self.assertGreater(result["distance"], 1350)
        self.assertLess(result["distance"], 1480)
        self.assertLess(land_nm(coords), 5)

    def test_rotterdam_hong_kong_stays_at_sea_through_malacca(self):
        # The screenshot route: line cut across Malaysia/Singapore.
        result, coords = self.route((4.49, 51.9), (114.17, 22.31))
        self.assertGreater(result["distance"], 9000)
        self.assertLess(result["distance"], 10500)
        self.assertLess(land_nm(coords), 5)

    def test_singapore_rotterdam_stays_at_sea(self):
        _, coords = self.route((103.75, 1.26), (4.49, 51.9))
        self.assertLess(land_nm(coords), 5)

    def test_pacific_route_longitudes_continuous(self):
        _, coords = self.route((114.17, 22.31), (-118.25, 33.75))
        jumps = [abs(b[0] - a[0]) for a, b in zip(coords, coords[1:])]
        self.assertLess(max(jumps), 30)

    def test_shanghai_approach_follows_channel_no_loop(self):
        # Screenshot bug: final leg looped up to Wusongkou and back
        # south-east over land to the berth.
        result, coords = self.route((-72.38, 46.4), (121.6, 31.38))
        self.assertIn("Shanghai approach",
                      result["route_geojson"].properties["corridors_applied"])
        tail = [(lon % 360, lat) for lon, lat in coords[-6:]]
        # Approach stays in the Yangtze south channel: never west of
        # the port, latitudes monotonic-ish towards the berth.
        self.assertTrue(all(lon >= 121.55 for lon, _ in tail))
        self.assertAlmostEqual(coords[-1][0] % 360, 121.6, places=6)
        self.assertEqual(coords[-1][1], 31.38)
        self.assertGreater(result["distance"], 11000)
        self.assertLess(result["distance"], 12500)

    def test_suez_centreline_through_ismailia(self):
        result, coords = self.route((4.49, 51.9), (114.17, 22.31))
        self.assertIn("Suez Canal",
                      result["route_geojson"].properties["corridors_applied"])
        suez = [(lon, lat) for lon, lat in coords
                if 31.8 < lon < 33.2 and 29.3 < lat < 32.2]
        # Centreline passes Ismailia/Lake Timsah and the Bitter Lakes,
        # not one straight segment beside the canal.
        self.assertTrue(any(abs(lat - 30.60) < 0.05 for _, lat in suez))
        self.assertTrue(any(abs(lat - 30.35) < 0.05 for _, lat in suez))
        self.assertGreaterEqual(len(suez), 10)

    def test_kiel_canal_shortcut_baltic(self):
        # Network alone routes Hamburg->Gdansk around Denmark (~804 nm).
        result, _ = self.route((9.99, 53.54), (18.65, 54.4))
        self.assertIn("Kiel Canal",
                      result["route_geojson"].properties["corridors_applied"])
        self.assertLess(result["distance"], 550)

    def test_corinth_and_panama_corridors(self):
        result, _ = self.route((23.65, 37.94), (21.73, 38.25))
        self.assertIn("Corinth Canal",
                      result["route_geojson"].properties["corridors_applied"])
        result, _ = self.route((-74.0, 40.7), (-118.25, 33.75))
        self.assertIn("Panama Canal",
                      result["route_geojson"].properties["corridors_applied"])

    def test_port_approach_legs_not_inflated(self):
        # Benchmark 16 Dec 2026: approach zigzags made distances run
        # +0.1% to +2.4% long vs free planners/tables (Algeciras->
        # Rotterdam 1,392-1,398 nm; Rotterdam->Hong Kong 9,833-9,838;
        # Hamburg->Gdansk via Kiel 437-446). Approach shortcutting
        # should land near those figures without going under them by
        # more than planner-to-planner noise (~1%).
        result, coords = self.route((-5.43, 36.14), (4.49, 51.9))
        self.assertLess(result["distance"], 1410)
        self.assertGreater(result["distance"], 1380)
        self.assertLess(land_nm(coords), 5)
        result, coords = self.route((4.49, 51.9), (114.17, 22.31))
        self.assertLess(result["distance"], 9860)
        self.assertGreater(result["distance"], 9750)
        self.assertLess(land_nm(coords), 5)
        result, _ = self.route((9.96, 53.51), (18.68, 54.38))
        self.assertIn("Kiel Canal",
                      result["route_geojson"].properties["corridors_applied"])
        self.assertLess(result["distance"], 470)
        self.assertGreater(result["distance"], 430)

    def test_true_port_coordinates_kept(self):
        _, coords = self.route((-5.43, 36.14), (4.49, 51.9))
        self.assertEqual(coords[0], (-5.43, 36.14))
        self.assertEqual(coords[-1], (4.49, 51.9))


if __name__ == "__main__":
    unittest.main()
