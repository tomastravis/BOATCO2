"""Inland waterway routing: EURIS + NWN graph stitched at gateways."""
from app.services.inland import port_inland_status
from app.services.searoutes import calculate_combined_route

ROTTERDAM = (4.48, 51.95)
DUISBURG = (6.76, 51.43)
ALGECIRAS = (-5.45, 36.13)
BUFFALO = (-78.90, 42.88)
SEVILLA = (-6.00, 37.32)


def test_inland_port_flags():
    assert port_inland_status("Duisburg", "DE", *DUISBURG) == (True, True)
    assert port_inland_status("Rosario", "AR", -60.63, -32.95) == (True, False)
    assert port_inland_status("Rotterdam", "NL", *ROTTERDAM) == (False, False)


def test_rotterdam_duisburg_river_distance():
    result = calculate_combined_route(ROTTERDAM, DUISBURG, False, True)
    # Rhine river distance ~220 km ~ 119 nm; allow schematic slack.
    assert 100 < result["distance"] < 150
    assert result["routing_notes"]


def test_atlantic_to_buffalo_via_seaway():
    result = calculate_combined_route(ALGECIRAS, BUFFALO, False, True)
    assert 4500 < result["distance"] < 6500


def test_algeciras_sevilla_via_guadalquivir():
    result = calculate_combined_route(ALGECIRAS, SEVILLA, False, True)
    assert 100 < result["distance"] < 200
