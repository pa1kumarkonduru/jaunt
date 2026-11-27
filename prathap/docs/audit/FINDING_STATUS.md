# JAUNT — Finding status (gap-closure refresh)

**Date:** 26 Nov 2026, Asia/Singapore  
**Full prior reports:** `docs/audit/REACCEPTANCE_REVIEW.md`, Project store `docs/jaunt-gaps.md`  
**Refresh basis:** Default-algorithm change, annotated AMK path-proxy metrics, Docker smoke, submission packaging, architecture/docs update.

| ID | Severity | Status |
|---|---|---|
| JAUNT-001 | CRITICAL | CLOSED |
| JAUNT-002 | CRITICAL | CLOSED (Docker Compose smoke re-run 26 Nov 2026; see `submission/` + Project store `media/jaunt-close-gaps/`) |
| JAUNT-003 | CRITICAL | CLOSED |
| JAUNT-004 | HIGH | CLOSED |
| JAUNT-005 | HIGH | PARTIALLY RESOLVED — default/`UI` steer to `nearest`; parallel-edge confidence penalty; `hmm_uncertain` labelled research mode; baseline HMM still forces coverage when selected |
| JAUNT-006 | HIGH | ACCEPTABLE DOCUMENTED LIMITATION — AMK route-distance again shows HMM ≤ nearest; evidence in `docs/EVALUATION.md` |
| JAUNT-007 | HIGH | CLOSED |
| JAUNT-008 | HIGH | PARTIALLY RESOLVED — annotated route-distance + path-proxy `correctly_matched_percent` + event notes present; not surveyed street-section IDs |
| JAUNT-009 | MEDIUM | CLOSED |
| JAUNT-010 | MEDIUM | CLOSED |
| JAUNT-011 | MEDIUM | CLOSED |
| JAUNT-012 | MEDIUM | CLOSED |
| JAUNT-013 | MEDIUM | CLOSED |
| JAUNT-014 | MEDIUM | CLOSED — frontend consumes `/geometry` offline overlay |
| JAUNT-015 | MEDIUM | CLOSED |
| JAUNT-016 | LOW | CLOSED |
| JAUNT-017 | LOW | CLOSED |
| JAUNT-018 | LOW | CLOSED |

**Counts:** CLOSED 14 · PARTIALLY RESOLVED 2 · OPEN 0 · ACCEPTABLE DOCUMENTED LIMITATION 1 · BLOCKED 0

**Process notes (not finding IDs):** GitHub remote publish remains user-owned. First AMK GPX (24 Nov) remains coverage-only.
