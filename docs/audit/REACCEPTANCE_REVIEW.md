# JAUNT — Independent Re-Acceptance Review

**Reviewer role:** Independent Principal Geospatial / Algorithm / QA re-acceptance  
**Project path:** `/Users/prathapbezawada/Documents/V2/RD/Project J`  
**Executed:** 24 Nov 2026, Asia/Singapore  
**Method:** Re-ran original audit driver unchanged; re-ran backend pytest; regenerated corrected OSM comparative evaluation; executable behavioral checks for disputed API findings; code inspection. **No production application code was modified.**

**Re-acceptance verdict: CONDITIONAL PASS on remediation of prior CRITICAL engineering defects — NOT submission-ready**

Prior CRITICAL topology/Docker-config/checksum defects are independently verified closed. Claimed corrected zero-noise OSM figures reproduce. Mandatory real-world GPS validation remains incomplete, so final assignment acceptance is still blocked.

---

## 1. Executive summary

| Area | Verdict |
|---|---|
| Claimed zero-noise OSM results | **REPRODUCED** (SG 22/24, MH 23/24; coverage 100%; candidate recall 100%; all three algorithms) |
| Backend regression suite | **14 passed** |
| Original independent scenarios (14 + integrity extras) | **21/21 PASS** (original driver) |
| Original API static probes in audit driver | **10 PASS / 2 FAIL** — the two FAILs are **stale assertions**; behavioral tests PASS |
| Corrected OSM comparative evaluation | **RUN** — methodology valid; does not artificially inflate accuracy |
| Remaining CRITICAL implementation defects | **None verified open** |
| Remaining HIGH | **JAUNT-008 OPEN**; **JAUNT-005 PARTIALLY RESOLVED**; **JAUNT-006** documented limitation |
| Real-world readiness | **NOT READY** (`data/real/` empty) |
| Final submission readiness | **BLOCKED** by mandatory real-world validation (+ Docker/browser still environment-unverified) |

### Finding status counts (18)

| Status | Count |
|---|---|
| CLOSED | **13** |
| PARTIALLY RESOLVED | **2** |
| OPEN | **1** |
| ACCEPTABLE DOCUMENTED LIMITATION | **1** |
| BLOCKED | **0** |
| NOT VERIFIED | **1** *(Docker runtime only; config CLOSED under JAUNT-002)* |

Primary classification used in §3 treats JAUNT-002 as **CLOSED** (config) with runtime noted separately as environment-limited. Compact table also in `FINDING_STATUS.md`.

---

## 2. Verification executed (actual results)

| Suite | Command / locus | Result |
|---|---|---|
| Backend pytest | `PYTHONPATH=backend .venv/bin/python -m pytest backend/tests -q` | **14 passed**, 1 Starlette deprecation warning |
| Original audit driver (unchanged) | `scripts/audit/independent_verification.py` | scenarios **21 PASS**; API **10 PASS / 2 FAIL** (stale); `hmm_worse_than_nearest_detected: true` |
| Corrected OSM comparison | `scripts/compare_osm_models.py` → `data/osm-comparative-evaluation.json` | Zero-noise claims reproduced; full noise matrix captured |
| Synthetic demo-grid evaluation | `scripts/evaluate.py data/scenarios/synthetic_grid_evaluation.json` | Raw 10.205 / nearest 7.782 / HMM 1.853 reproduced |
| Dataset checksums | `scripts/verify_datasets.py` | Manhattan + Singapore match `data/manifest.json` |
| Behavioral API (disputed findings) | TestClient: timestamp sort, 5 MiB upload 413, HDOP ignored | **PASS** |
| `npm audit` (frontend) | `frontend/` with Vite **6.4.6** | **0 vulnerabilities** |
| Docker Compose runtime | `docker` binary absent | **NOT VERIFIED** |
| Browser E2E | No interactive browser in this environment | **NOT VERIFIED** |
| Real-world recorder trace | `data/real/` | **PENDING** (empty aside from placeholder) |

Artifacts:

- `/Users/prathapbezawada/Documents/V2/RD/Project J/data/audit/independent_verification_results.json` (regenerated this run, Asia/Singapore 16:25)
- `/Users/prathapbezawada/Documents/V2/RD/Project J/data/osm-comparative-evaluation.json` (regenerated this run)

---

## 3. Finding-by-finding status (all 18)

### CRITICAL

#### JAUNT-001 — Undirected graph collapse — **CLOSED**
- **Evidence:** `graph.net` is `nx.MultiDiGraph`; independent driver `graph_undirected_collapse` PASS with Singapore 1444=1444 and Manhattan 4254=4254 directed edges retained.
- **Notes:** Directed transition semantics restored (`network_distance` no longer treats reverse motion as free on the same undirected edge).

#### JAUNT-002 — Docker data root mismatch — **CLOSED** (runtime **NOT VERIFIED**)
- **Evidence:** `JAUNT_DATA_DIR` honored in `graph.py`; `backend/Dockerfile` sets `ENV JAUNT_DATA_DIR=/app/data`; compose sets the same and mounts `./data:/app/data:ro`. Without the env var, container default would still resolve to `/data`; with the env var the mount matches.
- **Caveat:** Original audit driver’s static probe now PASSes because the literal string `parents[2]` is gone (it uses `.parent.parent.parent`). That probe text is stale; the env-based fix is the real closure. Full `docker compose up` was **not** executed (`docker` missing).

#### JAUNT-003 — ASSIGNMENT.md missing — **CLOSED**
- **Evidence:** `/Users/prathapbezawada/Documents/V2/RD/Project J/ASSIGNMENT.md` is present (UTF-8, ~322 lines). Independent driver JSON from this run still recorded `assignment_md_present: false` because the file appeared after that driver start; a subsequent existence check is **true**.
- **Notes:** Presence closes the process blocker. Mandatory **real-world validation** inside the assignment remains unmet (see JAUNT-008).

### HIGH

#### JAUNT-004 — Genuine U-turn / BACKTRACK — **CLOSED**
- **Evidence:** Unmodified scenario `05_genuine_uturn` PASS with multiple `BACKTRACK` events; `06_sustained_backtracking` ends at 0 m progress; pytest `test_progress_allows_real_backtrack_and_suppresses_jitter` PASS. Geometry is primary; continuity is tie-break only.

#### JAUNT-005 — High-noise 100% coverage with wrong edges — **PARTIALLY RESOLVED**
- **Evidence:** Baseline `hmm` / `nearest` still report **100% coverage** on severe/long noisy cases while edge correctness collapses (expanded audit eval + comparative matrix). Separate `hmm_uncertain` introduces an explicit unmatched Viterbi state and abstains (e.g. Singapore `severe_noise` coverage **0%**; Manhattan `severe_noise` **8.3%**). Regression `test_uncertainty_viterbi_abstains_on_isolated_jump_and_recovers` PASS.
- **Assessment:** Forced-match defect remains for default/`hmm`; mitigated only when callers select `hmm_uncertain`. Not fully closed.

#### JAUNT-006 — HMM worse than nearest — **ACCEPTABLE DOCUMENTED LIMITATION**
- **Evidence:** Unmodified expanded OSM eval still sets `hmm_worse_than_nearest_detected: true` (Singapore σ=20 edge 53% vs nearest 91%; stress HMM 0% vs nearest 60%; Manhattan σ=8 HMM 0% vs nearest 24%). Comparative matrix likewise shows frequent HMM regressions under noise. Calibration experiments were documented as reverted in the remediation tracker.
- **Assessment:** This is an algorithmic/model limitation under current parameters, not an unacknowledged implementation bug. HMM is **not** required to win every scenario; claims of uniform superiority would still be false.

#### JAUNT-007 — Manhattan checksum drift — **CLOSED**
- **Evidence:** Manifest SHA-256 matches on-disk GraphML for both regions; `verify_datasets.py` and integrity scenarios PASS.

#### JAUNT-008 — Real-world validation absent — **OPEN**
- **Evidence:** `data/real/` has no recorder GPX/CSV. ASSIGNMENT §6 explicitly requires at least one genuine real-world noisy recording as primary validation.
- **Impact:** **Mandatory submission blocker.**

### MEDIUM

#### JAUNT-009 — GPX HDOP as metres — **CLOSED**
- Behavioral: GPX `<hdop>1.2</hdop>` → `accuracy_m is None`. Independent API check `hdop_misused_as_metres: false`.

#### JAUNT-010 — Observations not timestamp-sorted — **CLOSED**
- Behavioral + pytest: reverse-chronological fully-timestamped payload returns match IDs `['earlier','later']`. Partial-timestamp batches are left unsorted (documented behavior).
- Original audit driver still hard-codes this check as FAIL with outdated note — **ignore as stale**.

#### JAUNT-011 — No upload size limit — **CLOSED**
- Behavioral + pytest: CSV/GPX bodies > `MAX_UPLOAD_BYTES` (5 MiB) return **413**.
- Original audit driver still hard-codes FAIL — **ignore as stale**.

#### JAUNT-012 — Confidence ignores transition / weak ambiguity — **CLOSED**
- Ambiguous equal-distance candidates + poor transition → **LOW** (score 0.0 in supplemental check). Pytest `test_ambiguous_candidates_are_not_high_confidence` PASS. API still disclaims non-calibrated probability.

#### JAUNT-013 — Published evaluation only demo-grid — **CLOSED**
- Corrected OSM artifact published at `data/osm-comparative-evaluation.json` with edge-correctness, coverage, candidate recall, and incorrect-accepted fields. Demo-grid synthetic remains a controlled fixture and is clearly labelled.

#### JAUNT-014 — Offline network layer — **PARTIALLY RESOLVED**
- API `GET /api/regions/{region}/geometry` returns FeatureCollection (Singapore 1444 features verified). Frontend does **not** yet consume/render that overlay.

#### JAUNT-015 — npm vite/esbuild vulnerabilities — **CLOSED**
- Direct Vite **6.4.6**; `npm audit` → **0 vulnerabilities** this run.

### LOW

#### JAUNT-016 — O(E) candidate scan — **CLOSED**
- Shapely `STRtree` bounding-box prefilter present in `graph.candidates`.

#### JAUNT-017 — OFF_ROUTE still assigns progress_m — **CLOSED**
- OFF_ROUTE observations return `progress_m` / completion / remaining **null** and reset continuity (verified via `estimate`).

#### JAUNT-018 — Confidence markers at raw GPS — **CLOSED**
- Frontend `CircleMarker` centers on matched `[latitude,longitude]` when `MATCHED`, else raw.

---

## 4. Evaluation methodology assessment

### 4.1 Claimed zero-noise results — reproduced

| Region | Correct / 24 | Coverage | Candidate recall | Algorithms |
|---|---|---|---|---|
| Singapore CBD | **22/24 (91.67%)** | 100% | 100% | nearest, hmm, hmm_uncertain identical |
| Manhattan | **23/24 (95.83%)** | 100% | 100% | nearest, hmm, hmm_uncertain identical |

### 4.2 Why not 24/24 — not inflation, genuine node ambiguity

Incorrect accepts are **endpoint observations that land exactly on shared graph nodes**, where an incident neighbouring edge also has distance 0 m. Example (Singapore longest edge `1947593969:1947593973:0`): indices 0 and 23 snap to adjacent edges at the terminals. Physical reverse twin of the reference is recognized; these wrong edges are **different geometries**, not reverse-direction false positives.

### 4.3 Corrections under review — mathematically valid

1. **Polyline vs chord sampling:** Sampling cumulative length along preserved OSM geometry is correct. Straight endpoint chords on the Singapore reference diverge by up to **~107 m** (mean ~60 m) from the true polyline — the prior chord method would falsely place “zero-noise” points off the walkable geometry and depress accuracy.
2. **Physical equivalence:** `same_physical_geometry` requires exact coordinate sequence or its reverse — **not** unordered endpoint identity. Regression `test_physical_geometry_equivalence_is_not_endpoint_equivalence` confirms parallel same-endpoint geometries are rejected. This is stricter and appropriate.
3. **Timestamps:** Comparative harness uses **8 s** spacing. Identical timestamps make `hmm_uncertain` collapse to **0/24** correct on the Singapore zero-noise path (baseline `hmm` still 22/24) because transition speed uses `max(1, Δt)` and the unmatched state becomes attractive. Using spaced timestamps is a **validity fix**, not score inflation; identical-Δt remains a real input-quality sensitivity for `hmm_uncertain`.

### 4.4 Broader OSM matrix (does not support uniform HMM superiority)

Highlights from regenerated comparative JSON:

- Singapore moderate noise: nearest correct **83%** vs hmm **75%** vs hmm_uncertain **38%** (with abstention).
- Singapore severe: nearest **79%** vs hmm **29%** vs hmm_uncertain **0%** (full abstention).
- Manhattan normal (σ=6 on longest edge): nearest **33%**, hmm **0%**, hmm_uncertain **21%**.
- Candidate recall falls with noise (Manhattan severe **45.8%**) — coverage can still be 100% for forced matchers.

Expanded independent long-trace eval continues to show HMM regressions vs nearest. **Coverage ≠ correct path** remains true for baseline matchers.

---

## 5. Uncertainty-aware HMM (`hmm_uncertain`)

- Explicit unmatched state in the Viterbi lattice with fixed emission/transition utilities (documented in `docs/ALGORITHM.md`).
- Useful abstention on isolated jumps and severe noise.
- Trade-off: over-abstains relative to nearest on moderate noise; fragile under identical timestamps.
- Baseline `hmm` is intentionally preserved and still forces snaps whenever any candidate exists inside the accuracy-aware radius.

---

## 6. Remaining CRITICAL / HIGH defects

| ID | Severity | Status | Residual risk |
|---|---|---|---|
| — | CRITICAL | none open | — |
| JAUNT-008 | HIGH | **OPEN** | No real-world recorder validation |
| JAUNT-005 | HIGH | **PARTIALLY RESOLVED** | Default/`hmm` still forces wrong-edge coverage |
| JAUNT-006 | HIGH (limitation) | **DOCUMENTED** | HMM edge% often < nearest under noise |

No open CRITICAL implementation defects were re-confirmed.

---

## 7. Recommended default algorithm

**Recommend changing the product default from baseline `hmm` to `nearest` for this prototype’s claimed edge-identification reliability**, and expose `hmm_uncertain` as the preferred HMM mode when observations have realistic timestamps and abstention is desired.

Justification from this run’s evidence:

| Criterion | nearest | hmm | hmm_uncertain |
|---|---|---|---|
| Zero-noise OSM (corrected) | Tied best | Tied best | Tied best |
| Noisy OSM edge correctness | **Usually best** | Often worse | Mixed; abstains |
| Honest coverage under severe noise | Poor (still ~100%) | Poor (still ~100%) | **Better (abstains)** |
| Temporal continuity value | None | Present | Present + unmatched |
| Identical-timestamp robustness | OK | OK | **Fails hard** |

HMM is a legitimate research option and need not beat nearest everywhere, but **keeping `hmm` as API/UI default is not justified** by the independent OSM evidence. If the submission narrative requires an HMM default, choose **`hmm_uncertain`** (not baseline `hmm`) and document timestamp/Δt requirements plus residual forced-match behavior of the baseline.

Current code defaults: `MatchRequest.algorithm = "hmm"` and frontend select default `"hmm"` — **not endorsed** by this review.

---

## 8. Readiness for real-world testing

**Engineering scaffolding is ready enough to attempt real-world testing** (bundled Singapore bbox, GPX/CSV import, match/evaluate APIs, progress/confidence, three algorithms).

**Not ready to claim real-world success:**

- No recorder trace or independent reference route in `data/real/`.
- Baseline matcher still overstates coverage under noise.
- Docker/`docker compose up` and browser E2E remain unverified here.
- Default algorithm choice should be settled before interpreting field results.

---

## 9. Remaining mandatory submission blockers

Per `ASSIGNMENT.md` and this re-acceptance:

1. **Real-world GPS recording + independent known-route validation with quantified metrics** (ASSIGNMENT §6) — **mandatory, unmet**.
2. **Do not claim final submission readiness** until (1) succeeds.
3. **Docker Compose end-to-end** still unverified in this environment (config appears fixed).
4. **Browser visual comparison E2E** still unverified.
5. **Product default algorithm** should be aligned with evidence before narrative claims of HMM primacy.
6. Frontend offline **network overlay wiring** still incomplete (API only).

Non-blockers relative to prior audit: directed graph collapse, Manhattan checksum, U-turn BACKTRACK, HDOP misuse, upload cap, timestamp sort (behavioral), Vite advisories, STRtree candidates, OFF_ROUTE null progress, matched marker centers, ASSIGNMENT.md presence.

---

## 10. Original audit-driver caveats

The unchanged driver remains valuable for scenarios/integrity/expanded eval, but:

- `observation_order_not_sorted` and `upload_size_limit` are **hard-coded FAIL** and no longer describe current behavior.
- `docker_data_path_static` PASS message text is stale relative to the `JAUNT_DATA_DIR` fix.
- Treat pytest + explicit behavioral tests as authoritative for JAUNT-010/011.

---

## 11. Final re-acceptance statement

**Remediation of the original CRITICAL engineering findings is independently accepted** (graph directionality, Docker data configuration, assignment text presence, checksum integrity) together with closure of most HIGH/MEDIUM/LOW items as listed above.

**Overall assignment acceptance remains FAIL / not submission-ready** solely because mandatory real-world validation is absent and because residual HIGH matching limitations (forced coverage; HMM regressions) must be honestly framed. Re-run acceptance after a successful labelled Singapore (or NYC) recorder validation against the bundled network bbox.
