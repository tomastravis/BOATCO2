"""Curated centreline corridors for canals, straits and tricky approaches.

The coarse `searoute` network draws straight segments between sparse
nodes. In narrow waterways that line can sit beside the actual channel
(Suez near Ismailia) or loop oddly at an estuary port (Shanghai: the
network goes up to Wusongkou and back south-east to the berth, crossing
land). This module splices hand-curated centreline waypoints into a
route polyline wherever the route passes through a known corridor:

- transit corridors (canals/straits): if the route passes near both
  gates, the span between them is replaced by the centreline, oriented
  to match the direction of travel;
- approach corridors (estuary ports): if a route endpoint is the port
  at the inner end, the final approach from the sea gate is replaced
  by the centreline, so the line follows the channel to the berth.

Waypoints are schematic (visualisation-grade, not navigation), placed
from general geographic knowledge of each waterway and checked against
the Natural Earth land mask in tests. Corridors are applied AFTER
land-avoidance repair so the repair cannot re-zigzag a centreline that
runs through water narrower than the mask resolution.
"""

from app.services.landmask import haversine_nm

# Each corridor: (name, kind, waypoints[(lon, lat), ...])
# kind "transit": gates are first/last waypoint.
# kind "approach": first waypoint is the sea gate, last is the port end.
CORRIDORS = [
    ("Suez Canal", "transit", [
        (32.32, 31.45),   # off Port Said
        (32.32, 31.26),   # Port Said
        (32.31, 31.02),
        (32.31, 30.85),   # El Qantara
        (32.33, 30.70),
        (32.36, 30.60),   # Ismailia / Lake Timsah
        (32.40, 30.47),   # Deversoir
        (32.45, 30.35),   # Great Bitter Lake north
        (32.53, 30.22),   # Great Bitter Lake south
        (32.56, 30.05),
        (32.58, 29.93),   # Suez
        (32.62, 29.75),   # Gulf of Suez
        (32.72, 29.60),
        (32.85, 29.38),
    ]),
    ("Panama Canal", "transit", [
        (-79.90, 9.32),   # off Colon / Atlantic entrance
        (-79.88, 9.22),
        (-79.83, 9.16),   # Gatun locks area
        (-79.78, 9.12),
        (-79.70, 9.10),   # Gatun Lake
        (-79.64, 9.04),
        (-79.59, 8.99),   # Pedro Miguel / Miraflores
        (-79.55, 8.94),   # Balboa
        (-79.50, 8.80),   # Pacific approach
    ]),
    ("Kiel Canal", "transit", [
        (9.14, 53.89),    # Brunsbuttel (Elbe)
        (9.25, 53.96),
        (9.30, 54.02),    # Hochdonn
        (9.48, 54.10),
        (9.60, 54.18),    # Oldenbuttel
        (9.68, 54.30),    # Rendsburg
        (9.85, 54.36),
        (10.00, 54.38),   # Konigsforde
        (10.14, 54.37),   # Holtenau (Kiel)
    ]),
    ("Corinth Canal", "transit", [
        (23.06, 37.90),   # Aegean entrance
        (23.02, 37.91),
        (22.98, 37.93),
        (22.94, 37.95),   # Gulf of Corinth entrance
    ]),
    ("Strait of Malacca and Singapore", "transit", [
        (98.13, 5.81),
        (98.65, 5.35),
        (99.25, 4.65),
        (99.76, 4.09),
        (100.35, 3.45),
        (100.85, 2.95),
        (101.32, 2.59),
        (101.78, 2.22),
        (102.20, 1.95),
        (102.70, 1.65),
        (103.20, 1.35),
        (103.60, 1.12),   # Singapore Strait
        (103.86, 1.17),
        (104.15, 1.25),
        (104.48, 1.34),
    ]),
    ("Strait of Gibraltar", "transit", [
        (-6.35, 35.95),
        (-5.95, 35.92),
        (-5.60, 35.95),   # Tarifa
        (-5.35, 35.98),
        (-5.05, 36.02),
        (-4.70, 36.08),
    ]),
    ("The Sound (Danish straits)", "transit", [
        (12.62, 56.18),
        (12.62, 56.03),   # Helsingor
        (12.65, 55.85),
        (12.68, 55.68),   # off Copenhagen
        (12.76, 55.55),   # Drogden
        (12.90, 55.38),
        (13.05, 55.28),
    ]),
    ("Bosphorus", "transit", [
        (29.15, 41.27),
        (29.10, 41.20),
        (29.06, 41.14),
        (29.07, 41.11),
        (29.04, 41.06),
        (29.00, 41.02),
        (28.98, 40.97),
    ]),
    ("Dardanelles", "transit", [
        (26.78, 40.44),
        (26.65, 40.40),
        (26.48, 40.29),
        (26.37, 40.16),   # Canakkale
        (26.20, 40.08),
        (26.05, 40.02),
    ]),
    # Shanghai: deep-water channel up the Yangtze south channel to the
    # Waigaoqiao berths, instead of the network's Wusongkou loop.
    ("Shanghai approach", "approach", [
        (122.20, 31.12),  # sea gate, Yangtze mouth
        (122.00, 31.20),
        (121.86, 31.27),
        (121.74, 31.33),
        (121.65, 31.37),
        (121.60, 31.38),  # Shanghai port coordinate
    ]),
]

# Route point must come this close to a gate for the corridor to apply.
GATE_TOLERANCE_NM = 45.0
# Approach corridor applies when the endpoint is this close to its
# inner (port) end.
APPROACH_ENDPOINT_NM = 15.0

KIEL_CORRIDOR = next(c for c in CORRIDORS if c[0] == "Kiel Canal")


def _nearest_index(coords, point, max_nm):
    """Index of route point nearest to `point` within max_nm, or None.

    Longitudes may be unwrapped (Pacific routes); compare with the
    point shifted by multiples of 360 to sit near the route.
    """
    best, best_d = None, max_nm
    for i, c in enumerate(coords):
        lon = point[0]
        while lon - c[0] > 180:
            lon -= 360
        while lon - c[0] < -180:
            lon += 360
        d = haversine_nm(c, (lon, point[1]))
        if d < best_d:
            best, best_d = i, d
    return best


def _shifted(waypoints, reference_lon):
    """Shift corridor longitudes to sit near reference_lon (unwrapping)."""
    out = []
    for lon, lat in waypoints:
        while lon - reference_lon > 180:
            lon -= 360
        while lon - reference_lon < -180:
            lon += 360
        out.append((lon, lat))
    return out


def _splice_transit(coords, waypoints):
    i = _nearest_index(coords, waypoints[0], GATE_TOLERANCE_NM)
    j = _nearest_index(coords, waypoints[-1], GATE_TOLERANCE_NM)
    if i is None or j is None or i == j:
        return coords, False
    # Endpoints inside the corridor (e.g. Algeciras in the Gibraltar
    # strait, Hamburg near the Kiel gates) must not be spliced away or
    # backtracked over; only interior transits are replaced.
    if i in (0, len(coords) - 1) or j in (0, len(coords) - 1):
        return coords, False
    # The replaced span must be comparable to the corridor itself.
    # Guards against a gate's nearest route point being across land on
    # a different leg (Holtenau vs Elbe points on Hamburg routes).
    lo, hi = min(i, j), max(i, j)
    span_nm = sum(haversine_nm(a, b)
                  for a, b in zip(coords[lo:hi], coords[lo + 1:hi + 1]))
    corridor_nm = sum(haversine_nm(a, b)
                      for a, b in zip(waypoints, waypoints[1:]))
    if not 0.4 * corridor_nm <= span_nm <= 3.0 * corridor_nm + 60:
        return coords, False
    if i < j:
        centreline = _shifted(waypoints, coords[i][0])
        return coords[:i] + centreline + coords[j + 1:], True
    centreline = _shifted(waypoints[::-1], coords[j][0])
    return coords[:j] + centreline + coords[i + 1:], True


def _splice_approach(coords, waypoints):
    """Replace the final/initial approach to the corridor's port end."""
    port_end = waypoints[-1]
    # Destination is the port: replace tail from the sea gate.
    if haversine_nm(coords[-1], port_end) <= APPROACH_ENDPOINT_NM:
        i = _nearest_index(coords[:-1], waypoints[0], GATE_TOLERANCE_NM)
        if i is not None:
            centreline = _shifted(waypoints, coords[i][0])
            tail = centreline + [coords[-1]]
            return coords[:i] + tail, True
    # Origin is the port: replace head up to the sea gate.
    if haversine_nm(coords[0], port_end) <= APPROACH_ENDPOINT_NM:
        j = _nearest_index(coords[1:], waypoints[0], GATE_TOLERANCE_NM)
        if j is not None:
            j += 1
            centreline = _shifted(waypoints[::-1], coords[j][0])
            return [coords[0]] + centreline + coords[j + 1:], True
    return coords, False


def apply_corridors(coords):
    """Splice every applicable corridor centreline into the polyline.

    Returns (coords, applied_corridor_names).
    """
    applied = []
    for name, kind, waypoints in CORRIDORS:
        if kind == "approach":
            coords, ok = _splice_approach(coords, waypoints)
        else:
            coords, ok = _splice_transit(coords, waypoints)
        if ok:
            applied.append(name)
    # Drop consecutive duplicates a splice may create at the joins.
    coords = [c for i, c in enumerate(coords)
              if i == 0 or haversine_nm(c, coords[i - 1]) > 0.05]
    return coords, applied
