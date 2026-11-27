# JAUNT project status — 26 Nov 2026

## What is demonstrably working

- Docker-oriented FastAPI/React application with locally bundled GraphML pedestrian networks.
- OSM regions: Lower Manhattan, Singapore CBD/Raffles Place, and bounded Ang Mo Kio. Integrity in `data/manifest.json`.
- Default algorithm **`nearest`**; also HMM/Viterbi and uncertainty-aware HMM.
- Geometry-aware candidates, directed MultiDiGraph transitions, disconnected-path protection, network-only segmented reconstruction.
- GPX/CSV import (5 MiB limit), timestamp ordering, observation identifiers retained.
- Intended-route progress API; dashboard scenario lab (Singapore CBD + Manhattan Pearl Street parallel-jump); offline OSM overlay.
- Annotated AMK evaluation: route-distance, path-proxy edge %, turn/end events.
- Local git repository; submission package includes demo walkthrough recording.

## Current verification evidence

| Check | Result |
|---|---|
| Backend regression suite | 21 passed (26 Nov 2026) |
| Dataset SHA-256 verification | 3/3 bundled regions verified |
| Default algorithm | `nearest` (API + UI + `/health`) |
| Annotated AMK eval | See `data/real/2026-11-25-amk-reference-evaluation.json` |
| API / Docker smoke | `scripts/api_smoke.py` + compose health/match |

## Real-world validation status

- **24 Nov GPX:** functional/coverage only.
- **25 Nov GPX + annotation:** honest graded metrics; HMM does not improve route-distance; path-proxy edges are not surveyed street IDs.

## Submission readiness

Prototype is demo-ready with packaged recording and local git. Remaining user-owned step: publish GitHub remote. Remaining data limitation: no human street-section ID labels; first GPX still without independent reference.
