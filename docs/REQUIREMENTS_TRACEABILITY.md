# Requirements traceability

| Requirement | Evidence | Status |
|---|---|---|
| Research and design | `docs/RESEARCH.md`, `docs/ARCHITECTURE.md`, `docs/ENGINEERING_WRITEUP.md` | Documented |
| HTTP API and GPS import | `/api/match`, `/api/import/gpx`, `/api/import/csv`, README curl example | Per-point matches, GeoJSON, confidence and progress |
| Offline OSM and local startup | `docker-compose.yml`, `scripts/verify_datasets.py`, `data/manifest.json` | Three bundled pedestrian networks |
| Matching and uncertainty | `backend/app/matcher.py`, navigation and route geometry tests | Nearest baseline, Viterbi comparison, and uncertainty-aware abstention |
| Route progress and backtracking | `backend/tests/test_route_progress.py`, Manhattan U-turn | Regression coverage for jitter, reversal, signal gaps, and off-route observations |
| Visual comparison | Dashboard, reviewer demo | Raw GPS, corrected path, intended route, and progress panel |
| Real-world validation | `docs/EVALUATION.md`, `data/real/` | 845 observations against a recorder-annotated route; mean improvement of 0.341 m with nearest |
| Edge cases and fixes | `docs/FAILURE_ANALYSIS.md`, bundled scenarios, backend tests | GPS loss, U-turn, inaccurate readings, off-network movement, and parallel streets |
