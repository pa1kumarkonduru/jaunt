# JAUNT — Requirements Compliance Matrix

**Audit date:** 24 Nov 2026 (Asia/Singapore)  
**Source of requirements:** Codex implementation brief + in-repo docs (`README.md`, `PROJECT_STATUS.md`, `docs/REQUIREMENTS_TRACEABILITY.md`).  

## Blocker: ASSIGNMENT.md

| Item | Status |
|---|---|
| Original `ASSIGNMENT.md` present in repo | **NO** |
| Searched under `/Users/prathapbezawada/Documents/V2/RD/Project J` | No matching assignment document |
| Impact | **BLOCKED** — mandatory assignment requirements cannot be independently confirmed or signed off |

All rows below are therefore mapped to the **supplied brief / claimed deliverables**, not a signed assignment text.

---

## Compliance matrix

| # | Requirement (from brief / claims) | Implementation locus | Verification evidence | Status |
|---|---|---|---|---|
| R1 | FastAPI backend | `backend/app/main.py` | Live `/health`, `/api/match` smoke | **PASS** |
| R2 | Bundled Manhattan OSM pedestrian network | `data/manhattan.graphml`, `load_region` | Loaded 4254 directed edge objects; API match on Manhattan | **PASS** (bounded extract) with **FAIL** checksum integrity (JAUNT-007) |
| R3 | Bundled Singapore OSM pedestrian network | `data/singapore-cbd.graphml` | Loaded 1444 edges; checksum matches manifest | **PASS** (bounded CBD) |
| R4 | Nearest-edge matching | `matcher.match(..., 'nearest')` | Unit tests + independent eval | **PASS** (implemented); correctness limited |
| R5 | HMM / Viterbi matching | `matcher.py` | Unit tests + OSM scenarios | **PASS** (implemented); **FAIL** under several correctness scenarios vs nearest |
| R6 | Network-aware candidate projection | `graph.candidates`, `geo.project` | Code review + scenarios | **PASS** (metric projection present) |
| R7 | Transition scoring | `matcher.transition` / `network_distance` | Code review | **PARTIAL** — uses undirected shortest path (JAUNT-001) |
| R8 | Segmented MultiLineString reconstruction | `matcher.reconstruct` | Scenarios 12/14; API GeoJSON | **PASS** (no fabricated bridges across unmatched) |
| R9 | Heuristic confidence (not calibrated probability) | `matcher.confidence` + API `confidence_note` | Disclaimer verified; quality FAIL cases | **PARTIAL** |
| R10 | Along-route progress, jitter, backtracking | `progress.estimate` | Jitter PASS; U-turn FAIL | **FAIL** |
| R11 | GPX and CSV import | `/api/import/gpx`, `/csv` | Independent API suite | **PARTIAL** (works; HDOP misuse) |
| R12 | React + Leaflet dashboard | `frontend/src.tsx` | Production build PASS; browser E2E **NOT VERIFIED** | **NOT VERIFIED** |
| R13 | Offline-capable map (tiles optional) | frontend tiles checkbox | Static code review | **PASS** (tiles optional); network graph layer missing |
| R14 | Reproducible evaluation engine | `scripts/evaluate.py`, `evaluation.py` | Synthetic repro PASS | **PASS** (engine) / **FAIL** (published evidence scope) |
| R15 | Automated tests | `backend/tests/*` | 8/8 PASS | **PASS** (unit scope only) |
| R16 | Frontend production build | `npm run build` | PASS | **PASS** |
| R17 | Docker Compose local startup | `docker-compose.yml` | Docker binary absent; static path FAIL | **BLOCKED** + **FAIL** |
| R18 | Pedestrian access filtering (`foot=no`, `access=private`) | `graph.load_region` | Code review | **PASS** (filter present); directedness lost afterward |
| R19 | Real-world validation with recorder GPS | `data/real/` | Empty (`.gitkeep` only) | **PENDING** |
| R20 | Comparative raw / nearest / HMM metrics | evaluation module | Reproduced + expanded | **PASS** machinery; claims overstated |
| R21 | Intended-route / off-route / events in UI | frontend section + API | Static present; browser **NOT VERIFIED** | **NOT VERIFIED** |
| R22 | Dependency security investigation | `npm audit` | high+moderate confirmed | **FAIL** (open vulns) |

---

## Codex phase claims vs independent verdict

| Phase (PROJECT_STATUS) | Codex claim | Independent verdict |
|---|---|---|
| 0 Research | PASS partial | **PASS** (docs exist); assignment still absent |
| 1 Geographic foundation | PASS bounded | **PASS** with checksum **FAIL** on Manhattan |
| 2 Core matching | NOT VERIFIED | **FAIL** (graph collapse; HMM regressions) |
| 3 Navigation intelligence | NOT VERIFIED | **FAIL** (U-turn progress) |
| 4 Application | NOT VERIFIED | **PARTIAL** (API ok; browser NOT VERIFIED) |
| 5 Verification | PASS unit scope | **PASS** unit; overall acceptance **FAIL** |
| 6 Real-world | PENDING | **PENDING** (unchanged) |

---

## Gaps that block “requirements satisfied” language

1. No authoritative assignment text → cannot assert full mandatory coverage.  
2. Real-world accuracy evaluation mandatory item remains **PENDING**.  
3. Docker documented path is broken even before environment Docker availability.  
4. Navigation intelligence does not meet U-turn acceptance behavior under independent test.  
5. Evaluation narrative must not imply OSM-validated accuracy from the 3-observation demo-grid file.
