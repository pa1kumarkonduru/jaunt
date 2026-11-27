# JAUNT demo checklist

## Start

```sh
docker compose up --build
```

Open `http://localhost:5173`. Verify `http://localhost:8000/health` lists `manhattan`, `singapore-cbd`, and `singapore-amk`, and reports `"default_algorithm":"nearest"`.

## Synthetic OSM demonstration

1. Select **GPS jumps between parallel streets** (Singapore CBD) and load it.
2. Run **nearest** (default), then **hmm_uncertain**, then baseline **hmm** for contrast.
3. Explain the colours: red raw GPS, dashed blue intended route, teal matched path, amber unmatched observations.
4. Use **Missing GPS observations** to show the split and recovery. Use **Genuine U-turn and backtracking** in Manhattan to show reverse movement and events in **Route progress**.
5. Load **Manhattan parallel-street GPS jumps (Pearl Street)** — assignment-preferred NY urban-canyon edge case on the bundled Lower Manhattan graph. Confirm the UI switches to `manhattan`, then compare nearest vs HMM vs `hmm_uncertain` without claiming HMM primacy.

## Real-world GPX demonstration

### Coverage / abstention (no independent reference)

1. Select `singapore-amk`.
2. Upload `data/real/2026-11-24-ang-mo-kio-walk.gpx`.
3. Run each algorithm and compare coverage, unmatched count, heuristic confidence, and runtime.
4. State honestly: functional import, graph selection, matching, and abstention only — **no** physical-path accuracy claim.

### Annotated route-distance + path-proxy edges

1. Upload `data/real/2026-11-25-amk-counterclockwise-partial.gpx`. Convert the recorder-confirmed annotation to GeoJSON, then use **Attach intended route**:

   ```sh
   jq '{type:"LineString",coordinates:[.route_points[]|[.longitude,.latitude]]}' \
     data/real/2026-11-25-amk-counterclockwise-partial-reference.json > /tmp/jaunt-amk-reference.geojson
   ```

2. Point reviewers at `data/real/2026-11-25-amk-reference-evaluation.json`:
   - Route-distance: nearest slightly better than raw; **baseline HMM worse** than nearest.
   - Path-proxy `correctly_matched_percent` derived by densify+nearest of the **annotated reference** (not GPS, not invented street IDs).
   - Turn/end events from the confirmed corner narrative; no stop/backtrack annotations beyond the incomplete loop.
3. Default remains **nearest**. Do not claim HMM primacy.

## API demonstration

Use Swagger at `http://localhost:8000/docs`, or POST a `MatchRequest` to `/api/match` (omit `algorithm` to exercise the `nearest` default).

## Before recording / packaging the demo

- `PYTHONPATH=backend .venv/bin/python -m pytest backend/tests -q`
- `.venv/bin/python scripts/verify_datasets.py`
- `.venv/bin/python scripts/api_smoke.py` (API must be up)
- Do not state that confidence is a calibrated probability or that HMM improves the annotated AMK trace on route distance.
