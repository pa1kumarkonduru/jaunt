from datetime import datetime
from itertools import pairwise

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.progress import estimate


client = TestClient(app)


def test_off_route_point_does_not_emit_backtrack_or_keep_stale_progress():
    route = [(1.0, 1.0), (1.0, 1.001)]
    result = estimate(route, [(1.0, 1.0008), (1.0005, 1.0001)], [False, False])

    assert result["observations"][0]["status"] == "AVAILABLE"
    assert result["status"] == "OFF_ROUTE"
    assert result["current"] is None
    assert [event["type"] for event in result["events"]] == ["OFF_ROUTE"]


@pytest.mark.parametrize("point, gap", [(None, False), ((1.0, 1.0002), True)])
def test_latest_uncertain_point_clears_stale_progress(point, gap):
    route = [(1.0, 1.0), (1.0, 1.001)]
    result = estimate(route, [(1.0, 1.0001), point], [False, gap])

    assert result["observations"][0]["status"] == "AVAILABLE"
    assert result["status"] == "UNCERTAIN"
    assert result["current"] is None


def test_zero_length_route_does_not_fail_matching():
    point = {"latitude": 40.7064389, "longitude": -74.0071479}
    response = client.post(
        "/api/match",
        json={
            "region": "manhattan",
            "observations": [{"id": "start", **point}],
            "intended_route": [point, point],
        },
    )

    assert response.status_code == 200
    result = response.json()
    assert result["matches"][0]["status"] == "MATCHED"
    assert result["route_progress"]["status"] == "UNAVAILABLE"


@pytest.mark.parametrize("algorithm", [None, "hmm", "hmm_uncertain"])
def test_bundled_manhattan_uturn_detects_unplanned_backtracking(algorithm):
    scenario = client.get("/api/scenarios/u-turn").json()
    payload = {
        key: scenario[key] for key in ("region", "observations", "intended_route")
    }
    if algorithm is not None:
        payload["algorithm"] = algorithm
    response = client.post("/api/match", json=payload)

    assert response.status_code == 200
    result = response.json()
    assert result["algorithm"] == (algorithm or "nearest")
    assert scenario["region"] == "manhattan"
    progress = result["route_progress"]
    distances = [item["progress_m"] for item in progress["observations"]]
    assert all(end > start for start, end in pairwise(distances[:4]))
    assert all(end < start for start, end in pairwise(distances[3:]))
    assert [event["type"] for event in progress["events"]] == ["BACKTRACK"] * 3
    assert progress["current"] == progress["observations"][-1]


def test_bundled_gap_preserves_observation_order_and_recovers_progress():
    scenario = client.get("/api/scenarios/missing-gps").json()
    timestamps = [
        datetime.fromisoformat(item["timestamp"]) for item in scenario["observations"]
    ]
    assert [(end - start).total_seconds() for start, end in pairwise(timestamps)] == [
        20,
        20,
        200,
        20,
    ]
    response = client.post("/api/match", json=scenario)

    assert response.status_code == 200
    result = response.json()
    assert [match["id"] for match in result["matches"]] == ["1", "2", "3", "4", "5"]
    assert [match["id"] for match in result["matches"] if match["gap_before"]] == ["4"]
    progress = result["route_progress"]
    assert progress["observations"][3]["status"] == "UNCERTAIN"
    assert progress["current"] == progress["observations"][4]
    assert progress["current"]["status"] == "AVAILABLE"
    assert progress["current"]["signed_change_m"] is None
