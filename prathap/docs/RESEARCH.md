# Research and investigation (Part 1)

This note records what was investigated before locking the JAUNT prototype design. Implementation details live in `docs/ALGORITHM.md` and `docs/ARCHITECTURE.md`; product defaults and evidence live in `docs/DECISIONS.md` and `docs/EVALUATION.md`.

## Map-matching approaches

Noisy time-stamped coordinates are observations; positions on the pedestrian network are the hidden states of interest. Three families were compared for this assignment:

| Approach | Strength | Limitation | Role in JAUNT |
|---|---|---|---|
| Nearest edge / projection | O(E′) per point after spatial index; transparent; easy to debug | Street hopping under parallel-path ambiguity; no sequence memory | **Product default** — supported by annotated AMK route-distance |
| HMM + Viterbi (Newson & Krumm style) | Uses network continuity across the sequence; can reject disconnected hops | O(T·K²); parameters need calibration; forced-match variant invents positions when candidates exist | **Implemented baseline / comparison mode** |
| Particle filter / sequential Monte Carlo | Online-friendly; can carry multimodal belief | Needs a usable motion model and usually extra sensors; harder to reproduce offline | Deferred |

**Selection judgment.** Literature often prefers HMM/Viterbi over independent nearest snapping because transition scores encode network continuity. JAUNT still ships HMM and an uncertainty-aware HMM variant for inspection, but the **runtime default is `nearest`**: on the annotated Ang Mo Kio package, baseline HMM does **not** improve route-distance versus nearest, and forced-match coverage on wrong edges remains a product risk. Do not treat HMM as primary for this submission.

Emission scoring assumes a Gaussian-like horizontal error around each candidate; reported accuracy widens sigma but is not a hard reject bound. Transition scoring compares shortest directed network travel to observed displacement and time; disconnected transitions are never drawn as straight-line joins. Pedestrian speeds above ~3.2 m/s are penalized rather than forbidden so genuine reversals remain possible.

## GPS reliability and system response

Pedestrian GPS in dense cities fails in several distinct ways. The prototype maps each failure mode to a concrete response:

| Failure mode | Effect on matching | JAUNT response |
|---|---|---|
| Poor reported accuracy / multipath | Large candidate sets; parallel-street ambiguity | Widen candidate radius from accuracy; heuristic confidence drops when top candidates are close and on distinct geometries |
| Large sudden jumps | Observation lands on the wrong block or through a building | Network transition cost rejects implausible hops; `hmm_uncertain` may abstain; reconstruction splits rather than bridging |
| Missing / sparse observations (tunnels, indoors, covered walkways) | Gaps in the sequence; weak temporal constraint | Unmatched layers allowed; gap layers skip reconstruction; scenario `missing-gps` |
| Irregular sampling | Transition likelihoods become poorly scaled | Transitions use elapsed time when present; still heuristic — not a calibrated motion model |
| Motion-sensor drift (no raw IMU supplied) | Dead-reckoning paths wander without GPS correction | Out of scope for this prototype; listed as a production fusion item |

Accuracy meters from consumer devices are themselves noisy. Confidence in JAUNT is therefore an **operational heuristic** (offset, candidate separation, transition consistency, parallel-edge penalty), not a calibrated probability of correctness.

## Pedestrian networks from OpenStreetMap

Walkable graphs are built offline from OSM via OSMnx / Overpass into versioned GraphML extracts (`data/*.graphml`, checksums in `data/manifest.json`). The loader keeps a directed `MultiDiGraph`, edge keys, and full geometries so parallel sidewalks are not collapsed into one undirected edge.

**Quality / completeness findings that constrain claims:**

- Sidewalks, crossings, and `highway=footway|path|steps|pedestrian` tagging are inconsistent by city and by mapper.
- Indoor mall connectors, grade-separated crossings, and privately managed paths are often missing or mis-tagged.
- Access restrictions (`access`, `foot`, barriers) are incomplete; the prototype therefore treats the extract as “reasonable outdoor walkability,” not legal or accessibility ground truth.
- Bundled regions: Lower Manhattan (assignment-preferred urban canyon), Singapore CBD, and a bounded Ang Mo Kio clip around the real GPX.

Because the network is incomplete, a matched OSM edge is **not** proof the pedestrian was on that physical sidewalk. Evaluation therefore separates coverage / abstention evidence from graded path-proxy metrics against an annotated reference.

## Route progress research

Turn-by-turn assistance needs “how far along the intended route,” not only “closest point on the polyline.”

Nearest-point-on-route is insufficient when:

1. **Jitter** moves the projected point slightly backward along the line even though the walker did not reverse.
2. **U-turns / backtracking** are real — progress must be allowed to decrease when geometry sustains a reverse move.
3. **Loops / revisits** make a pure closest-point reading ambiguous about which visit is current.
4. **Off-route / unmatched** positions should not invent remaining distance by projecting onto the nearest vertex.

JAUNT therefore measures cumulative distance along the intended route geometry, applies hysteresis so small backward deltas are treated as jitter, emits explicit backtrack events for sustained reverse movement, and withholds current/remaining progress when the observation is off-route or unmatched. This is navigation assistance, not surveyed positioning.

## Sources, assumptions, and limitations

**Sources (verified 24–26 Nov 2026 Asia/Singapore):**

- Newson & Krumm, *Hidden Markov Map Matching Through Noise and Sparseness* (2009): [PDF](https://www.ismll.uni-hildesheim.de/lehre/semSpatial-10s/script/6.pdf)
- OSM pedestrian mapping guidance: [wiki](https://wiki.openstreetmap.org/wiki/Pedestrian)
- OSMnx graph API: [docs](https://osmnx.readthedocs.io/en/stable/user-reference.html)
- Assignment framing: `ASSIGNMENT.md` (Manhattan / dense urban GPS challenge)

**Assumptions:**

- Selected local OSM extracts reasonably represent outdoor pedestrian connectivity for the bundled bboxes.
- Consumer GPS timestamps are usable for ordering; accuracy fields are useful hints, not truth.
- Synthetic catalog scenarios declare reference geometry **before** noise is added; they are labelled synthetic.

**Limitations (do not oversell):**

- HMM is implemented and useful for comparison; it is **not** the product default and does **not** win on annotated AMK route-distance.
- Path-proxy `correctly_matched_percent` densifies an annotated reference polyline and nearest-matches that clean geometry — it is **not** surveyed street-section ID accuracy.
- Confidence is heuristic; indoor / IMU fusion is absent; OSM completeness bounds absolute correctness.
- Real GPX from 24 Nov 2026 remains coverage/abstention evidence only (no independent reference). Graded metrics use the 25 Nov annotated package.
