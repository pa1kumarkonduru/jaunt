"""Tests for OpenRouteService (ORS) integration, geocoding, and dynamic routing metrics."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from src.common.types import Coordinate, RouteOptions
from src.engine.orchestrator import RoutingOrchestrator
from src.engine.ors_client import ORSClient


def test_ors_response_parsing():
    """Verify ORS GeoJSON response is accurately transformed into 3D RouteResult with bridge and steps metrics."""
    client = ORSClient(api_key="test_mock_key")

    mock_ors_geojson = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {
                    "type": "LineString",
                    "coordinates": [
                        [-74.0040, 40.7060, 5.0],
                        [-74.0020, 40.7080, 25.0],
                        [-73.9980, 40.7100, 40.5],
                        [-73.9920, 40.7040, 10.0],
                    ],
                },
                "properties": {
                    "summary": {
                        "distance": 1820.5,
                        "duration": 1450.0,
                        "ascent": 38.0,
                        "descent": 33.0,
                    },
                    "segments": [
                        {
                            "distance": 1820.5,
                            "duration": 1450.0,
                            "steps": [
                                {
                                    "distance": 150.0,
                                    "duration": 120.0,
                                    "type": 11,
                                    "instruction": "Walk up stairs to pedestrian promenade",
                                    "name": "Brooklyn Bridge Stairs",
                                    "way_points": [0, 1],
                                },
                                {
                                    "distance": 1500.0,
                                    "duration": 1200.0,
                                    "type": 6,
                                    "instruction": "Continue along Brooklyn Bridge pedestrian promenade",
                                    "name": "Brooklyn Bridge Promenade",
                                    "way_points": [1, 3],
                                },
                                {
                                    "distance": 170.5,
                                    "duration": 130.0,
                                    "type": 10,
                                    "instruction": "Arrive at destination in DUMBO",
                                    "name": "Washington St",
                                    "way_points": [3, 3],
                                },
                            ],
                        }
                    ],
                    "extras": {
                        "waytype": {
                            "values": [
                                [0, 1, 8],  # Steps
                                [1, 3, 4],  # Footway / Bridge
                            ]
                        }
                    },
                },
            }
        ],
    }

    origin = Coordinate(lat=40.7060, lon=-74.0040)
    dest = Coordinate(lat=40.7040, lon=-73.9920)

    result = client._parse_ors_response(mock_ors_geojson, origin, dest, RouteOptions())

    # Assertions on metrics
    assert result.distance_meters == 1820.5
    assert result.total_ascent_meters == 38.0
    assert result.no_of_bridges >= 1
    assert "Brooklyn Bridge" in result.bridge_names
    assert result.no_of_steps > 0
    assert result.stairs_segments_count >= 1
    assert len(result.elevation_profile) == 4
    assert result.elevation_profile[2].elevation == 40.5
    assert result.engine_used == "openrouteservice"


def test_api_config_endpoint(client: TestClient):
    """Verify /api/config returns configurable URLs and zero-key guarantees for tiles."""
    res = client.get("/api/config")
    assert res.status_code == 200
    data = res.json()
    assert "map_tile_url" in data
    assert "tile.openstreetmap.org" in data["map_tile_url"]
    assert data["osm_api_key_required"] is False
    assert "ors_base_url" in data
    assert "geocoding_api_url" in data


def test_surface_api_lists_surfaces_from_loaded_graph(client: TestClient):
    response = client.get("/api/surfaces")

    assert response.status_code == 200
    surfaces = {surface["id"]: surface for surface in response.json()}
    assert {"street", "high_line", "brooklyn_bridge"}.issubset(surfaces)
    assert all(surface["node_count"] > 0 for surface in surfaces.values())

    scenarios_response = client.get("/api/scenarios")
    scenarios = scenarios_response.json()
    assert all(scenario["origin_surface"] in surfaces for scenario in scenarios)
    assert all(scenario["destination_surface"] in surfaces for scenario in scenarios)
    assert scenarios[0]["baseline_options"]["origin_surface"] == "street"
    assert scenarios[0]["baseline_options"]["destination_surface"] == "street"


def test_nearby_surface_api_filters_choices_per_endpoint(client: TestClient):
    origin_response = client.get(
        "/api/surfaces/nearby",
        params={"lat": 40.747704, "lon": -74.004891},
    )
    destination_response = client.get(
        "/api/surfaces/nearby",
        params={"lat": 40.7020, "lon": -73.9916},
    )

    assert origin_response.status_code == 200
    assert destination_response.status_code == 200
    assert origin_response.json()["max_snap_distance_meters"] == 75.0
    origin_surfaces = {item["id"]: item for item in origin_response.json()["surfaces"]}
    destination_surfaces = {
        item["id"]: item for item in destination_response.json()["surfaces"]
    }

    assert origin_surfaces["high_line"]["selectable"] is True
    assert origin_surfaces["brooklyn_bridge"]["selectable"] is False
    assert destination_surfaces["brooklyn_bridge"]["selectable"] is True
    assert destination_surfaces["high_line"]["selectable"] is False


def test_api_route_with_ors_mode_fallback(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    """Verify /api/route supports mode='openrouteservice' and returns bridges and steps metrics."""
    import httpx

    mock_response_data = {
        "code": "Ok",
        "routes": [
            {
                "distance": 1540.0,
                "duration": 1200.0,
                "geometry": {
                    "type": "LineString",
                    "coordinates": [
                        [-74.0090, 40.7380],
                        [-74.0070, 40.7420],
                        [-74.0050, 40.7460],
                        [-74.0040, 40.7500],
                    ],
                },
                "legs": [
                    {
                        "steps": [
                            {
                                "name": "Gansevoort St",
                                "distance": 200.0,
                                "duration": 150.0,
                                "maneuver": {
                                    "type": "depart",
                                    "location": [-74.0090, 40.7380],
                                },
                            },
                            {
                                "name": "High Line Promenade",
                                "distance": 1340.0,
                                "duration": 1050.0,
                                "maneuver": {
                                    "type": "turn",
                                    "modifier": "right",
                                    "location": [-74.0070, 40.7420],
                                },
                            },
                        ]
                    }
                ],
            }
        ],
    }

    class MockResponse:
        status_code = 200

        def json(self):
            return mock_response_data

    monkeypatch.setattr(httpx.Client, "get", lambda *args, **kwargs: MockResponse())

    req_payload = {
        "origin": {"lat": 40.7380, "lon": -74.0090},
        "destination": {"lat": 40.7500, "lon": -74.0040},
        "mode": "openrouteservice",
        "prefer_elevated": True,
        "accessible": False,
    }
    res = client.post("/api/route", json=req_payload)
    assert res.status_code == 200
    data = res.json()

    assert "no_of_bridges" in data
    assert "bridge_names" in data
    assert "no_of_steps" in data
    assert "stairs_segments_count" in data
    assert "engine_used" in data
    assert data["distance_meters"] > 0
    assert len(data["elevation_profile"]) > 0


def test_api_route_honors_named_surface_selection_and_logs_trace(
    client: TestClient, caplog: pytest.LogCaptureFixture
):
    import logging

    request_id = "surface-route-trace-01"
    caplog.set_level(logging.INFO)
    response = client.post(
        "/api/route",
        headers={"X-Request-ID": request_id},
        json={
            "origin": {"lat": 40.7398, "lon": -74.0083},
            "destination": {"lat": 40.7525, "lon": -74.0020},
            "mode": "elevation_aware",
            "origin_surface": "high_line",
            "destination_surface": "high_line",
        },
    )

    assert response.status_code == 200, response.text
    assert response.headers["X-Request-ID"] == request_id
    result = response.json()
    assert result["engine_used"] == "dynamic_live_osm"
    assert any(segment["type"] == "elevated-path" for segment in result["segments"])
    assert f"id={request_id} stage=route_validated" in caplog.text
    assert (
        f"id={request_id} stage=snap_completed endpoint=elevation_aware.origin"
        in caplog.text
    )
    assert (
        f"id={request_id} stage=snap_completed endpoint=elevation_aware.destination"
        in caplog.text
    )
    assert f"id={request_id} stage=route_completed" in caplog.text


def test_invalid_coordinate_is_logged_as_http_422(
    client: TestClient, caplog: pytest.LogCaptureFixture
):
    import logging

    request_id = "invalid-coordinate-trace-01"
    caplog.set_level(logging.INFO)
    response = client.post(
        "/api/route",
        headers={"X-Request-ID": request_id},
        json={
            "origin": {"lat": 91, "lon": -74},
            "destination": {"lat": 40.74, "lon": -74.0},
        },
    )

    assert response.status_code == 422
    assert response.headers["X-Request-ID"] == request_id
    assert (
        f"id={request_id} stage=http_completed path=/api/route status=422"
        in caplog.text
    )
    assert f"id={request_id} stage=schema_rejected" in caplog.text
    assert "body.origin.lat" in caplog.text
    assert "request={'origin': {'lat': 91, 'lon': -74}" in caplog.text


def test_snap_rejection_log_identifies_endpoint_and_distance(
    client: TestClient, caplog: pytest.LogCaptureFixture
):
    import logging

    request_id = "far-surface-trace-01"
    caplog.set_level(logging.INFO)
    response = client.post(
        "/api/route",
        headers={"X-Request-ID": request_id},
        json={
            "origin": {"lat": 40.05, "lon": -74.0},
            "destination": {"lat": 40.7525, "lon": -74.0020},
            "mode": "elevation_aware",
            "origin_surface": "high_line",
            "destination_surface": "high_line",
        },
    )

    assert response.status_code == 422
    assert "snap limit is 75 m" in response.json()["detail"]
    assert (
        f"id={request_id} stage=snap_rejected endpoint=elevation_aware.origin"
        in caplog.text
    )
    assert f"id={request_id} stage=route_rejected status=422" in caplog.text


def test_stepfree_ors_without_key_returns_actionable_error(
    client: TestClient,
    orchestrator: RoutingOrchestrator,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(orchestrator.ors_client, "api_key", None)
    response = client.post(
        "/api/route",
        json={
            "origin": {"lat": 40.7398, "lon": -74.0083},
            "destination": {"lat": 40.7525324, "lon": -74.0021264},
            "mode": "openrouteservice",
            "accessible": True,
        },
    )

    assert response.status_code == 503
    assert (
        "Step-free routing requires a local step-free path or a configured ORS API key"
        in response.json()["detail"]
    )
