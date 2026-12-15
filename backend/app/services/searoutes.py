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
not navigation. Importing this module has no side effects.
"""

import logging

import searoute as sr

from app.services.landmask import (densify, haversine_nm, repair_route,
                                   unwrap_longitudes)

logger = logging.getLogger(__name__)

_NM_PER_UNIT = {"naut": 1.0, "km": 1 / 1.852, "mi": 1 / 1.15078}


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

    try:
        route = sr.searoute(
            origin,
            destination,
            units=units,
            speed_knot=speed_knot,
            append_orig_dest=append_orig_dest,
            restrictions=restrictions,
            include_ports=include_ports,
            return_passages=return_passages,
        )
    except Exception:
        logger.exception("Route calculation failed for %s -> %s", origin, destination)
        return None

    coords = [tuple(c) for c in route.geometry.coordinates]
    # Drop consecutive duplicates the network sometimes emits.
    coords = [c for i, c in enumerate(coords) if i == 0 or c != coords[i - 1]]
    coords = unwrap_longitudes(coords)
    try:
        coords, repaired = repair_route(coords)
    except Exception:
        logger.exception("Land-avoidance repair failed; using raw route")
        repaired = 0
    coords = densify(coords)

    distance_nm = sum(haversine_nm(a, b) for a, b in zip(coords, coords[1:]))
    distance = distance_nm / _NM_PER_UNIT.get(units, 1.0)

    route.geometry.coordinates = [[lon, lat] for lon, lat in coords]
    route.properties["length"] = distance
    route.properties["units"] = units
    if speed_knot:
        route.properties["duration_hours"] = distance_nm / speed_knot
    route.properties["land_segments_repaired"] = repaired

    return {
        "route_geojson": route,
        "distance": distance,
        "units": units,
    }
