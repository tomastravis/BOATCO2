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
    assert port_inland_status("Rosario", "AR", -60.63, -32.95) == (True, True)
    assert port_inland_status("Turkmenbashi", "TM", 53.1, 39.84) == (True, False)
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
    # Regression (Tomas screenshots 17 Dec 2026): Montreal -> Quebec
    # leg cut land through Boucherville/Varennes east bank and
    # Sorel-Tracy even after first densification; waypoints sat on
    # the bank, not in the channel. Land mask counts rivers as land,
    # so assert channel bounds + segment spacing instead.
    from app.services.inland import inland_legs_to_gateways
    from app.services.landmask import haversine_nm
    options = inland_legs_to_gateways(-73.51, 45.55)
    quebec = [o for o in options if o[0] == (-71.2, 46.81)][0]
    coords = quebec[1]
    assert len(coords) >= 30
    longest = max(haversine_nm(a, b) for a, b in zip(coords, coords[1:]))
    assert longest < 7  # no straight crossover leg at zoom
    # East-bank bound Montreal -> Sorel: channel stays west of the
    # Boucherville/Varennes/Sorel-Tracy shoreline (lon ceiling falls
    # as the river bends east). Interpolated ceiling per latitude.
    ceiling = [(45.55, -73.50), (45.65, -73.45), (45.75, -73.38),
               (45.85, -73.28), (45.95, -73.18), (46.06, -73.10)]
    for lon, lat in coords:
        if lat > 46.06:
            break
        for (la, ca), (lb, cb) in zip(ceiling, ceiling[1:]):
            if la <= lat <= lb:
                limit = ca + (cb - ca) * (lat - la) / (lb - la)
                assert lon <= limit + 0.01, (lon, lat, limit)
    # Sorel approach stays in the channel north-west of the town.
    assert any(abs(lon + 73.155) < 0.02 and abs(lat - 45.99) < 0.02
               for lon, lat in coords)


def test_sevilla_leg_follows_guadalquivir_centreline():
    # Audit 17 Dec 2026 (same defect class): Guadalquivir points cut
    # west across the marshes. Now Natural Earth centreline geometry.
    from app.services.inland import inland_legs_to_gateways
    from app.services.landmask import haversine_nm
    options = inland_legs_to_gateways(*SEVILLA)
    sanlucar = [o for o in options if o[0] == (-6.35, 36.78)][0]
    coords = sanlucar[1]
    assert len(coords) >= 25
    longest = max(haversine_nm(a, b) for a, b in zip(coords, coords[1:]))
    assert longest < 4
    # Above the estuary the centreline never goes west of -6.20
    # (old marsh-cutting points reached -6.30 at lat 36.95).
    assert all(lon > -6.20 for lon, lat in coords if lat > 36.93)


def test_algeciras_sevilla_via_guadalquivir():
    result = calculate_combined_route(ALGECIRAS, SEVILLA, False, True)
    assert 100 < result["distance"] < 200


def test_river_corridor_ports_follow_centreline():
    # Regression (Tomas screenshot 17 Dec 2026): Zhenjiang/Yangtze leg
    # was drawn straight over land. Corridor ports must route via a
    # densified river centreline, no coarse straight crossover.
    from app.services.inland import inland_legs_to_gateways
    from app.services.landmask import haversine_nm
    for pt in [(119.39, 32.21), (113.20, 29.53), (-60.58, -33.02),
               (-54.27, -2.12), (0.05, 51.50), (14.09, 59.31),
               (88.30, 22.54), (39.67, 47.19)]:
        options = inland_legs_to_gateways(*pt)
        assert options
        _, coords, _ = min(options, key=lambda o: o[2])
        longest = max(haversine_nm(a, b) for a, b in zip(coords, coords[1:]))
        assert longest < 20
        assert len(coords) >= 10


def test_algeciras_zhenjiang_via_yangtze():
    result = calculate_combined_route(ALGECIRAS, (119.39, 32.21), False, True)
    assert 8500 < result["distance"] < 10500
    assert result["routing_notes"]
