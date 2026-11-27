"""Regression tests for vertical connectivity, access tags, and safe failures."""

from __future__ import annotations

import pytest

from src.common.constants import BROOKLYN_BRIDGE_ANCHORAGE_ELEVATION_METERS
from src.common.types import Coordinate, RouteOptions
from src.engine.elevation_model import ElevationModel
from src.engine.errors import RouteUnavailableError, SnapError
from src.engine.graph_builder import GraphBuilder
from src.engine.osm_parser import OSMNode, OSMParser, OSMWay
from src.engine.router_elevation import ElevationAwareRouter
from src.engine.segment_classifier import SegmentClassifier
from src.engine.spatial_snapper import SpatialSnapper


def _node(node_id: int, lat: float, lon: float) -> OSMNode:
    return OSMNode(node_id, lat, lon)


def test_shared_layer_node_does_not_create_implicit_access() -> None:
    nodes = {
        1: _node(1, 40.0, -74.0),
        2: _node(2, 40.0001, -74.0),
        3: _node(3, 40.0002, -74.0),
    }
    ways = {
        10: OSMWay(10, [1, 2], highway="footway", layer=0),
        11: OSMWay(11, [2, 3], highway="footway", layer=1),
    }

    graph = GraphBuilder(ElevationModel()).build_graph(nodes, ways)

    assert graph.has_node((2, 0)) and graph.has_node((2, 1))
    assert not graph.has_edge((2, 0), (2, 1))
    assert not graph.has_edge((2, 1), (2, 0))


def test_named_structure_shared_node_connects_inconsistent_layer_tags() -> None:
    nodes = {
        1: _node(1, 40.7400, -74.0080),
        2: _node(2, 40.7401, -74.0080),
        3: _node(3, 40.7402, -74.0080),
    }
    ways = {
        10: OSMWay(
            10,
            [1, 2],
            tags={"name": "High Line"},
            name="High Line",
            highway="footway",
            layer=1,
        ),
        11: OSMWay(
            11,
            [2, 3],
            tags={"name": "High Line"},
            name="High Line",
            highway="footway",
            layer=2,
        ),
    }

    graph = GraphBuilder(ElevationModel()).build_graph(nodes, ways)

    edge = graph.get_edge_data((2, 1), (2, 2))[0]
    assert edge["is_structure_continuity"] is True
    assert edge["is_vertical_transition"] is True
    assert edge["is_steps"] is False


def test_tagged_stairs_connect_layers_at_the_access_endpoint() -> None:
    nodes = {
        1: _node(1, 40.0, -74.0),
        2: _node(2, 40.0001, -74.0),
        3: _node(3, 40.0002, -74.0),
        4: _node(4, 40.0003, -74.0),
    }
    ways = {
        10: OSMWay(10, [1, 2], highway="footway", layer=0),
        11: OSMWay(
            11,
            [2, 3],
            tags={"highway": "steps"},
            highway="steps",
            layer=0,
            is_steps=True,
        ),
        12: OSMWay(12, [3, 4], highway="footway", layer=1),
    }

    graph = GraphBuilder(ElevationModel()).build_graph(nodes, ways)

    transition = graph.get_edge_data((3, 0), (3, 1))[0]
    assert transition["is_vertical_transition"] is True
    assert transition["is_steps"] is True
    assert graph.has_edge((2, 0), (3, 0))


def test_accessible_router_can_use_a_tagged_ramp() -> None:
    nodes = {
        1: _node(1, 40.0, -74.0),
        2: _node(2, 40.0002, -74.0),
    }
    ways = {
        10: OSMWay(10, [1], highway="footway", layer=0),
        11: OSMWay(
            11,
            [1, 2],
            tags={"highway": "footway", "ramp": "yes"},
            highway="footway",
            layer=0,
            is_ramp=True,
        ),
        12: OSMWay(12, [2], highway="footway", layer=1),
    }
    graph = GraphBuilder(ElevationModel()).build_graph(nodes, ways)
    snapper = SpatialSnapper(graph, max_snap_distance_meters=75.0)
    router = ElevationAwareRouter(graph, snapper, ElevationModel(), SegmentClassifier())

    result = router.calculate_route(
        Coordinate(40.0, -74.0),
        Coordinate(40.0002, -74.0),
        RouteOptions(accessible=True, origin_layer=0, destination_layer=1),
    )

    assert any(segment.type.value == "ramp" for segment in result.segments)
    assert not any(segment.type.value == "stairs" for segment in result.segments)


def test_elevator_node_level_list_creates_explicit_floor_connector() -> None:
    nodes = {
        1: OSMNode(1, 40.0, -74.0, {"highway": "elevator", "level": "0;1"}),
        2: _node(2, 40.0001, -74.0),
    }
    ways = {10: OSMWay(10, [1, 2], highway="footway", layer=0)}

    graph = GraphBuilder(ElevationModel()).build_graph(nodes, ways)

    assert graph.has_edge((1, 0), (1, 1))
    edge = graph.get_edge_data((1, 0), (1, 1))[0]
    assert edge["is_vertical_transition"] is True
    assert edge["is_elevator"] is True


def test_elevator_way_level_list_does_not_create_horizontal_walk_edges() -> None:
    nodes = {1: _node(1, 40.0, -74.0), 2: _node(2, 40.0001, -74.0)}
    ways = {
        10: OSMWay(
            10,
            [1],
            tags={"highway": "elevator", "level": "0;1"},
            highway="elevator",
            is_elevator=True,
        ),
        11: OSMWay(11, [1, 2], highway="footway", layer=0),
    }

    graph = GraphBuilder(ElevationModel()).build_graph(nodes, ways)

    assert graph.has_edge((1, 0), (1, 1))
    assert graph.get_edge_data((1, 0), (1, 1))[0]["is_elevator"] is True
    assert not graph.has_edge((1, 1), (2, 1))


def test_accessible_planar_snap_avoids_stair_only_nodes() -> None:
    nodes = {
        1: _node(1, 40.0, -74.0),
        2: _node(2, 40.0001, -74.0),
        3: _node(3, 40.00002, -74.0002),
        4: _node(4, 40.00008, -74.0002),
    }
    ways = {
        10: OSMWay(
            10, [1, 2], tags={"highway": "steps"}, highway="steps", is_steps=True
        ),
        11: OSMWay(11, [3, 4], highway="footway"),
    }
    graph = GraphBuilder(ElevationModel()).build_graph(nodes, ways)
    snapper = SpatialSnapper(graph, max_snap_distance_meters=75.0)

    snapped = snapper.snap_2d(Coordinate(40.00005, -74.0), accessible_only=True)

    assert snapped not in {(1, 0), (2, 0)}


def test_parser_excludes_foot_restrictions_and_keeps_oneway_direction() -> None:
    parser = OSMParser()
    parser.parse_json(
        {
            "elements": [
                {"type": "node", "id": 1, "lat": 40.0, "lon": -74.0},
                {"type": "node", "id": 2, "lat": 40.0001, "lon": -74.0},
                {
                    "type": "way",
                    "id": 10,
                    "nodes": [1, 2],
                    "tags": {"highway": "footway", "foot": "no"},
                },
                {
                    "type": "way",
                    "id": 11,
                    "nodes": [1, 2],
                    "tags": {"highway": "footway", "oneway:foot": "yes"},
                },
                {
                    "type": "way",
                    "id": 12,
                    "nodes": [1, 2],
                    "tags": {"highway": "footway", "layer": "1.5"},
                },
            ]
        }
    )

    assert set(parser.ways) == {11}
    assert parser.ways[11].forward_allowed is True
    assert parser.ways[11].backward_allowed is False


def test_snapper_rejects_coordinates_far_from_local_network() -> None:
    nodes = {1: _node(1, 40.0, -74.0), 2: _node(2, 40.0001, -74.0)}
    ways = {10: OSMWay(10, [1, 2], highway="footway", layer=0)}
    graph = GraphBuilder(ElevationModel()).build_graph(nodes, ways)
    snapper = SpatialSnapper(graph, max_snap_distance_meters=75.0)

    with pytest.raises(SnapError):
        snapper.snap(Coordinate(41.0, -74.0))


def test_named_surface_snap_error_explains_surface_mismatch() -> None:
    nodes = {1: _node(1, 40.0, -74.0), 2: _node(2, 40.0001, -74.0)}
    ways = {
        10: OSMWay(
            10,
            [1, 2],
            tags={"name": "High Line"},
            name="High Line",
            highway="footway",
            layer=1,
        )
    }
    graph = GraphBuilder(ElevationModel()).build_graph(nodes, ways)
    snapper = SpatialSnapper(graph, max_snap_distance_meters=75.0)

    with pytest.raises(SnapError, match="selected surface"):
        snapper.snap(Coordinate(40.05, -74.0), preferred_surface="high_line")


def test_auto_snap_uses_a_clearly_closer_available_surface() -> None:
    nodes = {
        1: _node(1, 40.7400, -74.0080),
        2: _node(2, 40.7401, -74.0080),
        3: _node(3, 40.7400, -74.0082),
        4: _node(4, 40.7401, -74.0082),
    }
    ways = {
        10: OSMWay(
            10,
            [1, 2],
            tags={"name": "High Line"},
            name="High Line",
            highway="footway",
            layer=1,
        ),
        11: OSMWay(11, [3, 4], highway="footway", layer=0),
    }
    graph = GraphBuilder(ElevationModel()).build_graph(nodes, ways)
    snapper = SpatialSnapper(graph)

    assert snapper.snap(Coordinate(40.7400, -74.0080)) == (1, 1)


def test_auto_snap_uses_street_when_surface_distances_are_ambiguous() -> None:
    nodes = {
        1: _node(1, 40.740005, -74.0080),
        2: _node(2, 40.740105, -74.0080),
        3: _node(3, 40.740020, -74.0080),
        4: _node(4, 40.740120, -74.0080),
    }
    ways = {
        10: OSMWay(
            10,
            [1, 2],
            tags={"name": "High Line"},
            name="High Line",
            highway="footway",
            layer=1,
        ),
        11: OSMWay(11, [3, 4], highway="footway", layer=0),
    }
    graph = GraphBuilder(ElevationModel()).build_graph(nodes, ways)
    snapper = SpatialSnapper(graph)

    assert snapper.snap(Coordinate(40.7400, -74.0080)) == (3, 0)


def test_unreachable_local_route_does_not_return_a_straight_line(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    nodes = {
        1: _node(1, 40.0, -74.0),
        2: _node(2, 40.00005, -74.0),
        3: _node(3, 40.0005, -74.0),
        4: _node(4, 40.00055, -74.0),
    }
    ways = {
        10: OSMWay(10, [1, 2], highway="footway", layer=0),
        11: OSMWay(11, [3, 4], highway="footway", layer=0),
    }
    graph = GraphBuilder(ElevationModel()).build_graph(nodes, ways)
    snapper = SpatialSnapper(graph, max_snap_distance_meters=75.0)
    router = ElevationAwareRouter(graph, snapper, ElevationModel(), SegmentClassifier())

    def unavailable(*args, **kwargs):
        raise RuntimeError("network unavailable")

    monkeypatch.setattr("src.engine.ors_client.ORSClient.calculate_route", unavailable)
    with pytest.raises(RouteUnavailableError):
        router.calculate_route(
            Coordinate(40.0, -74.0), Coordinate(40.0005, -74.0), RouteOptions()
        )


def test_custom_ors_key_reaches_stepfree_local_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    nodes = {
        1: _node(1, 40.0, -74.0),
        2: _node(2, 40.00005, -74.0),
        3: _node(3, 40.0005, -74.0),
        4: _node(4, 40.00055, -74.0),
    }
    ways = {
        10: OSMWay(10, [1, 2], highway="footway", layer=0),
        11: OSMWay(11, [3, 4], highway="footway", layer=0),
    }
    graph = GraphBuilder(ElevationModel()).build_graph(nodes, ways)
    router = ElevationAwareRouter(
        graph,
        SpatialSnapper(graph, max_snap_distance_meters=75.0),
        ElevationModel(),
        SegmentClassifier(),
    )
    observed_keys: list[str | None] = []

    def unavailable(client, *args, **kwargs):
        observed_keys.append(client.api_key)
        raise RuntimeError("mocked external failure")

    monkeypatch.setattr("src.engine.ors_client.ORSClient.calculate_route", unavailable)
    with pytest.raises(RouteUnavailableError, match="Configure a valid ORS API key"):
        router.calculate_route(
            Coordinate(40.0, -74.0),
            Coordinate(40.0005, -74.0),
            RouteOptions(accessible=True),
            ors_api_key="test-key",
        )

    assert observed_keys == ["test-key"]


def test_route_geometry_preserves_requested_endpoints() -> None:
    nodes = {
        1: _node(1, 40.0, -74.0),
        2: _node(2, 40.0002, -74.0),
    }
    ways = {10: OSMWay(10, [1, 2], highway="footway", layer=0)}
    graph = GraphBuilder(ElevationModel()).build_graph(nodes, ways)
    snapper = SpatialSnapper(graph, max_snap_distance_meters=75.0)
    router = ElevationAwareRouter(graph, snapper, ElevationModel(), SegmentClassifier())
    origin = Coordinate(40.00001, -74.0)
    destination = Coordinate(40.00019, -74.0)

    result = router.calculate_route(
        origin, destination, RouteOptions(prefer_elevated=False)
    )

    assert result.coordinates[0].lat == origin.lat
    assert result.coordinates[-1].lat == destination.lat
    assert result.distance_meters > 0


def test_bridge_profile_uses_tower_and_midspan_control_points() -> None:
    model = ElevationModel()
    anchor_1 = model.get_structural_elevation(40.7126, -74.0048, 0, {"bridge": "yes"})
    tower_1 = model.get_structural_elevation(40.7070, -73.9968, 0, {"bridge": "yes"})
    midspan = model.get_structural_elevation(40.7051, -73.9949, 0, {"bridge": "yes"})
    tower_2 = model.get_structural_elevation(40.7032, -73.9930, 0, {"bridge": "yes"})
    anchor_2 = model.get_structural_elevation(40.6995, -73.9900, 0, {"bridge": "yes"})

    assert tower_1 > midspan
    assert tower_2 > midspan
    assert tower_1 > 35.0 and tower_2 > 35.0
    assert anchor_1 == pytest.approx(BROOKLYN_BRIDGE_ANCHORAGE_ELEVATION_METERS)
    assert anchor_2 == pytest.approx(BROOKLYN_BRIDGE_ANCHORAGE_ELEVATION_METERS)
