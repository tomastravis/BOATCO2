"""Loading of the CSV datasets in backend/data/.

Paths are resolved relative to this file, not the current working directory,
so the backend works no matter where uvicorn is launched from. Data is loaded
once and cached; the CSVs are static. See DATA.md at the repository root for
provenance and accuracy limits.
"""

import csv
from functools import lru_cache
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
BOATS_CSV = DATA_DIR / "boat_co2_data_list.csv"
PORTS_CSV = DATA_DIR / "ports_data.csv"


def _to_float(value):
    """Return float(value), or None for missing/NA/non-numeric values."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


@lru_cache(maxsize=1)
def load_boats():
    """Return all ships with their emission factors.

    Each ship: imo (str), name, ship_type, fuel_kg_per_nm, co2_kg_per_nm.
    Rows without usable emission factors are skipped.
    """
    boats = []
    with BOATS_CSV.open(encoding="utf-8", newline="") as csvfile:
        for row in csv.DictReader(csvfile):
            fuel = _to_float(row.get("fuel_kg_per_nm_consumption"))
            # Note: the CSV column really is spelled "c02" (with a zero).
            co2 = _to_float(row.get("c02_kg_per_nm_emissions"))
            if fuel is None or co2 is None:
                continue
            boats.append(
                {
                    "imo": str(row["imo"]).strip(),
                    "name": row["name"].strip(),
                    "ship_type": row["ship_type"].strip(),
                    "fuel_kg_per_nm": fuel,
                    "co2_kg_per_nm": co2,
                }
            )
    return boats


@lru_cache(maxsize=1)
def boats_by_imo():
    return {boat["imo"]: boat for boat in load_boats()}


@lru_cache(maxsize=1)
def load_ports():
    """Return ports that have usable coordinates.

    Each port: port, country, locode, lat (float), lon (float).
    Rows with missing/NA coordinates (54 of 1,466) are skipped because they
    cannot be routed to or drawn on a map.
    """
    ports = []
    seen = set()
    with PORTS_CSV.open(encoding="utf-8", newline="") as csvfile:
        for row in csv.DictReader(csvfile):
            lat = _to_float(row.get("LAT"))
            lon = _to_float(row.get("LON"))
            name = (row.get("PORT") or "").strip()
            if lat is None or lon is None or not name or name == "NA":
                continue
            key = (name, (row.get("COUNTRY") or "").strip(), lat, lon)
            if key in seen:
                continue
            seen.add(key)
            ports.append(
                {
                    "port": name,
                    "country": (row.get("COUNTRY") or "").strip(),
                    "locode": (row.get("LOCODE") or "").strip(),
                    "lat": lat,
                    "lon": lon,
                }
            )
    return ports
