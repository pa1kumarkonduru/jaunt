# Failure analysis

## Reconstruction defect (closed)

An implementation defect was found: the initial response emitted one `LineString` by concatenating every snapped position, including across unmatched observations. This could visually imply a walk through buildings. It was corrected by `matcher.reconstruct`, which emits only network-supported candidate transitions as a `MultiLineString`, and skips unmatched/disconnected transitions. `test_same_edge_reverse_and_reconstruction` and `test_missing_and_off_network_are_unmatched` are regression evidence.

A follow-up check found that reconstruction still drew straight lines across parts of curved OSM edges. It also drew a segment across flagged GPS gaps when both observations had matches. Reconstruction now keeps the source vertices between snapped positions, follows directed connections, and splits at flagged gaps. The Manhattan edge used to reproduce the issue retains all 16 source vertices. Regression tests cover curved edges, direction, and gap recovery.

The bundled U-turn now uses a Manhattan trace that reverses along an outbound intended route. The progress response clears the current estimate when the latest observation is off-route or uncertain, and off-route points do not trigger backtrack events.

## Real annotated AMK trace (documented limitation)

Against the 25 Nov 2026 recorder-confirmed annotated loop:

- Baseline HMM **worsens** mean route-distance vs raw GPS and vs nearest (104.2 m vs 100.0 / 99.7 m).
- Path-proxy edge labels (densify+nearest of the annotated reference) give HMM a higher `correctly_matched_percent` (13.0% vs nearest 8.1%), but absolute rates remain low and labels are not surveyed street IDs.
- Baseline HMM still forces ~100% coverage; use `hmm_uncertain` when abstention is required (JAUNT-005 residual).

These results are retained as failure/limitation evidence. Default algorithm is therefore `nearest`.
