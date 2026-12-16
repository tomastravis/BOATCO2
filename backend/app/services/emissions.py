"""Voyage CO2 estimation maths.

The model is deliberately simple and must be presented as an estimate:

    CO2 (kg) = route distance (nautical miles) x ship's CO2 per nautical mile

The per-nautical-mile figure is an *annual average* for that ship (see
DATA.md at the repository root). It does not account for the speed, load,
draught, weather or currents of a specific voyage, so results are indicative
only. This module is pure standard-library code so it can be unit-tested
without FastAPI or searoute installed.
"""

# Indicative uncertainty band applied to the point estimate. Annual-average
# kg/nm applied to a single voyage can easily be off by tens of percent
# (speed alone changes fuel burn roughly with the cube of speed), so we
# surface a wide, honest range instead of false precision. This is a
# communication band, not a statistical confidence interval.
UNCERTAINTY_LOW_FACTOR = 0.7
UNCERTAINTY_HIGH_FACTOR = 1.4

METHOD_NOTE = (
    "Estimate only: route distance (nautical miles, schematic "
    "sea/inland-waterway route) multiplied by this ship's annual-average "
    "CO2 per nautical mile from the EU MRV 2022 reporting year "
    "(see DATA.md). It does not account "
    "for speed, load, weather or currents on a specific voyage, so treat it "
    "as an order-of-magnitude comparison, not a measurement. The range shown "
    "is an indicative uncertainty band, not a confidence interval."
)

DATA_VINTAGE = "Ship emission factors: annual averages, EU MRV 2022 reporting year"


def estimate_voyage(distance_nm, fuel_kg_per_nm, co2_kg_per_nm):
    """Estimate fuel and CO2 for a voyage.

    Args:
        distance_nm: Route distance in nautical miles (>= 0).
        fuel_kg_per_nm: Ship's annual-average fuel consumption, kg/nm (> 0).
        co2_kg_per_nm: Ship's annual-average CO2 emissions, kg/nm (> 0).

    Returns:
        Dict with distance, fuel and CO2 totals (kg and tonnes), an
        indicative uncertainty range for CO2, and the method note.

    Raises:
        ValueError: If any input is negative / non-positive as above.
    """
    if distance_nm is None or distance_nm < 0:
        raise ValueError("distance_nm must be >= 0")
    if not fuel_kg_per_nm or fuel_kg_per_nm <= 0:
        raise ValueError("fuel_kg_per_nm must be > 0")
    if not co2_kg_per_nm or co2_kg_per_nm <= 0:
        raise ValueError("co2_kg_per_nm must be > 0")

    fuel_kg = distance_nm * fuel_kg_per_nm
    co2_kg = distance_nm * co2_kg_per_nm

    return {
        "distance_nm": round(distance_nm, 1),
        "fuel_kg": round(fuel_kg, 1),
        "fuel_tonnes": round(fuel_kg / 1000, 2),
        "co2_kg": round(co2_kg, 1),
        "co2_tonnes": round(co2_kg / 1000, 2),
        "co2_tonnes_low": round(co2_kg * UNCERTAINTY_LOW_FACTOR / 1000, 2),
        "co2_tonnes_high": round(co2_kg * UNCERTAINTY_HIGH_FACTOR / 1000, 2),
        "method": METHOD_NOTE,
        "data_vintage": DATA_VINTAGE,
    }
