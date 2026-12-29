# BOATCO2 data — provenance and limits

This file records what is known about the datasets in `backend/data/`, what is
inferred, and what is still unknown. It exists so that nobody — including us —
presents these numbers as more precise or more current than they are.

**Status key:** *evidenced* = directly visible in the repo or a cited source.
*Inference* = a reasoned conclusion from evidence, not confirmed. *Unknown* =
not recorded anywhere we have found.

## `boat_co2_data_list.csv` — ships (15,514 rows) — EU MRV 2025

Columns: `imo`, `name`, `ship_type`, `fuel_kg_per_nm_consumption`,
`c02_kg_per_nm_emissions` (note the `c02` spelling with a zero — kept for now
to avoid breaking anything that reads it).

- **Source:** EMSA THETIS-MRV, "EU MRV Publication of information",
  2025 reporting year, version 123 (generated 29 Dec 2026), "2025 Full ERs"
  sheet, downloaded 29 Dec 2026 from
  https://mrv.emsa.europa.eu/#public/emission-report
  (public downloadable-files endpoint). Workbook SHA-256:
  `73c63ad13cbdaf3c85576f11860ac22f6cc1def92574fffa92698aeb35011d32`.
- **Licence/reuse:** Regulation (EU) 2015/757 Article 21 requires the
  Commission to make per-ship emissions information publicly available.
  EMSA's site disclaimer states: "Reproduction is authorised, provided the
  source is acknowledged, save where otherwise stated"
  (http://www.emsa.europa.eu/disclaimer.html). No contrary restriction was
  found on the THETIS-MRV public pages. Attribution: Source: EMSA
  THETIS-MRV, EU MRV public emission reports 2025. © European Union.
  Derived/filtered by BOATCO2; not endorsed by EMSA or the Commission.
- **Processing:** identical filters to the 2024 build
  (`tools/build_ship_data.py <workbook.xlsx> 2025`): full-reporting-period
  reports only; kept ships with positive reported "Fuel consumption per
  distance [kg/n mile]" and "CO₂ emissions per distance [kg CO₂/n mile]"
  (≤5,000), deduplicated by IMO. 15,514 ships kept. Raw workbook not
  committed; reproduce by downloading the version above.
- **Scope decision (29 Dec 2026):** the wider 2025 MRV scope is included
  as published, with no ship-type exclusions — including 591
  "Other ship types (Offshore)" ships (586 of them new vs 2024) and the
  expanded general-cargo/bulk coverage. Excluding types would make the
  fleet definition arbitrary; the same filters as 2024 keep vintages
  comparable. Users should note offshore annual-average kg/nm reflects
  very different activity patterns from cargo voyages.
- Previous vintage was EU MRV 2024 (12,958 ships, version 258), before
  that EU MRV 2022 (11,614 ships, from Tomas's dissertation extract).
  Ships that stopped reporting to EU MRV drop out.
- **Validation:** before refreshing, the frozen 2024 model was tested
  out-of-sample against 2025 actuals (10,036 IMO-matched ships): median
  absolute error 7.1%, MAPE 11.3%, median actual/predicted 0.996 (no
  calibration factor applied), 91.6% within ±25%, and the app's
  ×0.7–×1.4 uncertainty band covered 96.1% of actuals. Full method,
  by-type results and limits: [docs/validation-2025.md](docs/validation-2025.md).
- Accuracy limits: kg/nm is an annual average over EEA-touching voyages,
  speeds, loads and weather. It is not a per-voyage measurement.

## `ports_data.csv` — ports (1,466 rows) — evidenced

Columns: `PORT`, `COUNTRY`, `ISEU`, `LOCODE`, `LAT`, `LON`, `PORT_CALL count`.
Some rows have missing coordinates (`NA`) and are filtered out by the API.

- **Evidenced (16 Dec 2026):** Tomas's uploaded `ports_coordinates.csv`
  (1,471 ports, same columns) is the source of this file (1,466 rows).
  **Inference:** the LOCODE + ISEU flag + port-call counts look like an
  EMSA/Eurostat-style port-call dataset. Exact source and year: **unknown**.

## `cluster_coordinates.csv` (6,881 rows) and `network.csv` (26,755 rows)

- *Evidenced:* a global grid of nodes (2.5° longitude steps, port coordinates
  appended at the end) and edges with a `count` and `distance`. No current
  code reads either file. 1,346 of our 1,412 ports appear in the graph at
  their exact coordinates; the other 66 would snap to a nearest node up to
  ~119 nm away (checked 16 Dec 2026). Tomas recalled 16 Dec 2026 that the
  nodes came from his dissertation teacher and port coordinates were
  approximated to their closest graph node.
- **Evidenced (16 Dec 2026, original R scripts uploaded by Tomas):** the
  dissertation algorithm (`network_preparation.R`, `build_network.R`,
  `distance_calculator.R`) built a 2.5° global grid, dropped every cell
  intersecting Natural Earth 1:10m land, took cell centroids (lat > -69),
  and hand-added strait/canal waypoints (`global_coordinates.csv`, e.g.
  Gibraltar, Suez). AIS observations were snapped to their nearest grid
  node; consecutive node transitions per ship (<24 h apart) became edges
  with a `count` and haversine `distance` (<360 nm). Origin/destination
  were snapped to the closest node, the two snap legs added to the
  Dijkstra shortest path, and the total rounded to the nearest 10 nm.
  Weaknesses: 2.5° cells leave no nodes in narrow straits/coastal water,
  straight centroid-to-centroid segments can cross land, and port snap
  legs can be long. The graph in this repo (6,881 nodes, port coordinates
  appended) is a later build than the uploaded one (5,534 nodes).
  Current routing instead uses the `searoute` library (Eurostat
  SeaRoute/MARNET-derived network; see https://pypi.org/project/searoute/)
  plus the land-mask repair below.
- Decision pending: archive these as dissertation artefacts with an
  explanation, or revive them as an alternative traffic-weighted routing
  mode. Do not delete them silently.

## Routing network and land mask — evidenced

- Current routing uses the `searoute` library (Eurostat
  SeaRoute/MARNET-derived network, Apache-2.0;
  https://pypi.org/project/searoute/), pinned in
  `backend/requirements.txt`. Ports snap to the nearest network node:
  for our 1,412 ports the snap leg is median ~12 nm, p90 ~50 nm, worst
  ~364 nm (inland ports). We keep each port's true coordinates and add
  a connector leg to its node.
- The coarse network's straight segments (and connector legs) sometimes
  cut across land — e.g. Malaysia/Singapore. `backend/app/services/
  landmask.py` repairs those segments with a local A* detour over water
  cells of a land mask rasterised from **Natural Earth 1:10m land
  polygons (public domain, no permission needed;
  https://www.naturalearthdata.com/about/terms-of-use/)** — the same
  dataset the dissertation graph used — at 0.025 degrees/cell
  (`backend/data/landmask_0.025.gz.b85`, regenerate with
  `tools/generate_landmask.py`). Canal transits (Suez, Panama, Kiel,
  Corinth) are exempt. Inland/river/Great-Lakes ports the network does
  not serve can still show land-crossing legs; no sane detour is
  invented for them.
- Reported distance is the haversine length of the final drawn
  polyline (densified along great circles), so map and number agree.
- Narrow waterways use curated centreline corridors
  (`backend/app/services/corridors.py`, schematic factual waypoints,
  not for navigation): Suez, Panama, Kiel and Corinth canals, Malacca/
  Singapore, Gibraltar, the Sound, Bosphorus, Dardanelles, and the
  Shanghai Yangtze approach. Where a route transits a corridor, the
  coarse network span is replaced by the centreline. The network has
  no Kiel Canal transit, so Baltic <-> North Sea/Elbe routes also
  evaluate a via-Kiel candidate and keep it when clearly shorter.

## Inland waterway graph — evidenced

- River/lake legs use a pruned navigable graph
  (`backend/data/inland_graph.json.gz.b85`, built offline by
  `tools/build_inland_graph.py`, loaded lazily only for inland routes)
  from two licence-clean sources, stitched to the sea network at
  gateways (Rotterdam, Antwerp, Elbe/Weser mouths, IJmuiden, Le Havre,
  Sulina, Quebec/Montreal, Mississippi/Columbia/Hudson mouths,
  San Francisco Bay, Lake Charles, Kiel, Sanlúcar):
  - **EURIS Inland Fairway Graph** (Europe), v0.2.1, Zenodo record
    18313951, **CC BY 4.0** — attribution: EURIS Inland Fairway Graph
    contributors, https://zenodo.org/records/18313951. Research
    extract, not for navigation.
  - **USACE/BTS National Waterway Network** (USA incl. Great Lakes),
    commercially navigable links (FUNC_CLASS S/B/D), unrestricted US
    federal data via NTAD — credit US Army Corps of Engineers /
    Bureau of Transportation Statistics.
  - Two short curated centreline corridors where those graphs stop:
    St Lawrence (Quebec–Montreal–Lake Ontario) and Guadalquivir
    (Sanlúcar–Sevilla). The Montreal–Quebec centreline (113 points,
    longest segment 2.4 nm) was derived offline from the **Canada
    National Hydro Network** waterbody/watercourse layers (1:50 000,
    Open Government Licence – Canada; attribution: Natural Resources
    Canada, National Hydro Network) by clearance-weighted A* over a
    fine water mask, segment-validated in-water — see
    `tools/refine_river_corridors.py`. Natural Earth 1:10m alone
    cannot do this: it generalises the river into the continent
    polygon, with no channel/island polygons at braided reaches.
    Guadalquivir follows the Natural Earth centreline, densified to
    <=1.2 nm segments.
- River centreline corridors (`backend/data/river_corridors.json`)
  cover the ports EURIS/NWN do not reach: Yangtze, Paraná (+ Palmas
  branch), Amazon, Orinoco, Thames, Pearl/Xi, Ou, Hooghly, Mahakam,
  Don, Göta älv/Lake Vänern, Lake Mälaren. Geometry derived from
  **Natural Earth 1:10m rivers/lake centrelines** (public domain, no
  permission needed, https://www.naturalearthdata.com/about/terms-of-use/),
  simplified/densified (segments <=5 nm after the item-23 audit),
  with factual estuary/lake waypoints where the centreline stops. No OpenStreetMap data (ODbL share-alike avoided).
- 82 of 83 labelled inland ports are covered. Turkmenbashi (Caspian)
  remains labelled inland-but-unsupported: the Caspian is isolated
  from the sea network, so its leg is approximated with a UI note. Ship dimensions
  are not in the MRV data, so no ship is blocked from an inland leg;
  the estimate notes that real access depends on size/draft/locks.

## Planned refresh (not done yet)

- CO₂/nm by ship type × size band (median and spread) as a fallback for
  ships not in MRV, keeping named-ship lookup where MRV covers the ship.
- Ports replaced/extended with the World Port Index (NGA Pub 150, public
  download): https://msi.nga.mil/Publications/WPI
- Every refreshed file gets its source, year, scope and licence recorded
  here, and the UI shows the method, data vintage and an uncertainty range
  next to every estimate.

## Rules for using this data in the app

1. Never present an annual-average kg/nm estimate as a precise voyage figure.
2. Always show the method and data vintage alongside a result.
3. Mark inference as inference (as above) — do not invent provenance.
