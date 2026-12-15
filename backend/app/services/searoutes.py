"""Thin wrapper around the `searoute` library.

searoute computes a schematic shortest sea route (GeoJSON) between two
points over a maritime network derived from Eurostat's SeaRoute/MARNET data.
It is visualisation-grade routing, not navigation. Importing this module has
no side effects.
"""

import logging

import searoute as sr

logger = logging.getLogger(__name__)


def calculate_maritime_route(origin, destination, units="naut", speed_knot=15,
                             append_orig_dest=True, restrictions=None,
                             include_ports=True, return_passages=True):
    """Calculate a maritime route between two (longitude, latitude) points.

    Returns a dict with route_geojson, distance and units, or None if the
    route could not be calculated.
    """
    if restrictions is None:
        restrictions = ["northwest"]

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

    return {
        "route_geojson": route,
        "distance": route.properties.get("length", 0),
        "units": route.properties.get("units", units),
    }
