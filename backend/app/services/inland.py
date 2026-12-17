"""Inland waterway (river/lake) routing beside the sea network.

Graph data (backend/data/inland_graph.json.gz.b85) is built offline by
tools/build_inland_graph.py from licence-clean navigable networks:
EURIS Inland Fairway Graph (Europe, CC BY 4.0) and USACE/BTS National
Waterway Network (USA/Great Lakes, unrestricted US federal data).
See DATA.md for attribution. The file is loaded lazily, only when a
route involves an inland port, so sea-only routes and cold start pay
nothing.

Format: {"nodes": [[lon, lat], ...],
         "edges": [[i, j, [[lon, lat], ...]], ...],   # polyline i -> j
         "gateways": [node_index, ...]}                # sea connections
Edge weight is the haversine length of its polyline. Plain Dijkstra;
no ship-size blocking (MRV data has no dimensions) — access caveats
are surfaced as routing notes by the caller.
"""

import base64
import gzip
import heapq
import json
import math
from functools import lru_cache
from pathlib import Path

from app.services.landmask import haversine_nm

GRAPH_FILE = (Path(__file__).resolve().parents[2] / "data"
              / "inland_graph.json.gz.b85")
INLAND_PORTS_FILE = (Path(__file__).resolve().parents[2] / "data"
                     / "inland_ports.json")
# River centreline corridors for inland ports the EURIS/NWN graph does
# not reach (Yangtze, Parana, Amazon, Orinoco, Thames, Pearl/Xi, Ou,
# Hooghly, Mahakam, Don, Gota/Vanern, Malaren). Geometry derived from
# Natural Earth 1:10m rivers/lake centrelines (public domain; see
# DATA.md), simplified and densified offline; factual estuary/lake
# waypoints added where the centreline stops. Each corridor's first
# point is its sea gateway.
CORRIDORS_FILE = (Path(__file__).resolve().parents[2] / "data"
                  / "river_corridors.json")

# A port further than this from every inland node is not served by the
# graph; it stays labelled inland-but-unsupported in the UI.
MAX_SNAP_NM = 15.0  # ~28 km

# Denser centrelines for the hand-curated corridors baked into the
# graph file (St Lawrence, Guadalquivir). Their coarse node spacing
# drew straight legs over land (e.g. Montreal -> Sorel cut across
# Longueuil/Boucherville/Varennes, Tomas screenshot 17 Dec 2026).
# Keyed by the coarse edge's endpoints; applied at load so no graph
# rebuild is needed. tools/build_inland_graph.py carries the same
# waypoints for future rebuilds. Factual river-centreline points.
_EDGE_REFINEMENTS = {
    # St Lawrence, Montreal -> Quebec City (downstream). Centreline
    # derived offline from Canada NHN waterbody/watercourse mask
    # (1:50k, Open Government Licence - Canada) by clearance-weighted
    # A* + slice-median, segment-validated in-water; see
    # tools/refine_river_corridors.py (item 23, Ile Marie/Bouchard).
    ((-73.51, 45.55), (-73.28, 45.83)): [
        (-73.51, 45.55), (-73.495, 45.577), (-73.489, 45.605), (-73.477, 45.633),
        (-73.459, 45.659), (-73.447, 45.687), (-73.435, 45.715), (-73.409, 45.737),
        (-73.389, 45.763), (-73.363, 45.785), (-73.331, 45.805), (-73.315, 45.831),
        (-73.291, 45.855)],
    ((-73.28, 45.83), (-73.12, 46.05)): [
        (-73.291, 45.855), (-73.263, 45.877), (-73.243, 45.903), (-73.217, 45.925),
        (-73.209, 45.953), (-73.191, 45.979), (-73.177, 46.007), (-73.163, 46.035),
        (-73.127, 46.049)],
    ((-73.12, 46.05), (-72.54, 46.34)): [
        (-73.127, 46.049), (-73.119, 46.037), (-73.133, 46.023), (-73.153, 45.997),
        (-73.133, 46.023), (-73.119, 46.041), (-73.093, 46.063), (-73.051, 46.067),
        (-73.015, 46.083), (-72.973, 46.087), (-72.933, 46.097), (-72.899, 46.115),
        (-72.877, 46.139), (-72.839, 46.151), (-72.797, 46.155), (-72.763, 46.171),
        (-72.727, 46.185), (-72.695, 46.203), (-72.671, 46.227), (-72.659, 46.255),
        (-72.627, 46.275), (-72.587, 46.267), (-72.593, 46.283), (-72.563, 46.303),
        (-72.541, 46.325)],
    ((-72.54, 46.34), (-71.85, 46.65)): [
        (-72.541, 46.325), (-72.52, 46.3477), (-72.5, 46.3535), (-72.48, 46.3535),
        (-72.46, 46.3703), (-72.44, 46.38), (-72.42, 46.3938), (-72.4, 46.3995), (-72.38, 46.4118),
        (-72.36, 46.4153), (-72.34, 46.4208), (-72.32, 46.4218), (-72.3, 46.4248),
        (-72.28, 46.429), (-72.26, 46.4415), (-72.24, 46.4675), (-72.22, 46.5058),
        (-72.2, 46.5315), (-72.18, 46.5423), (-72.16, 46.5563), (-72.14, 46.5635), (-72.12, 46.57),
        (-72.1, 46.5708), (-72.08, 46.5733), (-72.06, 46.5733), (-72.04, 46.5733),
        (-72.02, 46.582), (-72.0, 46.5953), (-71.98, 46.609), (-71.96, 46.6238), (-71.94, 46.6315),
        (-71.92, 46.64), (-71.9, 46.6603), (-71.88, 46.674), (-71.86, 46.674), (-71.84, 46.674)],
    ((-71.85, 46.65), (-71.2, 46.81)): [
        (-71.84, 46.674), (-71.82, 46.667), (-71.8, 46.6565), (-71.78, 46.6502), (-71.76, 46.6493),
        (-71.74, 46.649), (-71.72, 46.649), (-71.7, 46.6493), (-71.68, 46.6528), (-71.66, 46.657),
        (-71.64, 46.6645), (-71.62, 46.672), (-71.6, 46.6798), (-71.58, 46.6825),
        (-71.56, 46.6873), (-71.54, 46.6933), (-71.52, 46.6978), (-71.5, 46.7037),
        (-71.48, 46.7097), (-71.46, 46.7135), (-71.44, 46.7165), (-71.42, 46.719), (-71.4, 46.72),
        (-71.38, 46.7233), (-71.36, 46.7263), (-71.34, 46.734), (-71.32, 46.7423),
        (-71.3, 46.7448), (-71.28, 46.7478), (-71.26, 46.7573), (-71.24, 46.7705),
        (-71.22, 46.7762), (-71.2, 46.7818), (-71.2, 46.81)],
    # St Lawrence, Montreal -> Lake Ontario (upstream / Seaway)
    ((-73.51, 45.55), (-73.85, 45.42)): [
        (-73.51, 45.55), (-73.67, 45.43), (-73.85, 45.42)],
    ((-74.09, 45.22), (-74.65, 45.02)): [
        (-74.09, 45.22), (-74.40, 45.10), (-74.65, 45.02)],
    ((-74.65, 45.02), (-75.15, 44.85)): [
        (-74.65, 45.02), (-74.85, 44.98), (-75.15, 44.85)],
    ((-75.15, 44.85), (-75.63, 44.59)): [
        (-75.15, 44.85), (-75.49, 44.69), (-75.63, 44.59)],
    # Guadalquivir, Sanlucar -> Sevilla. Audit 17 Dec 2026: previous
    # points cut west across the marshes. Geometry now follows the
    # Natural Earth 1:10m centreline (public domain) from Lebrija
    # reach to Sevilla, with hand-verified estuary points below it.
    ((-6.35, 36.78), (-6.3, 36.95)): [
        (-6.35, 36.78), (-6.3425, 36.7925), (-6.335, 36.805), (-6.32, 36.82), (-6.305, 36.835),
        (-6.29167, 36.845), (-6.27833, 36.855), (-6.265, 36.865), (-6.25167, 36.87667),
        (-6.23833, 36.88833), (-6.225, 36.9), (-6.215, 36.91067), (-6.205, 36.92133),
        (-6.195, 36.932)],
    ((-6.3, 36.95), (-6.22, 37.05)): [
        (-6.195, 36.932), (-6.19, 36.9465), (-6.185, 36.961), (-6.178, 36.98), (-6.174, 36.997),
        (-6.17, 37.012), (-6.159, 37.023), (-6.146, 37.0325), (-6.133, 37.042)],
    ((-6.22, 37.05), (-6.15, 37.15)): [
        (-6.133, 37.042), (-6.123, 37.0515), (-6.113, 37.061), (-6.104, 37.074), (-6.099, 37.086),
        (-6.099, 37.099), (-6.1, 37.113), (-6.1135, 37.1085), (-6.127, 37.104), (-6.142, 37.1145),
        (-6.157, 37.125), (-6.168, 37.138)],
    ((-6.15, 37.15), (-6.08, 37.22)): [
        (-6.168, 37.138), (-6.15, 37.143), (-6.132, 37.148), (-6.118, 37.157), (-6.113, 37.176),
        (-6.109, 37.183), (-6.1, 37.19433), (-6.091, 37.20567), (-6.082, 37.217)],
    ((-6.08, 37.22), (-6.02, 37.28)): [
        (-6.082, 37.217), (-6.073, 37.23), (-6.068, 37.2475), (-6.063, 37.265), (-6.055, 37.278),
        (-6.042, 37.292), (-6.029, 37.306)],
    ((-6.02, 37.28), (-6.0, 37.32)): [
        (-6.029, 37.306), (-6.02, 37.322), (-6.0, 37.32)],
}


def _refine_polyline(pts):
    key = (pts[0], pts[-1])
    refined = _EDGE_REFINEMENTS.get(key)
    if refined:
        return list(refined)
    refined = _EDGE_REFINEMENTS.get((key[1], key[0]))
    if refined:
        return refined[::-1]
    return pts


@lru_cache(maxsize=1)
def _graph():
    if not GRAPH_FILE.exists():
        return None
    raw = gzip.decompress(base64.b85decode(
        "".join(GRAPH_FILE.read_text(encoding="ascii").split())))
    data = json.loads(raw)
    nodes = [tuple(n) for n in data["nodes"]]
    adjacency = [[] for _ in nodes]
    for i, j, polyline in data["edges"]:
        pts = _refine_polyline([tuple(p) for p in polyline])
        weight = sum(haversine_nm(a, b) for a, b in zip(pts, pts[1:]))
        adjacency[i].append((j, weight, pts))
        adjacency[j].append((i, weight, pts[::-1]))
    gateways = list(data.get("gateways", []))
    if CORRIDORS_FILE.exists():
        corridors = json.loads(CORRIDORS_FILE.read_text(encoding="utf-8"))
        for corridor in corridors:
            pts = [tuple(p) for p in corridor["points"]]
            base = len(nodes)
            nodes.extend(pts)
            adjacency.extend([] for _ in pts)
            for k in range(len(pts) - 1):
                weight = haversine_nm(pts[k], pts[k + 1])
                adjacency[base + k].append(
                    (base + k + 1, weight, [pts[k], pts[k + 1]]))
                adjacency[base + k + 1].append(
                    (base + k, weight, [pts[k + 1], pts[k]]))
            gateways.append(base)  # first point = sea gateway
    return {"nodes": nodes, "adjacency": adjacency,
            "gateways": gateways}


@lru_cache(maxsize=1)
def _inland_ports():
    """{(port, country): supported_bool} for labelled inland ports.

    Support is decided at graph-build time (port snaps to the inland
    graph), so listing ports never loads the graph itself.
    """
    if not INLAND_PORTS_FILE.exists():
        return {}
    data = json.loads(INLAND_PORTS_FILE.read_text(encoding="utf-8"))
    return {(p["port"], p.get("country", "")): bool(p.get("supported"))
            for p in data}


def _nearest_node(graph, lon, lat):
    """Nearest graph node within MAX_SNAP_NM, else None. Grid-free scan
    is fine: pruned graph is tens of thousands of nodes and this runs
    once per inland route."""
    best, best_d = None, MAX_SNAP_NM
    cos_lat = max(0.2, math.cos(math.radians(lat)))
    for idx, (nlon, nlat) in enumerate(graph["nodes"]):
        # Cheap degree-space prefilter before haversine.
        if abs(nlat - lat) > 0.3 or abs(nlon - lon) * cos_lat > 0.3:
            continue
        d = haversine_nm((lon, lat), (nlon, nlat))
        if d < best_d:
            best, best_d = idx, d
    return best


def port_inland_status(port, country, lon, lat):
    """(is_inland, is_supported) for a port."""
    supported = _inland_ports().get((port, country or ""))
    if supported is None:
        return False, False
    return True, supported


def _dijkstra(graph, start, goals):
    """Shortest path from start to any node in goals.

    Returns (goal_node, coords, distance_nm) or None.
    """
    dist = {start: 0.0}
    prev = {}
    heap = [(0.0, start)]
    goal_set = set(goals)
    found = None
    while heap:
        d, node = heapq.heappop(heap)
        if d > dist.get(node, math.inf):
            continue
        if node in goal_set:
            found = node
            break
        for nxt, weight, pts in graph["adjacency"][node]:
            nd = d + weight
            if nd < dist.get(nxt, math.inf):
                dist[nxt] = nd
                prev[nxt] = (node, pts)
                heapq.heappush(heap, (nd, nxt))
    if found is None:
        return None
    legs = []
    node = found
    while node != start:
        parent, pts = prev[node]
        legs.append(pts)
        node = parent
    legs.reverse()
    coords = []
    for pts in legs:
        coords.extend(pts[1:] if coords else pts)
    return found, coords, dist[found]


def inland_leg_to_gateway(lon, lat):
    """Route an inland port to its best sea gateway.

    Returns (gateway_coord, coords_from_port, distance_nm) or None.
    Caller picks among gateways by adding the sea leg; here we return
    every reachable gateway option via inland_legs_to_gateways().
    """
    options = inland_legs_to_gateways(lon, lat)
    return options[0] if options else None


def inland_legs_to_gateways(lon, lat):
    """All reachable gateway options, shortest inland leg first."""
    graph = _graph()
    if graph is None or not graph["gateways"]:
        return []
    start = _nearest_node(graph, lon, lat)
    if start is None:
        return []
    # One Dijkstra to all gateways: rerun per gateway is wasteful, but
    # gateway count is small and graph is pruned; keep code simple by
    # collecting paths with a multi-goal variant.
    options = []
    remaining = list(graph["gateways"])
    # Single-source Dijkstra recording predecessors once.
    dist = {start: 0.0}
    prev = {}
    heap = [(0.0, start)]
    while heap:
        d, node = heapq.heappop(heap)
        if d > dist.get(node, math.inf):
            continue
        for nxt, weight, pts in graph["adjacency"][node]:
            nd = d + weight
            if nd < dist.get(nxt, math.inf):
                dist[nxt] = nd
                prev[nxt] = (node, pts)
                heapq.heappush(heap, (nd, nxt))
    for gateway in remaining:
        if gateway not in dist:
            continue
        legs = []
        node = gateway
        while node != start:
            parent, pts = prev[node]
            legs.append(pts)
            node = parent
        legs.reverse()
        coords = [(lon, lat)]
        for pts in legs:
            coords.extend(pts[1:] if coords[-1] == pts[0] else pts)
        options.append((graph["nodes"][gateway], coords, dist[gateway]))
    options.sort(key=lambda o: o[2])
    return options


def inland_route_between(origin_lonlat, dest_lonlat):
    """Direct inland route between two ports, or None if not connected."""
    graph = _graph()
    if graph is None:
        return None
    start = _nearest_node(graph, *origin_lonlat)
    goal = _nearest_node(graph, *dest_lonlat)
    if start is None or goal is None:
        return None
    result = _dijkstra(graph, start, [goal])
    if result is None:
        return None
    _, coords, distance = result
    full = [tuple(origin_lonlat)] + coords + [tuple(dest_lonlat)]
    full = [c for i, c in enumerate(full) if i == 0 or c != full[i - 1]]
    return full, sum(haversine_nm(a, b) for a, b in zip(full, full[1:]))
