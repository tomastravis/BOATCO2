#!/usr/bin/env python3
"""Build pruned inland graph from EURIS + NWN downloads (not committed).

Usage: python3 tools/build_inland_graph.py <src_dir>
src_dir contains euris_edges.geojson and nwn_lines.geojson.
EURIS: CC BY 4.0, Zenodo 18313951 v0.2.1. NWN: USACE/BTS, unrestricted.
Output: backend/data/inland_graph.json.gz.b85 + supported flags in
backend/data/inland_ports.json. See DATA.md attribution.
"""
import base64, csv, gzip, heapq, json, math, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CEMT_KEEP = None  # all classes: pruning broke Rhine/Danube connectivity
# Sea gateways (lon, lat): inland graph nodes near these connect to sea.
GATEWAYS = [
    (3.95, 51.98),    # Hoek van Holland / Rotterdam
    (4.25, 51.35),    # Antwerp / Scheldt
    (8.65, 53.90),    # Cuxhaven / Elbe mouth (Hamburg, Bremen via canals)
    (4.60, 52.46),    # IJmuiden / Amsterdam
    (1.10, 49.45),    # Le Havre / Seine mouth (if EURIS reaches)
    (28.70, 45.35),   # Sulina / Danube mouth
    (-71.20, 46.82),  # Quebec City / St Lawrence
    (-73.55, 45.55),  # Montreal
    (-89.25, 29.20),  # Mississippi mouth / New Orleans
    (-123.95, 46.25), # Columbia mouth
    (-74.02, 40.65),  # New York / Hudson
    (-122.45, 37.85), # San Francisco Bay (West Sacramento)
    (-93.35, 29.68),  # Lake Charles / Gulf
    (-90.05, 29.95),  # New Orleans
    (8.57, 53.57),    # Bremerhaven / Weser mouth
    (10.15, 54.37),   # Kiel / Kiel Canal east end
    (-6.35, 36.78),   # Sanlucar de Barrameda / Guadalquivir mouth
]
MAX_SNAP_NM = 15.0
GATEWAY_SNAP_NM = 25.0


def hav_nm(a, b):
    la1, lo1, la2, lo2 = map(math.radians, [a[1], a[0], b[1], b[0]])
    h = math.sin((la2-la1)/2)**2 + math.cos(la1)*math.cos(la2)*math.sin((lo2-lo1)/2)**2
    return 3440.065 * 2 * math.asin(min(1, math.sqrt(h)))


def simplify(pts, tol=0.0025):
    """Douglas-Peucker in degrees (~250 m)."""
    if len(pts) <= 2:
        return pts
    def dp(seg):
        if len(seg) <= 2:
            return seg
        (x1, y1), (x2, y2) = seg[0], seg[-1]
        dx, dy = x2-x1, y2-y1
        norm = math.hypot(dx, dy) or 1e-12
        dists = [abs(dy*x - dx*y + x2*y1 - y2*x1)/norm for x, y in seg]
        i = max(range(len(seg)), key=lambda k: dists[k])
        if dists[i] <= tol:
            return [seg[0], seg[-1]]
        return dp(seg[:i+1])[:-1] + dp(seg[i:])
    return dp(pts)


def main(src):
    src = Path(src)
    nodes, index, edges = [], {}, []

    def node_id(pt):
        key = (round(pt[0], 4), round(pt[1], 4))
        if key not in index:
            index[key] = len(nodes)
            nodes.append([key[0], key[1]])
        return index[key]

    def add_edge(coords):
        pts = [[round(x, 4), round(y, 4)] for x, y in coords]
        pts = [p for i, p in enumerate(pts) if i == 0 or p != pts[i-1]]
        if len(pts) < 2:
            return
        pts = simplify(pts)
        i, j = node_id(pts[0]), node_id(pts[-1])
        if i != j:
            edges.append([i, j, pts])

    euris = json.loads((src/"euris_edges.geojson").read_text())["features"]
    kept = 0
    for f in euris:
        if CEMT_KEEP and str(f["properties"].get("cemt")) not in CEMT_KEEP:
            continue
        if f["geometry"]["type"] == "LineString":
            add_edge(f["geometry"]["coordinates"]); kept += 1
    print("EURIS kept", kept)

    nwn = json.loads((src/"nwn_lines.geojson").read_text())["features"]
    kept = 0
    for f in nwn:
        g = f.get("geometry")
        if not g:
            continue
        lines = [g["coordinates"]] if g["type"] == "LineString" else g["coordinates"]
        for line in lines:
            add_edge(line); kept += 1
    print("NWN kept", kept, "nodes", len(nodes), "edges", len(edges))

    # Curated corridors where source graphs stop at a border / do not
    # cover the river (factual centreline waypoints, hand-checked).
    corridors = [
        # St Lawrence: Quebec -> Montreal -> Ogdensburg -> Lake Ontario.
        # Channel centreline hand-verified at zoom (17 Dec 2026);
        # mirrors _EDGE_REFINEMENTS in backend/app/services/inland.py.
        [(-71.20,46.81),(-71.28,46.79),(-71.38,46.76),(-71.50,46.725),
         (-71.62,46.685),(-71.74,46.645),(-71.86,46.60),(-71.96,46.55),
         (-72.07,46.495),(-72.19,46.44),(-72.32,46.395),(-72.44,46.36),
         (-72.54,46.325),(-72.585,46.265),(-72.67,46.205),(-72.78,46.155),
         (-72.90,46.115),(-73.02,46.08),(-73.115,46.055),(-73.13,46.025),
         (-73.155,45.99),(-73.185,45.955),(-73.215,45.92),(-73.25,45.885),
         (-73.29,45.855),(-73.325,45.825),(-73.36,45.79),(-73.385,45.765),
         (-73.41,45.735),(-73.43,45.705),(-73.445,45.675),(-73.46,45.645),
         (-73.475,45.615),(-73.49,45.59),(-73.505,45.565),(-73.51,45.55),
         (-73.67,45.43),(-73.85,45.42),(-74.09,45.22),(-74.40,45.10),
         (-74.65,45.02),(-74.85,44.98),(-75.15,44.85),(-75.49,44.69),
         (-75.63,44.59),(-76.10,44.25),(-76.50,44.10)],
        # Guadalquivir: Sanlucar -> Sevilla. Natural Earth 1:10m
        # centreline (public domain) + hand-verified estuary points.
        [(-6.35,36.78),(-6.335,36.805),(-6.305,36.835),(-6.265,36.865),
         (-6.225,36.90),(-6.195,36.932),(-6.185,36.961),(-6.178,36.980),
         (-6.174,36.997),(-6.170,37.012),(-6.159,37.023),(-6.133,37.042),
         (-6.113,37.061),(-6.104,37.074),(-6.099,37.086),(-6.099,37.099),
         (-6.100,37.113),(-6.127,37.104),(-6.157,37.125),(-6.168,37.138),
         (-6.132,37.148),(-6.118,37.157),(-6.113,37.176),(-6.109,37.183),
         (-6.082,37.217),(-6.073,37.230),(-6.063,37.265),(-6.055,37.278),
         (-6.029,37.306),(-6.020,37.322),(-6.00,37.32)],
    ]
    for line in corridors:
        for a, b in zip(line, line[1:]):
            add_edge([list(a), list(b)])
    print("corridors added")

    # Adjacency + component/gateway reachability.
    adj = [[] for _ in nodes]
    for i, j, pts in edges:
        w = sum(hav_nm(a, b) for a, b in zip(pts, pts[1:]))
        adj[i].append((j, w)); adj[j].append((i, w))

    def nearest(lon, lat, max_nm):
        best, bd = None, max_nm
        for idx, (x, y) in enumerate(nodes):
            if abs(y-lat) > 0.6 or abs(x-lon) > 0.9:
                continue
            d = hav_nm((lon, lat), (x, y))
            if d < bd:
                best, bd = idx, d
        return best, bd

    gateways = []
    for lon, lat in GATEWAYS:
        idx, d = nearest(lon, lat, GATEWAY_SNAP_NM)
        print("gateway", (lon, lat), "->", idx, round(d, 1) if idx is not None else None)
        if idx is not None and idx not in gateways:
            gateways.append(idx)

    # Reachable-from-gateway set.
    seen, stack = set(gateways), list(gateways)
    while stack:
        n = stack.pop()
        for m, _ in adj[n]:
            if m not in seen:
                seen.add(m); stack.append(m)
    print("reachable nodes", len(seen), "of", len(nodes))

    # Prune to reachable component only.
    remap = {old: new for new, old in enumerate(sorted(seen))}
    nodes2 = [nodes[o] for o in sorted(seen)]
    edges2 = [[remap[i], remap[j], pts] for i, j, pts in edges
              if i in remap and j in remap]
    gateways2 = [remap[g] for g in gateways]
    print("pruned nodes", len(nodes2), "edges", len(edges2))

    # Supported flags for inland ports.
    ports = {}
    with open(ROOT/"backend/data/ports_data.csv", newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            try:
                ports[(row["PORT"], row["COUNTRY"])] = (float(row["LON"]), float(row["LAT"]))
            except (ValueError, KeyError):
                pass
    inland = json.loads((ROOT/"backend/data/inland_ports.json").read_text())
    nodes, index = nodes2, {}
    for p in inland:
        coord = ports.get((p["port"], p["country"]))
        if coord is None:
            p["supported"] = False; print("no coord", p); continue
        idx, d = nearest(coord[0], coord[1], MAX_SNAP_NM)
        p["supported"] = idx is not None
        print(p["port"], "supported" if idx is not None else "NO", round(d, 1))
    (ROOT/"backend/data/inland_ports.json").write_text(
        json.dumps(inland, indent=1, ensure_ascii=False) + "\n")

    payload = json.dumps({"nodes": nodes2, "edges": edges2,
                          "gateways": gateways2}, separators=(",", ":")).encode()
    blob = base64.b85encode(gzip.compress(payload, 9)).decode()
    out = ROOT/"backend/data/inland_graph.json.gz.b85"
    out.write_text("\n".join(blob[i:i+100] for i in range(0, len(blob), 100)) + "\n")
    print("wrote", out, len(blob), "bytes; supported",
          sum(p["supported"] for p in inland), "/", len(inland))


if __name__ == "__main__":
    main(sys.argv[1])
