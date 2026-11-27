# Phase-Wise Implementation Plan: Elevation-Aware Pedestrian Navigation Platform

> Historical planning document. Final decisions and corrections to the routing-engine/elevation research are in [the requirements review](../docs/requirements_review.md) and [engineering write-up](../docs/writeup.md).

**Project:** Jaunt — Experience-Driven Pedestrian Navigation Platform  
**Document:** Phase-Wise Implementation Roadmap & Technical Execution Plan (UV, SOLID & DRY Architecture)  
**Target File:** `plans/implementation_plan.md`  
**Date:** November 2026  

---

## 1. Architectural Principles & Engineering Standards

Before writing code, this implementation plan establishes strict software engineering guidelines to ensure code quality, maintainability, architectural rigor, and reproducibility:

### 1.1 Package Management & Environment via Astral `uv`
- **Zero Standard `venv` / Bare `pip` Usage:** All package management, project initialization, script execution, and testing will strictly utilize **Astral `uv`** (`uv 0.13+`), ensuring deterministic lockfiles, instant virtual environment isolation, and rapid execution.
- **Workflow:**
  - `pyproject.toml` as the single source of truth for dependencies and metadata.
  - `uv add <dependency>` to manage project and development dependencies.
  - `uv run <command>` (e.g., `uv run pytest`, `uv run uvicorn`, `uv run python scripts/...`) to execute all commands inside the UV-managed environment.
  - `uv lock` to generate a reproducible `uv.lock`.
  - In Docker: Utilize the official `ghcr.io/astral-sh/uv:latest` binary to install dependencies at high speed with frozen locks.

### 1.2 SOLID Object-Oriented Design Principles
The codebase will adhere strictly to SOLID principles:
- **S — Single Responsibility Principle (SRP):**
  Each class and module has one distinct reason to change:
  - `OSMDataIngestor`: Responsible solely for network fetching and raw caching of OSM geographic extracts.
  - `OSMFeatureExtractor`: Responsible solely for parsing raw OSM XML/JSON and extracting tagged nodes and ways.
  - `GraphTopologyBuilder`: Responsible solely for building the multi-layer topological graph (`MultiDiGraph`) and enforcing vertical connection isolation.
  - `ElevationSynthesizer`: Responsible solely for computing ground DEM heights and structural deck clearances.
  - `StratifiedSpatialSnapper`: Responsible solely for nearest-neighbor snapping with layer and vertical transition constraints.
  - `Standard2DRouter`: Baseline router simulating traditional planar 2D routing.
  - `ElevationAwareRouter`: 3D routing algorithm factoring in vertical transitions and layer continuity.
  - `SegmentClassifier`: Responsible solely for categorizing traversed edges into semantic segment types (`street`, `stairs`, `ramp`, `elevated-path`, `bridge`, `underpass`).
  - `CueGenerator`: Responsible solely for transforming geometric and vertical route events into natural language instructions.
  - `RoutingOrchestrator`: Coordinates snapping, routing, elevation interpolation, classification, and cue generation without holding algorithm-specific logic.

- **O — Open/Closed Principle (OCP):**
  Classes are open for extension but closed for modification.
  - All routing engines implement an abstract base class `BaseRouter(ABC)`:
    ```python
    class BaseRouter(ABC):
        @abstractmethod
        def calculate_route(
            self,
            origin: Coordinate,
            destination: Coordinate,
            options: RouteOptions
        ) -> RouteResult:
            """Calculate route between two coordinates."""
    ```
  - Additional routing profiles (e.g., `WheelchairAccessibleRouter`, `ScenicElevatedRouter`) or elevation models can be added by implementing new derived classes without modifying existing routing logic.

- **L — Liskov Substitution Principle (LSP):**
  - Any derived implementation of `BaseRouter` (`Standard2DRouter`, `ElevationAwareRouter`) can be swapped seamlessly by the `RoutingOrchestrator` or API endpoints without breaking expected behavior or altering response contracts.

- **I — Interface Segregation Principle (ISP):**
  - Fine-grained, role-specific interfaces (`Protocol` / `ABC`) rather than monolithic classes:
    - `ISpatialSnapper`: Methods for coordinate-to-node snapping.
    - `IElevationProvider`: Methods for coordinate and layer elevation queries.
    - `ISegmentClassifier`: Methods for edge classification.
    - `ICueGenerator`: Methods for cue generation.

- **D — Dependency Inversion Principle (DIP):**
  - High-level business logic (FastAPI endpoints, `RoutingOrchestrator`) depends on abstractions (`BaseRouter`, `IElevationProvider`), never on concrete low-level implementations.
  - Concrete dependencies are injected via class constructors and FastAPI's `Depends()` dependency injection container.

### 1.3 DRY (Don't Repeat Yourself) & Clean Code Standards
- **Centralized Common Domain (`src/common/`):**
  - `src/common/geo.py`: Pure, reusable geometric functions (Haversine distance calculation, bearing calculation, slope/gradient calculation).
  - `src/common/types.py`: Strongly typed Domain Enums (`RoutingMode`, `SegmentType`, `CueType`, `VerticalTransitionType`) and immutable Value Objects (`Coordinate`, `BoundingBox`).
  - `src/common/constants.py`: Elimination of magic numbers (e.g., High Line deck clearance `9.0` meters, Brooklyn Bridge clearance `40.5` meters, stair climbing effort penalty factors).
- **Strict Type Hinting:** Comprehensive type annotations across 100% of functions and methods (`int | None`, `list[T]`, `dict[str, Any]`, `tuple[float, float]`).
- **PEP 8 / Black / Flake8 Compliance:** Clean, well-documented code with Google/Sphinx style docstrings.
- **DRY Testing:** Shared pytest fixtures in `tests/conftest.py` providing mock graphs, test coordinates, and scenario configs without duplication across test files.

---

## 2. Implementation Roadmap (Phases 1 through 8)

```mermaid
flowchart TD
    P1["Phase 1: Environment (UV), OSM Data Ingestion & Common Domain"]
    P2["Phase 2: 3D Layer-Aware Graph Engine & Elevation Synthesis"]
    P3["Phase 3: Route Classification & 3D Navigation Cue Engine"]
    P4["Phase 4: FastAPI REST API & Benchmark Scenarios"]
    P5["Phase 5: Interactive Web Comparison UI (Leaflet + Chart.js)"]
    P6["Phase 6: Automated Verification & Failure Analysis"]
    P7["Phase 7: Docker Containerization (UV Multi-Stage)"]
    P8["Phase 8: Documentation, 2-Page Write-Up & Demo Walkthrough"]

    P1 --> P2
    P2 --> P3
    P3 --> P4
    P4 --> P5
    P5 --> P6
    P6 --> P7
    P7 --> P8
```

---

### Phase 1: Environment (UV), OSM Data Ingestion & Common Domain

#### Objectives
1. Initialize the project using Astral `uv` with a configured `pyproject.toml`.
2. Build the centralized `src/common/` domain layer (DRY geometric formulas, types, enums, constants).
3. Acquire genuine OSM pedestrian data extracts for the High Line and Brooklyn Bridge corridors.
4. Implement SRP-compliant OSM ingestor and parser modules.

#### Target Files & Directory Structure
```
Jaunt/
├── pyproject.toml                     # UV project specification
├── uv.lock                            # UV lockfile
├── scripts/
│   └── download_osm_data.py           # Ingestion script for real OSM data
├── data/
│   └── raw/
│       ├── high_line.json             # Authentic High Line OSM extract
│       └── brooklyn_bridge.json       # Authentic Brooklyn Bridge OSM extract
└── src/
    ├── __init__.py
    ├── common/
    │   ├── __init__.py
    │   ├── types.py                   # Enums (SegmentType, CueType, RoutingMode) & dataclasses
    │   ├── geo.py                     # DRY Haversine, bearing, and slope math
    │   └── constants.py               # Structural clearance & physical constants
    └── engine/
        ├── __init__.py
        ├── osm_ingestor.py            # Ingests raw OSM data (SRP)
        └── osm_parser.py              # Parses nodes, ways, and vertical tags (SRP)
```

#### Detailed Tasks
1. **Initialize UV Project:**
   ```bash
   uv init --lib
   uv add fastapi uvicorn pydantic networkx shapely scipy numpy httpx
   uv add --dev pytest pytest-asyncio
   ```
2. **Implement `src/common/` Domain (DRY Foundation):**
   - `src/common/types.py`:
     - `Coordinate`: `(lat: float, lon: float, ele: float | None = None)`
     - `SegmentType(str, Enum)`: `STREET`, `STAIRS`, `RAMP`, `ELEVATED_PATH`, `BRIDGE`, `UNDERPASS`
     - `CueType(str, Enum)`: `DEPART`, `ARRIVE`, `TURN`, `LEVEL_CHANGE_ASCENT`, `LEVEL_CHANGE_DESCENT`, `ELEVATED_CONTINUE`, `UNDERPASS`
     - `RoutingMode(str, Enum)`: `STANDARD_2D`, `ELEVATION_AWARE`
     - `RouteOptions`: `prefer_elevated: bool = True`, `accessible: bool = False`, `stair_penalty: float = 2.5`
   - `src/common/geo.py`:
     - `haversine_distance(c1: Coordinate, c2: Coordinate) -> float`: calculates 2D distance in meters.
     - `calculate_3d_distance(c1: Coordinate, c2: Coordinate) -> float`: calculates Euclidean 3D distance taking elevation into account.
     - `calculate_bearing(c1: Coordinate, c2: Coordinate) -> float`: compass bearing in degrees [0, 360).
     - `calculate_slope_percentage(c1: Coordinate, c2: Coordinate) -> float`: percentage grade.
   - `src/common/constants.py`:
     - `HIGHLINE_DECK_CLEARANCE_METERS = 9.0`
     - `BROOKLYN_BRIDGE_MAX_DECK_CLEARANCE_METERS = 40.5`
     - `BROOKLYN_BRIDGE_ANCHORAGE_ELEVATION_METERS = 15.0`
     - Bounding boxes for High Line and Brooklyn Bridge corridors.
3. **OSM Data Extraction & Ingestion (`scripts/download_osm_data.py` & `src/engine/osm_ingestor.py`):**
   - Query Overpass API with bounding boxes covering both corridors:
     - High Line: `[40.7350, -74.0150, 40.7580, -73.9980]`
     - Brooklyn Bridge: `[40.6980, -74.0080, 40.7160, -73.9880]`
   - Cache results offline in `data/raw/` to ensure 100% offline reproducibility.
4. **OSM Feature Extractor (`src/engine/osm_parser.py`):**
   - Extracts nodes: `id -> (lat, lon, tags)`.
   - Extracts ways: ordered node sequences with vertical tags (`layer`, `level`, `bridge`, `tunnel`, `highway=steps`, `footway=ramp`, `incline`).

#### Phase 1 Verification Checkpoint
- Run `uv run python scripts/download_osm_data.py`.
- Run unit test confirming OSM parser correctly extracts ways and nodes with vertical tags from cached files.

---

### Phase 2: 3D Layer-Aware Graph Engine & Elevation Modeling

#### Objectives
1. Build the layer-stratified 3D MultiDiGraph enforcing topological isolation across vertical strata (SRP/OCP).
2. Implement structural elevation synthesis (ground DEM + deck offsets).
3. Implement `BaseRouter` interface and both `Standard2DRouter` (baseline) and `ElevationAwareRouter` (LSP/DIP).

#### Target Files
```
src/engine/
├── interfaces.py              # BaseRouter, IElevationProvider, ISpatialSnapper (ISP/DIP)
├── graph_builder.py           # Layer-stratified MultiDiGraph builder (SRP)
├── elevation_model.py         # Ground + Structural Deck Synthesizer (SRP)
├── spatial_snapper.py         # Stratified nearest-neighbor mapper (SRP)
├── router_2d.py               # Standard2DRouter inheriting BaseRouter (LSP)
└── router_elevation.py        # ElevationAwareRouter inheriting BaseRouter (LSP)
```

#### Detailed Tasks
1. **Define Core Interfaces (`src/engine/interfaces.py`):**
   - `BaseRouter(ABC)`: abstract `calculate_route(origin, destination, options) -> RouteResult`.
   - `IElevationProvider(ABC)`: abstract `get_elevation(lat, lon, layer, tags) -> float`.
   - `ISpatialSnapper(ABC)`: abstract `snap_to_node(coord, preferred_layer) -> NodeKey`.
2. **Layer-Stratified Graph Construction (`src/engine/graph_builder.py`):**
   - Graph nodes are identified by a composite key `NodeKey = tuple[int, int]` (i.e. `(osm_node_id, layer)`).
   - Horizontal edges exist strictly within the same layer ($\text{layer}_u = \text{layer}_v$).
   - Vertical transit edges (`highway=steps`, `highway=elevator`, ramps) explicitly bridge layers:
     - E.g. Node `(node_A, layer=0)` connects to `(node_B, layer=1)` with attribute `is_vertical_transition=True`, `transition_type=SegmentType.STAIRS`.
   - **Crucial Rule:** Crossings where ways cross without sharing an explicit connection node or vertical tag are strictly non-intersecting.
3. **Elevation Model Synthesizer (`src/engine/elevation_model.py`):**
   - Implements `IElevationProvider`.
   - Computes ground elevation (using regional NYC baseline ~3m-15m ASL).
   - Computes structural elevations:
     - For High Line ways (`layer=1`): $\text{Elev}(p) = \text{Ground}(p) + 9.0\,\text{m}$.
     - For Brooklyn Bridge promenade (`bridge=yes`, `layer=2`): Computes catenary deck curve over the East River:
       $$z(x) = z_{\text{anchor}} + (z_{\text{tower}} - z_{\text{anchor}}) \cdot \sin^2\left(\frac{\pi x}{L}\right)$$
       reaching $40.5\,\text{m}$ clearance over the river.
     - For stairs and ramps: Computes smooth linear interpolation between lower and upper nodes.
4. **Stratified Spatial Snapper (`src/engine/spatial_snapper.py`):**
   - Implements `ISpatialSnapper` using `scipy.spatial.cKDTree`.
   - In elevation-aware mode: filters candidate nodes based on valid access points and target layer, preventing illegal mid-span vertical cross-snapping.
5. **Routers (`src/engine/router_2d.py` & `src/engine/router_elevation.py`):**
   - Both inherit from `BaseRouter` (LSP compliant).
   - `Standard2DRouter`: Collapses all layers into 2D planar space, allows illegal cross-layer snapping, and queries bare-earth ground elevation (showing 0m sea-level drop on the bridge).
   - `ElevationAwareRouter`: Enforces layer boundaries, uses A* with 3D edge weights, applies stair climbing penalties, and includes deck heights.

#### Phase 2 Verification Checkpoint
- Unit tests verify `Standard2DRouter` and `ElevationAwareRouter` can be called interchangeably via `BaseRouter`.
- Graph topology tests prove no edge exists between 10th Ave street and High Line deck except at verified stair/elevator nodes.
- Brooklyn Bridge elevation profile remains $\ge 15.0\,\text{m}$ throughout the river crossing.

---

### Phase 3: Route Classification & 3D Navigation Cue Engine

#### Objectives
1. Implement single-responsibility segment classification conforming to `ISegmentClassifier`.
2. Implement natural-language 3D navigation cue generation conforming to `ICueGenerator`.
3. Assemble the `RoutingOrchestrator` combining all components via Dependency Injection.

#### Target Files
```
src/engine/
├── segment_classifier.py      # ISegmentClassifier implementation (SRP)
├── cue_generator.py           # ICueGenerator implementation (SRP)
└── orchestrator.py            # RoutingOrchestrator combining routers, cues, etc. (DIP)
```

#### Detailed Tasks
1. **Segment Classification (`src/engine/segment_classifier.py`):**
   - Classifies each edge into `SegmentType` using priority rules:
     1. `highway=steps` $\rightarrow$ `STAIRS`
     2. `footway=ramp` or gradient $> 5\%$ $\rightarrow$ `RAMP`
     3. `bridge=yes` or Brooklyn Bridge promenade $\rightarrow$ `BRIDGE`
     4. `layer >= 1` and High Line $\rightarrow$ `ELEVATED_PATH`
     5. `tunnel=yes` or `layer < 0` $\rightarrow$ `UNDERPASS`
     6. Default $\rightarrow$ `STREET`
   - Merges contiguous edges of the same type into cohesive route segments with distance, elevation delta, and name.
2. **Navigation Cue Generator (`src/engine/cue_generator.py`):**
   - Calculates turn bearings (`straight`, `slight_left`, `left`, `sharp_left`, etc.).
   - Detects vertical events:
     - Level ascent via stairs: `"Take the stairs up to the High Line at Gansevoort Street (climb 29 ft)."`
     - Level descent via stairs: `"Descend the stairs at 23rd Street to exit the High Line to 10th Avenue."`
     - Ramp climb: `"Ascend the pedestrian access ramp onto the Brooklyn Bridge promenade."`
     - Continuous elevated walk: `"Continue along the Brooklyn Bridge pedestrian promenade. The path climbs gradually toward the Manhattan Tower."`
     - Viaduct underpass: `"Walk along 10th Avenue, passing beneath the High Line viaduct."`
3. **Routing Orchestrator (`src/engine/orchestrator.py`):**
   - Depends on `BaseRouter`, `IElevationProvider`, `ISegmentClassifier`, `ICueGenerator`.
   - Injected with both `Standard2DRouter` and `ElevationAwareRouter` to produce individual route responses or comparative diffs (`CompareResponse`).

#### Phase 3 Verification Checkpoint
- End-to-end route through High Line outputs sequential cue cards with vertical transition notices and classified segments.

---

### Phase 4: FastAPI REST API & Benchmark Scenarios

#### Objectives
1. Define Pydantic v2 schemas for request and response models.
2. Implement FastAPI asynchronous endpoints (`/health`, `/api/route`, `/api/compare`, `/api/scenarios`).
3. Define the 5 mandatory benchmark scenarios in `data/scenarios.json`.

#### Target Files
```
src/api/
├── __init__.py
├── models.py                  # Pydantic v2 schemas
├── dependencies.py            # FastAPI dependency injection providers (DIP)
└── app.py                     # FastAPI application & route endpoints
data/
└── scenarios.json             # 5 benchmark test scenarios
```

#### Detailed Tasks
1. **Pydantic Schemas (`src/api/models.py`):**
   - `CoordinateModel`, `RouteRequestModel`, `ElevationPointModel`, `RouteSegmentModel`, `NavigationCueModel`, `RouteResponseModel`, `CompareResponseModel`.
2. **FastAPI Dependency Injection (`src/api/dependencies.py`):**
   - Singleton provider for `RoutingOrchestrator` initialized with parsed graphs and elevation models.
3. **API Endpoints (`src/api/app.py`):**
   - `GET /health`: Health status, node/edge counts, loaded corridors.
   - `GET /api/scenarios`: Returns benchmark scenario definitions.
   - `POST /api/route`: Generates route for specified mode (`standard_2d` vs `elevation_aware`).
   - `POST /api/compare`: Generates both routes in parallel and computes difference metrics (distance delta, ascent delta, vertical violation count).
4. **Benchmark Scenarios (`data/scenarios.json`):**
   - Scenario 1: High Line Full Traverse (Gansevoort St to 30th St).
   - Scenario 2: High Line Mid-Route Entry (10th Ave & 20th St to High Line & 26th St).
   - Scenario 3: Brooklyn Bridge Crossing (City Hall to Cadman Plaza).
   - Scenario 4: Ground-Level Avoidance (10th Ave straight walk under High Line).
   - Scenario 5: Missing Access Tag / Discontinuity Edge Case.

#### Phase 4 Verification Checkpoint
- Run `uv run uvicorn src.api.app:app --port 8000`.
- Verify with `curl http://localhost:8000/api/scenarios` and `curl -X POST http://localhost:8000/api/compare`.

---

### Phase 5: Interactive Web Comparison UI

#### Objectives
1. Build a zero-build, responsive web application served directly by FastAPI.
2. Render dual-route comparison on an interactive map (Leaflet / MapLibre GL).
3. Display interactive synchronized elevation profile chart (Chart.js) and audible navigation cues (Web Speech API).

#### Target Files
```
src/web/
├── index.html                 # UI layout & scenario selector
├── app.js                     # Interactive map, Chart.js sync, Web Speech API
└── style.css                  # Responsive styling & Tailwind utility classes
```

#### Detailed Tasks
1. **Map Interface (`src/web/app.js`):**
   - Slippy map centered on NYC with scenario selector buttons.
   - Dual-route rendering:
     - Blue solid polyline: Elevation-Aware route (color-coded segment types: orange for stairs, purple for elevated deck, cyan for bridge).
     - Red dashed polyline: Standard 2D route.
   - Stair and elevator access point pin markers.
2. **Synchronized Elevation Profile Chart (`Chart.js`):**
   - Two line curves: Elevation-Aware (blue) vs Standard 2D (red).
   - Hover crosshair: Moving mouse over the elevation chart moves a circle waypoint along the map route (and vice versa).
3. **Audio Navigation Cue Audition:**
   - Display cue cards with cue type badges, distances, and instructions.
   - "🔊 Listen" button on each cue using `window.speechSynthesis.speak()` to simulate real-world audio pedestrian guidance.

#### Phase 5 Verification Checkpoint
- Open `http://localhost:8000` in browser.
- Switch between scenarios and verify simultaneous rendering of map paths, elevation profile differences, and audio cue playback.

---

### Phase 6: Automated Testing & Failure Analysis

#### Objectives
1. Create comprehensive automated pytest test suites covering graph integrity, snapping, and all 5 scenarios.
2. Demonstrate and document a real-world failure mode and its engineering resolution.

#### Target Files
```
tests/
├── conftest.py                # Reusable pytest fixtures (DRY)
├── test_graph_integrity.py    # Topological isolation & layer tests
├── test_scenarios.py          # Validation of all 5 benchmark scenarios
└── test_failure_fix.py        # Failure mode reproduction and fix verification
```

#### Detailed Tasks
1. **DRY Fixtures (`tests/conftest.py`):**
   - Fixtures for `orchestrator`, `graph_builder`, `elevation_model`, `scenarios_data`.
2. **Graph Integrity Tests (`tests/test_graph_integrity.py`):**
   - Verify zero horizontal edges between `layer=0` and `layer=1` without intermediate `highway=steps`.
   - Verify elevation values across all nodes are physically plausible ($>0\text{m}$ ASL).
3. **Scenario Tests (`tests/test_scenarios.py`):**
   - Run tests for Scenarios 1 through 5, asserting expected segment types, ascent/descent metrics, and cue contents.
4. **Failure Analysis & Resolution (`tests/test_failure_fix.py`):**
   - **Documented Failure Mode:** *Vertical Cross-Snapping at Overhead Crossings.*
     - When routing along 10th Avenue beneath the High Line, standard 2D nearest-edge snapping snaps to the overhead High Line rail deck because it is closest in 2D Euclidean distance, forcing an absurd detour up stairs and back down.
     - **The Fix:** Implemented *Stratified Snapping with Topological Layer Affinity* in `StratifiedSpatialSnapper`. Snapping candidates are evaluated with layer continuity penalties.
     - **Verification:** Test explicitly verifies that standard 2D snapping produces the failure while the elevation-aware snapper resolves it cleanly.

#### Phase 6 Verification Checkpoint
- Run `uv run pytest -v tests/` and verify 100% test pass rate.

---

### Phase 7: Docker Containerization (UV Multi-Stage)

#### Objectives
1. Build an optimized, production-grade Docker container using Astral `uv`.
2. Configure `docker-compose.yml` for single-command startup (`docker compose up --build`).
3. Ensure offline operation with bundled preprocessed data cache.

#### Target Files
```
Dockerfile                     # UV multi-stage container build
docker-compose.yml             # Single-command execution definition
.dockerignore                  # Clean build context
```

#### Detailed Tasks
1. **Dockerfile Engineering:**
   - Multi-stage build leveraging `ghcr.io/astral-sh/uv:latest`.
   - Install dependencies using `uv sync --frozen --no-install-project`.
   - Copy source code, processed OSM data, and web assets.
   - Command: `uv run uvicorn src.api.app:app --host 0.0.0.0 --port 8000`.
2. **Docker Compose:**
   - Expose port `8000:8000`.
   - Healthcheck querying `http://localhost:8000/health`.

#### Phase 7 Verification Checkpoint
- Run `docker compose down && docker compose up --build -d`.
- Verify container starts in `< 5 seconds` and `curl http://localhost:8000/health` returns healthy.

---

### Phase 8: Documentation, 2-Page Write-Up & Demo Walkthrough

#### Objectives
1. Write the formal 1–2 page Engineering write-up covering research findings, architecture decisions, and failure analysis.
2. Complete `README.md` with quickstart instructions and copy-paste `curl` examples.
3. Provide a step-by-step demo guide and video/walkthrough script.

#### Target Files
```
README.md                      # Setup, API examples, UI walkthrough
docs/
├── writeup.md                 # 1-2 page Engineering write-up
└── demo_guide.md              # Demonstration walkthrough guide
```

#### Detailed Tasks
1. **Engineering Write-Up (`docs/writeup.md`):**
   - Problem definition & assumptions.
   - OSM tagging research & routing engine limitations (ORS, Valhalla).
   - Elevation data research (Bare-earth DEM vs LiDAR DSM).
   - Architectural decisions & rejected alternatives.
   - Failure analysis and resolution.
2. **Project README (`README.md`):**
   - Quickstart: `docker compose up --build`.
   - API reference with concrete `curl` examples.
   - Instructions for viewing the web comparison dashboard.
   - Test execution instructions: `uv run pytest`.

#### Phase 8 Verification Checkpoint
- Review markdown documents for accuracy, readability, and complete requirement coverage.

---

## 3. Technology Stack & Design Patterns Matrix

| Component | Technology / Library | Design Pattern / Architecture Role |
|---|---|---|
| **Package Management** | Astral `uv` (`0.13+`) | Fast, reproducible package management and virtual environment execution |
| **API Framework** | FastAPI (`>=0.110.0`) + Uvicorn | Asynchronous REST API, auto OpenAPI docs, Dependency Injection container |
| **Data Validation** | Pydantic v2 | Immutable typed DTOs and schema enforcement |
| **Graph Modeling** | NetworkX (`MultiDiGraph`) | 3D multi-layer directed graph with custom vertical transit edge weights |
| **Spatial Snapping** | SciPy `cKDTree` + Shapely | Fast spatial nearest-neighbor search with layer-stratified candidate filtering |
| **Elevation Math** | NumPy + SciPy | Catenary suspension bridge deck curves & linear ramp/stair gradients |
| **Routing Strategy** | Abstract Base Class `BaseRouter` | Strategy Pattern (LSP/OCP): interchangeable 2D and 3D routers |
| **Orchestration** | `RoutingOrchestrator` | Facade / Mediator Pattern (DIP): coordinates snapper, router, classifier, cues |
| **Client UI** | Leaflet / MapLibre GL + Chart.js | Interactive dual-route visualizer & synchronized elevation profile |
| **Audio Guidance** | Web Speech API | Client-side speech synthesis preview for natural language navigation cues |
| **Testing** | Pytest + HTTPX | Automated integration and regression test suite with DRY fixtures |
| **Deployment** | Docker + Docker Compose | Portable, zero-configuration local execution (`docker compose up`) |

---

## 4. Execution Readiness

With the architectural foundation, SOLID principles, DRY standards, and UV workflow established, we are ready to commence **Phase 1** upon your signal.
