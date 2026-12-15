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

app.include_router(router.api_boat_list)
app.include_router(router.api_port_list)
app.include_router(router.api_route_calc)


@app.get("/health")
async def health():
    return {"status": "ok"}
