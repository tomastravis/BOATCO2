"""API endpoints: ships, ports, route calculation and voyage CO2 estimate."""

import logging
from typing import List, Optional, Tuple

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.services.data import boats_by_imo, load_boats, load_ports
from app.services.emissions import estimate_voyage
from app.services.searoutes import calculate_maritime_route

logger = logging.getLogger(__name__)

api_boat_list = APIRouter()
api_port_list = APIRouter()
api_route_calc = APIRouter()


class RouteRequest(BaseModel):
    origin: Tuple[float, float]  # (longitude, latitude)
    destination: Tuple[float, float]  # (longitude, latitude)
    units: Optional[str] = "naut"  # nautical miles by default
    speed_knot: Optional[float] = 15
    append_orig_dest: Optional[bool] = True
    restrictions: Optional[List[str]] = ["northwest"]
    include_ports: Optional[bool] = False
    return_passages: Optional[bool] = True


class RouteResponse(BaseModel):
    distance: float
    units: str
    route_geojson: dict


class PortRef(BaseModel):
    port: str
    country: Optional[str] = None
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class VoyageRequest(BaseModel):
    imo: str
    origin: PortRef
    destination: PortRef
    speed_knot: Optional[float] = 15


@api_boat_list.get("/get_boats")
async def get_boats() -> list:
    """All ships, including ship type and fuel/CO2 per nautical mile.

    The emission factors are annual averages (see DATA.md); the frontend
    must present estimates derived from them as indicative only.
    """
    return load_boats()


@api_boat_list.get("/search_boats")
async def search_boats(
    q: str = Query(min_length=2, max_length=80),
    limit: int = Query(default=20, ge=1, le=50),
) -> list:
    """Search ships by name, IMO or type; returns at most ``limit`` matches.

    This replaces downloading the full 11,614-ship list (~1.33 MB) on every
    page load. Exact/prefix name and IMO matches rank first.
    """
    needle = q.strip().lower()
    if len(needle) < 2:
        return []
    ranked = []
    for boat in load_boats():
        name = boat["name"].lower()
        if boat["imo"] == needle or name == needle:
            rank = 0
        elif name.startswith(needle) or boat["imo"].startswith(needle):
            rank = 1
        elif needle in name or needle in boat["ship_type"].lower():
            rank = 2
        else:
            continue
        ranked.append((rank, boat["name"], boat))
    ranked.sort(key=lambda item: (item[0], item[1]))
    return [boat for _, _, boat in ranked[:limit]]


@api_port_list.get("/get_ports")
async def get_ports() -> list:
    """All ports with usable coordinates (lat/lon as numbers)."""
    return load_ports()


@api_route_calc.post("/calculate_route", response_model=RouteResponse)
async def calculate_route(request: RouteRequest):
    """Calculate a schematic sea route between two coordinates."""
    result = calculate_maritime_route(
        origin=request.origin,
        destination=request.destination,
        units=request.units,
        speed_knot=request.speed_knot,
        append_orig_dest=request.append_orig_dest,
        restrictions=request.restrictions,
        include_ports=request.include_ports,
        return_passages=request.return_passages,
    )
    if result is None:
        raise HTTPException(status_code=400, detail="Route calculation failed.")
    return RouteResponse(
        distance=result["distance"],
        units=result["units"],
        route_geojson=result["route_geojson"],
    )


@api_route_calc.post("/estimate_voyage")
async def estimate_voyage_endpoint(request: VoyageRequest):
    """Estimate fuel and CO2 for a ship sailing origin -> destination.

    Distance comes from the schematic searoute network (nautical miles);
    fuel/CO2 use the ship's annual-average kg/nm. The response includes the
    method note and an indicative uncertainty range — see
    app/services/emissions.py and DATA.md.
    """
    boat = boats_by_imo().get(str(request.imo).strip())
    if boat is None:
        raise HTTPException(status_code=404, detail=f"Unknown ship IMO: {request.imo}")

    result = calculate_maritime_route(
        origin=(request.origin.lon, request.origin.lat),
        destination=(request.destination.lon, request.destination.lat),
        units="naut",
        speed_knot=request.speed_knot or 15,
    )
    if result is None:
        raise HTTPException(status_code=400, detail="Route calculation failed.")

    estimate = estimate_voyage(
        distance_nm=result["distance"],
        fuel_kg_per_nm=boat["fuel_kg_per_nm"],
        co2_kg_per_nm=boat["co2_kg_per_nm"],
    )
    return {
        "ship": boat,
        "origin": request.origin.model_dump(),
        "destination": request.destination.model_dump(),
        "route_geojson": result["route_geojson"],
        **estimate,
    }
