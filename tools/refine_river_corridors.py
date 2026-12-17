#!/usr/bin/env python3
"""Refine a river corridor centreline against a fine water mask.

Why this exists (checklist item 23, 17 Dec 2026): hand-placed river
waypoints 3-6 nm apart still drew straight segments across islands
(St Lawrence, Ile Marie / Ile Bouchard near Vercheres) because the
only global licence-clean land data we had, Natural Earth 1:10m,
generalises the river into the continent polygon -- it has no water
polygon for the channel and no polygons for those islands. Perfect
node resolution is therefore a data problem, not a spacing problem:
you need detailed hydrography for the specific river.

Licence-clean detailed options checked:
- Canada National Hydro Network (NHN), 1:50 000 or better, Open
  Government Licence - Canada (attribution). Waterbody polygons +
  single-line watercourse, served by the NHN WMS. Used here.
- Natural Earth 1:10m (public domain): land/lakes/river centrelines,
  too generalised for braided channels (see above).
- EURIS (CC BY 4.0) / USACE-BTS NWN (unrestricted): already the
  inland graph; they stop at borders / do not cover this reach.
- OpenStreetMap (ODbL): most detailed, but a routing graph derived
  from it is a derived database -- attribution + share-alike of the
  derived database. Avoided while official open data suffices.

Method (offline only; nothing here ships to Vercel, so runtime size
and cold start are unchanged -- only refined coordinates are
committed):
1. Render NHN WMS layers waterbody_2 + slwatercourse_1 for the
   corridor bbox as PNGs (max 4096 px per side; tile if needed).
2. Water mask = waterbody pixels OR watercourse-line pixels,
   dilated 2 cells so line-only reaches stay connected.
3. Clearance-weighted A* on a ~0.002-degree grid between successive
   guide waypoints (guide points choose the channel; A* keeps the
   line in water and prefers the channel centre via a clearance
   penalty from a BFS distance transform).
4. Where guide points themselves sit off the mask (downstream
   St Lawrence), derive the centreline by longitude-slice median of
   waterbody pixels instead.
5. Simplify by greedy shortcutting only while segment samples stay
   >=90% in the mask and the segment is <=2.5 nm, so drawn segments
   are validated in-water at mask resolution (~100-200 m).

Usage:
  python3 tools/refine_river_corridors.py <mask_dir>
mask_dir holds nhn_waterbody_2.png / nhn_slwatercourse_1.png
(bbox lat 45.45..46.95, lon -73.65..-70.95, 2700x1500) and
east_waterbody_2.png (bbox lat 46.0..46.95, lon -72.6..-70.95,
3300x1900). Prints the refined St Lawrence Montreal->Quebec
centreline as JSON. Requires Pillow (offline tool only).
"""
import heapq
import json
import math
import statistics
import sys
from collections import deque
from pathlib import Path

from PIL import Image

GUIDE = [
    (-73.51, 45.55), (-73.505, 45.565), (-73.49, 45.59),
    (-73.475, 45.615), (-73.46, 45.645), (-73.445, 45.675),
    (-73.43, 45.705), (-73.41, 45.735), (-73.385, 45.765),
    (-73.36, 45.79), (-73.325, 45.825), (-73.29, 45.855),
    (-73.25, 45.885), (-73.215, 45.92), (-73.185, 45.955),
    (-73.155, 45.99), (-73.115, 46.055),
    (-73.02, 46.08), (-72.90, 46.115), (-72.78, 46.155),
    (-72.67, 46.205), (-72.585, 46.265), (-72.54, 46.325),
]
# West mask geometry.
W, H, LON0, LAT1 = 2700, 1500, -73.65, 46.95
DLON, DLAT = 2.7 / W, 1.5 / H
STEP = 2  # grid cell = 2 mask pixels (~0.002 deg)


def build_mask(mask_dir):
    wb = Image.open(Path(mask_dir) / "nhn_waterbody_2.png").convert("RGBA")
    sl = Image.open(Path(mask_dir) / "nhn_slwatercourse_1.png").convert("RGBA")
    gw, gh = W // STEP, H // STEP
    water = [[False] * gw for _ in range(gh)]
    for gy in range(gh):
        for gx in range(gw):
            x, y = gx * STEP, gy * STEP
            water[gy][gx] = any(
                wb.getpixel((x + dx, y + dy))[3] > 128
                or sl.getpixel((x + dx, y + dy))[3] > 40
                for dx in (0, 1) for dy in (0, 1))
    for _ in range(2):  # dilate so line-only reaches stay connected
        src = [row[:] for row in water]
        for gy in range(gh):
            for gx in range(gw):
                if src[gy][gx]:
                    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        if 0 <= gx + dx < gw and 0 <= gy + dy < gh:
                            water[gy + dy][gx + dx] = True
    return water


def clearance(water):
    gw, gh = len(water[0]), len(water)
    clear = [[0] * gw for _ in range(gh)]
    queue = deque((x, y) for y in range(gh) for x in range(gw)
                  if not water[y][x])
    while queue:
        gx, gy = queue.popleft()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = gx + dx, gy + dy
            if (0 <= nx < gw and 0 <= ny < gh and water[ny][nx]
                    and clear[ny][nx] == 0):
                clear[ny][nx] = clear[gy][gx] + 1
                if clear[ny][nx] < 12:
                    queue.append((nx, ny))
    return clear


def to_cell(lon, lat):
    return int((lon - LON0) / DLON / STEP), int((LAT1 - lat) / DLAT / STEP)


def to_lonlat(cell):
    gx, gy = cell
    return (round(LON0 + (gx * STEP + 1) * DLON, 5),
            round(LAT1 - (gy * STEP + 1) * DLAT, 5))


def snap(water, cell, radius=40):
    gx, gy = cell
    if water[gy][gx]:
        return cell
    for rad in range(1, radius):
        for dy in range(-rad, rad + 1):
            for dx in range(-rad, rad + 1):
                if max(abs(dx), abs(dy)) != rad:
                    continue
                nx, ny = gx + dx, gy + dy
                if (0 <= nx < len(water[0]) and 0 <= ny < len(water)
                        and water[ny][nx]):
                    return nx, ny
    return cell


def astar(water, clear, a, b):
    a, b = snap(water, a), snap(water, b)
    coslat = 0.7

    def heuristic(c):
        return math.hypot((c[0] - b[0]) * coslat, c[1] - b[1])

    dist, prev, heap = {a: 0.0}, {}, [(heuristic(a), 0.0, a)]
    while heap:
        _, d, cell = heapq.heappop(heap)
        if cell == b:
            break
        if d > dist.get(cell, math.inf):
            continue
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if not dx and not dy:
                    continue
                nxt = (cell[0] + dx, cell[1] + dy)
                if not (0 <= nxt[0] < len(water[0])
                        and 0 <= nxt[1] < len(water)) \
                        or not water[nxt[1]][nxt[0]]:
                    continue
                if dx and dy and not (water[cell[1]][nxt[0]]
                                      and water[nxt[1]][cell[0]]):
                    continue  # no corner-cutting past land
                step = math.hypot(dx * coslat, dy)
                penalty = 1 + 2.5 / max(1, clear[nxt[1]][nxt[0]])
                nd = d + step * penalty
                if nd < dist.get(nxt, math.inf):
                    dist[nxt] = nd
                    prev[nxt] = cell
                    heapq.heappush(heap, (nd + heuristic(nxt), nd, nxt))
    if b not in prev and b != a:
        return None
    path = [b]
    while path[-1] != a:
        path.append(prev[path[-1]])
    return path[::-1]


def segment_in_water(water, a, b, min_fraction=0.98):
    steps = 60
    hits = 0
    for k in range(steps + 1):
        lon = a[0] + (b[0] - a[0]) * k / steps
        lat = a[1] + (b[1] - a[1]) * k / steps
        gx, gy = to_cell(lon, lat)
        if 0 <= gx < len(water[0]) and 0 <= gy < len(water) \
                and water[gy][gx]:
            hits += 1
    return hits / (steps + 1) >= min_fraction


def hav_nm(a, b):
    la1, lo1, la2, lo2 = map(math.radians, [a[1], a[0], b[1], b[0]])
    h = (math.sin((la2 - la1) / 2) ** 2
         + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2)
    return 3440.065 * 2 * math.asin(min(1, math.sqrt(h)))


def simplify(water, pts, max_segment_nm=1.8):
    """Greedy shortcut, only over validated in-water segments."""
    if len(pts) <= 2:
        return pts
    out, i = [pts[0]], 0
    while i < len(pts) - 1:
        j = i + 1
        while (j + 1 < len(pts)
               and hav_nm(pts[i], pts[j + 1]) <= max_segment_nm
               and segment_in_water(water, pts[i], pts[j + 1])):
            j += 1
        out.append(pts[j])
        i = j
    return out


def slice_centreline(mask_dir):
    """Trois-Rivieres -> Quebec: longitude-slice median of NHN water."""
    im = Image.open(Path(mask_dir) / "east_waterbody_2.png").convert("RGBA")
    pts, lon = [], -72.54
    while lon <= -71.20:
        x = int((lon + 72.6) / 1.65 * 3300)
        ys = [y for y in range(im.height) if im.getpixel((x, y))[3] > 128]
        expected_y = (46.95 - (46.325 + (lon + 72.54) * 0.36)) / 0.95 * 1900
        clusters = []
        for y in ys:
            if clusters and y - clusters[-1][-1] <= 3:
                clusters[-1].append(y)
            else:
                clusters.append([y])
        clusters = [c for c in clusters if len(c) > 5]
        if clusters:
            cluster = min(clusters,
                          key=lambda c: abs(statistics.median(c) - expected_y))
            lat = 46.95 - statistics.median(cluster) / 1900 * 0.95
            pts.append((round(lon, 3), round(lat, 4)))
        lon += 0.02
    # Median-filter latitude outliers (small side-channel clusters).
    smoothed = []
    for i, (lon, lat) in enumerate(pts):
        window = [p[1] for p in pts[max(0, i - 2):i + 3]]
        smoothed.append((lon, round(statistics.median(window), 4)))
    return smoothed


def main(mask_dir):
    water = build_mask(mask_dir)
    clear = clearance(water)
    cells = []
    for a, b in zip(GUIDE, GUIDE[1:]):
        path = astar(water, clear, to_cell(*a), to_cell(*b))
        if path is None:
            raise SystemExit(f"no water path {a} -> {b}")
        cells.extend(path[1:] if cells else path)
    west = simplify(water, [to_lonlat(c) for c in cells])
    west[0] = GUIDE[0]
    east = slice_centreline(mask_dir)
    pts = west + [p for p in east if p[0] > west[-1][0] + 0.01]
    if pts[-1] != (-71.20, 46.81):
        pts.append((-71.20, 46.81))
    print(json.dumps(pts))
    segs = [hav_nm(a, b) for a, b in zip(pts, pts[1:])]
    print(f"# {len(pts)} points, longest segment {max(segs):.2f} nm, "
          f"total {sum(segs):.1f} nm", file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1])
