"""Sea routing: `searoute` network + land-avoidance repair.

searoute computes a schematic shortest sea route (GeoJSON) between two
points over a maritime network derived from Eurostat's SeaRoute/MARNET
data. Ports are snapped to the nearest network node (median ~12 nm for
our port list, p90 ~50 nm); we keep the port's true coordinates and add
a connector leg to that node. Both network segments and connector legs
can cut across land, so the polyline is then repaired against a Natural
Earth land mask (see landmask.py) and densified along great circles.
Distance reported is the haversine length of the final drawn polyline,
so geometry and distance always agree. Visualisation-grade routing,
not navigation. Importing this module has no side effects: `searoute`
(and its MARNET network) is imported lazily on the first route
calculation, so health checks, ship search and the port list do not
pay its import cost on a serverless cold start.
"""

import logging
import time

from app.services.corridors import KIEL_CORRIDOR, apply_corridors
from app.services.landmask import (densify, haversine_nm, repair_route,
                                   shortcut_approach_legs,
                                   unwrap_longitudes)

logger = logging.getLogger(__name__)

_NM_PER_UNIT = {"naut": 1.0, "km": 1 / 1.852, "mi": 1 / 1.15078}

_searoute = None
_searoute_import_seconds = None


def _load_searoute():
    """Import searoute once, on first route calculation, and cache it."""
    global _searoute, _searoute_import_seconds
    if _searoute is None:
        start = time.perf_counter()
        import searoute

        _searoute_import_seconds = time.perf_counter() - start
        _searoute = searoute
        logger.info("Imported searoute in %.2fs", _searoute_import_seconds)
    return _searoute


def searoute_import_seconds():
    """Seconds the lazy searoute import took, or None if not yet imported.

    Used by /api/health?verbose=1; never triggers the import itself.
    """
    return _searoute_import_seconds


def calculate_maritime_route(origin, destination, units="naut", speed_knot=15,
                             append_orig_dest=True, restrictions=None,
                             include_ports=False, return_passages=True):
    """Calculate a maritime route between two (longitude, latitude) points.

    Returns a dict with route_geojson, distance and units, or None if the
    route could not be calculated.

    include_ports defaults to False: searoute's port snapping added a
    spurious detour to the distance (Algeciras->Rotterdam 1,426 nm with
    it vs ~1,410 nm without) and, in searoute 1.6.2, combining
    include_ports with return_passages raises TypeError. True port
    coordinates are kept via append_orig_dest instead.
    """
    if restrictions is None:
        restrictions = ["northwest"]
    if include_ports and return_passages:
        # searoute 1.6.2 bug: unhashable list in passage processing.
        return_passages = False

    computed = _compute_route(origin, destination, restrictions,
                              include_ports, return_passages,
                              append_orig_dest)
    if computed is None:
        return None
    route, coords, repaired, corridors = computed

    # The network has no Kiel Canal transit: Baltic <-> North Sea/Elbe
    # routes go around Denmark. Evaluate a via-Kiel candidate and keep
    # it when it is clearly shorter.
    if "Kiel Canal" not in corridors and _kiel_worth_trying(origin, destination):
        candidate = _kiel_candidate(origin, destination, restrictions,
                                    include_ports, return_passages)
        if candidate is not None:
            cand_route, cand_coords = candidate
            if _path_nm(cand_coords) < 0.97 * _path_nm(coords):
                route, coords = cand_route, cand_coords
                corridors = corridors + ["Kiel Canal"]

    distance_nm = _path_nm(coords)
    distance = distance_nm / _NM_PER_UNIT.get(units, 1.0)

    route.geometry.coordinates = [[lon, lat] for lon, lat in coords]
    route.properties["length"] = distance
    route.properties["units"] = units
    if speed_knot:
        route.properties["duration_hours"] = distance_nm / speed_knot
    route.properties["land_segments_repaired"] = repaired
    route.properties["corridors_applied"] = corridors

    return {
        "route_geojson": route,
        "distance": distance,
        "units": units,
    }


def _path_nm(coords):
    return sum(haversine_nm(a, b) for a, b in zip(coords, coords[1:]))


def _compute_route(origin, destination, restrictions, include_ports,
                   return_passages, append_orig_dest=True):
    """Network route + land repair + corridor centrelines + densify.

    Returns (route_feature, coords, repaired_segments, corridors) or
    None. Corridors splice after repair so a centreline through water
    narrower than the land mask is not re-zigzagged by the repair.
    """
    try:
        route = _load_searoute().searoute(
            origin,
            destination,
            units="naut",
            speed_knot=15,
            append_orig_dest=append_orig_dest,
            restrictions=restrictions,
            include_ports=include_ports,
            return_passages=return_passages,
        )
    except Exception:
        logger.exception("Route calculation failed for %s -> %s",
                         origin, destination)
        return None

    coords = [tuple(c) for c in route.geometry.coordinates]
    coords = [c for i, c in enumerate(coords)
              if i == 0 or c != coords[i - 1]]
    coords = unwrap_longitudes(coords)
    try:
        coords, repaired = repair_route(coords)
    except Exception:
        logger.exception("Land-avoidance repair failed; using raw route")
        repaired = 0
    coords = shortcut_approach_legs(coords)
    coords, corridors = apply_corridors(coords)
    coords = densify(coords)
    return route, coords, repaired, corridors


def _in_baltic(point):
    lon, lat = point
    return 10.5 <= lon <= 31.0 and 53.5 <= lat <= 66.0


def _kiel_worth_trying(origin, destination):
    """One endpoint Baltic-side, the other west/south of the canal."""
    return _in_baltic(origin) != _in_baltic(destination)


def _kiel_candidate(origin, destination, restrictions, include_ports,
                    return_passages):
    """Route via the Kiel Canal centreline, or None."""
    _, _, waypoints = KIEL_CORRIDOR
    gate_west, gate_east = waypoints[0], waypoints[-1]
    if _in_baltic(origin):
        gate_in, gate_out = gate_east, gate_west
        centreline = waypoints[::-1]
    else:
        gate_in, gate_out = gate_west, gate_east
        centreline = waypoints
    leg_in = _compute_route(origin, gate_in, restrictions, include_ports,
                            return_passages)
    leg_out = _compute_route(gate_out, destination, restrictions,
                             include_ports, return_passages)
    if leg_in is None or leg_out is None:
        return None
    coords = _join(leg_in[1], centreline, leg_out[1])
    return leg_in[0], densify(unwrap_longitudes(coords))


def _join(*legs):
    coords = []
    for leg in legs:
        for c in leg:
            c = tuple(c)
            if not coords or c != coords[-1]:
                coords.append(c)
    return coords


def _sea_coords(origin, destination):
    result = calculate_maritime_route(origin, destination)
    if result is None:
        return None
    return [tuple(c) for c in result["route_geojson"].geometry.coordinates]


def calculate_combined_route(origin, destination,
                             origin_inland=False, dest_inland=False):
    """Sea route, stitching inland waterway legs at gateways if needed.

    origin/destination are (lon, lat); *_inland mean the port is a
    supported inland (river/lake) port. Returns the same shape as
    calculate_maritime_route plus routing_notes, or None. Falls back
    to the plain sea route (with a note) if inland stitching fails.
    """
    from app.services.inland import (inland_legs_to_gateways,
                                     inland_route_between)

    notes = []
    coords = None
    if origin_inland or dest_inland:
        # Also covers sea ports sitting on the inland graph (Rotterdam).
        direct = inland_route_between(origin, destination)
        if direct:
            coords = direct[0]
    if coords is None and (origin_inland or dest_inland):
        # A zero-length leg to a gateway at the port itself (e.g.
        # Montreal) lets the coarse sea network draw the river leg
        # straight across islands, defeating the inland centreline.
        # Prefer a real inland leg when one exists.
        def real_legs(lonlat):
            legs = inland_legs_to_gateways(*lonlat)
            real = [leg for leg in legs if leg[2] > 1.0]
            return real or legs

        candidates = []
        if origin_inland and dest_inland:
            for gw_o, leg_o, _ in real_legs(origin)[:2]:
                for gw_d, leg_d, _ in real_legs(destination)[:2]:
                    sea = _sea_coords(gw_o, gw_d)
                    if sea:
                        candidates.append(_join(leg_o, sea, leg_d[::-1]))
        elif origin_inland:
            for gw, leg, _ in real_legs(origin)[:3]:
                sea = _sea_coords(gw, destination)
                if sea:
                    candidates.append(_join(leg, sea))
        else:
            for gw, leg, _ in real_legs(destination)[:3]:
                sea = _sea_coords(origin, gw)
                if sea:
                    candidates.append(_join(sea, leg[::-1]))
        if candidates:
            coords = min(candidates, key=lambda cs: sum(
                haversine_nm(a, b) for a, b in zip(cs, cs[1:])))
    if coords is None:
        result = calculate_maritime_route(origin, destination)
        if result is not None:
            result["routing_notes"] = notes
        return result

    coords = densify(unwrap_longitudes(coords))
    distance_nm = sum(haversine_nm(a, b) for a, b in zip(coords, coords[1:]))
    notes.append(
        "Includes an inland waterway (river/lake) leg. In reality, river "
        "and lake access depends on the ship's size, draft and locks "
        "(for example the St Lawrence Seaway limit, Seawaymax: 225.5 m x "
        "23.8 m, draft 8.08 m); this estimate assumes the ship can make "
        "the transit, as ship dimensions are not in the dataset.")
    geojson = {
        "type": "Feature",
        "geometry": {"type": "LineString",
                     "coordinates": [[lon, lat] for lon, lat in coords]},
        "properties": {"length": distance_nm, "units": "naut",
                       "inland_leg": True},
    }
    return {"route_geojson": geojson, "distance": distance_nm,
            "units": "naut", "routing_notes": notes}
