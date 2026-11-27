# Jaunt: elevation-aware pedestrian routing

A locally runnable prototype for the High Line and Brooklyn Bridge, using genuine bundled OpenStreetMap walking geometry. It compares a planar control with routing that preserves vertical separation, uses mapped access points, models structure heights, classifies segments, and generates level-aware navigation cues.

![High Line and street routing comparison](docs/comparison.png)

## Start

Install Docker with Compose, then run from this repository:

```sh
docker compose up
```

Open [the comparison UI](http://localhost:8000), [interactive API documentation](http://localhost:8000/docs), or [health](http://localhost:8000/health). The first build downloads images and locked Python dependencies; no `.env`, API key, manual data download, or routing service configuration is required. Compose binds port 8000 to localhost, runs the app as a non-root user, and uses bundled data without startup network fetches. Stop with `docker compose down`.

The UI's scripts/styles are bundled locally. Routes, profiles, cues, and nearby street/landmark suggestions work offline. Type at least two characters in either endpoint field to see suggestions, then click a result or use **Arrow Down + Enter**. Try **High Line**, **Brooklyn Bridge**, **Gansevoort**, or **10th Ave**. Use the visible **Search** button or press **Enter** without selecting a suggestion to submit an address lookup; addresses outside the local index need internet access. Public basemap tiles also need internet access. Without tiles, the route overlays and chart remain available over a blank basemap. Optional live ORS/public-router modes also need internet access.

If you have an older container/image, run `docker compose up --build -d` and refresh the browser to load the search controls. The separate [search browser check](scripts/check_search_ui.py) verifies both dropdowns and selection through to a calculated route.

For Python development (Python 3.12+ and [uv](https://docs.astral.sh/uv/)):

```sh
uv sync --frozen
uv run uvicorn src.api.app:app --host 127.0.0.1 --port 8000
```

## See the difference

Choose **Scenario 1: High Line vs Street** in the UI. It routes the same latitude/longitude endpoints on two surfaces: indigo follows the High Line; dashed red follows the street network. Compare the geometry and profiles, then inspect classified segments and navigation cues. The scenario supplies explicit endpoint surfaces and `baseline_options.avoid_elevated=true`, which excludes elevated paths throughout the street baseline. Endpoint surfaces alone do not constrain intermediate route segments. Click a cue's speaker button for the browser's speech preview when supported.

Other scenario buttons demonstrate High Line mid-route entry, the Manhattan-to-Brooklyn bridge crossing, a street journey beneath the viaduct, and avoiding mapped stairs. Each loads its own surface constraints and preferences. [The demo guide](docs/demo_guide.md) describes the walkthrough and [the captioned recording](docs/demo.webm) demonstrates the API and comparison.

`standard_2d` is an intentionally limited **local planar control**, using mapped topology with 2D costs and approximate ground heights. It is not a reproduction of ORS and does not invent intersections wherever ways cross. The first scenario deliberately chooses a street baseline to make the requested road-versus-deck difference explicit. ORS already supports walking profiles, elevation, and bridge/tunnel interpolation; see the [engineering write-up](docs/writeup.md).

## Invoke the API

Compare the street and High Line at the same coordinates:

```sh
curl -s http://localhost:8000/api/compare \
  -H 'Content-Type: application/json' \
  -d '{
    "origin": {"lat": 40.7398, "lon": -74.0083},
    "destination": {"lat": 40.7525, "lon": -74.0020},
    "origin_surface": "high_line",
    "destination_surface": "high_line",
    "baseline_options": {
      "origin_surface": "street",
      "destination_surface": "street",
      "avoid_elevated": true
    }
  }'
```

The response contains `standard_2d`, `elevation_aware`, and `comparison_metrics`. Each route includes GeoJSON `LineString` geometry, distance/time, ascent/descent, an elevation profile, segment classifications, navigation cues, and metadata. Segment types are `street`, `stairs`, `ramp`, `elevator`, `elevated-path`, `bridge`, and `underpass`. Coordinates use `[longitude, latitude, elevation]`; distances/heights use metres and durations use seconds.

Omit `baseline_options` to apply the same endpoint constraints to both algorithms. When supplied, it independently specifies the baseline's origin/destination surfaces or layers; it does not inherit the elevation-aware endpoint selections. With an independent baseline object, `avoid_elevated` defaults to false unless explicitly enabled there; other walking/scenic preferences remain shared.

Calculate one street-level route:

```sh
curl -s http://localhost:8000/api/route \
  -H 'Content-Type: application/json' \
  -d '{
    "origin": {"lat": 40.7420, "lon": -74.0075},
    "destination": {"lat": 40.7510, "lon": -74.0030},
    "mode": "elevation_aware",
    "origin_surface": "street",
    "destination_surface": "street",
    "avoid_elevated": true,
    "prefer_elevated": false
  }'
```

| Endpoint | Purpose |
|---|---|
| `POST /api/route` | One route; modes `standard_2d`, `elevation_aware`, or `openrouteservice`. |
| `POST /api/compare` | Both local modes, optionally with independent baseline endpoint constraints. |
| `GET /api/scenarios` | Five reproducible geographic scenarios and their options. |
| `GET /api/places?q=High%20Li` | Automatic local-only suggestions from named OSM walking-network locations; no external geocoder calls. |
| `GET /api/geocode?q=...` | Explicit address lookup: local matches first, then an optional NYC-biased online search; provider failures return 503. |
| `GET /api/surfaces` | Semantic surfaces present in the graph. |
| `GET /api/surfaces/nearby?lat=40.7398&lon=-74.0083` | Endpoint surfaces available within the default 75 m snap limit. |
| `GET /health` | Readiness and loaded graph counts. |

Select `origin_surface`/`destination_surface` for endpoint intent. Use `avoid_elevated=true` when the entire route must avoid elevated paths; merely selecting street endpoints or disabling scenic preference does not impose that restriction. Alternatively use `origin_layer`/`destination_layer` for raw OSM layers; do not combine a surface and layer for the same endpoint. Without constraints, Auto prefers a clearly closer named structure and resolves near ties toward street level. OSM layer numbers are relative stacking tags, not heights or permanent structure IDs. Optional input `ele` is a snapping hint; the returned local profile uses model heights instead of creating an unmapped vertical transfer.

Invalid coordinates/options, conflicting or unavailable surfaces, and out-of-range snaps return **422**. A disconnected constrained local route returns **503**, preserving the requested surface instead of using an incompatible external graph. Unconstrained local routes may use the existing external fallback; inspect `engine_used` and metadata, including `local_vertical_constraints_enforced` when returned. `traversed_layers` and `traversed_surfaces` expose the local route's actual graph path; they are more reliable for this check than the deliberately ground-only planar profile. ORS can be configured with `ORS_API_KEY` or the request's optional `ors_api_key`; the public no-key fallback cannot guarantee step-free routing. External mode cannot honor local surface/layer selectors or `avoid_elevated`.

## Architecture, evidence, and limits

`OSMParser` filters walking ways and access; `GraphBuilder` builds a directed graph keyed by OSM node and layer; `SpatialSnapper` selects nearby eligible surfaces; routing strategies choose paths; the elevation model, segment classifier, and cue generator construct the response. Shared coordinates alone do not connect ways. Mapped stairs/ramps/elevators establish transfers, with guarded same-structure continuity for relative-layer changes. The graph and spatial indexes are reused between requests.

Heights are **illustrative approximations**, not surveyed elevations or a bundled DEM/LiDAR product. Metadata records elevation source, approximation status, and unverified endpoint connectors. Short straight snaps from inputs to graph nodes are not verified sidewalks. `accessible=true` excludes mapped stairs and explicit `wheelchair=no` nodes/edges; missing tags remain unknown, and width, gradient, surface condition, operating elevators, and current park hours are not verified. Relation-level restrictions and dynamic closures are not enforced. The cropped extracts support a local prototype, not citywide coverage or a production navigation safety guarantee.

Read [the requirement gaps and implementation decisions](docs/requirements_review.md), [the concise engineering write-up and primary sources](docs/writeup.md), and [the data audit with hashes, OSM IDs, and provenance](data/README.md). The original planning documents are historical and superseded by that review. No Git remote is configured in this workspace; the repository contents are ready for sharing, but no remote publication has been performed.

## Validate and diagnose

```sh
uv run pytest -v tests/
uv run ruff check src tests scripts
uv run ruff format --check src tests scripts
docker compose config
```

The suite exercises the five real-data scenarios plus damaged/disconnected graph cases, node/way access, stair ramp channels, elevator levels, explicit wheelchair restrictions, surface snapping, independent street/deck comparison, finite API input, zero-length geometry, constrained external-fallback rejection, and local/remote place-search contracts. Validated on 27 November 2026: **149 tests passed** locally and in the Python 3.12 Docker image. Lint, formatting, build, health, and offline browser checks also passed. See the [actual validation results and limits](docs/validation.md).

For logs:

```sh
docker compose logs -f jaunt-navigation
```

Routing responses carry `X-Request-ID`. Match it to server `route_trace` entries or browser-console `Jaunt route trace` messages to inspect surface choices, snaps, metrics, and failures. Optional ORS keys are omitted from route diagnostics. Route coordinates are logged, so use an appropriate retention/privacy policy before public deployment.

Geographic data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), available under [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Vendored browser-library licenses are included alongside their assets. No database migration is required.
