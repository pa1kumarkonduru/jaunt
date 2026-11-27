# JAUNT — Independent Engineering Audit

**Auditor role:** Principal Geospatial Engineer / Algorithm Specialist / Software Architect / QA Lead  
**Project path:** `/Users/prathapbezawada/Documents/V2/RD/Project J`  
**Audit executed:** 24 Nov 2026, Asia/Singapore  
**Method:** Independent code inspection, deterministic OSM scenario tests, evaluation reproduction/expansion, API smoke tests, static Docker/frontend analysis, npm audit. No production code was modified.

**Final acceptance verdict: FAIL**

The prototype is a credible Phase-1/2 engineering sketch with real bounded OSM extracts and a working FastAPI + Leaflet shell, but it is **not submission-ready**. Mandatory requirements cannot be closed (`ASSIGNMENT.md` absent; real-world trace PENDING), and confirmed defects in graph topology, Docker data wiring, route-progress U-turn handling, and high-noise matching correctness block a technically defensible acceptance claim.

---

## 1. Executive summary

| Area | Verdict |
|---|---|
| Requirements compliance | **BLOCKED** (`ASSIGNMENT.md` missing) + partial evidence against Codex brief |
| Algorithm correctness | **FAIL** (undirected graph collapse; forced wrong-edge matches; HMM regresses vs nearest under noise) |
| Independent scenarios (14) | **PARTIAL** — 12/14 scenario checks PASS; U-turn FAIL; integrity/docker extras FAIL |
| Evaluation (reported 3-obs) | **PASS** (figures reproduced) — **FAIL** as sufficiency evidence |
| Expanded OSM evaluation | **FAIL** for correctness claims (coverage ≠ correct path) |
| Route progress | **FAIL** (genuine U-turn does not emit BACKTRACK; hysteresis freezes) |
| Confidence | **PASS** (disclaimer present) / **FAIL** (transition-blind; ambiguity under-penalized) |
| API / import | **PARTIAL** (CSV/GPX work; HDOP misuse; no upload size cap; no timestamp sort) |
| Browser workflow | **NOT VERIFIED** (no interactive browser in this environment) |
| Docker Compose | **BLOCKED** (`docker` binary absent) + **FAIL** on static path analysis |
| Dependency security | **FAIL** (1 high + 1 moderate npm; remediation identified, not applied) |
| Real-world validation | **PENDING** (`data/real/` empty) |

**Finding counts:** CRITICAL **3** · HIGH **5** · MEDIUM **7** · LOW **3** (18 total). See `REMEDIATION_PLAN.md`.

---

## 2. Requirements compliance

See `REQUIREMENTS_COMPLIANCE.md`.

`ASSIGNMENT.md` was **not present** anywhere under the project tree. This is a **requirements-verification blocker**. Compliance was mapped only against the Codex brief / `docs/REQUIREMENTS_TRACEABILITY.md` / README claims.

---

## 3. Actual tests executed

| Suite | Result | Evidence |
|---|---|---|
| Upstream `pytest backend/tests` | **8 passed** (0.39s), 1 Starlette deprecation warning | local run 24 Nov 2026 SGT |
| Synthetic evaluation reproduction | Metrics match reported means/medians/p95/rmse (timing varies) | `scripts/evaluate.py` → compared to `data/evaluation-results.json` |
| Independent scenario + integrity suite | 17 PASS / 4 FAIL | `data/audit/independent_verification_results.json` |
| Expanded OSM evaluation | 4 long traces + stress case; **HMM worse than nearest detected = true** | same JSON |
| API/import suite | 10 PASS / 3 FAIL | same JSON |
| Progress/confidence extras | 3 PASS | same JSON |
| Live API smoke (`uvicorn` :8000) | health/regions/match/import GPX OK | `/tmp/jaunt-api.log` session |
| Frontend `npm run build` | **PASS** (Vite 6.0.7, ~650ms) | local |
| `npm audit` | 1 high (`vite`), 1 moderate (`esbuild`); fixAvailable `vite@6.4.6` | local |
| Docker Compose | **BLOCKED** — `docker` not installed/on PATH | environment |
| Browser E2E | **NOT VERIFIED** | no browser automation available |
| Real-world trace | **PENDING** | `data/real/.gitkeep` only |

Verification driver (audit-only, no production edits):  
`/Users/prathapbezawada/Documents/V2/RD/Project J/scripts/audit/independent_verification.py`

---

## 4. Independent scenario results

Reference routes were chosen from actual bundled GraphML **before** noise was applied (deterministic seeds).

| # | Scenario | Status | Notes |
|---|---|---|---|
| 1 | Noisy GPS on known Singapore pedestrian edge | **PASS** | HMM edge frac 0.909; nearest 0.955 (nearest slightly better mean dev) |
| 2 | Parallel streets (~28 m) | **PASS** | HMM stayed on true edge 0.889 |
| 3 | Temporary GPS loss | **PASS** | endpoints recovered |
| 4 | Extended GPS loss (>90 s) | **PASS** | UNCERTAIN progress on gap |
| 5 | Genuine U-turn | **FAIL** | matched_frac 1.0 but **zero BACKTRACK events**; progress froze via hysteresis |
| 6 | Sustained backtracking | **PASS** | backtrack events present (progress endpoints degenerate on end-of-edge start) |
| 7 | Stationary jitter | **PASS** | max change 0 m with hysteresis |
| 8 | Highly inaccurate GPS | **PASS** | high_frac 0.0 under σ≈45 / accuracy 80 |
| 9 | Off-network | **PASS** | unmatched |
| 10 | Off-route then recovery | **PASS** | far point UNMATCHED; ends matched |
| 11 | Route loops | **PASS** | no overshoot beyond route length |
| 12 | Disconnected components | **PASS** | no fabricated bridge segment |
| 13 | Irregular sampling | **PASS** | 6/6 matched |
| 14 | Same-edge forward/reverse | **PASS** | reconstruction produced segments both ways |
| — | Manhattan runtime OSM match | **PASS** | uses real GraphML, not demo-grid |
| — | Manhattan checksum vs manifest | **FAIL** | SHA mismatch |
| — | Undirected graph collapse | **FAIL** | 4254→2117 / 1444→685 |
| — | Docker data path (static) | **FAIL** | `/data` vs `/app/data` |

---

## 5. Baseline versus HMM evaluation

### Reported synthetic (demo-grid, n=3) — reproduced

| Method | mean_m | median_m | p95_m | rmse_m | coverage |
|---|---|---|---|---|---|
| Raw GPS | 10.205 | 9.944 | 11.172 | 10.229 | n/a |
| Nearest | 7.782 | 8.893 | 11.117 | 8.442 | 100% |
| HMM | 1.853 | 1.112 | 4.448 | 2.647 | 100% |

Reproduction confirms numeric claims. **This does not validate OSM matching.** Region is `demo-grid`; `correctly_matched_percent` is null by design.

### Independent expanded OSM evaluation (coordinate + edge labels)

| Case | n | σ | Nearest mean / edge% | HMM mean / edge% |
|---|---|---|---|---|
| Singapore long | 32 | 8 | 5.968 / **93.75%** | 5.538 / **96.88%** |
| Singapore long | 32 | 20 | **19.044 / 90.62%** | 22.592 / **59.38%** |
| Manhattan long | 17 | 8 | 5.905 / **23.53%** | **4.381 / 82.35%** |
| Manhattan long | 17 | 25 | 31.913 / **0%** | 29.197 / **0%** |
| Stress (SG) | 5 | lateral spikes | **30.027 / 60%** | 42.026 / **0%** |

**HMM worse than nearest: confirmed** (Singapore σ=20 and stress case).  
**Critical interpretation:** Manhattan σ=25 shows ~100% coverage with **0% correct edge** — proximity to *a* network edge is not identification of the *actual* walking path.

P95 uses nearest-rank `ceil(0.95·n)-1` (`evaluation.py`); verified for small-n behavior.

---

## 6. Confirmed algorithmic defects

See findings **JAUNT-001, JAUNT-004, JAUNT-005, JAUNT-006** in `REMEDIATION_PLAN.md`.

Highlights:

1. **`Graph` builds `nx.Graph()`** (`backend/app/graph.py` ~L21–22), collapsing directed OSM multi-edges. Path search/reconstruction retains a single `edge_id` per undirected pair.
2. **Candidate radius** caps at 120 m but still returns a match whenever any edge is inside the radius — high-noise traces remain “fully matched” on wrong streets.
3. **Confidence** (`matcher.confidence`) ignores transition/Viterbi score; equal-distance ambiguity (`gap_to_second_m=0`) still yielded MEDIUM 0.55.
4. **Route progress** 4 m hysteresis + temporal continuity suppressed a clear U-turn (progress stuck; no BACKTRACK).

Runtime matching **does** load real `manhattan.graphml` / `singapore-cbd.graphml` via `load_region` (verified). `demo-grid` is correctly isolated as a unit/eval fixture — but the only published evaluation file still uses it.

---

## 7. Confidence and route-progress findings

| Check | Result |
|---|---|
| API disclaimer (“not a calibrated probability”) | **PASS** |
| Confidence drops under poor accuracy | **PASS** (scenario 08) |
| Ambiguity / transition inconsistency reflected | **FAIL** (transition unused; zero gap still MEDIUM) |
| Missing obs → UNCERTAIN progress | **PASS** |
| Off-route status when offset >30 m | **PASS** (status flag) |
| Off-route still writes `progress_m` | **LOW** concern — projection still assigned |
| Jitter suppression | **PASS** |
| Genuine U-turn → BACKTRACK | **FAIL** |
| Backtracking reduces progress | **PARTIAL** (events exist; U-turn path broken) |

---

## 8. API, browser and Docker verification

**API (executed):** CSV/GPX import, validation 422s, out-of-region UNMATCHED, match MultiLineString + route_progress fields — working. Defects: GPX `<hdop>` → `accuracy_m`, no file-size cap, no timestamp sort.

**Browser:** Frontend build PASS. Static UI checklist: region/algorithm/upload/raw/matched/intended/progress/events/tiles toggle present. **Offline network graph layer absent.** Interactive Leaflet verification **NOT VERIFIED**.

**Docker:** Binary unavailable → execution **BLOCKED**. Static review **FAIL**: compose mounts `./data:/app/data:ro` but `graph.ROOT = Path(__file__).parents[2]/"data"` resolves to `/data` inside the image (`/app/app/graph.py` → parents[2]=`/`). Regions would 404 even if Docker ran.

---

## 9. Security findings

| Package | Severity | Path | Runtime exposure | Remediation (not applied) |
|---|---|---|---|---|
| `vite@6.0.7` | **high** (aggregate) | direct frontend dep | Dev server / build tooling; production static `dist/` not the vulnerable server | Upgrade to `vite@6.4.6` (npm `fixAvailable`) after review |
| `esbuild` (via vite) | **moderate** | transitive | Dev server request forgery class | Cleared by vite upgrade path |

No force upgrade performed (per brief). Backend Python pins reviewed; no separate `pip audit` run claimed.

API notes: CORS locked to `http://localhost:5173`; observation cap 10 000; **no** multipart byte cap on imports.

---

## 10. Prioritized remediation plan

See `REMEDIATION_PLAN.md` (ordered CRITICAL → LOW with acceptance criteria).

---

## 11. Remaining submission blockers

1. **`ASSIGNMENT.md` unavailable** — cannot formally sign off mandatory scope (**BLOCKED**).
2. **Real-world recorder GPS + independent reference route** not supplied (**PENDING**).
3. **JAUNT-001** undirected graph collapse must be fixed before path claims are defensible.
4. **JAUNT-002** Docker data path must be fixed for the documented `docker compose up` workflow.
5. **JAUNT-004 / JAUNT-005 / JAUNT-006** — U-turn progress and high-noise correctness/coverage semantics.
6. **JAUNT-007** Manhattan checksum vs manifest integrity.
7. Publish OSM-scale evaluation with **edge-correctness** denominators (not only metre deviation).
8. Docker runtime + browser E2E still **NOT VERIFIED** in this environment.
9. npm high vulnerability on pinned Vite — remediate or explicitly accept risk for submission packaging.

---

## 12. Final acceptance verdict

# FAIL

The system demonstrates nontrivial map-matching scaffolding and passes narrow unit tests, but independent OSM evaluation and scenario testing show material correctness and integration defects. Treat Codex phase “PASS” labels as **overstated relative to independent evidence**. Re-audit after CRITICAL/HIGH remediations and after `ASSIGNMENT.md` + real-world trace are available.
