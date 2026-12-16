"""BOATCO2 backend: FastAPI application."""

import os
import sys
import time

# Cold-start diagnostics: how long importing this app (FastAPI + routers,
# but NOT searoute, which is lazy) took. Surfaced by /api/health?verbose=1.
_IMPORT_START = time.perf_counter()

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .routers import router

app = FastAPI(
    title="BOATCO2 API",
    description=(
        "Estimates ship-voyage CO2 from a schematic sea route and the ship's "
        "annual-average CO2 per nautical mile. Estimates are indicative only; "
        "see DATA.md in the repository."
    ),
)

# Comma-separated list, e.g. BOATCO2_CORS_ORIGINS="https://example.com,https://www.example.com"
_cors_origins = [
    origin.strip()
    for origin in os.environ.get("BOATCO2_CORS_ORIGINS", "http://localhost:4200").split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for _router in (router.api_boat_list, router.api_port_list, router.api_route_calc):
    app.include_router(_router)
    # On Vercel the frontend calls same-origin /api/* and the rewrite to this
    # service preserves the /api prefix, so mount the same routes there too.
    app.include_router(_router, prefix="/api")

_APP_IMPORT_SECONDS = time.perf_counter() - _IMPORT_START


@app.get("/health")
@app.get("/api/health")
async def health(verbose: bool = False):
    """Liveness check. ``?verbose=1`` adds cold-start timing diagnostics.

    Verbose only reports state; it deliberately does not import searoute
    or load datasets, so it stays cheap on a cold instance and shows
    whether the first route calculation has paid the lazy import yet.
    """
    if not verbose:
        return {"status": "ok"}
    # Look the module up instead of importing it, so health can never
    # pull searoute (or anything else) in as a side effect.
    searoutes = sys.modules.get("app.services.searoutes")
    searoute_seconds = (
        searoutes.searoute_import_seconds() if searoutes is not None else None)
    return {
        "status": "ok",
        "app_import_seconds": round(_APP_IMPORT_SECONDS, 3),
        "uptime_seconds": round(time.perf_counter() - _IMPORT_START, 3),
        "searoute_imported": "searoute" in sys.modules,
        "searoute_import_seconds": (
            round(searoute_seconds, 3) if searoute_seconds is not None
            else None),
    }


@app.get("/warm")
@app.get("/api/warm")
async def warm():
    """Pre-warm: pay the lazy searoute import in the background.

    The frontend fires this on page load so the cold-start cost happens
    while the user picks a ship, not after pressing Estimate.
    """
    from .services import searoutes

    searoutes._load_searoute()
    return {"status": "warm"}
