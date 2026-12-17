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
    # St Lawrence, Montreal -> Quebec City (downstream)
    ((-73.51, 45.55), (-73.28, 45.83)): [
        (-73.51, 45.55), (-73.48, 45.58), (-73.45, 45.62),
        (-73.43, 45.66), (-73.40, 45.71), (-73.36, 45.76),
        (-73.30, 45.81), (-73.28, 45.83)],
    ((-73.28, 45.83), (-73.12, 46.05)): [
        (-73.28, 45.83), (-73.24, 45.88), (-73.18, 45.96),
        (-73.12, 46.05)],
    ((-73.12, 46.05), (-72.54, 46.34)): [  # Lac Saint-Pierre channel
        (-73.12, 46.05), (-72.95, 46.12), (-72.75, 46.20),
        (-72.54, 46.34)],
    ((-72.54, 46.34), (-71.85, 46.65)): [
        (-72.54, 46.34), (-72.25, 46.50), (-71.95, 46.62),
        (-71.85, 46.65)],
    ((-71.85, 46.65), (-71.20, 46.81)): [
        (-71.85, 46.65), (-71.55, 46.72), (-71.35, 46.78),
        (-71.20, 46.81)],
    # St Lawrence, Montreal -> Lake Ontario (upstream / Seaway)
    ((-73.51, 45.55), (-73.85, 45.42)): [
        (-73.51, 45.55), (-73.67, 45.43), (-73.85, 45.42)],
    ((-74.09, 45.22), (-74.65, 45.02)): [
        (-74.09, 45.22), (-74.40, 45.10), (-74.65, 45.02)],
    ((-74.65, 45.02), (-75.15, 44.85)): [
        (-74.65, 45.02), (-74.85, 44.98), (-75.15, 44.85)],
    ((-75.15, 44.85), (-75.63, 44.59)): [
        (-75.15, 44.85), (-75.49, 44.69), (-75.63, 44.59)],
    # Guadalquivir, Sanlucar -> Sevilla
    ((-6.35, 36.78), (-6.30, 36.95)): [
        (-6.35, 36.78), (-6.34, 36.81), (-6.32, 36.88),
        (-6.30, 36.95)],
    ((-6.30, 36.95), (-6.22, 37.05)): [
        (-6.30, 36.95), (-6.28, 36.97), (-6.20, 37.03),
        (-6.22, 37.05)],
    ((-6.22, 37.05), (-6.15, 37.15)): [
        (-6.22, 37.05), (-6.13, 37.10), (-6.15, 37.15)],
    ((-6.15, 37.15), (-6.08, 37.22)): [
        (-6.15, 37.15), (-6.05, 37.20), (-6.08, 37.22)],
    ((-6.08, 37.22), (-6.02, 37.28)): [
        (-6.08, 37.22), (-6.02, 37.30), (-6.02, 37.28)],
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
