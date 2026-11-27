# Demo guide

## Watch or start locally

Open [demo.webm](demo.webm) in a browser or video player for the short captioned demonstration. It shows HTTP API behavior and visual route comparisons; captions explain the steps without requiring narration. The browser can optionally speak individual navigation cues during an interactive walkthrough.

```sh
docker compose up
```

Open [the app](http://localhost:8000). All required routing data, scripts, and styles are local. Nearby streets and landmarks appear automatically while typing in either endpoint field. Click a suggestion or use Arrow Down then Enter to select it. The Search buttons and Enter without a selected suggestion submit an explicit address lookup, using an online geocoder only if no local match exists. Typing never calls the public geocoder. Basemap tiles and broader address lookup are optional online features; the route overlays and elevation chart still work without tiles.

## Interactive walkthrough

1. Select **Scenario 1: High Line vs Street**. It uses identical input coordinates for both results, explicitly selecting `high_line` for the elevation-aware endpoints, `street` for the baseline, and `baseline_options.avoid_elevated=true` to keep the entire baseline off elevated paths. Indigo follows the elevated park, while dashed red follows the street network. Toggle either line, inspect the different geometry, and compare the model heights. This is a controlled local comparison, not an observed failure of ORS.
2. Select **Scenario 2: High Line Mid-Route Entry**. The origin is explicitly street-level; the destination is the deck. Inspect the mapped stairs/ramp/elevator segment and the ascent cue. A crossing underneath the park is not an entry point.
3. Select **Scenario 3: Brooklyn Bridge Crossing**. The Manhattan origin selects `brooklyn_bridge`; the Brooklyn endpoint selects `street` near the extract edge. Compare the approximate bridge profile with the planar ground-height control. The bridge profile is illustrative, not surveyed or a direct LiDAR measurement.
4. Select **Scenario 4: Ground Route Beneath Viaduct**. Both endpoints select street, and scenic preference is disabled. Confirm the route stays on the street network without unnecessary stairs.
5. Select **Scenario 5: Accessible / Step-Free Route**. This enables stair avoidance for a street journey. Explicit `wheelchair=no` nodes/edges are also excluded. The result does not certify gradients, width, surface condition, current closures, or elevator operation.

Scenario buttons load the endpoint constraints and preferences from `/api/scenarios`; no manual surface selection is needed for these examples. For custom coordinates, the origin and destination surface menus list only nearby available surfaces. Auto is a heuristic; explicitly choose the intended surface when levels overlap. Individual routes in external ORS mode cannot use local surface/layer constraints; the UI uses the local engine when those are selected.

## Show the HTTP API

The main comparison in the recording can be reproduced with:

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

Show the two response geometries, the `elevation_profile`, `segments`, `navigation_cues`, and `comparison_metrics`. Inspect metadata: `elevation_is_approximate` is true, and `endpoint_connectors_verified` is false. Optional input `ele` guides local snapping; it does not force the route to invent an altitude change. Inspect `traversed_layers` and `traversed_surfaces` to confirm the actual baseline uses streets; a planar profile alone cannot establish that. Street endpoints do not prevent an intermediate climb without `avoid_elevated`. The same constraints apply to both algorithms when `baseline_options` is omitted.

For a street-only single route:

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

Use [interactive API docs](http://localhost:8000/docs) for the full contract and [health](http://localhost:8000/health) for graph readiness/counts. A malformed or unsnappable request returns 422. A disconnected surface-constrained local route returns 503; it cannot silently switch to an external network that lacks the requested surface.

## Re-record the demo

The optional recorder uses Playwright; it is not required to run the application. With the app running and `uv` installed:

```sh
uv run --with playwright python -m playwright install chromium
uv run --with playwright python scripts/record_demo.py --url http://localhost:8000 --screenshot docs/comparison.png
```

The recorder saves `docs/demo.webm` and, with the option above, refreshes `docs/comparison.png`. It drives the actual local app/API and adds explanatory captions. Initial Playwright/browser installation requires internet access. This local artifact can be shared with the source repository; no remote hosting or publication account is configured automatically.

For a browser/API assertion run without recording or display pauses, block external resources as well:

```sh
uv run --with playwright python scripts/record_demo.py --url http://localhost:8000 --validate-only --offline
```

## Failure analysis and regressions

Run the real-data scenarios and deterministic damaged-graph/access cases:

```sh
uv run pytest -v tests/test_scenarios.py tests/test_osm_access_semantics.py tests/test_routing_contracts.py
```

The incomplete-data cases remove required graph access/connectivity rather than fabricating a new geographic route. They verify that a constrained request fails and that a private elevator/denied passage is not a public transfer. The meaningful fixes and their remaining limits are documented in [the requirements review](requirements_review.md) and [engineering write-up](writeup.md). The full regression command is `uv run pytest -v tests/`; execution outcomes are reported separately from these reproduction instructions.
