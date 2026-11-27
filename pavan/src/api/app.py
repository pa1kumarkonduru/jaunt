"""FastAPI Application: REST API endpoints and static web UI hosting for Jaunt Navigation."""

from __future__ import annotations

import json
import logging
import re
import threading
from functools import lru_cache
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from src.api.dependencies import get_orchestrator
from src.api.models import (
    CompareRequest,
    CompareResponse,
    GeocodeItemModel,
    RouteRequest,
    RouteResponse,
    ScenarioModel,
)
from src.common.config import settings
from src.common.log_context import route_request_id
from src.common.types import Coordinate, RouteOptions, RoutingMode
from src.engine.errors import RouteUnavailableError, SnapError
from src.engine.geocoding import GeocodingService, GeocodingUnavailableError
from src.engine.orchestrator import RoutingOrchestrator
from src.engine.place_search import PlaceSearchIndex

PROJECT_ROOT = Path(__file__).resolve().parents[2]
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger("jaunt_api")

geocoding_service = GeocodingService()
_PLACE_INDEX_LOCK = threading.Lock()


@lru_cache(maxsize=2)
def _place_index_for_graph(graph: Any) -> PlaceSearchIndex:
    return PlaceSearchIndex.from_graph(graph)


def _local_places(
    orchestrator: RoutingOrchestrator, query: str
) -> list[dict[str, Any]]:
    with _PLACE_INDEX_LOCK:
        index = _place_index_for_graph(orchestrator.graph)
    return index.search(query, limit=5)


app = FastAPI(
    title="Jaunt — Elevation-Aware Pedestrian Navigation API",
    description="Intelligent pedestrian routing with vertical structure awareness, elevation profiles, and 3D navigation cues.",
    version="1.0.0",
)

# Enable CORS for local development and web dashboard
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def log_routing_request(request: Request, call_next):
    """Attach a correlation ID and log routing HTTP status, including validation failures."""
    if request.url.path not in {"/api/route", "/api/compare"}:
        return await call_next(request)

    supplied_id = request.headers.get("x-request-id", "")
    request_id = (
        supplied_id
        if re.fullmatch(r"[A-Za-z0-9._-]{1,64}", supplied_id)
        else uuid4().hex[:12]
    )
    token = route_request_id.set(request_id)
    logger.info(
        "route_trace id=%s stage=http_received method=%s path=%s",
        request_id,
        request.method,
        request.url.path,
    )
    try:
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "route_trace id=%s stage=http_completed path=%s status=%d",
            request_id,
            request.url.path,
            response.status_code,
        )
        return response
    except Exception:
        logger.exception(
            "route_trace id=%s stage=http_exception path=%s",
            request_id,
            request.url.path,
        )
        raise
    finally:
        route_request_id.reset(token)


def _format_coordinate(coord: Coordinate) -> str:
    """Format route coordinates consistently for diagnostic logs."""
    elevation = f",ele={coord.ele:.1f}" if coord.ele is not None else ""
    return f"({coord.lat:.6f},{coord.lon:.6f}{elevation})"


def _safe_route_request_summary(body: Any) -> dict[str, Any]:
    """Select non-secret route request fields for schema-error diagnostics."""
    if not isinstance(body, dict):
        return {"body_type": type(body).__name__}

    summary: dict[str, Any] = {}
    for endpoint in ("origin", "destination"):
        value = body.get(endpoint)
        if isinstance(value, dict):
            summary[endpoint] = {
                key: value[key]
                for key in ("lat", "lon", "ele")
                if key in value
                and isinstance(value[key], (int, float, str, type(None)))
            }
        elif endpoint in body:
            summary[endpoint] = f"<{type(value).__name__}>"

    allowed_fields = (
        "mode",
        "prefer_elevated",
        "accessible",
        "avoid_elevated",
        "origin_layer",
        "destination_layer",
        "origin_surface",
        "destination_surface",
    )
    for key in allowed_fields:
        if key in body:
            value = body[key]
            summary[key] = value[:120] if isinstance(value, str) else value
    return summary


@app.exception_handler(RequestValidationError)
async def log_route_validation_error(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Log safe API fields and field-level details for invalid routing requests."""
    if request.url.path in {"/api/route", "/api/compare"}:
        safe_errors = [
            {
                "field": ".".join(str(part) for part in error.get("loc", ())),
                "type": error.get("type"),
                "message": error.get("msg"),
            }
            for error in exc.errors()
        ]
        logger.warning(
            "route_trace id=%s stage=schema_rejected method=%s path=%s status=422 errors=%s request=%s",
            route_request_id.get(),
            request.method,
            request.url.path,
            safe_errors,
            _safe_route_request_summary(exc.body),
        )
        # Never echo request input: model-level errors can include the entire
        # payload, including a caller's optional routing API key.
        return JSONResponse(
            status_code=422,
            content={
                "detail": [
                    {
                        "loc": list(error.get("loc", ())),
                        "type": error.get("type"),
                        "msg": error.get("msg"),
                    }
                    for error in exc.errors()
                ]
            },
        )
    return await request_validation_exception_handler(request, exc)


@app.get("/health", tags=["System"])
def health_check(
    orchestrator: RoutingOrchestrator = Depends(get_orchestrator),
) -> dict[str, Any]:
    """Health check endpoint returning graph statistics and loaded corridors."""
    return {
        "status": "healthy",
        "service": "jaunt-pedestrian-navigation",
        "version": "1.0.0",
        "graph": {
            "node_count": orchestrator.graph.number_of_nodes(),
            "edge_count": orchestrator.graph.number_of_edges(),
        },
        "corridors": [
            "High Line (Manhattan)",
            "Brooklyn Bridge (Manhattan - Brooklyn)",
        ],
    }


@app.get("/api/config", tags=["Configuration"])
def get_config() -> dict[str, Any]:
    """Return runtime configuration for map tiles, live OSM endpoints, and API parameters."""
    return {
        "map_tile_url": settings.map_tile_url,
        "map_tile_attribution": settings.map_tile_attribution,
        "map_dark_tile_url": settings.map_dark_tile_url,
        "map_dark_tile_attribution": settings.map_dark_tile_attribution,
        "osm_api_base_url": settings.osm_api_base_url,
        "enable_live_osm_fetch": settings.enable_live_osm_fetch,
        "osm_api_key_required": False,
        "has_ors_key": bool(settings.ors_api_key and settings.ors_api_key.strip()),
        "ors_base_url": settings.ors_base_url,
        "geocoding_api_url": settings.geocoding_api_url,
        "notice": "All basemap tiles and OSM data endpoints require zero API keys. ORS key is optional.",
    }


@app.get("/api/surfaces", tags=["Routing"])
def get_available_surfaces(
    orchestrator: RoutingOrchestrator = Depends(get_orchestrator),
) -> list[dict[str, Any]]:
    """List named surfaces present in the currently loaded walking graph."""
    return [
        {
            "id": surface,
            "label": surface.replace("_", " ").title(),
            "node_count": len(keys),
        }
        for surface, keys in sorted(orchestrator.snapper.surface_keys.items())
        if surface != "other" and keys
    ]


@app.get("/api/surfaces/nearby", tags=["Routing"])
def get_nearby_surfaces(
    lat: float = Query(..., ge=-90.0, le=90.0),
    lon: float = Query(..., ge=-180.0, le=180.0),
    accessible: bool = False,
    orchestrator: RoutingOrchestrator = Depends(get_orchestrator),
) -> dict[str, Any]:
    """Report which graph surfaces are within snap range for one endpoint."""
    return {
        "max_snap_distance_meters": orchestrator.snapper.max_snap_distance_meters,
        "surfaces": orchestrator.snapper.nearby_surfaces(
            Coordinate(lat=lat, lon=lon),
            accessible_only=accessible,
        ),
    }


@app.get("/api/geocode", response_model=list[GeocodeItemModel], tags=["Geocoding"])
def geocode_address(
    q: str = Query(..., max_length=300),
    orchestrator: RoutingOrchestrator = Depends(get_orchestrator),
) -> list[dict[str, Any]]:
    """Explicit search: local OSM matches first, then an optional online search."""
    if not q or len(q.strip()) < 2:
        return []
    local = _local_places(orchestrator, q)
    if local:
        return local
    try:
        return geocoding_service.search(q.strip(), limit=5)
    except GeocodingUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/api/places", response_model=list[GeocodeItemModel], tags=["Geocoding"])
def suggest_local_places(
    q: str = Query(..., max_length=300),
    orchestrator: RoutingOrchestrator = Depends(get_orchestrator),
) -> list[dict[str, Any]]:
    """Local-only typeahead; this endpoint never calls a public geocoder."""
    return _local_places(orchestrator, q)


@app.get("/api/scenarios", response_model=list[ScenarioModel], tags=["Scenarios"])
def get_scenarios() -> list[dict[str, Any]]:
    """Retrieve pre-defined evaluation scenarios for testing and demonstration."""
    scenarios_path = PROJECT_ROOT / "data/scenarios.json"
    if not scenarios_path.exists():
        raise HTTPException(
            status_code=404, detail="Scenarios definition file not found."
        )
    with open(scenarios_path, "r", encoding="utf-8") as f:
        return json.load(f)


@app.post("/api/route", response_model=RouteResponse, tags=["Routing"])
def calculate_route(
    request: RouteRequest,
    orchestrator: RoutingOrchestrator = Depends(get_orchestrator),
) -> dict[str, Any]:
    """
    Calculate a pedestrian walking route given an origin, destination, and mode.
    Modes:
    - 'standard_2d': Baseline planar routing (ground-height approximation, planar cues)
    - 'elevation_aware': 3D routing (layer isolation, deck elevation, classified segments, 3D cues)
    """
    origin = Coordinate(
        lat=request.origin.lat, lon=request.origin.lon, ele=request.origin.ele
    )
    destination = Coordinate(
        lat=request.destination.lat,
        lon=request.destination.lon,
        ele=request.destination.ele,
    )
    mode = RoutingMode(request.mode)
    options = RouteOptions(
        prefer_elevated=request.prefer_elevated,
        accessible=request.accessible,
        avoid_elevated=request.avoid_elevated,
        origin_layer=request.origin_layer,
        destination_layer=request.destination_layer,
        origin_surface=request.origin_surface,
        destination_surface=request.destination_surface,
    )
    request_id = route_request_id.get()
    logger.info(
        "route_trace id=%s stage=route_validated mode=%s origin=%s destination=%s "
        "origin_surface=%s destination_surface=%s origin_layer=%s destination_layer=%s "
        "accessible=%s prefer_elevated=%s ors_key_supplied=%s",
        request_id,
        mode.value,
        _format_coordinate(origin),
        _format_coordinate(destination),
        request.origin_surface or "auto",
        request.destination_surface or "auto",
        request.origin_layer if request.origin_layer is not None else "auto",
        request.destination_layer if request.destination_layer is not None else "auto",
        request.accessible,
        request.prefer_elevated,
        bool(request.ors_api_key),
    )
    try:
        result = orchestrator.route(
            origin,
            destination,
            mode=mode,
            options=options,
            ors_api_key=request.ors_api_key,
        )
    except SnapError as exc:
        logger.warning(
            "route_trace id=%s stage=route_rejected status=422 reason=%s",
            request_id,
            exc,
        )
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RouteUnavailableError as exc:
        logger.warning(
            "route_trace id=%s stage=route_unavailable status=503 reason=%s",
            request_id,
            exc,
        )
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception:
        logger.exception("route_trace id=%s stage=route_crashed", request_id)
        raise
    logger.info(
        "route_trace id=%s stage=route_completed engine=%s distance_m=%.1f duration_s=%.1f "
        "ascent_m=%.1f descent_m=%.1f segments=%d steps=%d bridges=%d",
        request_id,
        result.engine_used,
        result.distance_meters,
        result.duration_seconds,
        result.total_ascent_meters,
        result.total_descent_meters,
        len(result.segments),
        result.no_of_steps,
        result.no_of_bridges,
    )
    return result.to_dict()


@app.post("/api/compare", response_model=CompareResponse, tags=["Routing"])
def compare_routes(
    request: CompareRequest,
    orchestrator: RoutingOrchestrator = Depends(get_orchestrator),
) -> dict[str, Any]:
    """
    Simultaneously compute both standard 2D and elevation-aware routes,
    returning detailed comparative metrics, elevation profile divergence, and navigation cues.
    """
    origin = Coordinate(
        lat=request.origin.lat, lon=request.origin.lon, ele=request.origin.ele
    )
    destination = Coordinate(
        lat=request.destination.lat,
        lon=request.destination.lon,
        ele=request.destination.ele,
    )
    options = RouteOptions(
        prefer_elevated=request.prefer_elevated,
        accessible=request.accessible,
        avoid_elevated=request.avoid_elevated,
        origin_layer=request.origin_layer,
        destination_layer=request.destination_layer,
        origin_surface=request.origin_surface,
        destination_surface=request.destination_surface,
    )
    request_id = route_request_id.get()
    logger.info(
        "route_trace id=%s stage=compare_validated origin=%s destination=%s "
        "origin_surface=%s destination_surface=%s origin_layer=%s destination_layer=%s "
        "accessible=%s prefer_elevated=%s",
        request_id,
        _format_coordinate(origin),
        _format_coordinate(destination),
        request.origin_surface or "auto",
        request.destination_surface or "auto",
        request.origin_layer if request.origin_layer is not None else "auto",
        request.destination_layer if request.destination_layer is not None else "auto",
        request.accessible,
        request.prefer_elevated,
    )
    try:
        baseline_options = None
        if request.baseline_options is not None:
            baseline_options = RouteOptions(
                accessible=request.accessible,
                prefer_elevated=request.prefer_elevated,
                **request.baseline_options.model_dump(),
            )
        result = orchestrator.compare(
            origin, destination, options=options, baseline_options=baseline_options
        )
    except SnapError as exc:
        logger.warning(
            "route_trace id=%s stage=compare_rejected status=422 reason=%s",
            request_id,
            exc,
        )
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RouteUnavailableError as exc:
        logger.warning(
            "route_trace id=%s stage=compare_unavailable status=503 reason=%s",
            request_id,
            exc,
        )
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception:
        logger.exception("route_trace id=%s stage=compare_crashed", request_id)
        raise
    logger.info(
        "route_trace id=%s stage=compare_completed standard_2d_m=%.1f elevation_aware_m=%.1f "
        "ascent_difference_m=%.1f stairs=%d summary=%s",
        request_id,
        result["standard_2d"]["distance_meters"],
        result["elevation_aware"]["distance_meters"],
        result["comparison_metrics"]["ascent_diff_meters"],
        result["comparison_metrics"]["stairs_count_elevation_aware"],
        result["comparison_metrics"]["summary"],
    )
    return result


# Mount static assets directory
web_dir = PROJECT_ROOT / "src/web"
app.mount("/static", StaticFiles(directory=str(web_dir)), name="static")


@app.get("/", include_in_schema=False)
def serve_index() -> FileResponse:
    """Serve visual comparison web interface."""
    index_file = web_dir / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return {"message": "Jaunt API is running. UI assets loading."}
