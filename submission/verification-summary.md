# Verification summary — 27 Nov 2026

| Area | Evidence | Result |
|---|---|---|
| Backend regression | `PYTHONPATH=backend .venv/bin/python -m pytest backend/tests -q` | 33 passed, including curved edges, GPS gaps, and route progress. One upstream deprecation warning |
| Dataset integrity | `.venv/bin/python scripts/verify_datasets.py` | Manhattan, Singapore CBD, Singapore Ang Mo Kio checksums match |
| Frontend | `npm run build` in `frontend/` | Vite production build |
| Default algorithm | API `MatchRequest` + `/health` + UI | `nearest` |
| Real GPX (24 Nov) | Import + match smoke | Functional/coverage only (no independent reference) |
| Annotated AMK (25 Nov) | `data/real/2026-11-25-amk-reference-evaluation.json` | Route-distance + path-proxy edge % + turn/end events; HMM does not improve route-distance |
| API smoke | `scripts/api_smoke.py` | Health, regions, default nearest scenario match |
| Docker Compose | `docker compose up --build -d --wait` | API healthy and dashboard available after both images rebuilt |
| Browser workflow | `submission/after-walkthrough.webm` | Real GPX upload, attached intended route, live `POST /api/match` response, raw/matched map, and three Manhattan backtrack events |

## Claim boundary

- Do **not** claim HMM primacy or calibrated confidence.
- Path-proxy `correctly_matched_percent` is densify+nearest of the annotated reference polyline, not human street-section labels.
- First GPX remains coverage/abstention evidence only.
