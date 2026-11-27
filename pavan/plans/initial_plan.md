# Comprehensive Project Plan: Elevation-Aware Pedestrian Routing and Navigation Cues

> Historical planning document. Final decisions and corrections to the routing-engine/elevation research are in [the requirements review](../docs/requirements_review.md) and [engineering write-up](../docs/writeup.md).

**Project:** Jaunt — Experience-Driven Pedestrian Navigation Platform  
**Document:** Initial Architectural & Implementation Plan  
**Target File:** `plans/initial_plan.md`  
**Date:** November 2026  

---

## 1. Executive Summary & Problem Understanding

Standard 2D pedestrian routing engines (such as OpenRouteService, OSRM, or standard Valhalla profiles) treat the world as a two-dimensional planar graph or rely strictly on bare-earth Digital Elevation Models (DEMs) like SRTM or USGS NED. In dense urban environments with multi-level infrastructure—such as New York City's **High Line** (an elevated linear park ~9 meters / 30 feet above street level) and the **Brooklyn Bridge** (elevated pedestrian promenade suspended over roadways and water)—this 2D planar assumption causes catastrophic navigation failures:

1. **Vertical Cross-Snapping & Short-Circuiting:** When a user is on an elevated walkway, a standard routing engine may snap their GPS coordinates to the street directly below (or vice versa), generating impossible instructions (e.g., "turn left and drop 30 feet down to 10th Avenue").
2. **Topological Phantom Intersections:** In standard 2D graphs, paths that cross geographically are assumed to intersect unless explicitly isolated by complex layer tags that standard pedestrian routing profiles frequently misinterpret or disregard.
3. **Ghost Ingress/Egress:** Traditional routers often route pedestrians onto an elevated park midway between streets where no stairs, elevators, or ramps exist, ignoring the physical access hierarchy.
4. **The "Bare-Earth" Elevation Blind Spot:** Standard elevation integration queries a raster DEM (e.g., SRTM or USGS 3DEP). These bare-earth DEMs report the elevation of the ground surface beneath the bridge or viaduct. Routing across Brooklyn Bridge using a bare-earth DEM shows a pedestrian diving hundreds of feet down into the East River and climbing back up, rather than walking along the bridge deck's gradual catenary/camber slope.
5. **Absence of Vertical Spatial Cues:** Traditional turn-by-turn navigation announces planar changes ("turn left in 50 meters"). It lacks semantic understanding of vertical transitions ("take the stairs up to the High Line at Gansevoort Street", "ascend the ramp", "elevated promenade climbs gradually ahead").

### Objective
Design and implement a robust, locally runnable, Dockerized prototype demonstrating the clear contrast between **Traditional 2D Routing** and **Elevation-Aware Pedestrian Routing** across the **High Line** and the **Brooklyn Bridge**, featuring 3D elevation profiling, structural segment classification, and natural-language vertical navigation cues.

---

## 2. Research & Investigation Strategy (Part One)

### 2.1 OpenStreetMap (OSM) Vertical Data Representation
We will audit and document how OSM tags represent verticality and pedestrian accessibility:
- **Vertical Level Tags:**
  - `layer=*`: Relative vertical stacking of crossing features (e.g., `layer=1` for High Line, `layer=0` for street level, `layer=-1` for underpass). Crucial: `layer` does not imply physical elevation; it represents relative visual/topological ordering without intersections.
  - `level=*`: Real indoor or structural floor level (predominant in IndoorOSM/Simple 3D Buildings).
  - `bridge=yes` / `bridge=viaduct` / `bridge=boardwalk`: Denotes a structure carrying a way over an obstacle.
  - `tunnel=yes` / `tunnel=building_passage`: Denotes an underground or under-building way.
  - `ele=*`: Absolute elevation above sea level (rarely present on pedestrian ways in OSM; usually reserved for peaks or landmarks).
  - `incline=*`: Percentage or angle of slope (e.g., `incline=8%`, `incline=up`), often tagged on ramps and steps.
- **Pedestrian Transitions:**
  - `highway=steps`: Stairs providing discrete vertical transitions. Often annotated with `step_count=*`, `handrail=*`, `wheelchair=no/yes`.
  - `highway=footway` + `footway=ramp` or `incline=*`: Sloped pedestrian walkways connecting different vertical tiers.
  - `highway=elevator` or `highway=footway` + `elevator=yes`: Discrete point/way vertical lifts connecting distinct vertical layers (e.g., street to High Line at 14th St, 23rd St).
  - Access control and opening hours: `access=permissive/yes`, `opening_hours=*` (the High Line closes at night).
- **Physical Connectivity:**
  - In OSM topology, two ways only connect if they share an identical **Node ID**. If Way A (`layer=1`) and Way B (`layer=0`) intersect in 2D coordinates without a shared node, a strict topological router knows they do not connect. However, spatial snapping algorithms in naive routing engines often snap coordinates to whichever way is nearest in 2D Euclidean distance, bridging them illegally.

### 2.2 Routing Engine Evaluation
We will evaluate candidate routing engines against the problem requirements:
1. **OpenRouteService (ORS):**
   - *Strengths:* Popular OSM-based router with built-in pedestrian profile; supports SRTM elevation raster enrichment.
   - *Limitations:* Relies on 2D Dijkstra/Contraction Hierarchies; elevation is strictly queried from a ground DEM (causing the "drop to ground" bug on bridges); snapping radius can inadvertently snap to ground beneath elevated structures; custom dynamic vertical penalization requires modifying Java core / GH profiles.
2. **Valhalla:**
   - *Strengths:* Edge-based graph routing, dynamic costing, native understanding of `layer`, `bridge`, `tunnel`, and elevation integration.
   - *Limitations:* Heavy infrastructure footprint to configure and build tile extracts inside a lightweight local prototype; elevation tiles are ground-based.
3. **OSRM (Open Source Routing Machine):**
   - *Strengths:* Extremely fast C++ engine, Lua profile customization.
   - *Limitations:* Lua profiles can filter or penalize layers, but multi-level snapping and structural elevation reconstruction require custom post-processing or graph synthesis.
4. **Purpose-Built Hybrid Routing Engine (Python / NetworkX / SciPy + Custom 3D Multi-DiGraph):**
   - *Strengths:* Complete architectural transparency, zero external heavy Java/C++ build dependencies, exact control over layer-aware graph construction, vertical node transitions, structural elevation modeling, and dual-mode routing (`standard_2d` vs `elevation_aware`). Can directly ingest official OSM XML/PBF or overpass GeoJSON data for the target zones.
   - *Evaluation:* We will investigate whether a hybrid architecture—using a specialized elevation-aware graph engine alongside standard 2D routing—provides the most deterministic, demonstrable, and debuggable solution for this prototype.

### 2.3 Elevation Data & The "Bare-Earth vs. Surface" Dilemma
We will document the fundamental divergence in elevation data sources:
- **SRTM / Copernicus / USGS 3DEP (Bare-Earth DEM):**
  - High availability, 30m to 10m resolution.
  - *Critical Flaw:* Filters out human-made structures (bridges, viaducts, elevated boardwalks). On the Brooklyn Bridge, bare-earth elevation is 0m (sea level), while the bridge deck is up to 40m above the river. On the High Line, bare-earth elevation is street level (~4m-6m ASL), while the rail park deck is ~13m-15m ASL.
- **NYC LiDAR / 3D Building & Infrastructure Models (NYC Open Data / USGS QL2 LiDAR):**
  - Measures the first-return reflective surface (Digital Surface Model / DSM), capturing true bridge decks, viaducts, and elevated walkways at sub-meter vertical accuracy.
- **Structural Elevation Reconstruction (Hybrid Engineering Solution):**
  - Where dense DSM LiDAR is too heavy to bundle inside a zero-configuration Docker container, we define a structural elevation synthesis model:
    $$\text{Elev}(p) = \text{GroundDEM}(p) + \Delta H_{\text{structure}}(p)$$
    where $\Delta H_{\text{structure}}$ is determined by structural attributes (`layer`, `bridge=viaduct`, known structural clearance of High Line = ~9m, Brooklyn Bridge tower and deck height catenary profile).

### 2.4 Real-World Target Zone Audit (High Line & Brooklyn Bridge)
- **The High Line:**
  - Extends from Gansevoort Street in the Meatpacking District to 34th Street (Hudson Yards).
  - Access Points: Exactly 11 access points (stairs and 5-6 wheelchair-accessible elevators, e.g., Gansevoort, 14th, 16th, 23rd, 30th, 34th).
  - Validation: Ensure all intermediate street intersections along 10th and 11th Avenues have **no** spurious connections to the High Line.
- **Brooklyn Bridge:**
  - Extends from City Hall Park (Manhattan) to Adams St / Tillary St / DUMBO (Brooklyn).
  - Access Points: Manhattan approach (Centre St / Park Row), pedestrian underpass/stairs at Frankfort St; Brooklyn approach (Cadman Plaza, stairs at Washington St / Prospect St in DUMBO).
  - Validation: Verify separation between the pedestrian promenade (upper level, `layer=2`), vehicular roadways (`layer=1`), and ground streets/FDR Drive beneath (`layer=0`).

---

## 3. Architecture & Technical Decisions (Part Two)

### 3.1 Graph Representation & Prevention of Invalid Connections
- **Layer-Preserving 3D/Z-Level Topology:**
  - Every graph node $v$ possesses $(x, y, z_{\text{elev}}, \text{layer})$, where `layer` dictates the topological stratum.
  - Edges between horizontal pathways on different layers ($\text{layer}_A \neq \text{layer}_B$) are strictly forbidden unless connected via an explicit vertical transit edge:
    - `highway=steps`
    - `highway=elevator`
    - `footway=ramp` (with continuous layer transition nodes)
- **Elevation-Aware Snapping Engine (Smart Map-Matching):**
  - Traditional routers snap origin $(x_0, y_0)$ to the nearest edge in 2D space. If a user is on 10th Avenue directly underneath the High Line, 2D snapping could snap them to the High Line edge.
  - Our engine implements **Stratified Snapping**:
    - Evaluates candidate edges within a spatial radius.
    - If the user specifies or detects context (or in standard mode vs elevation-aware mode), snaps to valid entry points or appropriate layer edges, penalizing layer hops.

### 3.2 Dual Routing Modes for Direct Comparison
To satisfy the core requirement of demonstrating the difference between standard and elevation-aware routing, the engine will implement:
1. **Mode A (`standard_2d`):**
   - Simulates a conventional 2D router: ignores vertical layer isolation during snapping or flattens layers, queries bare-earth ground DEM for elevation profile, lacks structural segment classification, and generates standard 2D planar turn cues.
2. **Mode B (`elevation_aware`):**
   - Strictly enforces layer connectivity: enforces valid ingress/egress points (stairs, ramps, elevators).
   - Accurate 3D structural elevation profile (reconstructing true deck and step elevations).
   - Detailed segment classification (`street`, `stairs`, `ramp`, `elevated-path`, `bridge`, `underpass`).
   - Natural-language 3D navigation cues informing the pedestrian of vertical transitions and structural context.

### 3.3 Structural Segment Classification Engine
Each edge in the traversed route is classified using deterministic semantic rules based on OSM tags and geometric properties:
- `stairs`: `highway=steps` or explicit vertical step transitions.
- `ramp`: `highway=footway` + `footway=ramp` or slope $> 5\%$ connecting distinct layers.
- `elevated-path`: `layer >= 1` and `highway in [footway, pedestrian, path]` (e.g., High Line deck).
- `bridge`: `bridge=yes` or `bridge=viaduct` or `bridge=suspension` (e.g., Brooklyn Bridge promenade).
- `underpass`: `tunnel=yes` or `layer < 0` or passing under elevated structures.
- `street`: Standard street-level sidewalk, crosswalk, or pedestrian walkway (`layer=0`).

### 3.4 Elevation Profile Calculation
- For ground segments: Elevation $z$ is derived from high-resolution ground elevation data (USGS 3DEP / NYC DEM).
- For elevated structures:
  - **High Line:** Ground elevation plus constant structural clearance offset ($\sim 9.0\,\text{m}$ deck height above street grade) with linear gradients along stairs and access ramps.
  - **Brooklyn Bridge Promenade:** Modeled structural profile from Manhattan anchorage up to the main towers ($\sim 40\,\text{m}$ clearance over East River) following the suspension deck profile, descending to the Brooklyn anchorage and ramps.
- Total Ascent, Total Descent, Distance, and Elevation points $(d_i, z_i)$ are compiled for visualization in charts.

### 3.5 Natural-Language Navigation Cue Generator
Rather than generic "turn right in 100 feet", our cues incorporate spatial, vertical, and structural cues:
- **Layer Transition Cues:**
  - "Take the stairs up to the High Line at Gansevoort Street (climb 30 ft)."
  - "Take the elevator up to the High Line at 23rd Street."
  - "Descend the stairs to exit the High Line at 30th Street."
- **Structural Gradient Cues:**
  - "Continue along the Brooklyn Bridge pedestrian promenade. The path climbs gradually toward the Manhattan Tower."
  - "Walk along the High Line elevated path enjoying the garden walkway."
- **Level Crossing & Underpass Cues:**
  - "Pass underneath the High Line along 10th Avenue."

---

## 4. Prototype Implementation Plan (Part Three)

### 4.1 System Architecture & Detailed Tech Stack

The prototype is engineered as a self-contained, high-performance, containerized microservice with zero manual setup. Below is the detailed breakdown of the selected technology stack across all architectural layers, including libraries, versions, roles, and trade-off rationales.

```mermaid
flowchart TD
    subgraph Client ["Client Layer (Browser UI & HTTP Clients)"]
        UI["Web Comparison Dashboard\n(MapLibre GL / Leaflet + Chart.js)"]
        CURL["CLI / curl / Automated Tests\n(HTTP / JSON)"]
    end

    subgraph API ["Application & API Layer (FastAPI / Uvicorn)"]
        RouterEndpoint["/api/route & /api/compare"]
        ScenarioEndpoint["/api/scenarios & /health"]
        StaticServer["Static Web UI Server"]
    end

    subgraph Core ["Routing Engine & 3D Spatial Core"]
        Snapper["Stratified Spatial Snapper\n(cKDTree / R-Tree)"]
        Router2D["Baseline 2D Router\n(Planar Dijkstra/A*)"]
        Router3D["Elevation-Aware Router\n(3D MultiDiGraph + Layer Isolation)"]
        ElevModel["Structural & Ground\nElevation Synthesizer"]
        Classifier["Route Segment Classifier\n(street, stairs, ramp, elevated, bridge)"]
        CueGen["3D Natural Language\nNavigation Cue Generator"]
    end

    subgraph Data ["Data Layer & Offline Bundling"]
        OSMData["Authentic OSM Extracts\n(High Line & Brooklyn Bridge)"]
        GraphCache["Pre-compiled 3D Graph Cache\n(Fast startup < 3 sec)"]
    end

    UI --> RouterEndpoint
    CURL --> RouterEndpoint
    UI --> ScenarioEndpoint
    RouterEndpoint --> Snapper
    Snapper --> Router2D
    Snapper --> Router3D
    Router3D --> ElevModel
    Router2D --> ElevModel
    Router3D --> Classifier
    Classifier --> CueGen
    OSMData --> GraphCache
    GraphCache --> Router2D
    GraphCache --> Router3D
```

#### Detailed Technology Matrix

| Layer | Component / Tool | Version | Role & Responsibility | Architectural Rationale / Trade-Off |
|---|---|---|---|---|
| **Runtime & Language** | **Python** | `3.11+` | Primary programming language across all backend components | Fast development cycle, native async support, robust scientific and geospatial ecosystem. |
| **API Framework** | **FastAPI** | `>=0.110.0` | Asynchronous REST API framework | High throughput (ASGI), automatic OpenAPI/Swagger documentation (`/docs`), strict validation via Pydantic v2. |
| **ASGI Server** | **Uvicorn** | `>=0.28.0` | Production ASGI web server | Lightweight, event-loop driven, zero-overhead hosting for both API endpoints and static visualization frontend. |
| **Data Validation** | **Pydantic** | `v2.x` | Request/Response schema validation and serialization | Compile-time and runtime type safety, fast Rust-based parsing, auto-generated JSON schemas. |
| **Graph Modeling** | **NetworkX** | `>=3.2.1` | In-memory 3D Multi-Directed Graph (`MultiDiGraph`) | Direct programmatic control over edge attributes, layer tags, stair costs, and custom 3D A* heuristics. Allows exact side-by-side comparison between 2D and 3D graphs. |
| **Spatial Indexing** | **SciPy (`cKDTree`) & Shapely** | SciPy `>=1.12.0`, Shapely `>=2.0.0` | Fast spatial nearest-neighbor snapping and 2D/3D geometry operations | Sub-millisecond node and edge snapping; geometric projection; length and buffer calculations without heavy GIS database overhead (e.g. PostGIS). |
| **Elevation Modeling** | **NumPy & SciPy (`interpolate`)** | NumPy `>=1.26.0`, SciPy `>=1.12.0` | Vectorized gradient calculation, slope percentage, and catenary/spline structural curves | Calculates true deck profiles for suspension bridge spans and elevated rail decks, correcting the bare-earth DEM drop-to-sea-level flaw. |
| **OSM Data Ingestion** | **PyPBF / `xml.etree` / Custom OSM Parser** | Built-in / Lightweight | Extracts ways, nodes, relations, and vertical tags (`layer`, `bridge`, `highway=steps`, etc.) | Direct parsing of real OSM XML/PBF extracts for High Line and Brooklyn Bridge without requiring external database servers. |
| **Web Mapping UI** | **Leaflet / MapLibre GL JS** | Leaflet `1.9.4` / MapLibre `3.x` | Client-side interactive slippy map | Renders dual route geometries (`standard_2d` vs `elevation_aware`), distinct color-coded segment types, step/elevator icons, and interactive hover waypoints. |
| **Profile Visualization**| **Chart.js** | `4.4.x` | Interactive elevation profile chart | Dual-line chart plotting distance vs elevation, synced with map cursor via hover crosshair events to inspect heights at exact coordinates. |
| **Audio Cue Audition** | **HTML5 Web Speech API** | Native Browser API | Speech synthesis preview | Lets the evaluator click a "Listen" button on any generated navigation cue to hear the audio cue synthesized in natural speech. |
| **Styling & Layout** | **Modern CSS3 & TailwindCSS** | CDN / Modern Flex & Grid | Clean, responsive side-by-side comparison dashboard | Polished layout displaying map, elevation chart, segment breakdown table, and cue cards without heavyweight JS frameworks (React/Vue). |
| **Automated Testing** | **Pytest & HTTPX** | Pytest `>=8.0.0`, HTTPX `>=0.27.0` | Unit and integration test suite | Automates testing of graph connectivity, layer separation, snapping accuracy, and end-to-end API responses across all 5 benchmark scenarios. |
| **Containerization** | **Docker & Docker Compose** | Docker 24+, Compose v2 | Local execution & portability | Guarantees single-command startup (`docker compose up --build`), encapsulates all dependencies, packages data offline, runs in ~5 seconds. |

---

#### Why This Stack Over Alternatives?

1. **Why Python + NetworkX instead of Java + OpenRouteService (ORS)?**
   - *ORS Limitations:* ORS is built in Java and uses Contraction Hierarchies (CH). In Docker, compiling an ORS graph takes 5–15 minutes, requires 4GB–8GB of RAM, and hides layer connectivity logic deep within complex Java core classes. Most importantly, ORS's elevation engine queries raster DEMs (SRTM), meaning it *inherently suffers from the bridge drop-to-river bug* and cannot synthesize elevated structural clearance without extensive Java core modifications.
   - *Our Approach:* A Python 3D graph provides 100% architectural transparency. Evaluators can inspect the exact lines of code where layers are separated, stairs are connected, structural elevation is modeled, and navigation cues are synthesized. Graph load time is under 2 seconds, and the memory footprint is < 200MB.

2. **Why Vanilla JS + Leaflet/Chart.js instead of React/Next.js?**
   - Delivering a React/Next.js frontend requires a separate Node.js build container, `npm install`, and compilation overhead.
   - A single-file Vanilla JS / Leaflet dashboard can be served directly by FastAPI's static file handler, eliminating build steps, reducing Docker build time to seconds, and ensuring zero frontend build failures.

3. **Why cKDTree + Shapely instead of PostGIS / PostgreSQL?**
   - Running PostGIS requires spinning up a multi-container database, running SQL migrations, and managing persistent volumes.
   - For focused target zones (High Line corridor and Brooklyn Bridge corridor), in-memory spatial trees (`cKDTree`) and Shapely provide microsecond queries with zero database maintenance and instant Docker startup.

### 4.2 Docker Configuration
- `Dockerfile`: Multi-stage or clean Python container installing dependencies, copying local code and pre-processed OSM data.
- `docker-compose.yml`: Single command execution:
  ```bash
  docker compose up --build
  ```
- Exposes port `8000` (API & Web UI) with zero manual environment configuration required.

### 4.3 REST API Endpoints Specification
- `GET /health`: Health check and graph metadata status.
- `GET /api/scenarios`: Returns predefined benchmark scenarios for instant one-click demonstration in the UI and curl.
- `POST /api/route`:
  - **Request Body:**
    ```json
    {
      "origin": {"lat": 40.7398, "lon": -74.0083},
      "destination": {"lat": 40.7480, "lon": -74.0048},
      "mode": "elevation_aware", // or "standard_2d"
      "prefer_elevated": true,
      "accessible": false
    }
    ```
  - **Response Body:**
    ```json
    {
      "mode": "elevation_aware",
      "distance_meters": 1250.5,
      "duration_seconds": 980,
      "total_ascent_meters": 11.2,
      "total_descent_meters": 2.1,
      "geometry": { "type": "LineString", "coordinates": [[lon, lat, ele], ...] },
      "elevation_profile": [
        {"distance": 0, "elevation": 4.5, "layer": 0, "segment_type": "street"},
        {"distance": 50, "elevation": 13.5, "layer": 1, "segment_type": "stairs"},
        {"distance": 200, "elevation": 13.5, "layer": 1, "segment_type": "elevated-path"}
      ],
      "segments": [
        {"type": "street", "name": "Gansevoort St", "distance": 50.0},
        {"type": "stairs", "name": "High Line Stairs at Gansevoort", "distance": 15.0, "ascent": 9.0},
        {"type": "elevated-path", "name": "The High Line", "distance": 1185.5}
      ],
      "navigation_cues": [
        {
          "instruction": "Walk east on Gansevoort St toward Washington St",
          "cue_type": "depart",
          "distance_to_next": 50.0
        },
        {
          "instruction": "Take the stairs up to the High Line at Gansevoort Street (climb 29 ft)",
          "cue_type": "level_change_ascent",
          "distance_to_next": 15.0
        },
        {
          "instruction": "Continue along the High Line elevated path",
          "cue_type": "elevated_continue",
          "distance_to_next": 1185.5
        }
      ]
    }
    ```
- `POST /api/compare`: Executes both modes simultaneously and returns a structured diff highlighting the route divergence, elevation profile discrepancy, and cue differences.

---

## 5. Validation, Test Scenarios & Failure Analysis (Part Four)

We will configure and validate at least five specific test scenarios:

| Scenario | Origin & Destination | Expected Elevation-Aware Behavior | Traditional 2D Failure Highlighted |
|---|---|---|---|
| **1. High Line Full Traverse** | Gansevoort St entrance to 30th St / Hudson Yards | Enters via Gansevoort stairs/elevator, traverses continuous elevated deck (`layer=1`), exits at 30th St stairs. | 2D router might route on 10th Ave or jump between street and elevated deck at road crossings. |
| **2. High Line Mid-Route Entry/Exit** | Street level at 10th Ave & W 20th St to High Line & 26th St | Routes pedestrian to the nearest valid vertical access point (e.g., 23rd St stairs/elevator), climbs to deck, continues north. | 2D router snaps directly onto the High Line mid-block at 20th St where no stairs exist (ghost ingress). |
| **3. Brooklyn Bridge Crossing** | City Hall Park (Manhattan) to Cadman Plaza (Brooklyn) | Takes pedestrian promenade access ramp, climbs bridge deck gradually over vehicular traffic, descends via Brooklyn ramp. | 2D router with bare-earth DEM shows pedestrian dropping to sea level (0m) into the East River, or confuses promenade with lower-deck vehicular lanes. |
| **4. Ground-Level Route Avoiding Elevated Structure** | 10th Ave & 14th St to 10th Ave & 28th St (street-level destination) | Remains strictly at street level (`layer=0`), passing under the High Line without jumping onto it. | Naive router with high elevated preference or loose snapping snaps the pedestrian up to the High Line and back down for no reason. |
| **5. Edge Case / Incomplete Data & Missing Access Tag** | Access point with missing elevator tag or ambiguous layer connection | Fallback heuristics detect vertical discontinuity, flag warning, or safely route via verified adjacent stairs. | Complete failure or infinite routing loop in standard graph. |

### Failure Analysis & Meaningful Bug Fix
We will deliberately document and demonstrate at least one real-world edge-case failure (such as vertical cross-snapping or erroneous elevation profile on bridge approaches), implement a principled fix in the graph parsing/snapping pipeline, and explain the root cause, resolution, and remaining edge-case limitations.

---

## 6. Deliverables & Repository Structure

The project will be organized as follows:

```
Jaunt/
├── plans/
│   └── initial_plan.md              # This comprehensive plan
├── docs/
│   ├── writeup.md                   # 1-2 page Engineering write-up
│   └── architecture.md              # Deep dive into architecture & trade-offs
├── data/
│   ├── raw/                         # Raw OSM extract (High Line & Brooklyn Bridge)
│   ├── processed/                   # Preprocessed elevation-aware 3D graph cache
│   └── scenarios.json               # Benchmark test scenario coordinates & expectations
├── src/
│   ├── engine/
│   │   ├── __init__.py
│   │   ├── graph_builder.py         # OSM parser & 3D layer-aware graph generator
│   │   ├── router_2d.py             # Baseline 2D routing engine (traditional simulation)
│   │   ├── router_elevation.py      # Elevation-aware 3D pedestrian router
│   │   ├── elevation_model.py       # Structural & ground elevation synthesizer
│   │   ├── segment_classifier.py    # Segment classifier (stairs, bridge, ramp, etc.)
│   │   └── cue_generator.py         # Natural-language 3D navigation cue generator
│   ├── api/
│   │   ├── __init__.py
│   │   ├── app.py                   # FastAPI application & REST endpoints
│   │   └── models.py                # Pydantic request/response schemas
│   └── web/
│       ├── index.html               # Visual comparison map & profile viewer
│       ├── app.js                   # MapLibre/Leaflet & Chart.js logic
│       └── style.css                # Clean, responsive UI styling
├── tests/
│   ├── test_scenarios.py            # Automated test suite covering the 5 scenarios
│   └── test_graph_integrity.py      # Graph topology & layer connectivity tests
├── scripts/
│   ├── download_osm_data.py         # Script to fetch/extract targeted OSM data
│   └── build_graph.py               # Preprocessing script to compile the graph cache
├── Dockerfile                       # Production-grade self-contained Dockerfile
├── docker-compose.yml               # Single-command startup: docker compose up
├── README.md                        # Setup, quickstart, API curl examples, video demo link
└── requirements.txt                 # Python dependencies
```

---

## 7. Implementation Steps & Milestones

1. **Phase 1: Research & Data Acquisition**
   - Acquire authentic OSM data for NYC High Line corridor and Brooklyn Bridge corridor.
   - Verify all tags (`layer`, `bridge`, `highway=steps`, `level`, access points).
   - Write Part One research findings into `docs/writeup.md`.

2. **Phase 2: Core Engine & Graph Construction**
   - Implement `graph_builder.py` with multi-level topological isolation (preventing cross-layer short circuits).
   - Implement `elevation_model.py` providing ground elevation + structural deck offset modeling.
   - Implement both routing engines: `router_2d.py` (baseline) and `router_elevation.py` (elevation-aware).
   - Implement `segment_classifier.py` and `cue_generator.py`.

3. **Phase 3: API & Web Comparison Interface**
   - Implement FastAPI server with `/api/route`, `/api/compare`, and `/api/scenarios`.
   - Build single-page interactive UI with side-by-side or overlay route comparison and Chart.js elevation profile.

4. **Phase 4: Validation, Testing & Failure Analysis**
   - Execute the 5 scenarios and automated tests.
   - Document failure modes, implement a targeted bug fix, and capture comparative results.

5. **Phase 5: Dockerization, Documentation & Final Polish**
   - Build and test `docker compose up`.
   - Complete `README.md` with curl requests and visual verification guide.
   - Finalize the 1-2 page Engineering write-up.

---

## 8. Clarification Questions & Doubts for the User

Before executing the implementation, here are key architectural and preference questions to align on without making unwarranted assumptions:

1. **Routing Engine Architecture Preference:**
   - *Option A (Recommended):* A self-contained, purpose-built Python 3D graph routing engine (using NetworkX / spatial R-tree) that loads authentic OSM data for the High Line and Brooklyn Bridge, providing full transparency, instant Docker startup, and exact side-by-side comparison with simulated 2D routing.
   - *Option B:* Deploying an instance of OpenRouteService (ORS) / Valhalla via Docker alongside our service, and building an adapter/middleware layer that preprocesses the graph or post-processes the route. (Note: ORS requires Java, higher memory footprint, and significant build time for graph compilation in Docker).
   - *Which approach do you prefer for this evaluation?*

2. **Visual Comparison Interface Requirements:**
   - The prompt asks for a "clear way to compare the standard route with your elevation-aware result" (lightweight map interface, side-by-side, or GeoJSON).
   - We plan to deliver an embedded interactive web dashboard (Leaflet/MapLibre + Chart.js) served directly by the Docker container at `http://localhost:8000`, along with GeoJSON outputs. Does this meet your expectations?

3. **Demo Recording Format:**
   - The prompt mentions a "Short demo recording". In an automated agent environment, we can provide a video recording / animated walkthrough (or a screen recording script / detailed walkthrough guide). Would a recorded video file (e.g., MP4/GIF) committed to the repository, or an interactive demonstration with step-by-step reproduction instructions be preferred?

4. **Scope of Real Geographic Data:**
   - We will bundle the real OSM data extract for the High Line and Brooklyn Bridge corridors directly in the repo/Docker container so `docker compose up` works out-of-the-box without requiring external network API keys (like Mapbox tokens or Overpass API live calls). Is this offline, zero-dependency data bundling preferred?
