"""Along-route progress estimation driven by centralised heuristic policy."""

from .config import ProgressSettings, settings
from .geo import metres, project


def _projections(point, route):
    walked = 0
    values = []
    for start, end in zip(route, route[1:]):
        _, fraction, offset = project(point, start, end)
        length = metres(start, end)
        values.append((walked + fraction * length, offset))
        walked += length
    return values, walked


def estimate(
    route, matched_points, gap_flags, policy: ProgressSettings = settings.progress
):
    if len(route) < policy.min_route_points:
        return {
            "status": "UNAVAILABLE",
            "reason": "Intended route needs two or more points",
        }

    total = sum(metres(start, end) for start, end in zip(route, route[1:]))
    if total == 0:
        return {
            "status": "UNAVAILABLE",
            "reason": "Intended route must have nonzero length",
        }

    progress = []
    events = []
    previous = None
    for index, point in enumerate(matched_points):
        if point is None or gap_flags[index]:
            progress.append(
                {"status": "UNCERTAIN", "reason": "unmatched observation or signal gap"}
            )
            previous = None
            continue
        candidates, _ = _projections(point, route)
        candidates.sort(
            key=lambda candidate: (
                round(candidate[1], policy.projection_rounding_decimals),
                abs(candidate[0] - previous) if previous is not None else 0,
            )
        )
        distance, offset = candidates[0]
        if offset > policy.off_route_threshold_m:
            events.append(
                {
                    "type": "OFF_ROUTE",
                    "observation_index": index,
                    "offset_m": round(offset, 1),
                }
            )
            progress.append(
                {
                    "status": "OFF_ROUTE",
                    "progress_m": None,
                    "completion_percent": None,
                    "remaining_m": None,
                    "offset_m": round(offset, 1),
                    "signed_change_m": None,
                }
            )
            previous = None
            continue
        if (
            previous is not None
            and abs(distance - previous) < policy.jitter_hysteresis_m
        ):
            distance = previous
        change = None if previous is None else distance - previous
        if change is not None and change < -policy.backtrack_threshold_m:
            events.append(
                {
                    "type": "BACKTRACK",
                    "observation_index": index,
                    "metres": round(-change, 1),
                }
            )
        progress.append(
            {
                "status": "AVAILABLE",
                "progress_m": round(distance, 1),
                "completion_percent": round(100 * distance / total, 2),
                "remaining_m": round(max(0, total - distance), 1),
                "offset_m": round(offset, 1),
                "signed_change_m": None if change is None else round(change, 1),
            }
        )
        previous = distance
    latest = progress[-1] if progress else None
    status = latest["status"] if latest else "UNCERTAIN"
    return {
        "status": status,
        "total_distance_m": round(total, 1),
        "current": latest if status == "AVAILABLE" else None,
        "observations": progress,
        "events": events,
    }
