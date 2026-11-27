# JAUNT — reliable pedestrian map matching under noisy GPS

**Status:** working prototype · **Runtime:** Docker Compose · **Default algorithm:** `nearest` · **Also:** HMM/Viterbi, uncertainty-aware HMM · **Data:** bounded OpenStreetMap pedestrian networks

JAUNT turns a noisy, timestamped pedestrian GPS trace into a path constrained to a local OpenStreetMap walking network. It is designed for inspection and evaluation: the dashboard shows raw GPS, matched geometry, uncertainty, and—when an independently defined intended route is supplied—route progress and backtracking.

## What is included

- Offline GraphML pedestrian graphs for Lower Manhattan, Singapore CBD/Raffles Place, and a bounded Ang Mo Kio area.
- Three matching modes: **nearest (default)**, HMM/Viterbi baseline (forced match), and uncertainty-aware HMM (may abstain).
- Geometry-aware candidates, directed network transitions, partial-edge distance handling, and segmented reconstruction that never bridges disconnected/unmatched states.
- CSV and GPX import with validation and a 5 MiB upload limit.
- A Leaflet dashboard with deterministic OSM-backed scenarios (Singapore CBD catalog plus a Manhattan Pearl Street parallel-jump case) and real GPX upload.
- Intended-route progress, jitter suppression, genuine backtracking, off-route semantics, and heuristic confidence reporting.
- Annotated AMK real-world evaluation package with route-distance, path-proxy edge metrics, and turn/end event notes.

## Quick start

```sh
docker compose up --build
```

Open:

- Dashboard: `http://localhost:5173`
- API/OpenAPI: `http://localhost:8000/docs`
- Health: `http://localhost:8000/health` (reports `default_algorithm: nearest`)

The stack starts with all required geographic data bundled locally. No online map tiles are required: disabling **Online map tiles** renders the local OSM pedestrian-network overlay.

### Local (without Docker)

```sh
python3 -m venv .venv && .venv/bin/pip install -r backend/requirements.txt
JAUNT_DATA_DIR="$PWD/data" PYTHONPATH=backend .venv/bin/uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000
# separate terminal:
cd frontend && npm install && npm run dev
```

## Verify the build

```sh
PYTHONPATH=backend .venv/bin/python -m pytest backend/tests -q
.venv/bin/python scripts/verify_datasets.py
cd frontend && npm run build
# with API listening on :8000
.venv/bin/python scripts/api_smoke.py
```

## API example

Omit `algorithm` to use the default (`nearest`):

```sh
curl -X POST http://localhost:8000/api/match \
  -H 'content-type: application/json' \
  -d '{
    "region": "singapore-cbd",
    "observations": [
      {"id":"a","latitude":1.2840,"longitude":103.8520,"timestamp":"2026-11-24T09:00:00Z","accuracy_m":15},
      {"id":"b","latitude":1.2842,"longitude":103.8521,"timestamp":"2026-11-24T09:00:20Z","accuracy_m":15}
    ],
    "intended_route": [
      {"latitude":1.28400,"longitude":103.85200},
      {"latitude":1.28448,"longitude":103.85216}
    ]
  }'
```

`intended_route` is an optional polyline ordered from start to destination. With it, the API returns estimated progress and remaining distance when the latest observation supports an estimate. A signal gap or off-route observation clears `route_progress.current` until progress resumes.

## Dashboard walkthrough

1. Choose a built-in synthetic scenario and click **Load scenario**.
2. Compare **nearest** (default), **hmm_uncertain**, and baseline **hmm**.
3. Click **Run matching** to compare the red raw trace, dashed blue intended route, and teal matched path. Inspect the **Route progress** panel for remaining distance and detected backtracking.
4. For real data, choose **Upload GPX / CSV**. The dashboard selects a bundled region based on coverage. To calculate progress, use **Attach intended route** and choose a GeoJSON `LineString` or a `Feature` containing one. GeoJSON coordinates use `[longitude, latitude]` order.
5. Turn off **Online map tiles** to inspect the bundled offline graph overlay.

The complete reviewer flow is in [docs/DEMO_CHECKLIST.md](docs/DEMO_CHECKLIST.md). Demo recording: [submission/after-walkthrough.webm](submission/after-walkthrough.webm).

## Honest validation status

| Recording | What it supports |
|---|---|
| `data/real/2026-11-24-ang-mo-kio-walk.gpx` | Import, coverage, abstention, visualisation — **no** accuracy claim |
| `data/real/2026-11-25-amk-counterclockwise-partial.gpx` + annotated reference | Route-distance + path-proxy `correctly_matched_percent` + turn/end events |

On the annotated AMK trace, baseline HMM does **not** improve route-distance vs nearest. Path-proxy edge labels (densify+nearest of the annotated reference only) are reported honestly and are not surveyed street-section IDs. Default remains `nearest`. Details: [docs/EVALUATION.md](docs/EVALUATION.md).

## Git / GitHub handoff

Published at: https://github.com/prathap-sg-code/Gps-Map-Matching

```sh
git clone https://github.com/prathap-sg-code/Gps-Map-Matching.git
cd Gps-Map-Matching
docker compose up --build
```

## Repository layout

```text
backend/       FastAPI API (config, graph, matcher, evaluation, importers)
frontend/      React/Leaflet dashboard
data/          Bundled OSM GraphML, checksums, scenarios, real GPX + eval
docs/          Research, architecture, decisions, evaluation, demo, audit
plans/         Architectural and implementation plans
scripts/       Dataset acquisition, integrity, evaluation, API smoke
submission/    Reviewer checklist, verification summary, demo recording
```

## Evidence and documentation

| Document | Purpose |
|---|---|
| [Engineering write-up](docs/ENGINEERING_WRITEUP.md) | Problem, research, architecture, validation, production perspective |
| [Architecture](docs/ARCHITECTURE.md) | Module boundaries and data flow |
| [Decisions](docs/DECISIONS.md) | Default algorithm and labelling policy |
| [Evaluation](docs/EVALUATION.md) | Methodology and real annotated metrics |
| [Failure analysis](docs/FAILURE_ANALYSIS.md) | Defects and honest HMM limitation |
| [Demo checklist](docs/DEMO_CHECKLIST.md) | Reviewer walkthrough |
| [Submission package](submission/README.md) | Handoff checklist + checksums |
