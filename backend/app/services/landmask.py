"""Land-avoidance repair for schematic sea routes.

The `searoute` maritime network is coarse: some of its straight segments
(and the straight connector legs from a port's true coordinates to the
nearest network node) cut across peninsulas, islands or strait shores —
visibly so around Malaysia/Singapore. This module post-processes a route
polyline against a land mask rasterised from Natural Earth 1:10m land
polygons (public domain; see DATA.md and tools/generate_landmask.py):

- any segment that crosses land is replaced, where feasible, by a local
  A* detour over water cells, then shortcut-smoothed;
- canal transits (Suez, Panama, Kiel) are exempt — the mask has no canal
  cut, so "land" there is the canal itself;
- if no sane detour exists (inland/river/Great-Lakes ports the network
  does not really serve), the original segment is kept rather than
  inventing a huge detour;
- long segments are densified along the great circle so the line drawn
  on a Web-Mercator map follows the path whose length we report.

Pure standard library at runtime. The mask is a 0.025-degree global
bitmap (1 bit per cell, gzip + base85 text so it stays a plain text file
in git), loaded lazily once.
"""

import base64
import gzip
import heapq
import math
from functools import lru_cache
from pathlib import Path

RES = 0.025  # degrees per mask cell (~2.8 km at the equator)
WIDTH = int(360 / RES)
HEIGHT = int(180 / RES)
MASK_FILE = Path(__file__).resolve().parents[2] / "data" / "landmask_0.025.gz.b85"

EARTH_RADIUS_NM = 3440.065

# (min_lon, min_lat, max_lon, max_lat) boxes where crossing "land" is a
# canal transit, not an error.
CANAL_BOXES = [
    (32.0, 29.2, 33.0, 31.5),    # Suez + narrow Gulf of Suez
    (-80.2, 8.7, -79.3, 9.6),    # Panama
    (9.0, 53.7, 10.3, 54.5),     # Kiel
    (22.8, 37.8, 23.2, 38.1),    # Corinth
]

# Repair limits: beyond these, keep the schematic segment (documented
# limit for inland ports) instead of spending seconds or adding a
# wildly longer detour.
MAX_REPAIR_SEGMENT_NM = 700.0
MAX_DETOUR_RATIO = 2.5
GRID_STEP = 0.05  # A* grid spacing in degrees
MAX_GRID_CELLS = 220  # per axis


@lru_cache(maxsize=1)
def _mask():
    encoded = "".join(MASK_FILE.read_text(encoding="ascii").split())
    return gzip.decompress(base64.b85decode(encoded))


def is_land(lon, lat):
    """True if the mask cell containing (lon, lat) is land."""
    if lat <= -90 or lat >= 90:
        return True
    col = int((lon + 180) / RES) % WIDTH
    row = int((90 - lat) / RES)
    row = min(max(row, 0), HEIGHT - 1)
    i = row * WIDTH + col
    return bool(_mask()[i // 8] >> (i % 8) & 1)


def haversine_nm(a, b):
    """Great-circle distance in nautical miles between (lon, lat) points."""
    lat1, lon1 = math.radians(a[1]), math.radians(a[0])
    lat2, lon2 = math.radians(b[1]), math.radians(b[0])
    h = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2)
    return 2 * EARTH_RADIUS_NM * math.asin(min(1.0, math.sqrt(h)))


def _in_canal(lon, lat):
    return any(x0 <= lon <= x1 and y0 <= lat <= y1
               for x0, y0, x1, y1 in CANAL_BOXES)


def segment_crosses_land(a, b):
    """Sample the segment; True if it passes over land (canals exempt).

    Endpoints themselves are ignored: ports are often on land cells, and
    the connector leg out of port is exactly what we may need to repair.
    """
    if abs(b[0] - a[0]) > 180:  # antimeridian jump; leave as-is
        return False
    dist = haversine_nm(a, b)
    steps = max(2, int(dist / 1.5))  # sample roughly every 1.5 nm
    for k in range(1, steps):
        t = k / steps
        lon = a[0] + (b[0] - a[0]) * t
        lat = a[1] + (b[1] - a[1]) * t
        if is_land(lon, lat) and not _in_canal(lon, lat):
            return True
    return False


def _grid_detour(a, b):
    """A* over water cells in a padded box around segment a->b.

    Returns a list of (lon, lat) waypoints from a to b, or None.
    """
    pad = 0.6 + 0.35 * max(abs(b[0] - a[0]), abs(b[1] - a[1]))
    min_lon, max_lon = min(a[0], b[0]) - pad, max(a[0], b[0]) + pad
    min_lat = max(-85.0, min(a[1], b[1]) - pad)
    max_lat = min(85.0, max(a[1], b[1]) + pad)
    nx = int((max_lon - min_lon) / GRID_STEP) + 1
    ny = int((max_lat - min_lat) / GRID_STEP) + 1
    if nx > MAX_GRID_CELLS or ny > MAX_GRID_CELLS:
        return None

    def cell_point(i, j):
        return (min_lon + i * GRID_STEP, min_lat + j * GRID_STEP)

    def nearest_cell(p):
        i = round((p[0] - min_lon) / GRID_STEP)
        j = round((p[1] - min_lat) / GRID_STEP)
        return (min(max(i, 0), nx - 1), min(max(j, 0), ny - 1))

    start, goal = nearest_cell(a), nearest_cell(b)
    cos_lat = max(0.2, math.cos(math.radians((a[1] + b[1]) / 2)))

    def step_cost(di, dj):
        return GRID_STEP * 60 * math.hypot(di * cos_lat, dj)  # ~nm

    def heuristic(cell):
        return step_cost(goal[0] - cell[0], goal[1] - cell[1])

    # Blocked cells: land (canals count as water). Start/goal always allowed
    # so an inland port can still exit to the nearest water.
    blocked = {}
    def is_blocked(cell):
        if cell == start or cell == goal:
            return False
        if cell not in blocked:
            lon, lat = cell_point(*cell)
            blocked[cell] = is_land(lon, lat) and not _in_canal(lon, lat)
        return blocked[cell]

    open_heap = [(heuristic(start), 0.0, start)]
    came_from = {start: None}
    cost_so_far = {start: 0.0}
    while open_heap:
        _, cost, cell = heapq.heappop(open_heap)
        if cell == goal:
            break
        if cost > cost_so_far.get(cell, math.inf):
            continue
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                if di == 0 and dj == 0:
                    continue
                nxt = (cell[0] + di, cell[1] + dj)
                if not (0 <= nxt[0] < nx and 0 <= nxt[1] < ny):
                    continue
                if is_blocked(nxt):
                    continue
                # No corner-cutting diagonally past land.
                if di and dj and (is_blocked((cell[0] + di, cell[1]))
                                  or is_blocked((cell[0], cell[1] + dj))):
                    continue
                new_cost = cost + step_cost(di, dj)
                if new_cost < cost_so_far.get(nxt, math.inf):
                    cost_so_far[nxt] = new_cost
                    came_from[nxt] = cell
                    heapq.heappush(open_heap,
                                   (new_cost + heuristic(nxt), new_cost, nxt))
    if goal not in came_from:
        return None
    cells = []
    cell = goal
    while cell is not None:
        cells.append(cell)
        cell = came_from[cell]
    cells.reverse()
    points = [a] + [cell_point(*c) for c in cells[1:-1]] + [b]
    return _shortcut(points)


def shortcut_approach_legs(coords, end_nm=150.0):
    """String-pull the first/last ``end_nm`` of a route over water.

    The network's port-approach legs zigzag between coarse nodes (and
    sometimes backtrack), inflating distance by ~1-2% on short/coastal
    routes (benchmark 16 Dec 2026). Greedily dropping approach
    waypoints while the straight line stays over water removes that
    artefact. Mid-route ocean legs are left alone: their waypoints
    follow traffic lanes, and cutting them would understate distance.
    Canal centrelines are spliced in afterwards, so they are not
    shortcut away here.
    """
    if len(coords) <= 2:
        return coords
    cum = [0.0]
    for a, b in zip(coords, coords[1:]):
        cum.append(cum[-1] + haversine_nm(a, b))
    total = cum[-1]
    if total <= 2 * end_nm:
        return _shortcut_anchored(coords)
    head_end = max(i for i, c in enumerate(cum) if c <= end_nm)
    tail_start = min(i for i, c in enumerate(cum) if c >= total - end_nm)
    if head_end >= tail_start:
        return _shortcut_anchored(coords)
    return (_shortcut_anchored(coords[:head_end + 1])
            + coords[head_end + 1:tail_start]
            + _shortcut_anchored(coords[tail_start:]))


def _shortcut_anchored(coords):
    """_shortcut, but never drop/skip past a point inside a canal box.

    Canal transits are exempt from the land check, so an unanchored
    shortcut would draw one straight line through e.g. Corinth and
    the corridor splice would never trigger.
    """
    anchors = [i for i, (lon, lat) in enumerate(coords)
               if _in_canal(lon, lat)]
    if not anchors:
        return _shortcut(coords)
    out = []
    start = 0
    for anchor in anchors + [len(coords) - 1]:
        if anchor > start:
            out.extend(_shortcut(coords[start:anchor + 1])[bool(out):])
            start = anchor
    return out


def _shortcut(points):
    """Greedily drop waypoints while the straight line stays over water."""
    if len(points) <= 2:
        return points
    result = [points[0]]
    i = 0
    while i < len(points) - 1:
        j = len(points) - 1
        while j > i + 1 and segment_crosses_land(points[i], points[j]):
            j -= 1
        result.append(points[j])
        i = j
    return result


def unwrap_longitudes(coords):
    """Make longitudes continuous (may exceed +/-180 across the Pacific).

    The network mixes e.g. 200 and -160 for neighbouring points; drawn
    as-is, Leaflet streaks lines across the whole map. Shifting each
    point by a multiple of 360 to sit next to its predecessor keeps the
    drawn route continuous on a repeating-tile map.
    """
    if not coords:
        return coords
    out = [coords[0]]
    for lon, lat in coords[1:]:
        prev = out[-1][0]
        while lon - prev > 180:
            lon -= 360
        while lon - prev < -180:
            lon += 360
        out.append((lon, lat))
    return out


def repair_route(coords):
    """Return (coords, repaired_segments) with land crossings detoured."""
    if len(coords) < 2:
        return coords, 0
    out = [coords[0]]
    repaired = 0
    for a, b in zip(coords, coords[1:]):
        if (haversine_nm(a, b) <= MAX_REPAIR_SEGMENT_NM
                and segment_crosses_land(a, b)):
            detour = _grid_detour(a, b)
            if detour and _path_length(detour) <= MAX_DETOUR_RATIO * haversine_nm(a, b):
                out.extend(detour[1:])
                repaired += 1
                continue
        out.append(b)
    return out, repaired


def _path_length(coords):
    return sum(haversine_nm(a, b) for a, b in zip(coords, coords[1:]))


def densify(coords, max_segment_nm=60.0):
    """Insert great-circle points so no drawn segment exceeds the cap.

    Leaflet draws straight lines in Web Mercator; without this, a long
    ocean segment bows away from the great-circle path whose length we
    report (and can appear to cross land at high latitude).
    """
    if len(coords) < 2:
        return coords
    out = [coords[0]]
    for a, b in zip(coords, coords[1:]):
        dist = haversine_nm(a, b)
        if dist > max_segment_nm and abs(b[0] - a[0]) <= 180:
            steps = int(math.ceil(dist / max_segment_nm))
            va = _to_vector(a)
            vb = _to_vector(b)
            angle = math.acos(min(1.0, max(-1.0, sum(x * y for x, y in zip(va, vb)))))
            if angle > 1e-9:
                for k in range(1, steps):
                    t = k / steps
                    s = math.sin(angle)
                    w1 = math.sin((1 - t) * angle) / s
                    w2 = math.sin(t * angle) / s
                    v = tuple(w1 * x + w2 * y for x, y in zip(va, vb))
                    lon, lat = _to_lonlat(v)
                    # Keep continuity with the (possibly unwrapped) segment.
                    while lon - a[0] > 180:
                        lon -= 360
                    while lon - a[0] < -180:
                        lon += 360
                    out.append((lon, lat))
        out.append(b)
    return out


def _to_vector(p):
    lon, lat = math.radians(p[0]), math.radians(p[1])
    return (math.cos(lat) * math.cos(lon),
            math.cos(lat) * math.sin(lon),
            math.sin(lat))


def _to_lonlat(v):
    lon = math.degrees(math.atan2(v[1], v[0]))
    lat = math.degrees(math.asin(min(1.0, max(-1.0, v[2]))))
    return (lon, lat)
