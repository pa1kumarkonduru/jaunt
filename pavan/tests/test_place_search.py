"""Offline suggestions and explicit remote-search behavior regressions."""

from __future__ import annotations

import httpx
import networkx as nx
import pytest

from src.engine.geocoding import GeocodingService, GeocodingUnavailableError
from src.engine.place_search import PlaceSearchIndex


@pytest.mark.parametrize(
    "query, expected",
    [
        ("High", "High Line"),
        ("Highline", "High Line"),
        ("Brooklyn Bridge", "Brooklyn Bridge Promenade"),
        ("Gansevoort", "Gansevoort"),
        ("10th Ave", "10th Avenue"),
        ("W 14th St", "West 14th Street"),
        ("City Hall", "City Hall Park Greenway"),
    ],
)
def test_local_typeahead_uses_real_network_locations(
    client, orchestrator, monkeypatch, query, expected
):
    def no_external(*args, **kwargs):
        pytest.fail("Local typing must never invoke a public geocoder")

    monkeypatch.setattr("src.api.app.geocoding_service.search", no_external)
    response = client.get("/api/places", params={"q": query})
    assert response.status_code == 200
    items = response.json()
    assert items and expected in items[0]["display_name"]
    assert len(items) <= 5
    actual_vertices = {
        (node["lat"], node["lon"]) for _, node in orchestrator.graph.nodes(data=True)
    }
    assert all((item["lat"], item["lon"]) in actual_vertices for item in items)
    assert all(item["source"] == "local_osm" for item in items)
    assert len({(item["display_name"], item["surface"]) for item in items}) == len(
        items
    )


def test_explicit_search_prefers_local_places_without_network(client, monkeypatch):
    monkeypatch.setattr(
        "src.api.app.geocoding_service.search",
        lambda *args, **kwargs: pytest.fail("Unexpected network lookup"),
    )
    response = client.get("/api/geocode", params={"q": "High Line"})
    assert response.status_code == 200
    assert response.json()[0]["source"] == "local_osm"


def test_empty_local_query_does_not_fall_back_to_remote(client, monkeypatch):
    monkeypatch.setattr(
        "src.api.app.geocoding_service.search",
        lambda *args, **kwargs: pytest.fail("Unexpected network lookup"),
    )
    assert (
        client.get("/api/places", params={"q": "nonexistent-local-road-name"}).json()
        == []
    )
    assert client.get("/api/places", params={"q": " "}).json() == []
    assert client.get("/api/places", params={"q": "H"}).json() == []
    assert client.get("/api/places", params={"q": "a" * 301}).status_code == 422


def test_remote_unavailability_is_not_reported_as_no_matches(client, monkeypatch):
    def unavailable(*args, **kwargs):
        raise GeocodingUnavailableError("Online address search is unavailable.")

    monkeypatch.setattr("src.api.app.geocoding_service.search", unavailable)
    response = client.get("/api/geocode", params={"q": "remote-only-lookup"})
    assert response.status_code == 503
    assert "unavailable" in response.json()["detail"]


def test_genuine_remote_no_matches_remains_empty_200(client, monkeypatch):
    monkeypatch.setattr(
        "src.api.app.geocoding_service.search", lambda *args, **kwargs: []
    )
    response = client.get("/api/geocode", params={"q": "remote-only-lookup"})
    assert response.status_code == 200 and response.json() == []


def test_local_index_includes_addresses_and_does_not_invent_centroids():
    graph = nx.MultiDiGraph()
    for key, lat in ((1, 40.74), (2, 40.741), (3, 40.742)):
        graph.add_node(
            key,
            lat=lat,
            lon=-74.008,
            surface="street",
            tags={"name": "West 14th Street", "highway": "footway"},
        )
    graph.nodes[2]["tags"].update(
        {"addr:housenumber": "123", "addr:street": "West 14th Street"}
    )
    graph.add_edges_from([(1, 2), (2, 3)])
    index = PlaceSearchIndex.from_graph(graph)
    named = index.search("W 14th St")
    assert len([item for item in named if item["display_name"].startswith("West")]) == 1
    address = index.search("123 west 14 street")[0]
    assert address["type"] == "address"
    assert address["lat"] == 40.741 and address["lon"] == -74.008


@pytest.mark.parametrize(
    "payload", [{"error": "provider unavailable"}, [{"lat": "nan", "lon": "0"}]]
)
def test_malformed_remote_responses_raise_typed_error(monkeypatch, payload):
    monkeypatch.setattr(
        httpx.Client, "get", lambda *args, **kwargs: httpx.Response(200, json=payload)
    )
    with pytest.raises(GeocodingUnavailableError):
        GeocodingService(search_url="https://geocoder.example/search").search(
            "remote-only"
        )


@pytest.mark.parametrize("status", [403, 429, 500])
def test_remote_http_failures_raise_typed_error(monkeypatch, status):
    monkeypatch.setattr(
        httpx.Client, "get", lambda *args, **kwargs: httpx.Response(status)
    )
    with pytest.raises(GeocodingUnavailableError):
        GeocodingService(search_url="https://geocoder.example/search").search(
            "remote-only"
        )


def test_remote_search_is_biased_to_nyc_and_cached_without_shared_mutation(monkeypatch):
    calls = []

    def get(*args, **kwargs):
        calls.append(kwargs["params"])
        return httpx.Response(
            200, json=[{"lat": "40.74", "lon": "-74.008", "display_name": "Example"}]
        )

    monkeypatch.setattr(httpx.Client, "get", get)
    service = GeocodingService(search_url="https://geocoder.example/search")
    first = service.search("remote-only")
    first[0]["display_name"] = "Caller modification"
    second = service.search("REMOTE-ONLY")
    assert len(calls) == 1
    assert second[0]["display_name"] == "Example"
    assert calls[0]["bounded"] == 0 and calls[0]["accept-language"] == "en"
    assert calls[0]["viewbox"] == "-74.015,40.758,-73.989,40.7"


def test_public_nominatim_requests_are_serialized_and_rate_limited(monkeypatch):
    import src.engine.geocoding as module

    clock = [0.0]
    waits = []
    monkeypatch.setattr(module, "_NOMINATIM_LAST_REQUEST", None)
    monkeypatch.setattr(module.time, "monotonic", lambda: clock[0])

    def sleep(seconds):
        waits.append(seconds)
        clock[0] += seconds

    monkeypatch.setattr(module.time, "sleep", sleep)
    monkeypatch.setattr(
        httpx.Client, "get", lambda *args, **kwargs: httpx.Response(200, json=[])
    )
    service = GeocodingService(search_url="https://nominatim.openstreetmap.org/search")
    service.search("First place")
    service.search("Second place")
    assert waits == [1.0]
