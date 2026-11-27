# Architecture

```mermaid
flowchart LR
  I[GPS observations] --> V[Pydantic validation]
  V --> C[Candidate generation / STRtree]
  C --> M[Nearest, HMM or uncertainty-aware Viterbi]
  M --> Q[Confidence, progress and GeoJSON response]
  Q --> A[FastAPI] --> W[React/Leaflet dashboard]
  D[Offline OSM GraphML] --> C
```

```mermaid
sequenceDiagram
  participant UI as Dashboard
  participant API as FastAPI
  participant G as Local pedestrian graph
  participant MM as Matcher
  UI->>API: POST /api/match
  API->>G: Load selected local graph
  API->>MM: Validated observations + graph
  MM-->>API: Candidates, matched/unmatched states, segments
  API-->>UI: GeoJSON, heuristic confidence, timing, route progress
```

## Layout

```text
backend/app/
  config.py       Typed settings (data dir, upload limit, default algorithm)
  models.py       Request/response contracts
  graph.py        Offline GraphML loader + STRtree candidates
  matcher.py      nearest / hmm / hmm_uncertain + reconstruct + confidence
  evaluation.py   Reference-route metrics + path-proxy edge labels
  importers.py    CSV/GPX parsing shared by API
  progress.py     Intended-route progress / backtrack
  scenarios.py    Deterministic synthetic catalog (Singapore CBD + Manhattan Pearl Street)
  main.py         Thin FastAPI surface
frontend/         React/Leaflet dashboard (Vite)
data/             Bundled GraphML, scenarios, real GPX + annotated eval
docs/             Architecture, decisions, evaluation, demo, audit
scripts/          Dataset verify, evaluate, OSM prep, API smoke
submission/       Reviewer handoff (README, verification, demo recording)
tests/            Colocated under backend/tests/
```

## Package boundaries

| Package | Responsibility | Must not |
|---|---|---|
| `config` | Paths, limits, defaults | Business matching logic |
| `graph` | Load/filter OSM, candidates, shortest paths | Choose algorithms |
| `matcher` | Emissions, transitions, Viterbi, reconstruct, confidence | Invent geometry off-network |
| `evaluation` | Metrics vs independent reference | Derive reference from matcher GPS output |
| `importers` | Parse uploads | Match or evaluate |
| `main` | HTTP wiring only | Embed algorithm bodies |

## Components

- **Graph loader:** Reads local GraphML into a directed keyed `MultiDiGraph`, retains full edge geometry, filters inaccessible edges, and builds a Shapely `STRtree` for candidate prefiltering.
- **Matcher:** Projects an observation onto candidate edge segments, compares nearest-edge and Viterbi approaches, and uses directed shortest-path/partial-edge distances for temporal transitions. Default algorithm is `nearest`.
- **Uncertainty handling:** The experimental uncertainty-aware Viterbi lattice has an explicit unmatched state. Reconstruction skips unmatched/disconnected transitions instead of drawing invented straight lines.
- **Evaluation:** Route-distance against annotated polylines; optional path-proxy edge labels via densify+nearest map-match of the **reference**, not the noisy GPS.
- **Progress engine:** Projects matched observations onto an independently supplied intended route; suppresses jitter but records sustained backtracking.
- **API/UI:** FastAPI provides matching, evaluation, import, scenario and local-geometry endpoints. The React dashboard renders raw GPS, matched geometry, synthetic references, and the offline OSM graph when tiles are disabled.

## Data boundaries

`demo-grid` is a deterministic unit-test fixture only. Runtime regions are bounded OSM GraphML extracts for Lower Manhattan, Singapore CBD, and Ang Mo Kio. The runtime makes no OSM acquisition request.
