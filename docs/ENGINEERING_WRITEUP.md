# JAUNT — Reliable pedestrian map matching under noisy GPS

## Problem and assumptions

Pedestrian GPS is especially unreliable around tall buildings, crossings, covered walkways and building entrances. A raw point can lie on a nearby road, inside a building, or on a parallel footpath even when the pedestrian has not moved there. JAUNT is an offline-first prototype that receives timestamped latitude/longitude observations, optionally with reported horizontal accuracy and an intended route, and returns a network-constrained path, per-observation confidence information and route-progress information.

The prototype assumes the selected local OpenStreetMap (OSM) pedestrian graph represents accessible outdoor paths reasonably well. That is an important limitation: OSM footways, crossings, indoor connectors and access restrictions are incomplete or locally inconsistent. No result should be interpreted as ground truth merely because it aligns with an OSM edge.

## Design and algorithm choices

The system bundles small, versioned OSM GraphML extracts for Lower Manhattan, Singapore CBD, and the bounded Ang Mo Kio area used by the supplied real recording. At runtime there is no network download. A loader preserves the directed `MultiDiGraph` structure, edge keys and full edge geometries; this avoids losing directionality or collapsing physically distinct parallel edges. A Shapely `STRtree` filters candidate edges before exact geodesic projection onto every line segment.

Three matching modes are available:

- **Nearest edge (default)** independently selects the closest projected edge candidate. It is fast and transparent, but can switch streets when parallel paths are nearby. It is the product default because the annotated AMK real-world package does not support HMM primacy on route-distance.
- **HMM/Viterbi** uses a Gaussian-like emission score based on candidate offset and a transition score comparing observed displacement with directed network distance. Retained for comparison; it forces a match whenever candidates exist.
- **Uncertainty-aware HMM** adds an explicit unmatched state. It can abstain when evidence is insufficient instead of inventing a network position. Its costs are heuristic scores, not calibrated probabilities. Labelled as research mode in the UI.

Network transition distance includes the remaining fraction of the first edge, directed shortest-path distance between edges, and the partial fraction of the final edge. A disconnected transition is never rendered as a straight-line connection. The matcher reconstructs a `MultiLineString` only for supported network segments.

## Progress, confidence and failure handling

When an intended route is supplied, each matched point is projected onto the route geometry. Progress is measured as cumulative route distance, not simply distance to the nearest route point. Small backward changes are suppressed as jitter; sustained reverse movement is reported as backtracking. Off-route or unmatched observations make current progress/remaining distance unavailable rather than emitting a misleading projection.

Confidence combines candidate offset, candidate separation, transition consistency and a parallel-edge ambiguity penalty. It is deliberately labelled heuristic and should not be interpreted as a probability of correctness. Candidate ambiguity, implausible transitions, missing observations and off-network points reduce confidence or produce unmatched states.

## Validation and evidence

The repository includes deterministic OSM-backed scenarios for noisy walking, parallel jumps (Singapore CBD and Manhattan Pearl Street), missing observations, genuine U-turns, inaccurate readings and off-network movement. The reproducible comparative artifact (`data/osm-comparative-evaluation.json`) evaluates nearest, HMM and uncertainty-aware HMM against independently defined synthetic reference geometries. It deliberately records scenarios where HMM underperforms nearest-edge and where abstention reduces coverage.

A genuine Guru Maps recording captured on 24 Nov 2026 is preserved unchanged at `data/real/2026-11-24-ang-mo-kio-walk.gpx`. It contains 254 timestamped points in the bounded Ang Mo Kio OSM graph. Nearest and HMM force full coverage while uncertainty-aware HMM abstains on a subset. This is valid evidence of import, matching and uncertainty behavior, but not of physical-path accuracy (no independent reference).

A second recording (`2026-11-25-amk-counterclockwise-partial.gpx`) has a recorder-confirmed annotated reference. Evaluation reports route-distance (HMM does not improve vs nearest) and path-proxy `correctly_matched_percent` derived by densify+nearest map-match of that annotated polyline — not of the noisy GPS, and not surveyed street-section IDs. See `docs/EVALUATION.md` and `data/real/2026-11-25-amk-reference-evaluation.json`.

## Production perspective

A production navigation system would use larger versioned regional extracts, partitioned routing/index services, fixed-lag streaming Viterbi rather than batch decoding, monitored accuracy/coverage metrics, device- and city-specific calibration, privacy controls for trace retention, and sensor fusion with step/heading/dead-reckoning signals. Indoor maps and more complete accessibility/crossing attributes would be required before providing strong navigation promises in dense urban environments. The expanded roadmap (implemented today vs proposed next steps, scaling, and explicit non-goals) is in `docs/PRODUCTION_ROADMAP.md`.
