"""Reference-driven evaluation; never creates reference truth from a matcher result."""

from math import sqrt, ceil
from statistics import mean, median
from time import perf_counter
from .config import settings
from .geo import metres, project
from .matcher import match
from .models import Observation

CORRECTNESS_NOTE = (
    "Edge labels are derived by densifying the recorder-annotated reference polyline "
    "and nearest-edge map-matching that clean geometry onto the OSM network — not from "
    "the noisy GPS and not from human street-section IDs. Treat as path-proxy labels."
)


def _stats(values):
    if not values:
        return {
            "count": 0,
            "mean_m": None,
            "median_m": None,
            "p95_m": None,
            "rmse_m": None,
        }
    ordered = sorted(values)
    p95 = ordered[min(len(ordered) - 1, max(0, ceil(0.95 * len(ordered)) - 1))]
    return {
        "count": len(values),
        "mean_m": round(mean(values), 3),
        "median_m": round(median(values), 3),
        "p95_m": round(p95, 3),
        "rmse_m": round(sqrt(mean(x * x for x in values)), 3),
    }


def evaluate(graph, observations, reference_points):
    if len(observations) != len(reference_points):
        raise ValueError("observations and reference_points must have equal length")
    raw = [
        metres((o.latitude, o.longitude), p)
        for o, p in zip(observations, reference_points)
    ]
    report = {
        "denominator_observations": len(observations),
        "raw_gps": _stats(raw),
        "algorithms": {},
    }
    for algorithm in settings.algorithms:
        started = perf_counter()
        choices, _ = match(graph, observations, algorithm)
        elapsed = (perf_counter() - started) * 1000
        errors = [metres(c.point, p) for c, p in zip(choices, reference_points) if c]
        matched = sum(c is not None for c in choices)
        report["algorithms"][algorithm] = {
            **_stats(errors),
            "matched_count": matched,
            "unmatched_count": len(observations) - matched,
            "coverage_percent": (
                round(100 * matched / len(observations), 2) if observations else 0
            ),
            "processing_ms": round(elapsed, 3),
            "correctly_matched_percent": None,
            "correctness_note": "Street correctness requires independently labeled reference edges; coordinate-reference deviation is not proof of edge correctness.",
        }
    return report


def _distance_to_route(point, route):
    """Closest geodesic distance to a user-supplied reference polyline."""
    return min(project(point, a, b)[2] for a, b in zip(route, route[1:]))


def densify_polyline(route, step_m=None):
    """Evenly sample a sparse annotated polyline for map-matching onto the network."""
    step_m = step_m or settings.evaluation.reference_densify_step_m
    if len(route) < 2:
        return list(route)
    points = [route[0]]
    for a, b in zip(route, route[1:]):
        dist = metres(a, b)
        if dist <= 0:
            continue
        steps = max(1, int(dist // step_m))
        for i in range(1, steps + 1):
            t = i / steps
            points.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    return points


def _physical_key(edge):
    geometry = edge.geometry
    reversed_geometry = tuple(reversed(geometry))
    return geometry if geometry <= reversed_geometry else reversed_geometry


def map_match_reference_edges(graph, route, step_m=None):
    """Nearest-edge map-match a clean annotated reference onto OSM edges.

    Returns ordered directed edge ids and the set of undirected physical geometries.
    This is deliberately applied to the annotated reference, never to noisy GPS.
    """
    densified = densify_polyline(route, step_m=step_m)
    observations = [
        Observation(id=f"ref-{i}", latitude=lat, longitude=lon, accuracy_m=5.0)
        for i, (lat, lon) in enumerate(densified)
    ]
    choices, _ = match(graph, observations, "nearest")
    ordered_ids = []
    physical = set()
    unmatched = 0
    for choice in choices:
        if choice is None:
            unmatched += 1
            continue
        physical.add(_physical_key(choice.edge))
        if not ordered_ids or ordered_ids[-1] != choice.edge.id:
            ordered_ids.append(choice.edge.id)
    return {
        "method": "densify+nearest-edge map-match of annotated reference polyline",
        "densified_points": len(densified),
        "unmatched_densified_points": unmatched,
        "ordered_edge_ids": ordered_ids,
        "unique_physical_edges": len(physical),
        "physical_keys": physical,
    }


def evaluate_reference_route(graph, observations, route, events=None):
    """Evaluate observations against independent route geometry and path-proxy edge labels.

    Unlike ``evaluate``, this accepts a sparse, manually documented route and
    measures distance to that polyline. Edge correctness uses map-matched labels
    derived from the annotated reference only.
    """
    if len(route) < 2:
        raise ValueError("Reference route needs at least two points")
    reference_path = map_match_reference_edges(graph, route)
    physical_keys = reference_path["physical_keys"]
    raw = [_distance_to_route((o.latitude, o.longitude), route) for o in observations]
    report = {
        "denominator_observations": len(observations),
        "raw_gps": _stats(raw),
        "algorithms": {},
        "reference_path_labels": {
            "method": reference_path["method"],
            "densified_points": reference_path["densified_points"],
            "unmatched_densified_points": reference_path["unmatched_densified_points"],
            "ordered_edge_ids": reference_path["ordered_edge_ids"],
            "unique_physical_edges": reference_path["unique_physical_edges"],
            "note": CORRECTNESS_NOTE,
        },
        "events": events or [],
    }
    for algorithm in settings.algorithms:
        started = perf_counter()
        choices, _ = match(graph, observations, algorithm)
        elapsed = (perf_counter() - started) * 1000
        errors = [_distance_to_route(c.point, route) for c in choices if c]
        matched = sum(c is not None for c in choices)
        correct = sum(
            1
            for c in choices
            if c is not None and _physical_key(c.edge) in physical_keys
        )
        report["algorithms"][algorithm] = {
            **_stats(errors),
            "matched_count": matched,
            "unmatched_count": len(observations) - matched,
            "coverage_percent": (
                round(100 * matched / len(observations), 2) if observations else 0
            ),
            "processing_ms": round(elapsed, 3),
            "correct_edge_count": correct,
            "correctly_matched_percent": (
                round(100 * correct / len(observations), 2) if observations else 0
            ),
            "correctness_note": CORRECTNESS_NOTE,
        }
    return report
