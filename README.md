# BOATCO2

A public estimator for the CO₂ emissions of a ship voyage: pick a ship, pick an
origin and destination port, and BOATCO2 draws an approximate sea route on a map
and estimates the fuel burned and CO₂ emitted on that route.

BOATCO2 began as a master's dissertation project (originally an R Shiny app)
and is being rebuilt as a Python (FastAPI) backend with an Angular + Leaflet
frontend.

## How the estimate works

```
CO₂ for a voyage ≈ route distance (nautical miles) × ship's CO₂ per nautical mile (kg/nm)
```

- **Route distance** comes from the open-source
  [`searoute`](https://pypi.org/project/searoute/) library, which finds a
  shortest sea route over a maritime network derived from Eurostat's
  SeaRoute/MARNET data, post-processed so segments that would cut across
  land are detoured over water (Natural Earth land mask; see DATA.md).
  It is a schematic shipping-lane route, not a navigational route.
- **CO₂ per nautical mile** is a per-ship *annual average* from the dataset in
  `backend/data/` (see [DATA.md](DATA.md) for provenance and limits).

## Honest caveats — please read

This is an **estimator, not a measurement**:

- A ship's kg CO₂/nm is an annual average across all its voyages, speeds,
  loads and weather. Applying it to one specific route gives an indicative
  figure, not that voyage's actual emissions. Speed alone changes fuel burn
  roughly with the cube of speed, and this model does not account for speed,
  load, draught, currents, weather or time in port.
- The ship dataset is several years old (see DATA.md). Ships have been
  renamed, scrapped or re-engined since, and newer ships are missing.
- Treat results as order-of-magnitude comparisons between ships and routes,
  not as auditable emissions figures.

## Running locally

Backend (Python 3.12):

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt uvicorn
uvicorn app.main:app --reload --port 8000
```

Frontend (Node 20+):

```bash
cd frontend
npm ci
npm start          # http://localhost:4200
```

The frontend talks to `http://localhost:8000` by default; set the API base URL
in `frontend/src/environments/environment.ts` for other deployments. The
backend allows CORS from `http://localhost:4200` by default; set
`BOATCO2_CORS_ORIGINS` (comma-separated) to change it.

A dev-only Docker setup also exists (`docker-compose.dev.yml`); it is pinned
to `linux/arm64/v8` and runs development servers, so it is not a production
deployment.

## Project layout

- `backend/` — FastAPI app (`app/main.py`, `app/routers/`, `app/services/`)
  and the CSV datasets in `backend/data/`.
- `frontend/` — Angular 18 app with a Leaflet/OpenStreetMap map.
- `DATA.md` — data provenance, vintage and known accuracy limits.

## Status

Work in progress. The ship/port browsing, route calculation and CO₂ estimate
are being wired together and the dataset is due a refresh from current
official sources (EU MRV/THETIS-MRV, World Port Index) with documented
provenance. See DATA.md for what is known and what is inferred about the
current data.

## Licence

GPL-3.0 (see [LICENSE](LICENSE)). Map tiles © OpenStreetMap contributors.
