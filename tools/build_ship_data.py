#!/usr/bin/env python3
"""Rebuild backend/data/boat_co2_data_list.csv from EMSA THETIS-MRV.

Source: EU MRV Publication of information (Regulation (EU) 2015/757
Article 21), public download at https://mrv.emsa.europa.eu/#public/emission-report
Reuse: EMSA disclaimer authorises reproduction provided the source is
acknowledged. Attribution: Source: EMSA THETIS-MRV. © European Union.

Usage: download the workbook, then
    python3 tools/build_ship_data.py <workbook.xlsx> <reporting_year>
Requires openpyxl. Keeps full-period reports with positive fuel/CO2
per-distance values, deduplicated by IMO.
"""
import csv
import sys

import openpyxl

FUEL_PER_NM = 72   # "Fuel consumption per distance [kg / n mile]"
CO2_PER_NM = 85    # "CO2 emissions per distance [kg CO2 / n mile]"


def main(path: str, year: str) -> None:
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb[f"{year} Full ERs"]
    ships = {}
    for row in ws.iter_rows(min_row=4, values_only=True):
        imo, name, ship_type = str(row[0]).strip(), row[1], row[2]
        try:
            fuel, co2 = float(row[FUEL_PER_NM]), float(row[CO2_PER_NM])
        except (TypeError, ValueError):
            continue
        if imo.isdigit() and name and 0 < fuel and 0 < co2 <= 5000:
            ships[imo] = (imo, name, ship_type, round(fuel, 2), round(co2, 2))
    rows = sorted(ships.values(), key=lambda r: r[1])
    with open("backend/data/boat_co2_data_list.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["imo", "name", "ship_type",
                    "fuel_kg_per_nm_consumption", "c02_kg_per_nm_emissions"])
        w.writerows(rows)
    print(f"{len(rows)} ships written")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
