# Requirement review and implementation decisions

Reviewed 27 November 2026 against the supplied assignment and existing source. This review supersedes the broad claims about routing engines and terrain models in the initial planning documents. The assignment requests a locally runnable **prototype**; production navigation accuracy is not established by synthetic elevations or passing software tests.

## Requirement understanding

Deliver a single-command Docker application with a walking-route HTTP API and visual comparison at the High Line and Brooklyn Bridge. Routes must use real network geometry, preserve vertical separation, enter/exit only through mapped access, classify segments, show ascent/descent, and explain meaningful level changes. Research must distinguish topology from height; validation must include normal routes, street-only travel, and damaged geographic data. Source, setup examples, a short demo, and a concise engineering write-up form the submission.

The existing architecture already supplies FastAPI, frozen OSM XML, parser/graph builder, two local routing strategies, a spatial snapper, elevation provider, segment classifier, cue generator, external ORS adapter, and a browser comparison. The implementation extends these components instead of introducing a second routing stack or database.

## Gaps, priority, and disposition

| Priority | Missing or ambiguous requirement | Why it matters | Decision or recommendation |
|---|---|---|---|
| **Critical** | Coordinates alone cannot identify street versus deck. | A mathematically valid path can begin on the wrong surface. | Keep explicit semantic endpoint surfaces and raw layers; bound snaps; treat elevation as nearby model evidence. Auto remains a heuristic. |
| **Critical** | Failure behavior for missing access/disconnected graphs is unspecified. | A fallback can discard surface constraints and imply an impossible transfer. | Fail constrained local requests clearly; never invent network links or silently hand them to an engine lacking those constraints. Test damaged graphs. |
| **Critical** | Street endpoint selection is not a street-only path constraint. | A shortest path can climb onto the High Line between two street endpoints while a ground-height baseline hides it. | Add explicit `avoid_elevated` graph filtering and assert actual `traversed_layers`/`traversed_surfaces`; use it in the road-versus-deck example. |
| **Critical** | Access restrictions on nodes as well as ways. | Public walking ways can join a private elevator or closed passage node. | Apply explicit `foot` permission/restriction before generic `access` to both; preserve disconnected runs across denied nodes. |
| **High** | Meaning of “standard 2D” and a fair comparison. | An intentionally weak baseline can be mistaken for observed ORS behavior. | Label it a local planar control over genuine OSM topology. Document existing ORS bridge interpolation; use optional independent baseline endpoint choices for the requested street/deck comparison. |
| **High** | Required height accuracy, datum, and confidence are undefined. | `layer` is not height, and a detailed chart can imply surveyed precision. | Expose/document approximate model provenance; prefer valid OSM `ele` without calling it surveyed. Accuracy targets and surveyed data are a product/data decision. |
| **High** | Ramp channels on stairs and scope of “accessible.” | `steps+ramp=yes` can be a bicycle channel; treating it as a full ramp allows stairs in step-free paths. | Stairs take precedence; model distinct ramps separately. `accessible` means avoiding mapped stairs and explicit `wheelchair=no` nodes/edges, not verified wheelchair accessibility. Width/grade/operation policy requires clarification before production. |
| **High** | `layer`, structural identity, and elevator `level` are different concepts. | Hardcoding one layer per named structure fragments valid walks or connects unrelated levels. | Preserve explicit node topology and guarded named-structure continuity; only explicit access evidence may bridge independently separated surfaces. Inconsistent/unsupported tags remain limitations. |
| **High** | API validation and error contracts. | Non-finite values, conflicting surface/layer constraints, unsupported endpoints, and disconnected paths must be distinguishable. | Validate finite bounded coordinates and options, preserve existing route fields, use documented validation/unavailable responses, and regression-test API schemas. |
| **High** | Endpoint connectors are not walking-network geometry. | A straight snap can cross a wall or level boundary even if the graph route is correct. | Keep backward-compatible endpoint geometry but flag connectors as unverified and expose snap distances. Verified arbitrary-coordinate access needs point-to-edge and entrance-aware snapping. |
| **High** | Park hours, temporary barriers, conditional access, and elevator outages. | The snapshot cannot establish current availability. | Document these as unsupported; do not invent hours/outage rules or describe a route as currently open. A live operator source and time-aware routing policy need business clarification. |
| **Medium** | Pedestrian direction semantics differ from car direction. | Ordinary street `oneway=yes` can incorrectly forbid reverse walking. | Honor explicit pedestrian direction restrictions; do not apply generic motor direction to ordinary road classes. |
| **Medium** | Zero-length routes, low cost multipliers, and profile/geometry consistency. | A one-position LineString is invalid; an inadmissible A* heuristic can choose the wrong path. | Return valid zero-walk geometry and keep the heuristic below all eligible edge costs. Cover them with focused regressions. |
| **Medium** | Offline operation and repeatable data provenance. | A demo depending on live map fetches or unknown snapshots is hard to reproduce. | Default to frozen extracts, record checksums/counts and honest unknown acquisition time in [the data audit](../data/README.md). Distinguish optional public tiles/search/external routing from local calculations. |
| **Medium** | Observability, privacy, and deployment authorization. | Diagnostics should identify failures without exposing API keys; coordinates are sensitive. | Reuse request tracing, sanitize secrets, and restrict diagnostic retention for deployment. No user/accounts model is required for the local demo; public authentication and retention policy need deployment requirements. |
| **Medium** | Scale, latency, concurrency, and availability targets. | An in-memory NetworkX prototype is not a city-scale service guarantee. | Build the graph once per process, reuse indexes, avoid request-time mutation, and keep dependency/data errors explicit. Benchmark real target loads before selecting worker/cache/graph technology. |
| **Low** | Repository hosting and demo publication destination. | A local source tree is not automatically a submitted GitHub repository or public recording. | Deliver repository contents and a reproducible demo artifact/script locally. Publishing to an account requires a known destination and explicit publication instruction. |

## Assumptions and unresolved business choices

- The frozen corridors are the supported local routing scope. External routing is optional; it cannot guarantee local surface constraints.
- Distances and effort are estimates. Synthetic ground/deck heights illustrate structural relationships; the implementation does not claim vertical survey accuracy.
- Explicit mapped stairs, ramps, elevators, and qualified same-structure shared-node continuity establish graph connections. Proximity alone does not.
- Existing request defaults and response fields remain compatible. A separate optional baseline choice makes the street-versus-deck intent explicit.
- The existing scenic preference and stair cost remain prototype preferences. Production priorities between shortest distance, scenery, exertion, and accessibility require product confirmation.
- There is no persistent application database or user state, so no schema migration or transactional data change is needed. Graph snapshots should be rebuilt and validated when source data changes.

Unresolved business decisions are the required accuracy and routing safety scope, real-time closure policy, verified accessibility criteria, scenic preference defaults, public-service authentication/privacy policy, and performance SLOs. These do not prevent a clearly labelled offline prototype; they prevent calling it a verified production navigation service.

For a concrete comparison at identical coordinates, choose the deck for the elevation-aware route and street for the independent baseline:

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

Omit `baseline_options` to use the same endpoint constraints for both algorithms. The independent baseline object specifies its own endpoints; it does not inherit the elevation-aware surface selections. Both routes still follow mapped OSM topology. Combined with street endpoint selectors, `avoid_elevated=true` filters elevated intermediate graph edges; endpoint constraints alone cannot guarantee a street-only route.

## Implementation sequence and files

1. **Audit before editing:** inspect README/plans, API/domain contracts, graph/parser, routers/snapper, elevation/cues, UI, tests, Docker and bundled XML; verify primary research. Record actual counts, tags, IDs and hashes in `data/README.md`; condense findings in `docs/writeup.md`.
2. **Fix graph/access semantics:** update `src/engine/osm_parser.py`, `graph_builder.py`, `segment_classifier.py`, and `cue_generator.py`; keep restrictive nodes disconnected, stair precedence, explicit pedestrian direction, authoritative node elevation, and correct ascent/descent destinations. Add `tests/test_osm_access_semantics.py`.
3. **Fix routing contracts:** update `spatial_snapper.py`, `router_2d.py`, `router_elevation.py`, and `orchestrator.py`; share accessibility predicates in `src/engine/accessibility.py` for height hints, constrained failures, admissible search, zero-walk geometry, and connector metadata. Add `tests/test_routing_contracts.py`.
4. **Make comparison concrete:** extend `src/api/models.py` and `src/api/app.py` compatibly with optional baseline endpoint constraints; show road and High Line alternatives at the same coordinates in `src/web/`. Reuse current map/profile/cue rendering; add API regression coverage.
5. **Package and verify:** preserve `docker compose up`, locked dependencies, bundled data, health checking, and setup/API examples in Docker/README configuration. Run the existing suite plus targeted regressions, formatting/lint and image/container checks where available. Report actual executions, including environmental failures, without inferring a pass.
6. **Review deliverables:** check the five geographic scenarios and incomplete-data regressions; verify clear provenance/limits, update `docs/demo_guide.md`, and produce a short local demonstration where recording tooling permits.

## Validation and meaningful failure analysis

| Scenario | Evidence/expected behavior |
|---|---|
| High Line deck walk | `tests/test_scenarios.py`: deck classification/cues, no unnecessary stairs. Compare the same coordinate pair with explicit street baseline endpoints and `avoid_elevated=true`; inspect actual traversed surfaces to prove the road alternative. |
| High Line mid-route entry | A route from street to deck must traverse a mapped access category and show ascent. |
| Brooklyn Bridge, Manhattan to Brooklyn | Genuine promenade geometry and a continuous illustrative elevated profile; the planar control reports its ground approximation. This does not establish an ORS defect. |
| Street journey beneath the High Line | Remains street-level with no unnecessary vertical access; explicit street choice removes endpoint ambiguity. |
| Step-free request | Excludes mapped stairs and explicit `wheelchair=no` nodes/edges; does not promise measured gradient/width or operating elevators. |
| Incomplete or incorrect geography | Fixtures with missing access/disconnected paths and denied passage/elevator nodes cannot invent transfers; constrained requests fail instead of escaping to an unconstrained provider. |

**Cause and fix:** visual QA found the supposed street baseline still traversed High Line nodes between its correctly selected street endpoints. Its planar elevation profile displayed ground heights, concealing the elevated network usage. Endpoint snapping was correct; the missing requirement was a route-wide exclusion. Explicit `avoid_elevated` graph filtering now prevents the intermediate climb, and regression checks inspect actual traversed layers/surfaces rather than accepting ground-only profile labels as evidence.

Node-level access checks were also absent from graph construction. A publicly tagged way could therefore pass through an explicitly private node/elevator. The audited bundled files contain examples including elevator node `11136536202` (`access=private`) and gate `9109739058` (`foot=private`). Blocking denied nodes and retaining separate valid edge runs corrects the connection without changing source OSM. Regression tests prove private passage/elevator failure and explicit foot-permission precedence. A second regression corrects stairs carrying `ramp=yes`: treating a channel as an independent ramp made step-free routing unsafe. Stair semantics now win; a separately mapped ramp remains eligible.

**Remaining failure modes:** source OSM can be incorrectly permissive; a shared node can itself be a mapping error; named-structure recognition is heuristic; relation restrictions and dynamic access are not enforced; short endpoint connectors can cross an obstacle; height approximation can produce inaccurate slopes. Tests establish software behavior against the provided data and fixtures, not field truth. Actual executed checks belong in the final delivery results, separate from this validation strategy.
