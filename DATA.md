# BOATCO2 data — provenance and limits

This file records what is known about the datasets in `backend/data/`, what is
inferred, and what is still unknown. It exists so that nobody — including us —
presents these numbers as more precise or more current than they are.

**Status key:** *evidenced* = directly visible in the repo or a cited source.
*Inference* = a reasoned conclusion from evidence, not confirmed. *Unknown* =
not recorded anywhere we have found.

## `boat_co2_data_list.csv` — ships (11,614 rows) — evidenced

Columns: `imo`, `name`, `ship_type`, `fuel_kg_per_nm_consumption`,
`c02_kg_per_nm_emissions` (note the `c02` spelling with a zero — kept for now
to avoid breaking anything that reads it).

- Ship-type labels ("Ro-pax ship", "Container/ro-ro cargo ship",
  "Refrigerated cargo carrier", …) are the EU MRV / THETIS-MRV categories, and
  the two indicator columns match the MRV-style indicators "annual average
  fuel consumption per distance [kg/n mile]" and "annual average CO₂
  emissions per distance [kg CO₂/n mile]". — *evidenced*
- A public OECD/ITF AIS project notebook contains the same ships in the same
  order (IMO 5383304 ASTORIA, 6417097 MARCO POLO, 6511128 RED STAR 1, …) with
  the same indicator columns, built from AIS input tables for 2019/2020 merged
  with ship-registry data:
  https://gitlab.algobank.oecd.org/Yuri.KIM/ais/-/blob/a79384aa7713ac6eea8f8e02413d2b7866956699/guideline/Guideline-monthly21.ipynb
  — *evidenced*
- **Inference:** this file most likely derives from an EU-MRV-based and/or
  OECD-ITF AIS-derived per-ship dataset from around 2019–2021, supplied during
  the original master's dissertation. The values differ slightly from the
  OECD notebook (ASTORIA: 139.07 kg fuel/nm here vs 157.56 there), so it is a
  different year or aggregation. The exact source, year and reuse licence are
  **unknown** and must be confirmed before the raw file is redistributed
  beyond this repository.
- Accuracy limits (*evidenced* by the indicator definition): kg/nm is an
  annual average over all voyages, speeds, loads and weather. It is not a
  per-voyage measurement, and the fleet has changed since the data was
  compiled.

## `ports_data.csv` — ports (1,466 rows) — evidenced

Columns: `PORT`, `COUNTRY`, `ISEU`, `LOCODE`, `LAT`, `LON`, `PORT_CALL count`.
Some rows have missing coordinates (`NA`) and are filtered out by the API.

- **Inference:** the LOCODE + ISEU flag + port-call counts look like an
  EMSA/Eurostat-style port-call dataset. Exact source and year: **unknown**.

## `cluster_coordinates.csv` (6,881 rows) and `network.csv` (26,755 rows)

- *Evidenced:* a global grid of nodes (2.5° longitude steps, port coordinates
  appended at the end) and edges with a `count` and `distance`. No current
  code reads either file.
- **Inference:** these are remnants of the original dissertation algorithm —
  the ocean divided into grid "clusters", edges weighted by how often ships
  sailed them (presumably from AIS traffic), with a shortest-path search
  producing a realistic shipping-lane route. Current routing instead uses the
  `searoute` library (Eurostat SeaRoute/MARNET-derived network; see
  https://pypi.org/project/searoute/).
- Decision pending: archive these as dissertation artefacts with an
  explanation, or revive them as an alternative traffic-weighted routing
  mode. Do not delete them silently.

## Planned refresh (not done yet)

- Emission factors rebuilt from the latest public EU MRV / THETIS-MRV export
  (EMSA): CO₂/nm by ship type × size band, median and spread, keeping
  named-ship lookup where MRV covers the ship. Reuse licence to verify first.
- Ports replaced/extended with the World Port Index (NGA Pub 150, public
  download): https://msi.nga.mil/Publications/WPI
- Every refreshed file gets its source, year, scope and licence recorded
  here, and the UI shows the method, data vintage and an uncertainty range
  next to every estimate.

## Rules for using this data in the app

1. Never present an annual-average kg/nm estimate as a precise voyage figure.
2. Always show the method and data vintage alongside a result.
3. Mark inference as inference (as above) — do not invent provenance.
