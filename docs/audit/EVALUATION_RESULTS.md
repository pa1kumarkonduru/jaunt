# JAUNT — Evaluation Audit Results

**Audit date:** 24 Nov 2026 (Asia/Singapore)

---

## 1. Reproduction of reported synthetic evaluation

**Command:**
```sh
PYTHONPATH=backend .venv/bin/python scripts/evaluate.py \
  data/scenarios/synthetic_grid_evaluation.json --out /tmp/jaunt-eval-repro.json
```

**Input:** `data/scenarios/synthetic_grid_evaluation.json`  
**Region:** `demo-grid` (artificial fixture — **not** OSM)  
**n:** 3 observations  
**Reference:** defined before observations (confirmed in file)

| Metric | Reported | Reproduced | Match |
|---|---|---|---|
| Raw mean_m | 10.205 | 10.205 | YES |
| Raw median_m | 9.944 | 9.944 | YES |
| Raw p95_m | 11.172 | 11.172 | YES |
| Raw rmse_m | 10.229 | 10.229 | YES |
| Nearest mean_m | 7.782 | 7.782 | YES |
| Nearest median/p95/rmse | 8.893 / 11.117 / 8.442 | same | YES |
| HMM mean_m | 1.853 | 1.853 | YES |
| HMM median/p95/rmse | 1.112 / 4.448 / 2.647 | same | YES |
| Coverage both algos | 100% | 100% | YES |
| `correctly_matched_percent` | null | null | YES |
| `processing_ms` | machine-specific | differs | expected |

**Verdict:** Numeric claims **PASS** reproduction.  
**Sufficiency for product acceptance:** **FAIL** — n=3 on demo-grid cannot support OSM accuracy claims.

---

## 2. Metric methodology review

| Topic | Finding | Status |
|---|---|---|
| Mean / median / RMSE | Standard definitions in `evaluation._stats` | PASS |
| P95 | Nearest-rank via `ceil(0.95·n)-1` | PASS (documented behavior; small-n p95≈max) |
| Observation alignment | Requires equal-length obs/reference; raises otherwise | PASS |
| Matched / unmatched denominators | Reported per algorithm; errors only over matched | PASS |
| Matching coverage | `matched/n` | PASS computation; **misleading** when wrong edges still “matched” |
| Reference independence | Synthetic file defines refs first; engine never derives refs from matcher | PASS |
| Runtime measurements | `perf_counter` around `match` | PASS (noisy) |
| Street correctness | Explicitly null without edge labels | PASS honesty / FAIL evidence depth |

---

## 3. Expanded independent OSM evaluation

Reference = sampled points on a long real edge (chosen before noise). Edge correctness = matched edge shares `{u,v}` with reference edge.

### Singapore CBD

| σ (m) | n | Raw mean | Nearest mean | HMM mean | Nearest edge% | HMM edge% |
|---|---|---|---|---|---|---|
| 8 | 32 | 8.604 | 5.968 | **5.538** | 93.75 | **96.88** |
| 20 | 32 | 26.278 | **19.044** | 22.592 | **90.62** | 59.38 |

### Manhattan

| σ (m) | n | Raw mean | Nearest mean | HMM mean | Nearest edge% | HMM edge% |
|---|---|---|---|---|---|---|
| 8 | 17 | 8.111 | 5.905 | **4.381** | 23.53 | **82.35** |
| 25 | 17 | 31.299 | 31.913 | 29.197 | **0.0** | **0.0** |

### Stress case (short intervals + large lateral spikes)

| Algo | mean_m | edge% |
|---|---|---|
| Nearest | **30.027** | **60** |
| HMM | 42.026 | **0** |

**`hmm_worse_than_nearest_detected`: true**

Processing times (indicative, this machine): nearest ~150–350 ms, HMM ~160–490 ms on these traces (O(E) candidate scan dominates).

---

## 4. Interpretation (mandatory)

1. **Do not confuse proximity with path identity.** Manhattan σ=25 yields ~100% coverage and ~30 m mean deviation while **0%** of matches land on the reference edge.  
2. **HMM is not uniformly better.** Under moderate/high Singapore noise and the stress case, nearest-edge beat HMM on both deviation and edge correctness.  
3. **Published `data/evaluation-results.json` must not be cited as OSM validation.** It is a controlled demo-grid fixture.  
4. Low sample counts on single edges are still stronger than n=3 demo-grid, but are **not** a city-scale benchmark. Multi-edge routes with labelled edge sequences remain needed.  
5. Real-world recorder evaluation: **PENDING** (no file in `data/real/`).

---

## 5. Evaluation acceptance verdict

| Claim | Verdict |
|---|---|
| Reproducible synthetic script works | **PASS** |
| Reported synthetic numbers accurate | **PASS** |
| Synthetic results prove OSM HMM superiority | **FAIL** |
| System ready to claim real-world accuracy | **PENDING** / **FAIL** |
