# Initial plan — JAUNT pedestrian map matching

**Date:** 24 Nov 2026  
**Objective:** deliver a local, inspectable prototype that maps noisy pedestrian GPS observations to a real walking network without concealing uncertainty.

## Problem framing

In dense urban areas, a pedestrian GPS reading can fall inside a building, on a parallel street, or on a nearby road rather than a footpath. A useful system needs to combine geometric proximity with the temporal and topological constraints of a walking network. It must also distinguish normal GPS jitter from genuine reverse movement and avoid inventing continuity through disconnected network segments.

## Questions to resolve

1. Which network candidate explains each GPS observation?
2. Does the sequence of candidates describe physically plausible pedestrian movement?
3. When should the system abstain rather than snap an observation to an edge?
4. How should intended-route progress respond to jitter, U-turns, and off-route movement?
5. What evidence is sufficient to claim an improvement?

## Alternatives considered

| Approach | Benefit | Limitation | Decision |
|---|---|---|---|
| Nearest edge | Simple, fast, interpretable | Independent snaps can hop across nearby paths | Retain as baseline |
| HMM/Viterbi | Uses a whole observation sequence and network transitions | Heuristic parameterisation, can still force a state | Retain as baseline sequence model |
| HMM with unmatched state | Can report insufficient evidence | Lower coverage; costs are not calibrated | Retain as experimental comparison mode |
| Particle filter | Supports streaming and motion-state modelling | Requires more tuning/sensor assumptions than evidence supports | Defer |

## Architecture decisions

- Bundle small versioned OSM extracts and keep runtime matching offline.
- Preserve a directed `MultiDiGraph` with edge keys and full geometries.
- Use a spatial index for candidate discovery, then exact geodesic projection onto edge segments.
- Use directed, partial-edge shortest-path distance for transition scoring.
- Return network-supported path segments only; do not render a straight connection across uncertainty or disconnected graph components.
- Treat confidence as an explicitly heuristic operational signal, not as a calibrated probability.

## Validation strategy

1. Deterministic OSM-backed synthetic scenarios: noisy walk, parallel streets, GPS gaps, U-turn, high inaccuracy, and off-network movement.
2. Reference-defined OSM comparison covering nearest, HMM and uncertainty-aware HMM, including coverage and failures.
3. Upload a genuine GPX recording and preserve it unchanged.
4. Obtain an independently documented reference route before publishing physical-path accuracy claims.

## Non-goals for this prototype

- City-scale coverage or a live global OSM download service.
- Calibrated probability-of-correctness estimates.
- Indoor navigation or sensor fusion.
- Claiming accuracy from a matcher-derived reference route.
