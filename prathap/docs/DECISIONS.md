# Decisions

- **Default algorithm = `nearest`:** Real annotated AMK evaluation (25 Nov 2026) shows baseline HMM does **not** improve route-distance (104.2 m vs nearest 99.7 m). Path-proxy edge labels can favour HMM on that one trace, but forced-match coverage on wrong edges remains a product risk (JAUNT-005). The API and UI therefore default to `nearest`. See `data/real/2026-11-25-amk-reference-evaluation.json`.
- **`hmm_uncertain` is the research / abstention mode:** Use when unmatched states are useful. It is not the default.
- **Baseline `hmm` retained for comparison only:** Forced-match Viterbi remains available; UI and docs steer away from treating it as primary.
- **Offline graph runtime:** Graph acquisition belongs to a build step so matching remains offline.
- **No invented OSM or validation data:** Bounded OSM GraphML extracts and genuine GPX recordings are bundled. Synthetic scenarios remain visibly labelled.
- **Path-proxy edge labels from annotated reference only:** `correctly_matched_percent` for the AMK annotated case is derived by densifying the recorder-confirmed reference polyline and nearest-edge map-matching that clean geometry — never by labelling the noisy GPS itself, and never by inventing street-section IDs.
- **Heuristic confidence:** Useful operational signal, including a parallel-edge ambiguity penalty; never stated as probability of correctness.
