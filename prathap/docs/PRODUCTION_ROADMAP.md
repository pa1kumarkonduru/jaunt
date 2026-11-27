# Production roadmap

This document expands the short “Production perspective” section in `docs/ENGINEERING_WRITEUP.md`. Everything below is a **proposal** relative to the offline batch prototype that ships today — not a claim that these capabilities already exist.

## What is implemented today

- Offline batch map matching over bundled, checksummed OSM GraphML extracts (Manhattan, Singapore CBD, Ang Mo Kio).
- HTTP API returning matched GeoJSON, per-observation matches, heuristic confidence, and optional intended-route progress.
- Three algorithms: `nearest` (product default), forced-match `hmm`, research `hmm_uncertain`.
- Deterministic synthetic edge scenarios (including a Manhattan parallel-street case) plus real GPX import.
- Graded real-world package for annotated AMK with explicit path-proxy limitations.

## Gaps between prototype and production navigation

| Area | Prototype | Production need |
|---|---|---|
| Graph coverage | Three small bboxes | City-scale, versioned extracts with publish/rollback |
| Matching latency | Full-trace batch Viterbi / nearest | Fixed-lag streaming decode for turn prompts |
| Confidence | Heuristic HIGH/MED/LOW | Calibrated probabilities with city/device priors |
| Sensors | GPS (+ optional accuracy) only | Step detection, heading, barometer, dead reckoning |
| Indoor / grade separation | Outdoor OSM only | Indoor graphs + vertical topology |
| Ops | Local Docker demo | SLOs, unmatched/latency telemetry, canaries |
| Privacy | Local upload for demo | Retention limits, purpose binding, deletion |

## Proposed roadmap (ordered)

### 1. Versioned regional graph pipeline

Replace ad-hoc bbox GraphML with a build pipeline that:

- Pulls OSM extracts on a schedule, filters pedestrian modes, and stamps `graph_version` into every match response.
- Partitions cities into tiles with cached STRtrees / contraction hierarchies for candidate search and network distance.
- Supports A/B of graph revisions without redeploying the matcher binary.

### 2. Fixed-lag streaming matcher

Batch Viterbi is fine for post-walk analysis; live navigation needs:

- A sliding window (e.g. 5–15 s lag) that commits matches as evidence stabilizes.
- Explicit holding / “uncertain” UX when the lag window cannot decide — prefer abstention over a wrong turn prompt.
- Keep `nearest` as a low-latency fallback when HMM parameters are uncalibrated for a city (same honesty as this prototype’s default).

### 3. Calibrated confidence and monitoring

- Fit emission/transition parameters per city and device class; report Brier/reliability diagrams on labelled traces.
- Emit product metrics: unmatched rate, mean offset, forced-match rate, progress jitter events, p95 latency.
- Gate releases when forced-match rate rises on canary cities (JAUNT-005 class regressions).

### 4. Sensor fusion and dead reckoning

- Fuse GNSS with pedestrian dead reckoning during gaps (tunnels, malls, underground transfers).
- Use heading/step constraints to break parallel-street ties that pure GPS cannot resolve in Manhattan canyons.
- Treat fusion outputs as another observation channel with its own uncertainty — do not silently overwrite GPS.

### 5. Indoor and accessibility graphs

- Ingest venue floor plans / proprietary indoor networks where OSM is incomplete.
- Model stairs, elevators, and crossing signals so progress and ETA remain meaningful vertically.
- Withhold strong navigation promises until accessibility attributes meet a published completeness bar.

### 6. Privacy, retention, and abuse controls

- Default short retention for raw traces; separate opt-in for model improvement.
- Strip precise coordinates from logs used for latency telemetry.
- Enforce upload size, rate limits, and region allow-lists (prototype already caps uploads at 5 MiB).

## Scaling notes

- Candidate generation should stay geometry-first (spatial index → project); sequence models only rank shortlists.
- Network distance must remain directed and multi-edge-aware; collapsing parallel sidewalks recreates urban-canyon failures.
- Evaluation harnesses should keep separate tracks for synthetic regression, coverage/abstention, and graded annotated references — the same honesty split used in `docs/EVALUATION.md`.

## Non-goals for this submission

- Claiming survey-grade street-section accuracy.
- Claiming HMM primacy or calibrated confidence.
- Shipping streaming, indoor, or IMU fusion in the Docker demo.

The prototype is intentionally small, inspectable, and honest about limits. The items above are the path from that demo to a city-scale pedestrian navigation service.
