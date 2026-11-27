# Evaluation methodology and results

Run `PYTHONPATH=backend .venv/bin/python scripts/evaluate.py data/scenarios/synthetic_grid_evaluation.json --out data/evaluation-results.json`.

The included result is a deterministic **synthetic controlled-fixture** evaluation, not real-world or OSM ground truth. The reference route was defined before generating observations. It uses three observations: raw mean deviation is 10.205 m; nearest-edge mean is 7.782 m; HMM mean is 1.853 m. All methods cover 3/3 observations; processing times are machine-specific. Correct-street percentage is intentionally null because no independently labelled edge truth exists for that fixture.

The independent audit's longer real-OSM, labelled-edge evaluation is preserved at `docs/audit/EVALUATION_RESULTS.md`. It demonstrates that HMM is not uniformly better than nearest-edge: Singapore σ=20 and the short-interval lateral-spike stress trace regress. This remains a documented model limitation (JAUNT-006), not a claim of resolution.

Evaluation correction (Phase 5): the first `compare_osm_models.py` artifact sampled endpoint chords rather than each OSM edge's full polyline. This made nominal zero-noise samples fall off curved geometries and falsely depressed physical-path correctness. The script now samples cumulative length along the preserved edge geometry. The original artifact is retained only as superseded methodology evidence; regenerate before comparing models.

## Real-world execution — Ang Mo Kio, 24 Nov 2026

The original recording is `data/real/2026-11-24-ang-mo-kio-walk.gpx`: 254 timestamped observations around 5 Ang Mo Kio Ave 2A. A dedicated bounded OSM graph covers `[103.8680, 1.3760, 103.8730, 1.3800]`. The API imported all 254 observations; nearest and HMM force full coverage while `hmm_uncertain` abstains on a subset. This remains a **functional/coverage** demonstration only — no independent reference route.

## Real-world annotated route: 25 Nov 2026 (route-distance + path-proxy edges)

The recorder supplied a separate map annotation and route narrative for `2026-11-25-amk-counterclockwise-partial.gpx`, stored in `data/real/2026-11-25-amk-counterclockwise-partial-reference.json` (not derived from matcher output).

Regenerate with:

```sh
PYTHONPATH=backend .venv/bin/python scripts/evaluate_real_reference.py \
  data/real/2026-11-25-amk-counterclockwise-partial.gpx \
  data/real/2026-11-25-amk-counterclockwise-partial-reference.json
```

### Route-distance (845 observations)

| Method | Mean (m) | Coverage |
|---|---:|---:|
| Raw GPS | 100.047 | — |
| nearest | 99.706 | 100% |
| hmm | 104.220 | 100% |
| hmm_uncertain | 100.740 | 96.8% |

Baseline HMM does **not** improve this trace under route-distance.

### Path-proxy edge correctness

Edge labels are produced by densifying the annotated reference polyline and nearest-edge map-matching that **clean** geometry onto the OSM network (12 unique physical edges; 53 densified samples). This is **not** human street-section labelling and **not** labelling of the noisy GPS.

| Method | correctly_matched_percent | correct_edge_count |
|---|---:|---:|
| nearest | 8.05 | 68 |
| hmm | 13.02 | 110 |
| hmm_uncertain | 8.17 | 69 |

HMM scores higher on this path-proxy metric while still losing on route-distance. Product default remains `nearest` (see `docs/DECISIONS.md`). Absolute correctness is low — expected for noisy GPS against a coarse annotated loop — and must not be inflated.

### Events

Recorder-confirmed corner turns (NW, SW, SE) and incomplete-loop end are listed in the evaluation JSON. No independent stop/backtrack annotations beyond that end event.

## Graded framing (ASSIGNMENT §6)

Report the metric package above honestly. Do **not** claim “accuracy proven” or HMM primacy. The package meets the metric list with explicit limitations: path-proxy labels rather than surveyed street IDs; first GPX still coverage-only.
