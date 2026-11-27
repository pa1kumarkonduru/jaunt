from fastapi.testclient import TestClient

from app import main
from app.graph import Edge, Graph
from app.matcher import Candidate, reconstruct


def snapped(graph, point):
    edge, projection, fraction, offset = graph.candidates(point, radius=5)[0]
    return Candidate(edge, projection, fraction, offset, 0)


def test_same_edge_reconstruction_clips_to_the_snapped_positions():
    edge = Edge(
        "bend",
        "a",
        "b",
        (
            (0.0, 0.0),
            (0.001, 0.0),
            (0.001, 0.001),
            (0.0, 0.001),
            (0.0, 0.002),
            (0.001, 0.002),
        ),
    )
    graph = Graph([edge])
    start = snapped(graph, (0.001, 0.0005))
    end = snapped(graph, (0.0, 0.0015))

    assert reconstruct(graph, [start, end]) == [
        [[0.0005, 0.001], [0.001, 0.001], [0.001, 0.0], [0.0015, 0.0]]
    ]
    assert reconstruct(graph, [end, start]) == []


def test_transition_uses_the_partial_edges_and_the_full_directed_connector():
    graph = Graph(
        [
            Edge("start", "a", "b", ((0, 0), (0, 0.001), (0.001, 0.001))),
            Edge(
                "connector",
                "b",
                "c",
                ((0.001, 0.001), (0.002, 0.001), (0.002, 0.002)),
            ),
            Edge("end", "c", "d", ((0.002, 0.002), (0, 0.002), (0, 0.003))),
        ]
    )
    start = snapped(graph, (0, 0.0005))
    end = snapped(graph, (0, 0.0025))

    assert reconstruct(graph, [start, end]) == [
        [
            [0.0005, 0],
            [0.001, 0],
            [0.001, 0.001],
            [0.001, 0.002],
            [0.002, 0.002],
            [0.002, 0],
            [0.0025, 0],
        ]
    ]
    assert reconstruct(graph, [end, start]) == []


def test_match_api_splits_geojson_at_timestamp_gap_and_resumes(monkeypatch):
    graph = Graph([Edge("walk", "a", "b", ((0, 0), (0, 0.001)))])
    monkeypatch.setattr(main, "load_region", lambda _region: graph)
    client = TestClient(main.app)
    observations = [
        {
            "id": str(index),
            "latitude": 0,
            "longitude": longitude,
            "timestamp": f"2026-01-01T00:{time}Z",
        }
        for index, (longitude, time) in enumerate(
            [(0.0001, "00:00"), (0.0002, "00:10"), (0.0003, "03:00"), (0.0004, "03:10")]
        )
    ]

    response = client.post("/api/match", json={"observations": observations})

    assert response.status_code == 200
    result = response.json()
    assert [item["gap_before"] for item in result["matches"]] == [
        False,
        False,
        True,
        False,
    ]
    points = [[item["longitude"], item["latitude"]] for item in result["matches"]]
    assert result["matched_geojson"]["geometry"]["coordinates"] == [
        points[:2],
        points[2:],
    ]


def test_match_api_explains_abstention_when_candidates_exist(monkeypatch):
    graph = Graph([Edge("walk", "a", "b", ((0, 0), (0, 0.001)))])
    monkeypatch.setattr(main, "load_region", lambda _region: graph)
    client = TestClient(main.app)
    observations = [
        {"id": "near", "latitude": 0, "longitude": 0.0005, "accuracy_m": 100},
        {"id": "far", "latitude": 1, "longitude": 1, "accuracy_m": 100},
    ]

    response = client.post(
        "/api/match", json={"observations": observations, "algorithm": "hmm_uncertain"}
    )

    assert response.status_code == 200
    near, far = response.json()["matches"]
    assert near["status"] == far["status"] == "UNMATCHED"
    assert "insufficient" in near["reasons"][0]
    assert "no candidate edge" in far["reasons"][0]
