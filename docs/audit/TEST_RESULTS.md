# JAUNT — Independent Test Results

**Executed:** 24 Nov 2026, Asia/Singapore  
**Driver:** `/Users/prathapbezawada/Documents/V2/RD/Project J/scripts/audit/independent_verification.py`  
**Raw JSON:** `/Users/prathapbezawada/Documents/V2/RD/Project J/data/audit/independent_verification_results.json`  
**Rule:** Unexecuted work marked NOT VERIFIED / BLOCKED / PENDING — nothing fabricated as PASS.

---

## A. Upstream automated tests

```
PYTHONPATH=backend .venv/bin/pytest backend/tests -q
........  8 passed, 1 warning in 0.39s
```

| Test | File | Result |
|---|---|---|
| `test_health` | `test_api.py` | PASS |
| `test_hmm_preserves_ids_and_matches` | `test_api.py` | PASS |
| `test_out_of_bounds_is_unmatched` | `test_api.py` | PASS |
| `test_invalid_coordinate_rejected` | `test_api.py` | PASS |
| `test_evaluation_reports_all_denominators_and_unmatched` | `test_evaluation.py` | PASS |
| `test_same_edge_reverse_and_reconstruction` | `test_navigation.py` | PASS |
| `test_missing_and_off_network_are_unmatched` | `test_navigation.py` | PASS |
| `test_progress_allows_real_backtrack_and_suppresses_jitter` | `test_navigation.py` | PASS |

**Note:** These tests are largely demo-grid / shallow API checks. Passing them does **not** clear OSM scenario failures below.

---

## B. Integrity / environment

| Check | Status | Evidence |
|---|---|---|
| Singapore GraphML SHA-256 vs `manifest.json` | **PASS** | `810cfc2c…54c5b` |
| Manhattan GraphML SHA-256 vs `manifest.json` | **FAIL** | expected `ed56211f…ebf6`, actual `5a0c9aef…7796c` |
| Undirected collapse (SG 1444→685, MH 4254→2117) | **FAIL** | `nx.Graph` construction |
| Docker CLI available | **BLOCKED** | `docker: command not found` |
| Docker data path static analysis | **FAIL** | ROOT→`/data`, compose→`/app/data` |
| `ASSIGNMENT.md` present | **BLOCKED** | absent |
| Real GPS in `data/real/` | **PENDING** | empty |
| Browser E2E | **NOT VERIFIED** | no browser tool in environment |

---

## C. Fourteen independent scenarios (+ extras)

Methodology: pick real OSM edge geometry as reference → sample along-route points → add seeded Gaussian noise → assert matcher/progress behavior.

| ID | Status | Key assertion outcome |
|---|---|---|
| 01 noisy known route (SG) | **PASS** | HMM correct-edge 90.9% |
| 02 parallel streets | **PASS** | HMM true-edge 88.9% |
| 03 temporary GPS loss | **PASS** | endpoints matched |
| 04 extended GPS loss | **PASS** | ≥1 UNCERTAIN progress |
| 05 genuine U-turn | **FAIL** | no BACKTRACK; progress frozen |
| 06 sustained backtracking | **PASS** | BACKTRACK events ≥1 |
| 07 stationary jitter | **PASS** | max ‖Δ‖ = 0 m |
| 08 highly inaccurate GPS | **PASS** | HIGH confidence frac = 0 |
| 09 off-network | **PASS** | unmatched |
| 10 off-route recovery | **PASS** | far UNMATCHED; ends OK |
| 11 route loops | **PASS** | no length overshoot |
| 12 disconnected components | **PASS** | zero bridge segments |
| 13 irregular sampling | **PASS** | 6/6 matched |
| 14 same-edge fwd/rev | **PASS** | both directions reconstruct |
| Manhattan OSM runtime | **PASS** | matched_frac 1.0 on real GraphML |
| confidence disclaimer API | **PASS** | note present |
| confidence false-high probe | **PASS** | this seed → MEDIUM (risk remains documented) |

**Scenario summary:** FAIL 4 · PASS 17 (includes integrity/extras in the JSON counter).

---

## D. API / import suite

| Test | Status |
|---|---|
| Valid CSV | PASS |
| Valid GPX | PASS (functional) |
| GPX HDOP as `accuracy_m` | **FAIL** (stores 1.2 as metres) |
| Malformed CSV → 422 | PASS |
| Malformed GPX → 422 | PASS |
| Missing optional accuracy | PASS |
| Invalid coordinates → 422 | PASS |
| Empty input → 422 | PASS |
| Duplicate timestamps accepted | PASS |
| Reverse-chronological not sorted | **FAIL** (behavior defect) |
| Out-of-region → UNMATCHED | PASS |
| Upload size limit | **FAIL** (none beyond 10k obs) |
| Wrong extension → 415 | PASS |

Live smoke (separate uvicorn): `/health`, `/api/regions`, `/api/match`, `/api/import/gpx` succeeded.

---

## E. Progress / confidence extras

| Check | Status |
|---|---|
| Off-route status when far from intended route | PASS |
| Missing GPS → UNCERTAIN | PASS |
| Ambiguity effect (gap_to_second=0 → score 0.55 MEDIUM) | PASS vs threshold `<0.9`; still **quality concern** |

---

## F. Frontend

| Check | Status |
|---|---|
| `npm run build` | **PASS** |
| Static controls (region, algo, upload, layers, progress text) | **PASS** |
| Offline OSM network graph overlay | **FAIL** / absent |
| Interactive browser workflow | **NOT VERIFIED** |

---

## G. Security scan

| Check | Status |
|---|---|
| `npm audit` | **FAIL** — 1 high (`vite`), 1 moderate (`esbuild`); compatible fix `vite@6.4.6` identified, **not applied** |

---

## H. What was deliberately not marked PASS

- Docker Compose up / in-container dataset presence — **BLOCKED**
- Full browser acceptance checklist — **NOT VERIFIED**
- Real-world trace accuracy — **PENDING**
- Assignment-mandated items beyond the brief — **BLOCKED**
