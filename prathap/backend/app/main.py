"""FastAPI surface — thin routers over graph, matcher, import and evaluation packages."""

from time import perf_counter
from collections.abc import Callable
from fastapi import APIRouter, FastAPI, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from .config import settings
from .models import MatchRequest, EvaluationRequest, CoverageRequest
from .graph import load_region
from .matcher import build_candidates, match
from .match_results import MatchResultAssembler
from .evaluation import evaluate
from .importers import parse_csv_bytes, parse_gpx_bytes
from .scenarios import scenario_data, get as scenario_get

app = FastAPI(title=settings.api.title, version=settings.api.version)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.api.cors_origins),
    allow_methods=["*"],
    allow_headers=["*"],
)

router = APIRouter(prefix=settings.api.prefix)
result_assembler = MatchResultAssembler()


@app.get(settings.api.health_path)
def health():
    return {
        "status": "ok",
        "regions": list(settings.regions),
        "offline": True,
        "default_algorithm": settings.default_algorithm,
    }


@router.get("/regions")
def regions():
    return [
        {"id": name, "status": "bundled-osm"}
        for name in settings.regions
        if (settings.data_dir / f"{name}.graphml").exists()
    ]


@router.get("/regions/{region}/geometry")
def region_geometry(region: str):
    try:
        graph = load_region(region)
    except FileNotFoundError as exc:
        raise HTTPException(404, "Region unavailable locally") from exc
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"id": edge.id},
                "geometry": {
                    "type": "LineString",
                    "coordinates": [[lon, lat] for lat, lon in edge.geometry],
                },
            }
            for edge in graph.edges
        ],
    }


@router.post("/coverage")
def coverage(request: CoverageRequest):
    """Report observations that have no nearby pedestrian candidate before matching."""
    try:
        graph = load_region(request.region)
    except FileNotFoundError as exc:
        raise HTTPException(404, "Region unavailable locally") from exc
    outside = [o.id for o in request.observations if not build_candidates(graph, o)]
    total = len(request.observations)
    inside = total - len(outside)
    return {
        "region": request.region,
        "total_observations": total,
        "within_network_count": inside,
        "outside_network_count": len(outside),
        "coverage_percent": round(100 * inside / total, 2),
        "outside_observation_ids": outside,
        "warning": (
            f"{len(outside)} observation(s) have no pedestrian candidate in {request.region}; "
            "choose another region or expect unmatched results."
            if outside
            else None
        ),
    }


@router.get("/scenarios")
def scenarios():
    return [
        {
            "id": item["id"],
            "label": item["label"],
            "synthetic": True,
            "region": item["region"],
        }
        for item in scenario_data()
    ]


@router.get("/scenarios/{scenario_id}")
def scenario(scenario_id: str):
    result = scenario_get(scenario_id)
    if not result:
        raise HTTPException(404, "Unknown scenario")
    return result


@router.post("/evaluate")
def api_evaluate(request: EvaluationRequest):
    try:
        graph = load_region(request.region)
    except FileNotFoundError as exc:
        raise HTTPException(404, "Region unavailable locally") from exc
    try:
        return evaluate(
            graph,
            request.observations,
            [(point.latitude, point.longitude) for point in request.reference_points],
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


async def _import_upload(
    file: UploadFile,
    file_format: str,
    parser: Callable[[bytes], list],
):
    if file_format not in settings.uploads.allowed_extensions:
        raise HTTPException(500, f"Upload format is not configured: {file_format}")
    if not (file.filename or "").lower().endswith(f".{file_format}"):
        raise HTTPException(415, f"Expected a .{file_format} file")
    raw = await file.read()
    if len(raw) > settings.uploads.max_bytes:
        raise HTTPException(413, "Upload exceeds configured size limit")
    observations = parser(raw)
    return {
        "format": file_format,
        "source_filename": file.filename,
        "observations": [
            observation.model_dump(mode="json") for observation in observations
        ],
    }


@router.post("/import/csv")
async def import_csv(file: UploadFile = File(...)):
    return await _import_upload(file, "csv", parse_csv_bytes)


@router.post("/import/gpx")
async def import_gpx(file: UploadFile = File(...)):
    return await _import_upload(file, "gpx", parse_gpx_bytes)


@router.post("/match")
def api_match(request: MatchRequest):
    try:
        graph = load_region(request.region)
    except FileNotFoundError as exc:
        raise HTTPException(404, "Region unavailable locally") from exc
    started = perf_counter()
    choices, layers = match(graph, request.observations, request.algorithm)
    return result_assembler.build(
        graph, request, choices, layers, (perf_counter() - started) * 1000
    )


app.include_router(router)
