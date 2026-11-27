# Algorithm

**Default:** `nearest` — project each observation to the closest walkable edge candidate. Chosen because real annotated AMK evaluation does not support HMM primacy on route-distance (see `docs/DECISIONS.md`).

For observation *t*, candidates are projections on walkable edges within `min(120m, max(25m, 3 × reported_accuracy))`. Each candidate emission is a log Gaussian-style distance score.

**`hmm` (forced-match Viterbi):** Maximizes emission plus a transition penalty based on shortest pedestrian-network distance versus observed geodesic movement and elapsed time. Missing candidate layers become unmatched; otherwise every observation with candidates is forced onto an edge.

**`hmm_uncertain` (research / abstention):** Each time layer includes a real UNMATCHED state with log emission −4.5. Matched↔UNMATCHED transitions cost −3.5 and UNMATCHED self-transitions −1.5. Use when abstention is useful; not the product default.

Confidence is a heuristic (not calibrated probability): offset, separation from the next-best candidate, predecessor continuity, and an extra parallel-edge ambiguity penalty when the top two candidates sit on distinct physical geometries. HIGH/MEDIUM/LOW/UNMATCHED classes are operational signals only.

Reconstruction returns a GeoJSON `MultiLineString` of network-supported candidate-to-candidate transitions. Unmatched layers, long gaps, and disconnected paths split output rather than creating straight-line joins.

Intended-route progress projects matched positions onto each route segment with jitter hysteresis and backtracking detection. This is heuristic navigation assistance, not ground-truth positioning.

Evaluation is reference-driven. For the annotated AMK package, path-proxy edge labels come from densify+nearest map-match of the **annotated reference polyline**, never from labelling the noisy GPS.
