# Delivery and validation report

Validated 27 November 2026 against the bundled OSM extracts. This is a working local prototype; software checks do not establish field safety or survey accuracy.

## Requirement understanding and implementation

The application compares pedestrian routing around the High Line and Brooklyn Bridge using genuine OSM topology, explicit walking surfaces, approximate structure elevations, segment classifications, and natural-language/audio-preview cues. It starts with `docker compose up` and exposes the map, HTTP API, and interactive API documentation on port 8000.

The existing FastAPI/NetworkX architecture was retained. Graph construction, surface snapping, route costs, access filtering, classifications, cues, HTTP contracts, external-provider validation, offline browser assets, and Docker packaging were completed or corrected. No application database or migration is required.

## Gaps and assumptions

The [requirements review](requirements_review.md) records each gap, priority, rationale, recommendation, implementation sequence, and unresolved business decision. The [engineering write-up](writeup.md) documents primary research, alternatives, and architecture; the [data audit](../data/README.md) records actual OSM identifiers, bounds, hashes, and provenance limitations.

The supported scope is the frozen two-corridor snapshot. Heights are illustrative estimates; OSM `ele` takes precedence where valid. GPS and elevation alone do not establish a person's walking level. A surface choice constrains an endpoint; `avoid_elevated` explicitly constrains intermediate edges. Step-free filtering avoids mapped stairs and explicit wheelchair prohibitions without claiming comprehensive wheelchair accessibility. Short endpoint snaps remain unverified and are labeled in metadata.

## Meaningful defects fixed

- **The street comparison secretly entered the park.** Street endpoint selections alone left the baseline free to use the shortest intermediate network. The old 1,714.6 m path visited 107 High Line nodes. Explicit route-wide `avoid_elevated` filtering now produces a 1,790.4 m street route; metadata and regressions verify layer `[0]`, surface `["street"]`, and zero elevated edges. The deck route is 1,572.1 m. Neither result depends on fabricated crossing connections.
- **Restricted access nodes were traversable.** Filtering ways without filtering nodes admitted private elevators/passageways, including private elevator node `11136536202`. Graph construction now applies pedestrian access precedence at nodes as well as ways and preserves disconnected edge runs.
- **Stair channels were mistaken for step-free ramps.** `highway=steps` plus `ramp=yes` can describe a bicycle/luggage channel. Stair classification now takes precedence; independently mapped ramps remain routable.
- **Fallbacks could discard level intent.** Disconnected routes with surface/layer/avoidance constraints now fail explicitly rather than switch to an incompatible external graph. Optional unconstrained external results disclose their actual provider and uncertainty.
- **Profiles and presentation could misrepresent evidence.** Altitude is a local snapping hint rather than a fabricated vertical connector. Baseline/provider geometry, profiles, and totals are consistent; charts plot each route against its own distance. UI labels identify approximate heights, and untrusted geographic/instruction text is escaped.
- **Endpoint search appeared broken while typing.** The previous UI only searched on Enter. Both fields now offer debounced local OSM suggestions, visible Search buttons, keyboard selection, loading/empty/error feedback, and cancellation of stale lookups. Editing a selected label invalidates its old coordinates. `/api/places` stays offline; explicit `/api/geocode` prefers local matches before a NYC-biased online lookup, with bounded caching/rate limiting and distinct provider-failure responses.

## Executed checks

| Check | Actual outcome |
|---|---|
| `.venv/bin/python -m pytest -q` on macOS/Python 3.14.3 | **149 passed**, one dependency deprecation warning, 2.60 s |
| Full pytest suite in the built Linux/Python 3.12.16 image | **149 passed**, the same dependency warning, 3.51 s |
| Ruff 0.17.6 `check src tests scripts` | Passed |
| Ruff `format --check src tests scripts` | Passed; 45 files formatted |
| `node --check src/web/app.js` | Passed |
| Python `compileall` for `src` and `scripts` | Passed |
| Frozen lockfile consistency (`uv lock --check --offline`) | Passed |
| `docker compose config --quiet` | Passed |
| `docker compose build` | Passed using locked dependencies and non-root runtime |
| `docker compose up -d --wait` and `/health` | Healthy; 17,979 graph nodes and 42,119 directed edges |
| Final headless browser/API checks against Docker with external requests blocked | All five scenarios passed; zero browser errors; chart distance data, hidden controls, explicit address submission, and HTML-injection regressions passed |
| `scripts/check_search_ui.py` with external requests blocked | Both automatic dropdowns, keyboard/click selection through to a successful route, stale responses, clearing, explicit submission, provider errors and HTML escaping passed |
| HTTP validation | Invalid coordinates returned 422 with request correlation ID; pytest covers malformed constraints, unavailable surfaces, secret redaction, and constrained failures |
| Concurrent HTTP smoke check | Five simultaneous comparisons returned successfully; this is not a load/capacity benchmark |
| Captioned recording and screenshot | [demo.webm](demo.webm), [comparison.png](comparison.png); generated by [the browser recorder](../scripts/record_demo.py) against the running Docker app |

The test warning is Starlette's deprecation of its existing HTTPX TestClient adapter. Tests ran successfully with the locked dependencies; no dependency migration was attempted solely to suppress it. Live ORS credentials and provider availability were not tested; external contracts use mocked responses.

The container suite was executed with the read-only test directory mounted into a disposable container:

```sh
docker compose run --rm --no-deps \
  --volume "$PWD/tests:/app/tests:ro" --entrypoint uv \
  jaunt-navigation run --no-cache --frozen --group dev pytest -q
```

Some initial local commands required sandbox escalation for downloads, browser launch, server binding, and Docker access. The approved reruns completed. The final required checks above passed; initial exploratory failures are not represented as successful checks.

## Geographic scenario results

Final HTTP responses from the rebuilt container, distances in metres. Ascent is from the approximate elevation-aware model.

| Scenario | Baseline distance | Elevation-aware distance | Ascent | Observed behavior |
|---|---:|---:|---:|---|
| High Line versus street, identical coordinates | 1,790.4 | 1,572.1 | 0.8 | Baseline stays on street; aware route follows deck |
| Enter High Line mid-route | 560.9 | 566.6 | 9.3 | Uses mapped stairs to reach deck |
| Brooklyn Bridge, Manhattan to Brooklyn | 1,965.3 | 1,968.2 | 25.4 | Promenade/deck profile and mapped access |
| Street journey beneath viaduct | 1,304.8 | 1,304.8 | 0.6 | Street/underpass; no unnecessary deck access |
| Step-free street journey | 1,187.2 | 1,187.2 | 0.6 | No stairs or explicitly prohibited wheelchair edges/nodes |
| Missing/incorrect access | Deterministic regression fixtures | Explicit failure | — | Missing links/private access cannot invent a constrained route |

The planar baseline deliberately reports ground-height estimates even when its requested route follows a bridge or deck. It is a controlled local comparison, not a measured ORS defect. The first scenario additionally excludes elevated edges so its road alternative is actually a road route.

## Files and purposes

| Files/modules | Purpose |
|---|---|
| `src/engine/osm_parser.py`, `graph_builder.py` | OSM access/direction semantics, node restrictions, vertical graph and node-tag provenance |
| `src/engine/router_2d.py`, `router_elevation.py`, `spatial_snapper.py`, `orchestrator.py` | Surface intent, reusable route-wide avoidance, correct costs/snaps, independent comparison and failure behavior |
| `src/engine/accessibility.py`, `routing_constraints.py` | Shared explicit mobility and elevated-surface predicates |
| `src/engine/segment_classifier.py`, `cue_generator.py`, `interfaces.py`, `elevation_model.py` | Evidence-based classes/cues, correct structure/direction naming, honest elevation contracts |
| `src/engine/ors_client.py`, `osm_ingestor.py`, `geocoding.py` | Validated external geometry/metadata, safe provider failures, atomic XML cache refresh and valid geocoding coordinates |
| `src/api/app.py`, `models.py`, `dependencies.py`; `src/common/types.py`, `config.py` | Compatible HTTP extensions, finite input validation, key-safe errors, stable data paths, preferences/configuration |
| `src/web/` including licensed `vendor/` assets | Offline-capable map/chart UI, per-route distance axes, safe text rendering, explicit search and reliable scenario selection |
| `data/scenarios.json`, `data/README.md` | Reproducible explicit-surface examples and audited genuine OSM provenance; raw XML unchanged |
| `tests/` | Existing scenarios plus access, API, provider, accessibility, topology, avoidance and failure regressions |
| `scripts/record_demo.py`, `src/jaunt/__init__.py` | Reproducible browser verification/recording and working application CLI |
| `Dockerfile`, `docker-compose.yml`, ignore files, `pyproject.toml`, `uv.lock` | Locked packaging, localhost exposure, non-root container, private/cache exclusions and reproducible lint tooling |
| README, `docs/`, historical plan notices | Setup/API examples, research, gap analysis, failure evidence and delivery artifacts |

Remaining Python files received formatting/import cleanup; unrelated behavior was preserved.

## Remaining work and improvements

No configured Git remote or publication account was available, so the source, recording, and shareable submission archive are local deliverables. Nothing has been published externally.

Before production navigation, establish surveyed structure heights/datum and accuracy targets, verify entrances and operational availability with operators, support relation/conditional restrictions and fractional floors, replace node snaps with verified entrance/edge snapping, define scenic/accessibility policies, and benchmark the intended service load. Those decisions require additional data or product requirements; this prototype does not invent them.
