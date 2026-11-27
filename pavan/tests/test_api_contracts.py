"""HTTP contract tests using the frozen OSM graph with no routing service calls."""

from __future__ import annotations

import pytest


@pytest.mark.parametrize("scenario_index", range(5))
def test_bundled_comparisons_are_local_and_consistent(
    client, scenarios_data, scenario_index, monkeypatch
):
    def unexpected_network(*args, **kwargs):
        pytest.fail("Bundled comparisons must route on the local OSM graph")

    monkeypatch.setattr(
        "src.engine.ors_client.ORSClient.calculate_route", unexpected_network
    )
    scenario = scenarios_data[scenario_index]
    fields = (
        "origin",
        "destination",
        "origin_surface",
        "destination_surface",
        "accessible",
        "prefer_elevated",
        "baseline_options",
    )
    response = client.post(
        "/api/compare", json={key: scenario[key] for key in fields if key in scenario}
    )
    assert response.status_code == 200, response.text
    assert response.headers["x-request-id"]
    for mode in ("standard_2d", "elevation_aware"):
        route = response.json()[mode]
        assert route["mode"] == mode
        assert route["metadata"]["endpoint_connectors_verified"] is False
        coordinates = route["geometry"]["coordinates"]
        profile = route["elevation_profile"]
        assert len(coordinates) == len(profile) >= 2
        assert all(len(point) == 3 for point in coordinates)
        assert profile[0]["distance"] == 0.0
        assert profile[-1]["distance"] == pytest.approx(
            route["distance_meters"], abs=0.11
        )
        assert sum(s["distance"] for s in route["segments"]) == pytest.approx(
            route["distance_meters"], abs=1.0
        )
        assert route["navigation_cues"][0]["cue_type"] in {
            "depart",
            "elevated_continue",
        }
        assert route["navigation_cues"][-1]["cue_type"] == "arrive"


def test_same_coordinates_can_compare_street_and_high_line_via_http(
    client, scenarios_data
):
    scenario = scenarios_data[0]
    response = client.post(
        "/api/compare",
        json={
            key: scenario[key]
            for key in (
                "origin",
                "destination",
                "origin_surface",
                "destination_surface",
                "baseline_options",
            )
        },
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["standard_2d"]["metadata"]["traversed_layers"] == [0]
    assert "high_line" not in result["standard_2d"]["metadata"]["traversed_surfaces"]
    assert result["standard_2d"]["geometry"] != result["elevation_aware"]["geometry"]
    assert any(
        segment["type"] == "elevated-path"
        for segment in result["elevation_aware"]["segments"]
    )
    assert all(
        segment["type"] == "street" for segment in result["standard_2d"]["segments"]
    )


@pytest.mark.parametrize("endpoint", ["/api/route", "/api/compare"])
@pytest.mark.parametrize(
    "invalid",
    [
        {"origin": {"lat": 91, "lon": -74}},
        {"origin": {"lat": 40.74, "lon": -74, "ele": "Infinity"}},
        {"origin_surface": " "},
        {"origin_surface": "street", "origin_layer": 0},
    ],
)
def test_invalid_route_inputs_return_structured_422(client, endpoint, invalid):
    payload = {
        "origin": {"lat": 40.74, "lon": -74.008},
        "destination": {"lat": 40.75, "lon": -74.004},
    }
    payload.update(invalid)
    response = client.post(endpoint, json=payload)
    assert response.status_code == 422
    assert response.json()["detail"]
    assert response.headers["x-request-id"]


def test_validation_does_not_echo_optional_provider_key(client, caplog):
    secret = "secret-provider-key-for-contract-test"
    response = client.post(
        "/api/route",
        json={
            "origin": {"lat": 40.74, "lon": -74.008},
            "destination": {"lat": 40.75, "lon": -74.004},
            "origin_layer": 0,
            "origin_surface": "street",
            "ors_api_key": secret,
        },
    )
    assert response.status_code == 422
    assert secret not in response.text
    assert secret not in caplog.text


def test_baseline_options_reject_unsupported_or_conflicting_constraints(client):
    for invalid in (
        {"accessible": False},
        {"origin_layer": 0, "origin_surface": "street"},
    ):
        response = client.post(
            "/api/compare",
            json={
                "origin": {"lat": 40.74, "lon": -74.008},
                "destination": {"lat": 40.75, "lon": -74.004},
                "baseline_options": invalid,
            },
        )
        assert response.status_code == 422


def test_unknown_surface_and_outside_coverage_fail_clearly(client):
    for origin, surface in (
        ({"lat": 40.74, "lon": -74.008}, "unknown_surface"),
        ({"lat": 0, "lon": 0}, "street"),
    ):
        response = client.post(
            "/api/route",
            json={
                "origin": origin,
                "destination": {"lat": 40.75, "lon": -74.004},
                "origin_surface": surface,
            },
        )
        assert response.status_code == 422
        assert response.json()["detail"]


def test_request_ids_are_preserved_or_sanitized(client):
    payload = {"origin": {"lat": 91, "lon": 0}, "destination": {"lat": 0, "lon": 0}}
    response = client.post(
        "/api/route", json=payload, headers={"X-Request-ID": "demo-123"}
    )
    assert response.headers["x-request-id"] == "demo-123"
    response = client.post(
        "/api/route", json=payload, headers={"X-Request-ID": "<invalid>"}
    )
    assert response.headers["x-request-id"] != "<invalid>"
