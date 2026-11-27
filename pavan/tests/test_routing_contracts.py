"""Routing regressions for vertical intent and internally consistent results."""

from __future__ import annotations

import math

import networkx as nx
import pytest

from src.common.geo import haversine_distance
from src.common.types import (
    Coordinate,
    ElevationPoint,
    RouteOptions,
    RouteResult,
    RoutingMode,
    SegmentType,
)
from src.engine.elevation_model import ElevationModel
from src.engine.errors import RouteUnavailableError
from src.engine.router_2d import Standard2DRouter
from src.engine.router_elevation import ElevationAwareRouter
from src.engine.spatial_snapper import SpatialSnapper


def _graph(points: dict[tuple[int, int], Coordinate]) -> nx.MultiDiGraph:
    graph = nx.MultiDiGraph()
    for key, point in points.items():
        graph.add_node(
            key,
            lat=point.lat,
            lon=point.lon,
            ele=point.ele,
            layer=key[1],
            coord=point,
            surface="street" if key[1] == 0 else "high_line",
        )
    return graph


def _edge(graph: nx.MultiDiGraph, source, target, **attrs) -> None:
    distance = haversine_distance(
        graph.nodes[source]["coord"], graph.nodes[target]["coord"]
    )
    graph.add_edge(
        source,
        target,
        distance=distance,
        distance_3d=distance,
        layer=source[1],
        **attrs,
    )


@pytest.mark.parametrize("router_type", [Standard2DRouter, ElevationAwareRouter])
@pytest.mark.parametrize("constraint", ["layer", "surface"])
def test_disconnected_constrained_routes_never_discard_vertical_intent(
    router_type,
    constraint: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    graph = _graph(
        {
            (1, 0): Coordinate(40.0, -74.0, 15.0),
            (2, 0): Coordinate(40.0005, -74.0, 15.0),
        }
    )
    router = router_type(graph, SpatialSnapper(graph), ElevationModel())
    options = RouteOptions(
        **(
            {"origin_layer": 0, "destination_layer": 0}
            if constraint == "layer"
            else {"origin_surface": "street", "destination_surface": "street"}
        )
    )

    def external_must_not_run(*args, **kwargs):
        pytest.fail("An external provider cannot honor local surface/layer identifiers")

    monkeypatch.setattr(
        "src.engine.ors_client.ORSClient.calculate_route", external_must_not_run
    )
    with pytest.raises(RouteUnavailableError, match="surface or layer constraints"):
        router.calculate_route(
            graph.nodes[(1, 0)]["coord"], graph.nodes[(2, 0)]["coord"], options
        )


@pytest.mark.parametrize("altitude, expected", [(15.0, (1, 0)), (24.0, (2, 1))])
def test_absolute_altitude_compares_nearby_surface_heights(altitude, expected) -> None:
    graph = _graph(
        {
            (1, 0): Coordinate(40.74, -74.008, 15.0),
            (2, 1): Coordinate(40.74, -74.008, 24.0),
        }
    )

    assert SpatialSnapper(graph).snap(Coordinate(40.74, -74.008, altitude)) == expected


def test_altitude_hint_supports_bridge_with_missing_layer_tag() -> None:
    graph = _graph(
        {
            (1, 0): Coordinate(40.705, -73.995, 2.0),
            (2, 0): Coordinate(40.705, -73.995, 38.0),
        }
    )
    graph.nodes[(2, 0)]["surface"] = "brooklyn_bridge"

    assert SpatialSnapper(graph).snap(Coordinate(40.705, -73.995, 38.0)) == (2, 0)


def test_astar_keeps_discounted_stair_detour_optimal() -> None:
    graph = _graph(
        {
            (1, 0): Coordinate(40.0, -74.0, 15.0),
            (2, 0): Coordinate(40.0, -74.01, 15.0),
            (3, 0): Coordinate(40.001, -74.0, 15.0),
        }
    )
    _edge(graph, (1, 0), (3, 0), highway="footway")
    _edge(graph, (1, 0), (2, 0), is_steps=True, highway="steps")
    _edge(graph, (2, 0), (3, 0), is_steps=True, highway="steps")
    router = ElevationAwareRouter(graph, SpatialSnapper(graph), ElevationModel())

    result = router.calculate_route(
        graph.nodes[(1, 0)]["coord"],
        graph.nodes[(3, 0)]["coord"],
        RouteOptions(prefer_elevated=False, stair_penalty=0.01),
    )

    assert graph.nodes[(2, 0)]["coord"] in result.coordinates
    assert any(segment.type == SegmentType.STAIRS for segment in result.segments)


@pytest.mark.parametrize("penalty", [0.0, -1.0, math.inf, math.nan])
def test_stair_cost_must_be_positive_and_finite(penalty) -> None:
    point = Coordinate(40.74, -74.008, 15.0)
    graph = _graph({(1, 0): point})
    router = ElevationAwareRouter(graph, SpatialSnapper(graph), ElevationModel())

    with pytest.raises(ValueError, match="positive finite"):
        router.calculate_route(point, point, RouteOptions(stair_penalty=penalty))


@pytest.mark.parametrize("router_type", [Standard2DRouter, ElevationAwareRouter])
def test_zero_walk_is_valid_geojson(router_type) -> None:
    point = Coordinate(40.74, -74.008)
    graph = _graph({(1, 0): Coordinate(point.lat, point.lon, 15.0)})
    router = router_type(graph, SpatialSnapper(graph), ElevationModel())

    result = router.calculate_route(point, point)

    assert len(result.to_dict()["geometry"]["coordinates"]) == 2
    assert result.coordinates[0] == result.coordinates[-1]
    assert result.distance_meters == 0.0
    assert result.elevation_profile[-1].distance == 0.0


def test_high_line_layer_two_connector_is_not_called_a_bridge() -> None:
    graph = _graph(
        {
            (1, 2): Coordinate(40.74, -74.008, 15.0),
            (2, 2): Coordinate(40.741, -74.008, 15.0),
        }
    )
    _edge(
        graph,
        (1, 2),
        (2, 2),
        highway="footway",
        name="High Line",
        tags={"name": "High Line"},
    )
    router = ElevationAwareRouter(graph, SpatialSnapper(graph), ElevationModel())

    result = router.calculate_route(
        Coordinate(40.74001, -74.008),
        Coordinate(40.74099, -74.008),
        RouteOptions(origin_surface="high_line", destination_surface="high_line"),
    )

    assert all(segment.type == SegmentType.ELEVATED_PATH for segment in result.segments)
    assert not any("Brooklyn" in cue.instruction for cue in result.navigation_cues)
    assert result.metadata["endpoint_connectors_verified"] is False


def test_altitude_hint_does_not_create_an_unmapped_vertical_connector() -> None:
    graph = _graph(
        {
            (1, 0): Coordinate(40.74, -74.008, 15.0),
            (2, 0): Coordinate(40.741, -74.008, 15.0),
        }
    )
    _edge(graph, (1, 0), (2, 0), highway="footway")
    router = ElevationAwareRouter(graph, SpatialSnapper(graph), ElevationModel())

    result = router.calculate_route(
        Coordinate(40.74, -74.008, 12.0),
        Coordinate(40.741, -74.008, 18.0),
    )

    assert result.total_ascent_meters == 0.0
    assert result.total_descent_meters == 0.0
    assert all(coord.ele == 15.0 for coord in result.coordinates)
    assert result.metadata["requested_origin"][-1] == 12.0
    assert result.metadata["input_elevation_usage"] == "snapping_hint_only"


def test_compare_can_select_street_below_the_same_high_line_coordinates(
    orchestrator,
) -> None:
    result = orchestrator.compare(
        Coordinate(40.7398, -74.0083),
        Coordinate(40.7525, -74.0020),
        RouteOptions(origin_surface="high_line", destination_surface="high_line"),
        baseline_options=RouteOptions(
            origin_surface="street", destination_surface="street", avoid_elevated=True
        ),
    )

    assert all(
        point["layer"] == 0 for point in result["standard_2d"]["elevation_profile"]
    )
    assert any(
        segment["type"] == "elevated-path"
        for segment in result["elevation_aware"]["segments"]
    )
    assert (
        result["standard_2d"]["geometry"]["coordinates"]
        != result["elevation_aware"]["geometry"]["coordinates"]
    )
    assert result["standard_2d"]["metadata"]["traversed_layers"] == [0]
    assert result["standard_2d"]["metadata"]["traversed_surfaces"] == ["street"]
    assert result["standard_2d"]["metadata"]["traversed_elevated_edges"] == 0


def test_layer_number_continuity_does_not_invent_stair_steps() -> None:
    point = Coordinate(40.74, -74.008, 15.0)
    graph = _graph({(1, 1): point, (1, 2): point})
    _edge(
        graph,
        (1, 1),
        (1, 2),
        is_vertical_transition=True,
        is_structure_continuity=True,
        structure="high_line",
        name="High Line",
    )
    router = ElevationAwareRouter(graph, SpatialSnapper(graph), ElevationModel())

    result = router.calculate_route(
        point, point, RouteOptions(origin_layer=1, destination_layer=2)
    )

    assert result.no_of_steps == 0
    assert result.stairs_segments_count == 0


def test_external_baseline_has_matching_geometry_profile_and_metrics(
    monkeypatch,
) -> None:
    graph = _graph(
        {
            (1, 0): Coordinate(40.74, -74.008, 15.0),
            (2, 0): Coordinate(40.741, -74.008, 15.0),
        }
    )
    router = Standard2DRouter(graph, SpatialSnapper(graph), ElevationModel())
    external_result = RouteResult(
        mode=RoutingMode.OPENROUTESERVICE,
        distance_meters=120.0,
        duration_seconds=90.0,
        total_ascent_meters=99.0,
        total_descent_meters=99.0,
        coordinates=[
            Coordinate(40.74, -74.008, 100.0),
            Coordinate(40.741, -74.008, 200.0),
        ],
        elevation_profile=[
            ElevationPoint(0.0, 100.0, 2, SegmentType.BRIDGE),
            ElevationPoint(120.0, 200.0, 2, SegmentType.BRIDGE),
        ],
        segments=[],
        navigation_cues=[],
        no_of_bridges=1,
        bridge_names=["Other bridge"],
    )
    monkeypatch.setattr(
        "src.engine.ors_client.ORSClient.calculate_route",
        lambda *args, **kwargs: external_result,
    )

    result = router.calculate_route(
        Coordinate(40.74, -74.008), Coordinate(40.741, -74.008)
    )

    assert result.mode == RoutingMode.STANDARD_2D
    assert result.no_of_bridges == 0
    assert all(segment.type == SegmentType.STREET for segment in result.segments)
    assert [point.elevation for point in result.elevation_profile] == [
        point.ele for point in result.coordinates
    ]
    delta = result.coordinates[-1].ele - result.coordinates[0].ele
    assert result.total_ascent_meters == max(0.0, delta)
    assert result.total_descent_meters == max(0.0, -delta)
    assert result.elevation_profile[-1].distance == pytest.approx(
        result.distance_meters
    )
