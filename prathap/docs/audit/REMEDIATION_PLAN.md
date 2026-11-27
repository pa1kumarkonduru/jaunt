# JAUNT — Findings and Prioritized Remediation Plan

**Audit date:** 24 Nov 2026 (Asia/Singapore)  
**Counts:** CRITICAL **3** · HIGH **5** · MEDIUM **7** · LOW **3** → **18** findings  
**Overall acceptance:** **FAIL**

Production application code was **not** modified during this audit. Fixes below are recommendations only.

---

## CRITICAL

### JAUNT-001 — Undirected graph collapses directed OSM multiedges
- **Severity:** CRITICAL  
- **Affected requirement:** Network-aware transitions / reconstruction / pedestrian topology  
- **Source:** `backend/app/graph.py` L21–22 (`self.net=nx.Graph()`), L42 (`edge_id` overwrite)  
- **Reproduction:** Load Singapore/Manhattan; compare `len(graph.edges)` vs `graph.net.number_of_edges()` → 1444 vs 685; 4254 vs 2117.  
- **Expected:** Preserve directed MultiGraph semantics (or explicit bidirectional edges) and unique geometries for routing.  
- **Actual:** Undirected simple graph; one `edge_id` retained per node pair; reverse/parallel geometries discarded from the router.  
- **Evidence:** `data/audit/independent_verification_results.json` → `graph_undirected_collapse` FAIL  
- **Recommended correction:** Use `nx.MultiDiGraph` (or undirected MultiGraph with keyed edges); store per-key geometry; update `shortest` / `path_coordinates` / `network_distance` accordingly.  
- **Acceptance criteria:** Router edge count matches walkable directed edges after filters; reconstruction uses the same edge keys chosen by Viterbi; unit test with two distinct parallel geometries between same nodes.

### JAUNT-002 — Docker data root resolves to `/data` while compose mounts `/app/data`
- **Severity:** CRITICAL  
- **Affected requirement:** Local Docker startup with bundled datasets  
- **Source:** `backend/app/graph.py` L9 `ROOT = Path(__file__).resolve().parents[2] / "data"`; `docker-compose.yml` L5 `./data:/app/data:ro`; `backend/Dockerfile` WORKDIR `/app`  
- **Reproduction (static):** In container, `__file__=/app/app/graph.py` → `parents[2]=/` → ROOT=`/data`. Mount is `/app/data`.  
- **Expected:** `load_region` reads mounted GraphML; `/api/regions` usable after `docker compose up`.  
- **Actual:** Path mismatch → FileNotFound / 404 region even if Docker runs.  
- **Evidence:** `docker_data_path_static` FAIL; Docker runtime **BLOCKED** in this environment.  
- **Recommended correction:** Set ROOT from env (`JAUNT_DATA_DIR`) defaulting to `Path(__file__).resolve().parents[1] / "data"` **or** mount `./data:/data:ro` **and** copy/test in Dockerfile.  
- **Acceptance criteria:** `docker compose up --build` healthcheck green; `POST /api/match` with `region=singapore-cbd` returns MATCHED inside container.

### JAUNT-003 — ASSIGNMENT.md missing (requirements acceptance blocker)
- **Severity:** CRITICAL (process / acceptance)  
- **Affected requirement:** All mandatory assignment items  
- **Source:** Project root (absent)  
- **Reproduction:** `find` for ASSIGNMENT* under project → none.  
- **Expected:** Signed requirements text available for traceability.  
- **Actual:** Only Codex brief / internal docs.  
- **Evidence:** `assignment_md_present: false` in audit JSON; `REQUIREMENTS_COMPLIANCE.md`  
- **Recommended correction:** Obtain and place `ASSIGNMENT.md`; rematerialize requirements matrix against it.  
- **Acceptance criteria:** Every mandatory assignment clause mapped with PASS evidence or explicit waiver.

---

## HIGH

### JAUNT-004 — Genuine U-turn does not produce BACKTRACK; progress freezes
- **Severity:** HIGH  
- **Affected requirement:** Route progress / U-turn / backtracking  
- **Source:** `backend/app/progress.py` L18–25 (continuity sort + 4 m hysteresis)  
- **Reproduction:** Independent scenario `05_genuine_uturn` on Singapore long edge (seed 505).  
- **Expected:** Material reversal emits `BACKTRACK` and decreasing `progress_m`.  
- **Actual:** `matched_frac=1.0`, **zero** BACKTRACK events; `signed_change_m` stuck at 0 after early progress.  
- **Evidence:** audit JSON scenario 05 FAIL; diagnostic progress sequence plateau at 53.2 m with OFF_ROUTE spam.  
- **Recommended correction:** Disable hysteresis when offset suggests alternative projection; detect sign runs of negative Δ; separate off-route from progress updates; add OSM U-turn regression test.  
- **Acceptance criteria:** Scenario 05 PASS with ≥1 BACKTRACK and terminal progress < peak−threshold.

### JAUNT-005 — High-noise traces report ~100% coverage with 0% correct edge
- **Severity:** HIGH  
- **Affected requirement:** Accuracy-aware unmatched / trustworthy coverage  
- **Source:** `matcher.build_candidates` radius; match always picks best candidate if any  
- **Reproduction:** Manhattan σ=25 expanded eval — coverage 100%, correct_edge_percent 0 for nearest and HMM.  
- **Expected:** Large residual / inconsistent transitions → UNMATCHED or LOW with coverage reflecting uncertainty.  
- **Actual:** Forced snaps onto wrong streets; coverage looks perfect.  
- **Evidence:** `EVALUATION_RESULTS.md` Manhattan σ=25  
- **Recommended correction:** Residual gate (e.g. unmatched if distance > f(accuracy)); optional emission floor; expose `correctness` separately from coverage in UI/docs.  
- **Acceptance criteria:** On labelled high-noise set, coverage falls when edge identity is wrong; docs never equate coverage with correctness.

### JAUNT-006 — HMM can be substantially worse than nearest-edge
- **Severity:** HIGH  
- **Affected requirement:** HMM as primary matcher superiority narrative  
- **Source:** `matcher.transition` / Viterbi parameters  
- **Reproduction:** Singapore σ=20 (HMM edge 59% vs nearest 91%); stress case (HMM edge 0% vs 60%).  
- **Expected:** HMM ≥ nearest on ambiguous continuous walks, or documented failure modes.  
- **Actual:** Clear regressions under noise + short Δt.  
- **Evidence:** `hmm_worse_than_nearest_detected: true`  
- **Recommended correction:** Recalibrate transition (β on mismatch, speed prior, Δt floors); add regression suite; tone down README claims.  
- **Acceptance criteria:** On expanded suite, HMM edge% ≥ nearest on ≥ target fraction of continuous routes; failures catalogued.

### JAUNT-007 — Manhattan GraphML checksum ≠ manifest
- **Severity:** HIGH  
- **Affected requirement:** Reproducible bundled geographic data  
- **Source:** `data/manhattan.graphml`, `data/manifest.json`  
- **Reproduction:** SHA-256 actual `5a0c9aef…7796c` vs manifest `ed56211f…ebf6`. Singapore matches.  
- **Expected:** Manifest digests match files.  
- **Actual:** Manhattan drift / stale manifest.  
- **Recommended correction:** Regenerate manifest from current files (or restore file to digest); add CI checksum test.  
- **Acceptance criteria:** `sha256sum` equals manifest for both areas.

### JAUNT-008 — Real-world validation absent
- **Severity:** HIGH (mandatory PENDING)  
- **Affected requirement:** Real-world GPS acceptance  
- **Source:** `data/real/` empty  
- **Expected:** Recorder GPX/CSV + independent route documentation evaluated.  
- **Actual:** **PENDING** — not fabricated.  
- **Recommended correction:** Collect per `docs/GPS_COLLECTION_GUIDE.md`; run evaluator with labelled refs.  
- **Acceptance criteria:** Documented real-world report with metrics + known event annotations.

---

## MEDIUM

### JAUNT-009 — GPX `<hdop>` stored as `accuracy_m`
- **Source:** `backend/app/main.py` L41  
- **Reproduction:** Import GPX with `<hdop>1.2</hdop>` → `accuracy_m=1.2`  
- **Expected:** Metres accuracy (e.g. from Garmin extensions) or ignore HDOP / convert with documented model.  
- **Actual:** Unitless HDOP treated as metres → overconfident emissions.  
- **Acceptance criteria:** API test proves HDOP does not become metre accuracy silently; docs state mapping.

### JAUNT-010 — Observations not ordered by timestamp
- **Source:** `main.api_match` processes request order  
- **Reproduction:** Reverse-chronological payload keeps `['later','earlier']` order through Viterbi.  
- **Expected:** Sort by timestamp when present, or reject unsorted input.  
- **Acceptance criteria:** Explicit sort or 422; tested.

### JAUNT-011 — No multipart upload size limit
- **Source:** import endpoints  
- **Expected:** Byte cap + obs cap.  
- **Actual:** Only `MatchRequest` max 10 000 observations.  
- **Acceptance criteria:** Configurable size limit returns 413.

### JAUNT-012 — Confidence ignores transition quality; weak ambiguity penalty
- **Source:** `matcher.confidence` L60–64  
- **Evidence:** `gap_to_second_m=0` → score 0.55 MEDIUM  
- **Acceptance criteria:** Ambiguous / poor-transition states cannot be HIGH; documented as heuristic remains.

### JAUNT-013 — Published evaluation only demo-grid n=3
- **Source:** `data/evaluation-results.json`  
- **Acceptance criteria:** Checked-in OSM evaluation artifacts with edge-correctness fields; README disclaims demo-grid clearly (partially present — strengthen).

### JAUNT-014 — Dashboard lacks offline pedestrian network layer
- **Source:** `frontend/src.tsx`  
- **Acceptance criteria:** Optional GeoJSON/network overlay from API without requiring online tiles.

### JAUNT-015 — npm high/moderate vulnerabilities (vite/esbuild)
- **Evidence:** `npm audit` — vite high aggregate, esbuild moderate; fixAvailable `vite@6.4.6`  
- **Exposure:** Primarily dev-server; production static build less exposed but supply chain still relevant.  
- **Acceptance criteria:** Audit clean or written risk acceptance; **no unreviewed force upgrade** without smoke build.

---

## LOW

### JAUNT-016 — O(E) candidate scan per observation
- **Source:** `graph.candidates`  
- **Impact:** Hundreds of ms on Manhattan traces.  
- **Acceptance criteria:** Spatial index (STRtree/R-tree) with benchmark improvement.

### JAUNT-017 — OFF_ROUTE still assigns `progress_m`
- **Source:** `progress.estimate`  
- **Acceptance criteria:** Progress nullable/uncertain when OFF_ROUTE unless explicitly projected.

### JAUNT-018 — Confidence markers plotted at raw GPS centers
- **Source:** `frontend/src.tsx` CircleMarker `center={raw[i]}`  
- **Acceptance criteria:** Option to plot matched coordinates; legend for confidence classes.

---

## Suggested remediation order

1. JAUNT-003 (obtain assignment) in parallel with engineering fixes  
2. JAUNT-001 graph topology  
3. JAUNT-002 Docker data path  
4. JAUNT-005 / JAUNT-006 matching correctness + eval republish (JAUNT-013)  
5. JAUNT-004 progress U-turn  
6. JAUNT-007 checksum  
7. JAUNT-009–012 API hardening  
8. JAUNT-015 dependency bump (reviewed)  
9. JAUNT-014 / 016–018 polish  
10. JAUNT-008 real-world validation → final re-audit  

---

## Re-audit gate

Acceptance may move from **FAIL** only when:

- CRITICAL items closed (or JAUNT-003 waived in writing by assignee),  
- HIGH JAUNT-004/005/006/007 closed,  
- JAUNT-008 completed or formally deferred by stakeholders,  
- Docker and browser checks executed (no longer BLOCKED/NOT VERIFIED) or environment limitations accepted in writing.
