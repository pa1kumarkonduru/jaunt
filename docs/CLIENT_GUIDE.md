# JAUNT Client Guide

How to show pedestrian GPS matching case by case — with screenshots from the live product.

## Plain-language summary

JAUNT does **not** replace the original GPS data. It shows the raw readings next to a proposed route on a local OpenStreetMap pedestrian network. When the data is ambiguous, the product should say so.

A covered GPS trace is not the same as a verified walked route. Coverage means “nearby network candidates exist.” Correctness needs an independent reference.

**Product default:** the matcher defaults to **nearest** (honest baseline). The zig-zag demo in this guide uses **HMM** as the controlled comparison from the written client brief; say that clearly when you demo.

---

## How a client conversation runs

1. Upload (or load) the evidence.
2. Inspect the candidate on the map.
3. Explain confidence, coverage, and limits.

### Map visual guide

| Element | What to say | What not to say |
|---|---|---|
| Red raw GPS | These are the readings from the device. | This is the exact path walked. |
| Blue dotted reference | This is an independently defined intended route (only when supplied before matching). | The matcher created this route. |
| Dark-teal candidate with ivory outline | This is the path proposed by the selected matcher. The ivory is only a contrast outline, not another route. | This is already verified. |
| Muted blue-grey network | This is the local walking network available to the matcher. | Every entrance and path is guaranteed to be mapped. |
| Amber warning | The system found an ambiguous or weakly supported result. | The route is reliable for navigation. |

![Empty / overview workspace](client-guide/case-00-overview.png)

---

## Case 1 — Controlled zig-zag (synthetic known route)

**What you do**

1. Select **Zig-zag GPS around a known route**.
2. Click **Load scenario**.
3. Set Algorithm to **hmm** (forced-match Viterbi) for this controlled demo.
4. Click **Run matching**.

**What you see**

The red readings deliberately swing around a green dashed reference that was defined **before** noise was added. In this run the candidate recovers all 7 observations. Mean deviation from the reference is **5.08 m**; 95th-percentile deviation is **9.39 m**. A low-confidence flag can still appear — confidence is an ambiguity signal, not a contradiction of those controlled deviation numbers.

![Zig-zag scenario matched with HMM](client-guide/case-01-zigzag-hmm.png)

**What to say**

> This controlled test shows that JAUNT can turn deliberately noisy GPS into a close network-constrained candidate when the intended route is known independently. It demonstrates behaviour under this test condition, not a universal real-world accuracy guarantee.

**What not to say**

- That this proves navigation accuracy everywhere.
- That HMM is the product default (it is not — **nearest** is).

**Honest product-default view of the same scenario**

![Same zig-zag with nearest (product default)](client-guide/case-01b-zigzag-nearest-default.png)

---

## Case 2 — Real GPX / CSV upload

**What you do**

1. Click **Upload GPX / CSV**.
2. Choose a recording (example: `data/real/2026-11-24-ang-mo-kio-walk.gpx`).
3. Confirm the automatic region selection before matching.
4. Run matching (prefer **nearest** for real walks unless you are deliberately comparing modes).

**What you see**

After upload, JAUNT picks the bundled region with the best local network coverage and labels the source as a real upload.

![AMK walk uploaded; region selected from GPS coverage](client-guide/case-02-real-gpx-upload.png)

![AMK walk matched with nearest](client-guide/case-02b-real-gpx-matched-nearest.png)

| Screen outcome | Meaning | Next step |
|---|---|---|
| Region selected automatically | The trace overlaps this bundled network better than the alternatives. | Confirm it makes geographic sense; change region only when needed. |
| High coverage | Most observations have nearby network candidates. | Describe the area as supported. Do not call the route correct yet. |
| Unmatched observations | No nearby candidate in the selected network. | Check region choice and network completeness. Do not force a conclusion. |

**What to say**

> The recording is within the area supported by this local network. Coverage is not the same as a verified walk.

**What not to say**

- “High coverage proves the route is correct.”
- Accuracy claims without an independent reference.

---

## Case 3 — Low confidence or incorrect-looking route

**What you do**

1. Upload the annotated AMK partial-loop recording (`data/real/2026-11-25-amk-counterclockwise-partial.gpx`).
2. Run **hmm** (baseline forced match) to show the ambiguity case.
3. Keep the amber low-confidence warning visible while you talk.

**What you see**

A continuous, fully covered candidate can still disagree with the recorder’s independent route narrative. The product marks the result **low confidence** and warns that it is not reliable for navigation. That is evidence the product exposes uncertainty — not something to hide.

![AMK partial loop — low-confidence HMM candidate](client-guide/case-03-low-confidence-amk-hmm.png)

**What to say**

> The system has found a possible route, but the data and local network do not justify saying this is the verified walk. We keep the warning visible and collect stronger reference evidence before making an accuracy claim.

**What not to say**

- That a continuous candidate is automatically the remembered journey.
- That low confidence is a minor UI detail.

---

## Case 4 — Choosing a matching mode

**What you do**

Load a parallel-street scenario (Singapore CBD **GPS jumps between parallel streets** works well). Run **nearest**, then **hmm**, then **hmm_uncertain** on the same observations.

**What you see**

![Mode: nearest (default honest baseline)](client-guide/case-04a-mode-nearest.png)

![Mode: hmm (forced continuous Viterbi)](client-guide/case-04b-mode-hmm.png)

![Mode: hmm_uncertain (may abstain)](client-guide/case-04c-mode-hmm-uncertain.png)

| Mode | Best used for | Limitation to explain |
|---|---|---|
| **Nearest** (default) | Transparent baseline: each reading → closest network edge. | Nearby parallel roads can cause visible jumps. |
| **HMM Viterbi** | Continuous network candidate that considers sequence. | A connected route can still be the wrong connected route. |
| **Uncertainty-aware HMM** | Cautious alternative that may abstain. | Fewer matched points can be an honest outcome, not a failure. |

**What to say**

> We compare modes for this trace. We do not present one algorithm as best for every city or recording quality.

**What not to say**

- “HMM is always better than nearest.”
- That the product default is HMM.

---

## Case 5 — Online vs offline map tiles

**What you do**

1. Run any scenario with a visible match.
2. Toggle **Online map tiles** on, then off.

**What you see**

Online tiles add familiar OpenStreetMap background context. Matching still uses the bundled local pedestrian network. With tiles off, the offline indicator appears and the bundled network remains visible.

![Online tiles on](client-guide/case-05a-online-tiles.png)

![Offline tiles — bundled OSM network](client-guide/case-05b-offline-tiles.png)

**What to say**

> Turning tiles on improves map context only. It does not change the matching algorithm or make the route more accurate. If tiles are unavailable, JAUNT shows the local network in offline display mode.

**What not to say**

- That online tiles are required for matching.
- That enabling tiles improves the route result.

---

## Case 6 — Coverage warning / missing network

**What you do**

1. Upload a Singapore (AMK) recording.
2. Manually switch **OSM region** to `manhattan` (or another non-overlapping region).

**What you see**

A coverage warning: observations have no nearby pedestrian candidate in the selected region. The map may show raw GPS without a sensible local network under the trace.

![Coverage warning — AMK file on Manhattan region](client-guide/case-06-coverage-warning.png)

| If you see | Explain it as | Recommended action |
|---|---|---|
| Coverage warning | Trace is outside, or poorly represented by, the selected local network. | Check automatic region selection; choose the correct bundled region. |
| No network for the trace | Product has no suitable local coverage for this journey. | Do not infer a route. Acquire an appropriate network first. |
| File import error | File lacks supported GPS structure or exceeds 5 MiB. | Use valid GPX or timestamped CSV with latitude/longitude. |

**What to say**

> The warning protects the integrity of the result. We do not invent a route when the local network does not cover the upload.

**What not to say**

- That unmatched points can be ignored and still trusted for navigation.

---

## Edge demos (built-in synthetic catalog)

Use these after the six core cases. Prefer the product default (**nearest**) unless you are deliberately showing sequence behaviour.

### Normal walking with noisy GPS

**What you do**

1. Select **Normal walking with noisy GPS**.
2. Click **Load scenario**.
3. Keep Algorithm on **nearest** (product default).
4. Click **Run matching**.

**What you see**

Modest synthetic offsets around a Singapore CBD corridor that was defined before noise was added. In this run all 5 observations are matched (100% coverage). Mean deviation from the reference is **17.84 m**; 95th-percentile deviation is **30.64 m**. The product still shows **low confidence** — coverage is not the same as a verified walk.

![Normal walking with noisy GPS — nearest (default)](client-guide/case-12-edge-noisy-walk-nearest.png)

Optional comparison on the same scenario with **hmm**: mean deviation rises to **25.58 m** (P95 still **30.64 m**). Use that only to show that HMM is not automatically better here.

![Same scenario with HMM (optional comparison)](client-guide/case-12b-edge-noisy-walk-hmm.png)

**What to say**

> This is the everyday noisy-walk synthetic: the raw readings scatter around a known corridor, and nearest produces a network-constrained candidate. Full coverage still comes with a low-confidence warning, so we do not treat the candidate as navigation truth.

**What not to say**

- That 100% coverage proves the walked route is correct.
- That HMM should replace nearest for ordinary noisy walks (on this scenario nearest is closer to the reference).

### Missing GPS observations

![Missing GPS scenario](client-guide/case-07-edge-missing-gps.png)

Gaps in the sequence are expected (tunnels, indoors). Unmatched gaps are honest abstention.

### Genuine U-turn / backtracking

![U-turn scenario](client-guide/case-08-edge-u-turn.png)

A real reverse walk can look like noise. Compare modes before claiming direction.

### Highly inaccurate GPS

![Inaccurate GPS scenario](client-guide/case-09-edge-inaccurate.png)

Large offsets stress every matcher. Keep confidence language cautious.

### Off-network movement

![Off-network scenario](client-guide/case-10-edge-off-network.png)

When the walk leaves the bundled pedestrian graph, unmatched or low-confidence outcomes are correct behaviour.

### Manhattan parallel-street jumps (Pearl Street)

![Manhattan parallel-jump scenario](client-guide/case-11-edge-manhattan-parallel-jump.png)

Assignment-preferred urban-canyon edge case on the bundled Lower Manhattan graph. Compare nearest vs HMM vs `hmm_uncertain` without claiming HMM primacy.

---

## Safe client wording

> JAUNT makes noisy GPS traces auditable by keeping the original observations visible, proposing a network-constrained candidate, and showing uncertainty. In the controlled known-route zig-zag test, the candidate was within **5.08 m** on average and **9.39 m** at the 95th percentile of the independently defined reference. For real walks, we report coverage and confidence honestly; a low-confidence result is not used for navigation guidance.

## What not to claim

- A fully matched route is necessarily the path the person walked.
- A high coverage percentage proves physical accuracy.
- One algorithm is best for every city, recording quality, or path geometry.
- Online map tiles are required for matching.
- A low-confidence candidate can guide a pedestrian safely.

## Client session checklist

1. Start with the controlled zig-zag scenario and explain the four map elements.
2. Note that the product default algorithm is **nearest**; HMM is used for the controlled zig-zag comparison.
3. Upload the real recording and confirm the automatically selected region.
4. Read coverage, matched/unmatched counts, and confidence together with the map.
5. Use the exact safe wording above when the result is ambiguous.
6. Record any conclusion and the evidence that supports it; do not convert a candidate into ground truth without an independent reference.

## Supporting material

- [Engineering write-up](ENGINEERING_WRITEUP.md)
- [Evaluation](EVALUATION.md)
- [Failure analysis](FAILURE_ANALYSIS.md)
- [GPS collection guide](GPS_COLLECTION_GUIDE.md)
- [Demo checklist](DEMO_CHECKLIST.md)

Screenshot capture script: `scripts/capture_client_guide_screenshots.py` (requires the compose stack at `http://localhost:5173`).
