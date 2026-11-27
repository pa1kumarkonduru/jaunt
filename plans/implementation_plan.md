# Implementation plan and delivery record

## Phase 1 — Geographic foundation

- [x] Acquire and bundle bounded OSM pedestrian graphs for Manhattan and Singapore CBD.
- [x] Record provenance, licence, bounding boxes, counts, and SHA-256 checksums.
- [x] Load GraphML as a directed `MultiDiGraph` with edge-key identity and geometry preservation.
- [x] Add bounded Ang Mo Kio coverage for the supplied real recording.

## Phase 2 — Matching and uncertainty

- [x] Implement geometry projection and nearest-edge baseline.
- [x] Implement HMM/Viterbi emissions and directed network transitions.
- [x] Handle partial-edge distances, same-edge movement, reverse direction, missing candidates, and disconnected paths.
- [x] Add separate uncertainty-aware HMM with explicit unmatched state.
- [x] Keep all confidence language heuristic/non-calibrated.

## Phase 3 — Navigation intelligence

- [x] Support intended route input and route distance/progress/remaining distance.
- [x] Suppress small GPS-jitter regressions.
- [x] Detect genuine backtracking.
- [x] Return unavailable progress for off-route/unmatched spans rather than false precision.

## Phase 4 — Application and import

- [x] GPX and CSV import with coordinate/timestamp validation and 5 MiB limits.
- [x] Preserve original observation identifiers; sort fully timestamped requests chronologically.
- [x] Add Leaflet comparison dashboard, algorithm selector, scenario lab, real upload, and region selector.
- [x] Render bundled OSM overlay when online tiles are disabled.

## Phase 5 — Evidence and verification

- [x] Implement deterministic OSM-backed scenarios and reference-driven comparison artifacts.
- [x] Preserve a real GPX recording and record its checksum.
- [x] Run backend tests, dataset integrity verification, and frontend production build.
- [ ] Add an independently documented outdoor reference route for quantitative real-world accuracy metrics.
- [ ] Record the final short demo video using `docs/DEMO_CHECKLIST.md`.
- [ ] Run final Docker smoke test in the submission environment and record command output.

## Exit criteria for submission

The code and demo are ready when the checklist in `submission/README.md` is complete. The only evidence blocker for an accuracy claim is the independently documented real-world reference route; the prototype should describe this limitation directly if it remains unresolved.
