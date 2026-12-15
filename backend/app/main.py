"""BOATCO2 backend: FastAPI application."""

import os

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


@app.get("/health")
@app.get("/api/health")
async def health():
    return {"status": "ok"}
