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
        # Centreline from Canada NHN water mask A* (item 23);
        # mirrors _EDGE_REFINEMENTS in backend/app/services/inland.py.
        [(-71.2,46.81), (-71.2,46.7818), (-71.22,46.7762), (-71.24,46.7705), (-71.26,46.7573), (-71.28,46.7478), (-71.3,46.7448), (-71.32,46.7423), (-71.34,46.734), (-71.36,46.7263), (-71.38,46.7233), (-71.4,46.72), (-71.42,46.719), (-71.44,46.7165), (-71.46,46.7135), (-71.48,46.7097), (-71.5,46.7037), (-71.52,46.6978), (-71.54,46.6933), (-71.56,46.6873), (-71.58,46.6825), (-71.6,46.6798), (-71.62,46.672), (-71.64,46.6645), (-71.66,46.657), (-71.68,46.6528), (-71.7,46.6493), (-71.72,46.649), (-71.74,46.649), (-71.76,46.6493), (-71.78,46.6502), (-71.8,46.6565), (-71.82,46.667), (-71.84,46.674), (-71.86,46.674), (-71.88,46.674), (-71.9,46.6603), (-71.92,46.64), (-71.94,46.6315), (-71.96,46.6238), (-71.98,46.609), (-72.0,46.5953), (-72.02,46.582), (-72.04,46.5733), (-72.06,46.5733), (-72.08,46.5733), (-72.1,46.5708), (-72.12,46.57), (-72.14,46.5635), (-72.16,46.5563), (-72.18,46.5423), (-72.2,46.5315), (-72.22,46.5058), (-72.24,46.4675), (-72.26,46.4415), (-72.28,46.429), (-72.3,46.4248), (-72.32,46.4218), (-72.34,46.4208), (-72.36,46.4153), (-72.38,46.4118), (-72.4,46.3995), (-72.42,46.3938), (-72.44,46.38), (-72.46,46.3703), (-72.48,46.3535), (-72.5,46.3535), (-72.52,46.3477), (-72.541,46.325), (-72.563,46.303), (-72.593,46.283), (-72.587,46.267), (-72.627,46.275), (-72.659,46.255), (-72.671,46.227), (-72.695,46.203), (-72.727,46.185), (-72.763,46.171), (-72.797,46.155), (-72.839,46.151), (-72.877,46.139), (-72.899,46.115), (-72.933,46.097), (-72.973,46.087), (-73.015,46.083), (-73.051,46.067), (-73.093,46.063), (-73.119,46.041), (-73.133,46.023), (-73.153,45.997), (-73.133,46.023), (-73.119,46.037), (-73.127,46.049), (-73.163,46.035), (-73.177,46.007), (-73.191,45.979), (-73.209,45.953), (-73.217,45.925), (-73.243,45.903), (-73.263,45.877), (-73.291,45.855), (-73.315,45.831), (-73.331,45.805), (-73.363,45.785), (-73.389,45.763), (-73.409,45.737), (-73.435,45.715), (-73.447,45.687), (-73.459,45.659), (-73.477,45.633), (-73.489,45.605), (-73.495,45.577), (-73.51,45.55), (-73.67,45.43), (-73.85,45.42), (-74.09,45.22), (-74.4,45.1), (-74.65,45.02), (-74.85,44.98), (-75.15,44.85), (-75.49,44.69), (-75.63,44.59), (-76.1,44.25), (-76.5,44.1)],
        # Guadalquivir: Sanlucar -> Sevilla. Natural Earth 1:10m
        # centreline (public domain) + hand-verified estuary points.
        [(-6.35,36.78), (-6.3425,36.7925), (-6.335,36.805), (-6.32,36.82), (-6.305,36.835), (-6.29167,36.845), (-6.27833,36.855), (-6.265,36.865), (-6.25167,36.87667), (-6.23833,36.88833), (-6.225,36.9), (-6.215,36.91067), (-6.205,36.92133), (-6.195,36.932), (-6.19,36.9465), (-6.185,36.961), (-6.178,36.98), (-6.174,36.997), (-6.17,37.012), (-6.159,37.023), (-6.146,37.0325), (-6.133,37.042), (-6.123,37.0515), (-6.113,37.061), (-6.104,37.074), (-6.099,37.086), (-6.099,37.099), (-6.1,37.113), (-6.1135,37.1085), (-6.127,37.104), (-6.142,37.1145), (-6.157,37.125), (-6.168,37.138), (-6.15,37.143), (-6.132,37.148), (-6.118,37.157), (-6.113,37.176), (-6.109,37.183), (-6.1,37.19433), (-6.091,37.20567), (-6.082,37.217), (-6.073,37.23), (-6.068,37.2475), (-6.063,37.265), (-6.055,37.278), (-6.042,37.292), (-6.029,37.306), (-6.02,37.322), (-6.0,37.32)],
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
