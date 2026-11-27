# AI-assisted development notes

AI tools were used as an engineering aid. Design decisions, implementation scope, verification, and evidence claims were reviewed against executable results rather than accepted automatically.

## Meaningful uses

1. **Implementation scaffolding and review.** AI assistance accelerated the FastAPI/React skeleton, Pydantic request models, and test scaffolding. The resulting logic was then exercised by the regression suite and real API calls.
2. **Algorithm analysis.** AI-assisted code review identified that a plain `nx.Graph` would discard directed parallel-edge identity. The loader was changed to a keyed `MultiDiGraph`; geometry, directionality and network-distance tests were added.
3. **Evaluation instrumentation and documentation.** AI assistance helped structure reference-driven evaluation, the scenario dashboard, provenance documentation, and this submission package. The real recording was retained unchanged, and results are scoped to what can actually be measured.

## An inaccurate AI-generated approach that was rejected/corrected

The first OSM comparison generator interpolated only between an edge’s endpoints. Curved or multi-segment OSM geometries therefore generated supposed “zero-noise” samples that were not actually on the reference path, falsely depressing physical-path correctness. Candidate inspection revealed the discrepancy. The evaluator was changed to sample cumulative distance along the preserved polyline geometry, and the previous result was retained as superseded methodology evidence.

AI also suggested implying that a matched real trace was validation of physical accuracy. That was rejected: the Ang Mo Kio GPX has no independently documented reference route, so it is described as functional matching/uncertainty evidence only.
