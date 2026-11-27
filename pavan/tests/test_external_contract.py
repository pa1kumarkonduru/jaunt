"""Mocked provider-contract regressions; this suite makes no network requests."""

from __future__ import annotations

import copy
import logging
from pathlib import Path

import httpx
import pytest

from src.common.types import BoundingBox, Coordinate, RouteOptions, SegmentType
from src.engine.geocoding import GeocodingService
from src.engine.ors_client import ORSClient, ORSClientError
from src.engine.osm_ingestor import OSMDataIngestor

ORIGIN = Coordinate(40.7400, -74.0080)
DESTINATION = Coordinate(40.7402, -74.0080)


def payload() -> dict:
    return {
        "features": [
            {
                "geometry": {
                    "type": "LineString",
                    "coordinates": [
                        [-74.0080, 40.7400, 0.0],
                        [-74.0080, 40.7401, 5.0],
                        [-74.0080, 40.7402, 0.0],
                    ],
                },
                "properties": {
                    "summary": {"distance": 30.0, "duration": 25.0},
                    "segments": [
                        {
                            "steps": [
                                {
                                    "instruction": "Continue on West Street.",
                                    "name": "West Street",
                                    "way_points": [0, 2],
                                }
                            ]
                        }
                    ],
                    "extras": {"waytype": {"values": [[0, 2, 7]]}},
                },
            }
        ]
    }


def test_external_profile_preserves_zero_and_aligns_with_route_distance() -> None:
    result = ORSClient(api_key="mock")._parse_ors_response(
        payload(), ORIGIN, DESTINATION, RouteOptions()
    )

    assert result.elevation_profile[0].elevation == 0.0
    assert result.elevation_profile[-1].elevation == 0.0
    assert result.elevation_profile[-1].distance == pytest.approx(
        result.distance_meters
    )
    assert sum(segment.distance for segment in result.segments) == pytest.approx(
        result.distance_meters
    )
    assert result.total_ascent_meters == 5.0 and result.total_descent_meters == 5.0
    assert result.segments[0].ascent == 5.0 and result.segments[0].descent == 5.0
    assert result.no_of_bridges == 0
    assert all(
        point.segment_type == SegmentType.STREET for point in result.elevation_profile
    )


def test_terrain_altitude_does_not_imply_bridge_or_elevated_path() -> None:
    data = payload()
    for point in data["features"][0]["geometry"]["coordinates"]:
        point[2] = 100.0
    result = ORSClient(api_key="mock")._parse_ors_response(
        data, ORIGIN, DESTINATION, RouteOptions()
    )

    assert result.no_of_bridges == 0
    assert all(segment.type == SegmentType.STREET for segment in result.segments)
    assert all(point.layer == 0 for point in result.elevation_profile)


def test_provider_distance_requires_nonzero_geometry_length() -> None:
    data = payload()
    coordinates = data["features"][0]["geometry"]["coordinates"]
    coordinates[:] = [coordinates[0]] * len(coordinates)
    with pytest.raises(ORSClientError, match="empty route length"):
        ORSClient(api_key="mock")._parse_ors_response(
            data, ORIGIN, DESTINATION, RouteOptions()
        )


def test_stairs_from_instruction_and_waytype_are_counted_once() -> None:
    data = payload()
    properties = data["features"][0]["properties"]
    properties["segments"][0]["steps"][0].update(
        {"instruction": "Take the stairs.", "name": "Park Stairs"}
    )
    properties["extras"]["waytype"]["values"] = [[0, 2, 8]]
    result = ORSClient(api_key="mock")._parse_ors_response(
        data, ORIGIN, DESTINATION, RouteOptions()
    )

    assert result.stairs_segments_count == 1
    assert result.no_of_steps == round(10 / 0.18)
    assert all(segment.type == SegmentType.STAIRS for segment in result.segments)
    assert all(
        point.segment_type == SegmentType.STAIRS for point in result.elevation_profile
    )


def test_waytype_stairs_classify_geometry_even_when_instruction_omits_them() -> None:
    data = payload()
    data["features"][0]["properties"]["extras"]["waytype"]["values"] = [
        [0, 1, 8],
        [1, 2, 7],
    ]
    result = ORSClient(api_key="mock")._parse_ors_response(
        data, ORIGIN, DESTINATION, RouteOptions()
    )

    assert [segment.type for segment in result.segments] == [
        SegmentType.STAIRS,
        SegmentType.STREET,
    ]
    assert result.stairs_segments_count == 1


@pytest.mark.parametrize("waytypes", [[[0, 2, 8]], [[0, 1, 7]], []])
def test_stepfree_response_requires_complete_waytypes_without_stairs(
    waytypes: list,
) -> None:
    data = payload()
    data["features"][0]["properties"]["extras"]["waytype"]["values"] = waytypes

    with pytest.raises(ORSClientError):
        ORSClient(api_key="mock")._parse_ors_response(
            data, ORIGIN, DESTINATION, RouteOptions(accessible=True)
        )


def test_stepfree_response_accepts_verified_no_mapped_steps() -> None:
    result = ORSClient(api_key="mock")._parse_ors_response(
        payload(), ORIGIN, DESTINATION, RouteOptions(accessible=True)
    )

    assert result.stairs_segments_count == 0
    assert result.metadata["accessibility"] == "provider reports no mapped stairs"
    assert result.metadata["vertical_connectivity_verified"] is False


@pytest.mark.parametrize(
    "malformation",
    ["negative_index", "nan_elevation", "negative_distance", "bad_features"],
)
def test_malformed_provider_route_fails_with_sanitized_error(malformation: str) -> None:
    data = payload()
    if malformation == "negative_index":
        data["features"][0]["properties"]["segments"][0]["steps"][0]["way_points"] = [
            -1,
            2,
        ]
    elif malformation == "nan_elevation":
        data["features"][0]["geometry"]["coordinates"][0][2] = float("nan")
    elif malformation == "negative_distance":
        data["features"][0]["properties"]["summary"]["distance"] = -1
    else:
        data["features"] = ["invalid"]

    with pytest.raises(ORSClientError):
        ORSClient(api_key="mock")._parse_ors_response(
            data, ORIGIN, DESTINATION, RouteOptions()
        )


def test_ors_uses_geojson_endpoint_and_step_avoidance(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    observed = {}

    def post(client, url, **kwargs):
        observed.update(url=url, **kwargs)
        return httpx.Response(200, json=payload())

    monkeypatch.setattr(httpx.Client, "post", post)
    ORSClient(
        base_url="https://example.test/v2/directions/foot-walking", api_key="mock"
    ).calculate_route(ORIGIN, DESTINATION, RouteOptions(accessible=True))

    assert observed["url"].endswith("/foot-walking/geojson")
    assert observed["json"]["options"] == {"avoid_features": ["steps"]}
    assert "format" not in observed["json"]


def test_provider_error_body_and_api_key_are_not_logged_or_returned(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    secret = "test-credential-should-stay-private"
    monkeypatch.setattr(
        httpx.Client, "post", lambda *args, **kwargs: httpx.Response(401, text=secret)
    )
    caplog.set_level(logging.INFO)
    client = ORSClient(api_key=secret)

    with pytest.raises(ORSClientError) as error:
        client._route_via_ors(ORIGIN, DESTINATION)

    assert secret not in str(error.value)
    assert secret not in caplog.text
    assert "HTTP 401" in str(error.value)


def test_public_fallback_never_elevates_a_street_based_on_bounding_box(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = {
        "code": "Ok",
        "routes": [
            {
                "geometry": {
                    "type": "LineString",
                    "coordinates": [
                        [-74.0080, 40.7400],
                        [-74.0080, 40.7401],
                        [-74.0080, 40.7402],
                    ],
                },
                "distance": 30.0,
                "duration": 25.0,
                "legs": [
                    {
                        "steps": [
                            {
                                "name": "West Street",
                                "maneuver": {
                                    "type": "depart",
                                    "location": [-74.0080, 40.7400],
                                },
                            }
                        ]
                    }
                ],
            }
        ],
    }
    monkeypatch.setattr(
        httpx.Client, "get", lambda *args, **kwargs: httpx.Response(200, json=data)
    )

    result = ORSClient(api_key="").calculate_route(ORIGIN, DESTINATION)

    assert result.engine_used == "public_osrm_foot"
    assert result.no_of_bridges == 0
    assert all(point.elevation < 8.0 for point in result.elevation_profile)
    assert all(segment.type == SegmentType.STREET for segment in result.segments)
    assert "ground approximation" in result.metadata["elevation_source"]


def test_malformed_public_provider_payload_is_a_controlled_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        httpx.Client,
        "get",
        lambda *args, **kwargs: httpx.Response(
            200, json={"code": "Ok", "routes": ["invalid"]}
        ),
    )
    with pytest.raises(ORSClientError, match="invalid route response"):
        ORSClient(api_key="").calculate_route(ORIGIN, DESTINATION)


VALID_OSM = b'<osm version="0.6"><node id="1" lat="40" lon="-74"/><way id="2"><nd ref="1"/></way></osm>'
BBOX = BoundingBox(40.0, -74.0, 40.1, -73.9)


def test_invalid_live_xml_preserves_existing_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cache = tmp_path / "map.osm"
    cache.write_bytes(VALID_OSM)
    monkeypatch.setattr(
        httpx.Client,
        "get",
        lambda *args, **kwargs: httpx.Response(200, text="<html>error</html>" * 100),
    )

    result = OSMDataIngestor(cache_dir=tmp_path).fetch_bbox_xml(
        BBOX, "map.osm", force_live=True
    )

    assert result == cache
    assert cache.read_bytes() == VALID_OSM


def test_live_xml_refresh_is_validated_and_tempfile_cleaned(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        httpx.Client,
        "get",
        lambda *args, **kwargs: httpx.Response(200, content=VALID_OSM),
    )

    result = OSMDataIngestor(cache_dir=tmp_path).fetch_bbox_xml(
        BBOX, "map.osm", force_live=True
    )

    assert result.read_bytes() == VALID_OSM
    assert list(tmp_path.iterdir()) == [result]


def test_live_extract_uses_bundled_fallback_with_matching_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        httpx.Client, "get", lambda *args, **kwargs: httpx.Response(503)
    )

    result = OSMDataIngestor(cache_dir=tmp_path).fetch_bbox_xml(
        BBOX, "live_high_line.osm", force_live=True
    )

    assert result.name == "high_line.osm"
    assert result.parent.name == "raw"


def test_osm_cache_filename_cannot_escape_directory(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="single filename"):
        OSMDataIngestor(cache_dir=tmp_path).fetch_bbox_xml(BBOX, "../outside.osm")


def test_geocoding_skips_bad_records_instead_of_returning_zero_coordinates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    valid = {"lat": "40.74", "lon": "-74.0", "display_name": "West Street"}
    items = [
        {"display_name": "missing coordinates"},
        {"lat": "nan", "lon": "-74"},
        copy.copy(valid),
    ]
    monkeypatch.setattr(
        httpx.Client, "get", lambda *args, **kwargs: httpx.Response(200, json=items)
    )

    results = GeocodingService().search("West Street")

    assert len(results) == 1
    assert results[0]["lat"] == 40.74 and results[0]["lon"] == -74.0
