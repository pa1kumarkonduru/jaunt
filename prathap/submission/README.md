# Submission package checklist

## Include

- [x] Source code, Docker configuration and locally bundled data.
- [x] Root README with setup, API example and dashboard instructions.
- [x] Engineering write-up: `docs/ENGINEERING_WRITEUP.md`.
- [x] Demo guide: `docs/DEMO_CHECKLIST.md`.
- [x] OSM provenance and integrity manifest: `data/README.md`, `data/manifest.json`.
- [x] Synthetic and OSM comparison evidence: `docs/EVALUATION.md`, `data/osm-comparative-evaluation.json`.
- [x] Real GPX recordings under `data/real/` including annotated AMK eval JSON.
- [x] Failure analysis and AI-assisted-development notes.
- [x] Short screen recording: `submission/after-walkthrough.webm` shows the real GPS upload, matched map, live API exchange, and Manhattan backtracking (SHA-256 in `submission/CHECKSUMS.txt`).
- [x] Independent annotated reference + path-proxy edge metrics (not surveyed street IDs).
- [x] Repository URL and clone instructions in the root README.

## Final verification commands

```sh
PYTHONPATH=backend .venv/bin/python -m pytest backend/tests -q
.venv/bin/python scripts/verify_datasets.py
(cd frontend && npm run build)
docker compose up --build -d --wait
# with API up:
.venv/bin/python scripts/api_smoke.py
```

## Required claim boundary

Report honest graded metrics from `data/real/2026-11-25-amk-reference-evaluation.json`. Default matcher is `nearest`. Do not claim HMM improvement on route-distance for that trace, and do not present path-proxy edge labels as surveyed street-section ground truth.
