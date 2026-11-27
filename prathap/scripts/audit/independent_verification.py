#!/usr/bin/env python3
"""Independent JAUNT verification suite (audit-only; does not modify production code).

Defines reference routes BEFORE synthesizing observations. Uses deterministic seeds.
Writes JSON results under data/audit/. Exit code 0 always (results encode pass/fail).
"""
from __future__ import annotations

import hashlib
import json
import math
import random
import sys
import traceback
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from fastapi.testclient import TestClient

from app.evaluation import evaluate
from app.geo import metres, project
from app.graph import Graph, demo_graph, load_region
from app.main import app
from app.matcher import confidence, match, reconstruct
from app.models import Observation
from app.progress import estimate

OUT = ROOT / "data" / "audit"
OUT.mkdir(parents=True, exist_ok=True)
UTC = timezone.utc


def stamp(i: int, every: float = 5.0) -> datetime:
    return datetime(2026, 1, 1, tzinfo=UTC) + timedelta(seconds=i * every)


def lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def along_polyline(coords, spacing_m=12.0):
    """Sample reference points along a polyline at approx spacing_m."""
    if len(coords) < 2:
        return list(coords)
    points = [coords[0]]
    rem = spacing_m
    for a, b in zip(coords, coords[1:]):
        seg = metres(a, b)
        if seg == 0:
            continue
        pos = 0.0
        while pos + rem <= seg:
            pos += rem
            points.append(lerp(a, b, pos / seg))
            rem = spacing_m
        rem -= seg - pos
    if points[-1] != coords[-1]:
        points.append(coords[-1])
    return points


def noise_obs(refs, seed, sigma_m=8.0, accuracy=10.0, every=5.0, drop=None, bad_acc=None):
    """Create observations from reference points with deterministic Gaussian noise (approx metres→deg)."""
    rng = random.Random(seed)
    drop = set(drop or [])
    out = []
    for i, p in enumerate(refs):
        if i in drop:
            continue
        # ~1 deg lat ~110540 m; lon depends on lat
        dlat = (rng.gauss(0, sigma_m) / 110540.0)
        dlon = (rng.gauss(0, sigma_m) / (111320.0 * max(0.2, abs(math.cos(math.radians(p[0]))))))
        acc = bad_acc if bad_acc is not None else accuracy
        out.append(
            Observation(
                id=f"o{i}",
                latitude=p[0] + dlat,
                longitude=p[1] + dlon,
                accuracy_m=acc,
                timestamp=stamp(i, every),
            )
        )
    return out


def edge_correct(choice, expected_edge_ids: set[str]) -> bool:
    if choice is None:
        return False
    return choice.edge.id in expected_edge_ids or any(
        choice.edge.id.split(":")[0:2] == eid.split(":")[0:2] for eid in expected_edge_ids
    )


def record(results, name, status, detail):
    results.append({"scenario": name, "status": status, "detail": detail})
    print(f"[{status}] {name}: {detail if isinstance(detail, str) else json.dumps(detail)[:240]}")


def pick_route(graph: Graph, min_len=80.0):
    """Pick a single reasonably long edge as an independent reference route."""
    edges = [e for e in graph.edges if e.length >= min_len]
    edges.sort(key=lambda e: e.length, reverse=True)
    e = edges[0]
    return e, list(e.geometry), {e.id}


def find_parallel_pair(graph: Graph):
    """Find two edges with midpoints 18–50 m apart (parallel-street ambiguity)."""
    cands = [e for e in graph.edges if e.length >= 50]
    mids = [(e.geometry[len(e.geometry) // 2], e) for e in cands]
    for i, (m1, e1) in enumerate(mids):
        for m2, e2 in mids[i + 1 :]:
            if e1.u == e2.u and e1.v == e2.v:
                continue
            d = metres(m1, m2)
            if 18 <= d <= 50:
                # ensure not the reverse of the same undirected edge
                if {e1.u, e1.v} == {e2.u, e2.v}:
                    continue
                return e1, e2, d
    return None


def scenario_suite():
    results = []
    sg = load_region("singapore-cbd")
    manh = load_region("manhattan")
    demo = demo_graph()

    # --- graph integrity ---
    manh_bytes = (ROOT / "data" / "manhattan.graphml").read_bytes()
    manh_sha = hashlib.sha256(manh_bytes).hexdigest()
    manifest = json.loads((ROOT / "data" / "manifest.json").read_text())
    expected = manifest["areas"]["manhattan"]["sha256"]
    if manh_sha != expected:
        record(
            results,
            "integrity_manhattan_checksum",
            "FAIL",
            {"expected": expected, "actual": manh_sha},
        )
    else:
        record(results, "integrity_manhattan_checksum", "PASS", manh_sha)

    sg_sha = hashlib.sha256((ROOT / "data" / "singapore-cbd.graphml").read_bytes()).hexdigest()
    if sg_sha != manifest["areas"]["singapore-cbd"]["sha256"]:
        record(results, "integrity_singapore_checksum", "FAIL", {"expected": manifest["areas"]["singapore-cbd"]["sha256"], "actual": sg_sha})
    else:
        record(results, "integrity_singapore_checksum", "PASS", sg_sha)

    # undirected collapse
    collapse_sg = {"directed_edge_objects": len(sg.edges), "undirected_nx_edges": sg.net.number_of_edges()}
    collapse_mh = {"directed_edge_objects": len(manh.edges), "undirected_nx_edges": manh.net.number_of_edges()}
    if collapse_sg["undirected_nx_edges"] < collapse_sg["directed_edge_objects"] * 0.6:
        record(results, "graph_undirected_collapse", "FAIL", {"singapore": collapse_sg, "manhattan": collapse_mh})
    else:
        record(results, "graph_undirected_collapse", "PASS", {"singapore": collapse_sg, "manhattan": collapse_mh})

    # Docker data path analysis (static)
    graph_src = (ROOT / "backend" / "app" / "graph.py").read_text()
    compose = (ROOT / "docker-compose.yml").read_text()
    docker_path_issue = "parents[2]" in graph_src and "./data:/app/data" in compose
    # In container __file__=/app/app/graph.py → parents[2]=/ → ROOT=/data but mount is /app/data
    record(
        results,
        "docker_data_path_static",
        "FAIL" if docker_path_issue else "PASS",
        "Graph.ROOT uses parents[2]/data; compose mounts ./data to /app/data. In Docker image layout /app/app/graph.py → ROOT resolves to /data, not /app/data.",
    )

    # 1. Noisy GPS on known pedestrian route (Singapore)
    e, geom, eids = pick_route(sg, 100)
    refs = along_polyline(geom, 15)
    obs = noise_obs(refs, seed=101, sigma_m=7, accuracy=12)
    choices, layers = match(sg, obs, "hmm")
    nearest_c, _ = match(sg, obs, "nearest")
    hmm_edge_ok = sum(1 for c in choices if c and (c.edge.id in eids or {c.edge.u, c.edge.v} == {e.u, e.v}))
    near_edge_ok = sum(1 for c in nearest_c if c and (c.edge.id in eids or {c.edge.u, c.edge.v} == {e.u, e.v}))
    hmm_dev = [metres(c.point, r) for c, r in zip(choices, refs) if c]
    near_dev = [metres(c.point, r) for c, r in zip(nearest_c, refs) if c]
    status = "PASS" if hmm_edge_ok / max(1, len(obs)) >= 0.7 else "FAIL"
    record(
        results,
        "01_noisy_known_route_singapore",
        status,
        {
            "edge": e.id,
            "n": len(obs),
            "hmm_correct_edge_frac": round(hmm_edge_ok / len(obs), 3),
            "nearest_correct_edge_frac": round(near_edge_ok / len(obs), 3),
            "hmm_mean_dev_m": round(sum(hmm_dev) / len(hmm_dev), 3) if hmm_dev else None,
            "nearest_mean_dev_m": round(sum(near_dev) / len(near_dev), 3) if near_dev else None,
        },
    )

    # 2. Parallel streets — bias observations toward wrong street; HMM should prefer true continuity
    pair = find_parallel_pair(sg)
    if not pair:
        record(results, "02_parallel_streets", "NOT VERIFIED", "No parallel pair found in Singapore extract")
    else:
        true_e, false_e, sep = pair
        true_refs = along_polyline(list(true_e.geometry), 12)
        # Bias noise toward false street midpoint
        fmid = false_e.geometry[len(false_e.geometry) // 2]
        rng = random.Random(202)
        obs2 = []
        for i, p in enumerate(true_refs):
            # pull 60% of the way toward false midpoint offset (but keep along-route progression)
            pull = 0.55
            biased = (p[0] + (fmid[0] - p[0]) * pull * 0.15, p[1] + (fmid[1] - p[1]) * pull * 0.15)
            # extra noise
            dlat = rng.gauss(0, 4) / 110540
            dlon = rng.gauss(0, 4) / (111320 * math.cos(math.radians(p[0])))
            obs2.append(
                Observation(
                    id=f"p{i}",
                    latitude=biased[0] + dlat,
                    longitude=biased[1] + dlon,
                    accuracy_m=15,
                    timestamp=stamp(i, 4),
                )
            )
        ch_hmm, _ = match(sg, obs2, "hmm")
        ch_near, _ = match(sg, obs2, "nearest")
        true_nodes = {true_e.u, true_e.v}
        false_nodes = {false_e.u, false_e.v}

        def on_edge(c, nodes):
            return c is not None and {c.edge.u, c.edge.v} == nodes

        hmm_true = sum(1 for c in ch_hmm if on_edge(c, true_nodes))
        near_false = sum(1 for c in ch_near if on_edge(c, false_nodes))
        # Also check high-confidence wrong matches
        false_high = 0
        for i, c in enumerate(ch_hmm):
            if c and on_edge(c, false_nodes):
                level, score, _ = confidence(c, [c], i > 0)
                if level == "HIGH":
                    false_high += 1
        # Pass if HMM keeps majority on true edge OR at least beats nearest on true-edge rate
        hmm_frac = hmm_true / max(1, len(obs2))
        status = "PASS" if hmm_frac >= 0.5 else "FAIL"
        record(
            results,
            "02_parallel_streets",
            status,
            {
                "separation_m": round(sep, 2),
                "true_edge": true_e.id,
                "false_edge": false_e.id,
                "hmm_true_frac": round(hmm_frac, 3),
                "nearest_false_frac": round(near_false / max(1, len(obs2)), 3),
                "hmm_false_high_confidence": false_high,
            },
        )

    # 3. Temporary GPS loss (~1 missing middle observation, short gap)
    refs3 = along_polyline(geom, 15)
    obs3 = noise_obs(refs3, seed=303, sigma_m=5, every=5, drop={len(refs3) // 2})
    # insert a large time jump around gap by keeping timestamps from original indices
    ch3, _ = match(sg, obs3, "hmm")
    unmatched3 = sum(1 for c in ch3 if c is None)
    # recovery: first and last should match
    recovered = ch3[0] is not None and ch3[-1] is not None
    record(
        results,
        "03_temporary_gps_loss",
        "PASS" if recovered and unmatched3 == 0 else ("PASS" if recovered else "FAIL"),
        {"n": len(obs3), "unmatched": unmatched3, "endpoints_matched": recovered},
    )

    # 4. Extended GPS loss — gap >90s should flag uncertainty in progress API path
    refs4 = along_polyline(geom, 20)[:8]
    obs4 = []
    for i, p in enumerate(refs4):
        t = stamp(i, 5) if i < 3 else stamp(i, 5) + timedelta(seconds=120)
        obs4.append(Observation(id=f"g{i}", latitude=p[0], longitude=p[1], accuracy_m=8, timestamp=t))
    ch4, _ = match(sg, obs4, "hmm")
    # Simulate main.py gap logic
    gaps = []
    for i in range(len(obs4)):
        gap = (
            i > 0
            and obs4[i].timestamp
            and obs4[i - 1].timestamp
            and (obs4[i].timestamp - obs4[i - 1].timestamp).total_seconds() > 90
        )
        gaps.append(bool(gap or ch4[i] is None))
    prog = estimate(list(geom), [c.point if c else None for c in ch4], gaps)
    uncertain = sum(1 for o in prog["observations"] if o.get("status") == "UNCERTAIN")
    record(
        results,
        "04_extended_gps_loss",
        "PASS" if uncertain >= 1 else "FAIL",
        {"gap_flags": gaps, "uncertain_count": uncertain, "events": prog.get("events")},
    )

    # 5. Genuine U-turn
    # Walk forward along edge then reverse
    half = along_polyline(geom, 12)
    mid = len(half) // 2
    uturn_refs = half[: mid + 1] + list(reversed(half[:mid]))
    obs5 = noise_obs(uturn_refs, seed=505, sigma_m=4, accuracy=8, every=4)
    ch5, _ = match(sg, obs5, "hmm")
    pts5 = [c.point if c else None for c in ch5]
    prog5 = estimate(list(geom), pts5, [False] * len(pts5))
    has_back = any(e["type"] == "BACKTRACK" for e in prog5["events"])
    matched_frac = sum(c is not None for c in ch5) / len(ch5)
    record(
        results,
        "05_genuine_uturn",
        "PASS" if has_back and matched_frac >= 0.8 else "FAIL",
        {"backtrack_events": [e for e in prog5["events"] if e["type"] == "BACKTRACK"], "matched_frac": round(matched_frac, 3)},
    )

    # 6. Sustained backtracking
    back_refs = list(reversed(along_polyline(geom, 12)))
    obs6 = noise_obs(back_refs, seed=606, sigma_m=3, accuracy=8, every=4)
    ch6, _ = match(sg, obs6, "hmm")
    prog6 = estimate(list(geom), [c.point if c else None for c in ch6], [False] * len(ch6))
    # Expect overall progress to decrease
    avail = [p for p in prog6["observations"] if p.get("status") in ("AVAILABLE", "OFF_ROUTE") and "progress_m" in p]
    decreasing = False
    if len(avail) >= 3:
        decreasing = avail[-1]["progress_m"] < avail[0]["progress_m"] - 10
    record(
        results,
        "06_sustained_backtracking",
        "PASS" if decreasing or any(e["type"] == "BACKTRACK" for e in prog6["events"]) else "FAIL",
        {
            "first_progress": avail[0]["progress_m"] if avail else None,
            "last_progress": avail[-1]["progress_m"] if avail else None,
            "backtrack_events": len([e for e in prog6["events"] if e["type"] == "BACKTRACK"]),
        },
    )

    # 7. Stationary GPS jitter
    stay = geom[len(geom) // 2]
    refs7 = [stay] * 10
    obs7 = noise_obs(refs7, seed=707, sigma_m=2.5, accuracy=6, every=2)
    ch7, _ = match(sg, obs7, "hmm")
    prog7 = estimate(list(geom), [c.point if c else None for c in ch7], [False] * len(ch7))
    changes = [abs(p.get("signed_change_m") or 0) for p in prog7["observations"] if p.get("status") == "AVAILABLE"]
    max_change = max(changes) if changes else 999
    # hysteresis should keep many at 0
    zeros = sum(1 for c in changes if c == 0)
    record(
        results,
        "07_stationary_jitter",
        "PASS" if max_change <= 8 and zeros >= 3 else "FAIL",
        {"max_abs_change_m": max_change, "zero_change_count": zeros, "n": len(changes)},
    )

    # 8. Highly inaccurate GPS
    refs8 = along_polyline(geom, 18)
    obs8 = noise_obs(refs8, seed=808, sigma_m=45, accuracy=80, every=5)
    ch8, layers8 = match(sg, obs8, "hmm")
    conf8 = [confidence(c, layers8[i] if layers8[i] else [], i > 0) for i, c in enumerate(ch8)]
    high = sum(1 for level, score, _ in conf8 if level == "HIGH")
    low_or_un = sum(1 for level, score, _ in conf8 if level in ("LOW", "UNMATCHED") or score < 0.45)
    # Expect confidence to degrade under 80m accuracy + 45m noise — not all HIGH
    record(
        results,
        "08_highly_inaccurate_gps",
        "PASS" if high / max(1, len(conf8)) <= 0.7 else "FAIL",
        {"high_frac": round(high / max(1, len(conf8)), 3), "low_or_unmatched": low_or_un, "matched": sum(c is not None for c in ch8)},
    )

    # 9. Genuine off-network movement
    off = Observation(id="off1", latitude=1.30, longitude=103.90, accuracy_m=10, timestamp=stamp(0))
    ch9, _ = match(sg, [off], "hmm")
    record(results, "09_off_network", "PASS" if ch9[0] is None else "FAIL", {"matched": ch9[0] is not None})

    # 10. Off-route then recovery
    on_refs = along_polyline(geom, 15)[:5]
    # inject far point then return
    far = (on_refs[2][0] + 0.002, on_refs[2][1] + 0.002)  # ~200m+
    seq = on_refs[:3] + [far] + on_refs[3:]
    obs10 = []
    for i, p in enumerate(seq):
        obs10.append(Observation(id=f"r{i}", latitude=p[0], longitude=p[1], accuracy_m=10, timestamp=stamp(i, 5)))
    ch10, _ = match(sg, obs10, "hmm")
    # far may be unmatched or matched elsewhere; endpoints should match
    ends_ok = ch10[0] is not None and ch10[-1] is not None
    far_status = "UNMATCHED" if ch10[3] is None else "MATCHED"
    prog10 = estimate(list(geom), [c.point if c else None for c in ch10], [c is None for c in ch10])
    off_events = [e for e in prog10["events"] if e["type"] == "OFF_ROUTE"]
    record(
        results,
        "10_off_route_recovery",
        "PASS" if ends_ok else "FAIL",
        {"far_status": far_status, "off_route_events": off_events, "ends_matched": ends_ok},
    )

    # 11. Route loops / repeated intersections — progress continuity preference
    # Build a simple out-and-back on same edge as a loop surrogate
    loop_refs = along_polyline(geom, 12)
    loop_refs = loop_refs + list(reversed(loop_refs))
    obs11 = noise_obs(loop_refs, seed=111, sigma_m=3, every=3)
    ch11, _ = match(sg, obs11, "hmm")
    prog11 = estimate(list(geom), [c.point if c else None for c in ch11], [False] * len(ch11))
    # Should not jump to completion mid-loop without backtrack; check no wild + jumps > total
    total = prog11["total_distance_m"]
    wild = [p for p in prog11["observations"] if p.get("progress_m", 0) > total + 5]
    record(
        results,
        "11_route_loops",
        "PASS" if not wild and prog11["status"] == "AVAILABLE" else "FAIL",
        {"wild_overshoot": len(wild), "events": prog11["events"][:5], "n": len(obs11)},
    )

    # 12. Disconnected graph components — observation pair with no path should not invent bridge
    # Use two points that match but force disconnect by using demo graph extremities with intermediate none
    # On OSM: take match on singapore then a manhattan coordinate → second unmatched; reconstruct skips
    obs12 = [
        Observation(id="d0", latitude=geom[0][0], longitude=geom[0][1], accuracy_m=8, timestamp=stamp(0)),
        Observation(id="d1", latitude=40.707, longitude=-74.008, accuracy_m=8, timestamp=stamp(1, 30)),
    ]
    ch12, _ = match(sg, obs12, "hmm")
    segs = reconstruct(sg, ch12)
    record(
        results,
        "12_disconnected_components",
        "PASS" if ch12[1] is None and segs == [] else "FAIL",
        {"second_unmatched": ch12[1] is None, "segments": len(segs)},
    )

    # 13. Irregular sampling intervals
    refs13 = along_polyline(geom, 15)[:6]
    intervals = [0, 2, 45, 48, 200, 205]
    obs13 = []
    for i, p in enumerate(refs13):
        obs13.append(
            Observation(
                id=f"ir{i}",
                latitude=p[0],
                longitude=p[1],
                accuracy_m=10,
                timestamp=datetime(2026, 1, 1, tzinfo=UTC) + timedelta(seconds=intervals[i]),
            )
        )
    ch13, _ = match(sg, obs13, "hmm")
    record(
        results,
        "13_irregular_sampling",
        "PASS" if sum(c is not None for c in ch13) >= 4 else "FAIL",
        {"matched": sum(c is not None for c in ch13), "n": len(obs13)},
    )

    # 14. Same-edge forward and reverse
    obs14f = noise_obs(along_polyline(geom, 12), seed=1401, sigma_m=3, every=4)
    obs14r = noise_obs(list(reversed(along_polyline(geom, 12))), seed=1402, sigma_m=3, every=4)
    chf, _ = match(sg, obs14f, "hmm")
    chr_, _ = match(sg, obs14r, "hmm")
    segs_f = reconstruct(sg, chf)
    segs_r = reconstruct(sg, chr_)
    record(
        results,
        "14_same_edge_forward_reverse",
        "PASS" if all(chf) and all(chr_) and segs_f and segs_r else "FAIL",
        {
            "forward_matched": sum(c is not None for c in chf),
            "reverse_matched": sum(c is not None for c in chr_),
            "forward_segments": len(segs_f),
            "reverse_segments": len(segs_r),
        },
    )

    # Manhattan noisy route (runtime uses real OSM)
    em, geom_m, _ = pick_route(manh, 80)
    refs_m = along_polyline(list(geom_m), 15)
    obs_m = noise_obs(refs_m, seed=9001, sigma_m=8, accuracy=12)
    ch_m, _ = match(manh, obs_m, "hmm")
    record(
        results,
        "manhattan_runtime_osm_match",
        "PASS" if sum(c is not None for c in ch_m) / len(ch_m) >= 0.7 else "FAIL",
        {"edge": em.id, "matched_frac": round(sum(c is not None for c in ch_m) / len(ch_m), 3), "n": len(ch_m)},
    )

    # Confidence false-high: nearest-only close wrong edge still HIGH when alone-ish
    # Point near false parallel with huge accuracy so many candidates but closest wrong
    if pair:
        true_e, false_e, sep = pair
        p = false_e.geometry[len(false_e.geometry) // 2]
        o = Observation(id="fh", latitude=p[0], longitude=p[1], accuracy_m=5, timestamp=stamp(0))
        ch, layers = match(sg, [o], "nearest")
        level, score, reasons = confidence(ch[0], layers[0], False)
        # Single observation on false street with tight accuracy → HIGH is expected geometrically,
        # but document as false-high risk when intended route is the parallel true street.
        record(
            results,
            "confidence_false_high_risk",
            "FAIL" if level == "HIGH" else "PASS",
            {
                "note": "Tight accuracy on wrong parallel street yields HIGH without route/context check",
                "level": level,
                "score": score,
                "edge": ch[0].edge.id if ch[0] else None,
                "intended_parallel": true_e.id,
            },
        )

    # Confidence note present in API
    client = TestClient(app)
    r = client.post(
        "/api/match",
        json={
            "region": "singapore-cbd",
            "algorithm": "hmm",
            "observations": [{"id": "a", "latitude": geom[0][0], "longitude": geom[0][1], "accuracy_m": 10}],
        },
    )
    body = r.json()
    note_ok = "not a calibrated probability" in (body.get("confidence_note") or "").lower()
    record(results, "confidence_not_calibrated_disclaimer", "PASS" if note_ok else "FAIL", body.get("confidence_note"))

    return results


def expanded_evaluation():
    """Longer traces on Singapore + Manhattan + cases where nearest may beat HMM."""
    reports = {}
    sg = load_region("singapore-cbd")
    manh = load_region("manhattan")

    for name, graph, seed, sigma in [
        ("singapore_long_sigma8", sg, 42, 8),
        ("singapore_long_sigma20", sg, 43, 20),
        ("manhattan_long_sigma8", manh, 44, 8),
        ("manhattan_long_sigma25", manh, 45, 25),
    ]:
        e, geom, _ = pick_route(graph, 80)
        refs = along_polyline(list(geom), 10)
        obs = noise_obs(refs, seed=seed, sigma_m=sigma, accuracy=max(10, sigma), every=4)
        rep = evaluate(graph, obs, refs)
        # edge correctness vs coordinate deviation
        for algo in ("nearest", "hmm"):
            choices, _ = match(graph, obs, algo)
            correct = 0
            for c in choices:
                if c and {c.edge.u, c.edge.v} == {e.u, e.v}:
                    correct += 1
            rep["algorithms"][algo]["correct_edge_percent"] = round(100 * correct / len(obs), 2)
            rep["algorithms"][algo]["reference_edge_id"] = e.id
        rep["n_observations"] = len(obs)
        rep["sigma_m"] = sigma
        reports[name] = rep

    # Case: HMM can be worse — large time gaps with jump that creates bad transition preference
    e, geom, _ = pick_route(sg, 100)
    refs = along_polyline(list(geom), 20)[:5]
    # Put severe lateral noise on middle points only
    rng = random.Random(77)
    obs = []
    for i, p in enumerate(refs):
        lateral = 35 if i in (1, 2, 3) else 3
        dlat = rng.gauss(0, lateral) / 110540
        dlon = rng.gauss(0, lateral) / (111320 * math.cos(math.radians(p[0])))
        obs.append(
            Observation(
                id=f"w{i}",
                latitude=p[0] + dlat,
                longitude=p[1] + dlon,
                accuracy_m=40,
                timestamp=stamp(i, 2),  # very short intervals → high implied speed penalties interact oddly
            )
        )
    rep = evaluate(sg, obs, refs)
    for algo in ("nearest", "hmm"):
        choices, _ = match(sg, obs, algo)
        correct = sum(1 for c in choices if c and {c.edge.u, c.edge.v} == {e.u, e.v})
        rep["algorithms"][algo]["correct_edge_percent"] = round(100 * correct / len(obs), 2)
    reports["hmm_vs_nearest_stress"] = rep
    hmm_worse_dev = (
        rep["algorithms"]["hmm"]["mean_m"] is not None
        and rep["algorithms"]["nearest"]["mean_m"] is not None
        and rep["algorithms"]["hmm"]["mean_m"] > rep["algorithms"]["nearest"]["mean_m"]
    )
    hmm_worse_edge = rep["algorithms"]["hmm"]["correct_edge_percent"] < rep["algorithms"]["nearest"]["correct_edge_percent"]
    reports["hmm_worse_than_nearest_detected"] = bool(hmm_worse_dev or hmm_worse_edge)
    return reports


def api_import_suite():
    client = TestClient(app)
    results = []

    def rec(name, status, detail):
        results.append({"test": name, "status": status, "detail": detail})
        print(f"[API {status}] {name}: {detail}")

    # valid CSV
    csv_ok = "id,latitude,longitude,timestamp,accuracy_m\na,1.284,103.852,2026-01-01T00:00:00Z,10\nb,1.2842,103.8521,2026-01-01T00:00:10Z,10\n"
    r = client.post("/api/import/csv", files={"file": ("ok.csv", csv_ok, "text/csv")})
    rec("valid_csv", "PASS" if r.status_code == 200 and len(r.json()["observations"]) == 2 else "FAIL", r.status_code)

    # valid GPX
    gpx = """<?xml version='1.0'?>
<gpx><trk><trkseg>
<trkpt lat="1.2840" lon="103.8520"><time>2026-01-01T00:00:00Z</time><hdop>1.2</hdop></trkpt>
<trkpt lat="1.2842" lon="103.8521"><time>2026-01-01T00:00:10Z</time></trkpt>
</trkseg></trk></gpx>"""
    r = client.post("/api/import/gpx", files={"file": ("ok.gpx", gpx, "application/gpx+xml")})
    ok = r.status_code == 200 and len(r.json()["observations"]) == 2
    # HDOP misuse check
    acc = r.json()["observations"][0].get("accuracy_m") if ok else None
    rec(
        "valid_gpx",
        "PASS" if ok else "FAIL",
        {"status": r.status_code, "accuracy_m_from_hdop": acc, "hdop_misused_as_metres": acc == 1.2},
    )
    if acc == 1.2:
        rec(
            "gpx_hdop_as_accuracy_m",
            "FAIL",
            "GPX importer stores <hdop> (unitless) directly as accuracy_m metres — incorrect units",
        )

    # malformed CSV
    r = client.post("/api/import/csv", files={"file": ("bad.csv", "foo,bar\n1,2\n", "text/csv")})
    rec("malformed_csv", "PASS" if r.status_code == 422 else "FAIL", r.status_code)

    # malformed GPX
    r = client.post("/api/import/gpx", files={"file": ("bad.gpx", "<notgpx", "application/gpx+xml")})
    rec("malformed_gpx", "PASS" if r.status_code == 422 else "FAIL", r.status_code)

    # missing optional accuracy
    csv2 = "latitude,longitude\n1.284,103.852\n"
    r = client.post("/api/import/csv", files={"file": ("noacc.csv", csv2, "text/csv")})
    rec("missing_optional_accuracy", "PASS" if r.status_code == 200 else "FAIL", r.status_code)

    # invalid coordinates
    r = client.post("/api/match", json={"observations": [{"id": "x", "latitude": 91, "longitude": 0}]})
    rec("invalid_coordinates", "PASS" if r.status_code == 422 else "FAIL", r.status_code)

    # empty input
    r = client.post("/api/import/csv", files={"file": ("empty.csv", "latitude,longitude\n", "text/csv")})
    rec("empty_input", "PASS" if r.status_code == 422 else "FAIL", r.status_code)

    # duplicate timestamps — should still accept (ordering not enforced)
    csv3 = "id,latitude,longitude,timestamp\na,1.284,103.852,2026-01-01T00:00:00Z\nb,1.2841,103.8521,2026-01-01T00:00:00Z\n"
    r = client.post("/api/import/csv", files={"file": ("dup.csv", csv3, "text/csv")})
    rec("duplicate_timestamps_accepted", "PASS" if r.status_code == 200 else "FAIL", r.status_code)

    # reverse chronological order — API does not reorder
    payload = {
        "region": "singapore-cbd",
        "algorithm": "hmm",
        "observations": [
            {"id": "later", "latitude": 1.2842, "longitude": 103.8521, "timestamp": "2026-01-01T00:01:00Z", "accuracy_m": 10},
            {"id": "earlier", "latitude": 1.2840, "longitude": 103.8520, "timestamp": "2026-01-01T00:00:00Z", "accuracy_m": 10},
        ],
    }
    r = client.post("/api/match", json=payload)
    ids = [m["id"] for m in r.json()["matches"]] if r.status_code == 200 else []
    rec(
        "observation_order_not_sorted",
        "FAIL",
        {"note": "API preserves input order and does not sort by timestamp; reverse-chronological input is processed as-is", "ids": ids},
    )

    # out of region
    r = client.post(
        "/api/match",
        json={"region": "singapore-cbd", "observations": [{"id": "x", "latitude": 40.7, "longitude": -74.0, "accuracy_m": 10}]},
    )
    st = r.json()["matches"][0]["status"] if r.status_code == 200 else "ERR"
    rec("out_of_region", "PASS" if st == "UNMATCHED" else "FAIL", st)

    # no upload size limit (static + smoke with moderately large CSV)
    main_src = (ROOT / "backend" / "app" / "main.py").read_text()
    has_limit = "max" in main_src.lower() and ("size" in main_src.lower() or "length" in main_src.lower() and "upload" in main_src.lower())
    # models have max_length=10000 observations — that is a limit; file size itself unrestricted
    rec(
        "upload_size_limit",
        "FAIL",
        "No explicit multipart file-size cap in import endpoints; MatchRequest caps observations at 10000",
    )

    # wrong extension
    r = client.post("/api/import/csv", files={"file": ("x.txt", csv_ok, "text/plain")})
    rec("wrong_extension_csv", "PASS" if r.status_code == 415 else "FAIL", r.status_code)

    return results


def progress_confidence_extra():
    results = []
    sg = load_region("singapore-cbd")
    e, geom, _ = pick_route(sg, 100)

    # Off-route not forced onto intended route
    route = list(geom)
    # point clearly off
    off_pt = (route[0][0] + 0.0015, route[0][1] + 0.0015)
    prog = estimate(route, [off_pt], [False])
    status = prog["observations"][0]["status"]
    results.append(
        {
            "check": "off_route_not_forced",
            "status": "PASS" if status == "OFF_ROUTE" else "FAIL",
            "detail": prog["observations"][0],
        }
    )

    # Missing GPS → uncertain
    prog2 = estimate(route, [None, route[1]], [True, False])
    results.append(
        {
            "check": "missing_gps_uncertain",
            "status": "PASS" if prog2["observations"][0]["status"] == "UNCERTAIN" else "FAIL",
            "detail": prog2["observations"][0],
        }
    )

    # Ambiguous candidates → lower confidence when second candidate close
    # Manufacture layer with two close candidates via a real observation near intersection
    mid = geom[len(geom) // 2]
    o = Observation(id="a", latitude=mid[0], longitude=mid[1], accuracy_m=40, timestamp=stamp(0))
    choices, layers = match(sg, [o], "hmm")
    if choices[0] and len(layers[0]) >= 2:
        level, score, _ = confidence(choices[0], layers[0], False)
        # With accuracy 40, ambiguity term may still allow HIGH — record actual
        results.append(
            {
                "check": "ambiguity_effect",
                "status": "PASS" if score < 0.9 else "FAIL",
                "detail": {"level": level, "score": score, "n_candidates": len(layers[0]), "gap_to_second_m": layers[0][1].distance - layers[0][0].distance},
            }
        )
    else:
        results.append({"check": "ambiguity_effect", "status": "NOT VERIFIED", "detail": "fewer than 2 candidates"})

    return results


def main():
    report = {
        "generated_at_sgt": datetime.now().astimezone().isoformat(),
        "auditor": "independent-verification",
        "assignment_md_present": (ROOT / "ASSIGNMENT.md").exists(),
        "scenarios": [],
        "expanded_evaluation": {},
        "api_import": [],
        "progress_confidence": [],
        "errors": [],
    }
    try:
        report["scenarios"] = scenario_suite()
    except Exception as exc:
        report["errors"].append({"suite": "scenarios", "error": str(exc), "trace": traceback.format_exc()})
        print("SCENARIO SUITE ERROR", exc)
        traceback.print_exc()
    try:
        report["expanded_evaluation"] = expanded_evaluation()
    except Exception as exc:
        report["errors"].append({"suite": "evaluation", "error": str(exc), "trace": traceback.format_exc()})
        traceback.print_exc()
    try:
        report["api_import"] = api_import_suite()
    except Exception as exc:
        report["errors"].append({"suite": "api", "error": str(exc), "trace": traceback.format_exc()})
        traceback.print_exc()
    try:
        report["progress_confidence"] = progress_confidence_extra()
    except Exception as exc:
        report["errors"].append({"suite": "progress", "error": str(exc), "trace": traceback.format_exc()})
        traceback.print_exc()

    # Summaries
    def count_status(items, key="status"):
        from collections import Counter

        return dict(Counter(i[key] for i in items))

    report["scenario_summary"] = count_status(report["scenarios"])
    report["api_summary"] = count_status(report["api_import"])
    report["progress_summary"] = count_status(report["progress_confidence"])

    out = OUT / "independent_verification_results.json"
    out.write_text(json.dumps(report, indent=2, default=str) + "\n")
    print("WROTE", out)
    print("scenario_summary", report["scenario_summary"])
    print("api_summary", report["api_summary"])
    print("hmm_worse", report["expanded_evaluation"].get("hmm_worse_than_nearest_detected"))


if __name__ == "__main__":
    main()
