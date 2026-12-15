#!/usr/bin/env python3
"""Regenerate backend/data/landmask_0.025.gz.b85 (dev only).

Source: Natural Earth 1:10m land polygons (public domain — "No
permission is needed to use Natural Earth",
https://www.naturalearthdata.com/about/terms-of-use/; download:
https://www.naturalearthdata.com/downloads/10m-physical-vectors/).
This is the same dataset the original dissertation graph used to drop
land cells. The committed mask was rasterised from the ne_10m_land
v5.1.1 shapefile in Tomas's dissertation material.

Rasterises land at 0.025 degrees/cell (1 bit per cell, row-major from
90N, gzip + base85 text). Polygons are simplified by 0.01 degrees
first (finer than a mask cell) to keep generation tractable.

Usage:
    pip install shapely pyshp
    python tools/generate_landmask.py path/to/ne_10m_land.shp
"""
import base64
import gzip
import math
import sys
from pathlib import Path

import shapefile
from shapely.geometry import shape

RES = 0.025
WIDTH, HEIGHT = int(360 / RES), int(180 / RES)


def main(source):
    reader = shapefile.Reader(source)
    edges = []
    for record in reader.shapes():
        geom = shape(record.__geo_interface__).simplify(
            0.01, preserve_topology=True)
        if geom.is_empty:
            continue
        polys = [geom] if geom.geom_type == "Polygon" else list(geom.geoms)
        for poly in polys:
            for ring in [poly.exterior, *poly.interiors]:
                pts = list(ring.coords)
                for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
                    if y1 != y2:
                        edges.append((x1, y1, x2, y2))
    # Bucket edges by the mask rows they span, then fill between
    # even-odd scanline crossings per row.
    from collections import defaultdict
    rows = defaultdict(list)
    for edge in edges:
        lo, hi = min(edge[1], edge[3]), max(edge[1], edge[3])
        r0 = max(0, math.floor((90 - hi) / RES))
        r1 = min(HEIGHT - 1, math.floor((90 - lo) / RES))
        for row in range(r0, r1 + 1):
            rows[row].append(edge)
    bits = bytearray(WIDTH * HEIGHT // 8)
    for row in range(HEIGHT):
        lat = 90 - (row + 0.5) * RES
        xs = sorted(
            x1 + (lat - y1) * (x2 - x1) / (y2 - y1)
            for x1, y1, x2, y2 in rows.get(row, ())
            if (y1 <= lat < y2) or (y2 <= lat < y1))
        for a, b in zip(xs[0::2], xs[1::2]):
            c0 = max(0, math.ceil((a + 180) / RES - 0.5))
            c1 = min(WIDTH - 1, math.floor((b + 180) / RES - 0.5))
            for col in range(c0, c1 + 1):
                i = row * WIDTH + col
                bits[i // 8] |= 1 << (i % 8)
    encoded = base64.b85encode(gzip.compress(bytes(bits), 9)).decode()
    out = (Path(__file__).resolve().parents[1]
           / "backend/data/landmask_0.025.gz.b85")
    out.write_text("\n".join(encoded[i:i + 100]
                             for i in range(0, len(encoded), 100)) + "\n")
    print(f"wrote {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: generate_landmask.py path/to/ne_10m_land.shp")
    main(sys.argv[1])
