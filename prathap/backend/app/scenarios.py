"""Deterministic synthetic test inputs over bundled OSM graphs.
Reference geometry is declared here before matching; no matched output is stored.
"""

from datetime import datetime, timedelta, timezone

# Singapore CBD reference corridor (pre-noise truth).
BASE = [
    (1.28400, 103.85200),
    (1.28412, 103.85204),
    (1.28424, 103.85208),
    (1.28436, 103.85212),
    (1.28448, 103.85216),
]
# A directed pedestrian path copied from the bundled Singapore CBD OSM graph.
ZIGZAG_PATH = [
    (1.2843831, 103.8516870),
    (1.2843795, 103.8517140),
    (1.2843107, 103.8522263),
    (1.2842771, 103.8523435),
    (1.2840633, 103.8522682),
    (1.2839445, 103.8526366),
    (1.2839305, 103.8526799),
]
# Pearl Street corridor from the bundled Lower Manhattan OSM graph (pre-noise truth).
MANHATTAN_PEARL = [
    (40.7060367, -74.0074795),
    (40.7055980, -74.0079017),
    (40.7055197, -74.0079665),
    (40.7054413, -74.0080313),
    (40.7048531, -74.0089272),
]

# A bidirectional Manhattan segment and its planned continuation. The simulated
# walker reverses just before the junction, then retraces the outbound segment.
MANHATTAN_UTURN_ROUTE = [
    (40.7064389, -74.0071479),
    (40.7071227, -74.008222),
    (40.7072539, -74.0084281),
]


def _obs(points, offsets, accuracy=12, gaps=None):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    gaps = gaps or {}
    elapsed_gap_seconds = 0
    observations = []
    for index, ((latitude, longitude), (dx, dy)) in enumerate(zip(points, offsets)):
        # A gap delays this sample and all following samples, preserving order.
        elapsed_gap_seconds += gaps.get(index, 0)
        timestamp = start + timedelta(seconds=index * 20 + elapsed_gap_seconds)
        observations.append(
            {
                "id": str(index + 1),
                "latitude": latitude + dy,
                "longitude": longitude + dx,
                "accuracy_m": (
                    accuracy[index] if isinstance(accuracy, list) else accuracy
                ),
                "timestamp": timestamp.isoformat().replace("+00:00", "Z"),
            }
        )
    return observations


def _route_points(points):
    return [
        {"latitude": latitude, "longitude": longitude} for latitude, longitude in points
    ]


def _item(
    ident, label, region, points, offsets, accuracy, gaps=None, *, intended_route=None
):
    return {
        "id": ident,
        "label": label,
        "region": region,
        "synthetic": True,
        "reference_label": "Synthetic reference trace (defined before GPS noise)",
        "reference_points": _route_points(points),
        "intended_route": _route_points(
            points if intended_route is None else intended_route
        ),
        "observations": _obs(points, offsets, accuracy, gaps),
    }


def _manhattan_uturn():
    (start_lat, start_lon), (turn_lat, turn_lon), _ = MANHATTAN_UTURN_ROUTE
    walked_fractions = (0.15, 0.47, 0.79, 0.99, 0.67, 0.36, 0.13)
    walked_points = [
        (
            start_lat + fraction * (turn_lat - start_lat),
            start_lon + fraction * (turn_lon - start_lon),
        )
        for fraction in walked_fractions
    ]
    gps_noise = [
        (0.000011, -0.000006),
        (-0.000008, 0.000005),
        (0.000009, 0.000005),
        (0, 0),
        (-0.000011, 0.000006),
        (0.000005, -0.000005),
        (-0.000009, -0.000005),
    ]
    return _item(
        "u-turn",
        "Genuine U-turn and backtracking",
        "manhattan",
        walked_points,
        gps_noise,
        5,
        intended_route=MANHATTAN_UTURN_ROUTE,
    )


def scenario_data():
    output = []
    # Most catalog cases use the Singapore CBD BASE corridor as declared truth.
    sgd_cases = {
        "noisy-walk": (
            "Normal walking with noisy GPS",
            BASE,
            [
                (0.00004, 0.00002),
                (-0.00005, -0.00003),
                (0.00003, 0.00004),
                (-0.00004, 0.00002),
                (0.00002, -0.00003),
            ],
            12,
            None,
        ),
        "zigzag-noise": (
            "Zig-zag GPS around a known route",
            ZIGZAG_PATH,
            [
                (0.00002, 0.00003),
                (-0.00005, 0.00008),
                (0.00006, -0.00009),
                (-0.00006, 0.00009),
                (0.00006, -0.00009),
                (-0.00005, 0.00008),
                (0.00002, -0.00003),
            ],
            15,
            None,
        ),
        "parallel-jump": (
            "GPS jumps between parallel streets",
            BASE,
            [
                (0.00003, 0),
                (0.00042, 0.00002),
                (0.00040, -0.00002),
                (0.00002, 0.00001),
                (0.00001, -0.00002),
            ],
            18,
            None,
        ),
        "missing-gps": (
            "Missing GPS observations",
            BASE,
            [(0, 0), (0.00003, 0.00002), (0.00001, 0), (-0.00002, 0.00001), (0, 0)],
            12,
            {3: 180},
        ),
        "inaccurate": (
            "Highly inaccurate GPS readings",
            BASE,
            [
                (0.00045, 0.0003),
                (-0.00042, -0.00025),
                (0.00038, 0.00028),
                (-0.0004, 0.0002),
                (0.00035, -0.0003),
            ],
            [60] * 5,
            None,
        ),
        "off-network": (
            "Off-route and off-network movement",
            BASE,
            [(0, 0), (0.00002, 0), (0.006, 0.006), (0.006, 0.006), (0.00001, 0)],
            15,
            None,
        ),
    }
    for ident, (label, points, offsets, acc, gaps) in sgd_cases.items():
        output.append(_item(ident, label, "singapore-cbd", points, offsets, acc, gaps))

    output.append(_manhattan_uturn())
    # Assignment prefers New York data for edge cases: Manhattan urban-canyon parallel jump.
    output.append(
        _item(
            "manhattan-parallel-jump",
            "Manhattan parallel-street GPS jumps (Pearl Street)",
            "manhattan",
            MANHATTAN_PEARL,
            [
                (0.00002, 0.00001),
                (0.00050, 0.00005),
                (0.00048, -0.00004),
                (0.00003, 0.00002),
                (-0.00002, 0.00001),
            ],
            18,
            None,
        )
    )
    return output


def get(ident):
    return next((x for x in scenario_data() if x["id"] == ident), None)
