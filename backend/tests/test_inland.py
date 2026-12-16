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


def test_montreal_leg_follows_st_lawrence():
    # Regression (Tomas screenshot 17 Dec 2026): Montreal -> Quebec leg
    # was one straight segment over Longueuil/Boucherville/Varennes.
    from app.services.inland import inland_legs_to_gateways
    from app.services.landmask import haversine_nm
    options = inland_legs_to_gateways(-73.51, 45.55)
    quebec = [o for o in options if o[0] == (-71.2, 46.81)][0]
    coords = quebec[1]
    assert len(coords) >= 15
    longest = max(haversine_nm(a, b) for a, b in zip(coords, coords[1:]))
    assert longest < 25  # no coarse straight crossover leg
    # Waypoints stay near the river channel east of Montreal.
    assert any(abs(lon + 73.43) < 0.05 and abs(lat - 45.66) < 0.05
               for lon, lat in coords)


def test_algeciras_sevilla_via_guadalquivir():
    result = calculate_combined_route(ALGECIRAS, SEVILLA, False, True)
    assert 100 < result["distance"] < 200
