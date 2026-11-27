"""Explicit OSM mobility restrictions apply to snapping and path search."""

from __future__ import annotations

import networkx as nx
import pytest

from src.common.geo import haversine_distance
from src.common.types import Coordinate, RouteOptions
from src.engine.accessibility import is_step_free_node
from src.engine.elevation_model import ElevationModel
from src.engine.router_2d import Standard2DRouter
from src.engine.router_elevation import ElevationAwareRouter
from src.engine.spatial_snapper import SpatialSnapper


def _network() -> nx.MultiDiGraph:
    graph = nx.MultiDiGraph()
    for node_id, point in {
        1: Coordinate(40.74, -74.008, 15.0),
        2: Coordinate(40.7405, -74.008, 15.0),
        3: Coordinate(40.741, -74.008, 15.0),
        4: Coordinate(40.7405, -74.009, 15.0),
    }.items():
        graph.add_node(
            (node_id, 0),
            coord=point,
            lat=point.lat,
            lon=point.lon,
            ele=point.ele,
            layer=0,
            surface="street",
            tags={},
        )
    for source, target in [(1, 2), (2, 3), (1, 4), (4, 3)]:
        distance = haversine_distance(
            graph.nodes[(source, 0)]["coord"], graph.nodes[(target, 0)]["coord"]
        )
        graph.add_edge(
            (source, 0),
            (target, 0),
            distance=distance,
            distance_3d=distance,
            highway="footway",
            layer=0,
            tags={},
        )
    return graph


@pytest.mark.parametrize("router_type", [Standard2DRouter, ElevationAwareRouter])
@pytest.mark.parametrize("restriction", ["way", "node"])
def test_step_free_routing_avoids_explicit_wheelchair_no(
    router_type, restriction
) -> None:
    graph = _network()
    if restriction == "way":
        graph[(1, 0)][(2, 0)][0]["tags"] = {"wheelchair": "no"}
    else:
        graph.nodes[(2, 0)]["tags"] = {"wheelchair": "no"}
    router = router_type(graph, SpatialSnapper(graph), ElevationModel())
    origin = graph.nodes[(1, 0)]["coord"]
    destination = graph.nodes[(3, 0)]["coord"]

    ordinary = router.calculate_route(
        origin, destination, RouteOptions(prefer_elevated=False)
    )
    step_free = router.calculate_route(
        origin, destination, RouteOptions(accessible=True, prefer_elevated=False)
    )

    ordinary_positions = [point.to_tuple() for point in ordinary.coordinates]
    step_free_positions = [point.to_tuple() for point in step_free.coordinates]
    assert graph.nodes[(2, 0)]["coord"].to_tuple() in ordinary_positions
    assert graph.nodes[(2, 0)]["coord"].to_tuple() not in step_free_positions
    assert graph.nodes[(4, 0)]["coord"].to_tuple() in step_free_positions


def test_step_free_snapping_excludes_explicitly_restricted_node() -> None:
    graph = _network()
    graph.nodes[(1, 0)]["tags"] = {"wheelchair": "no"}
    snapper = SpatialSnapper(graph)

    assert snapper.snap(graph.nodes[(1, 0)]["coord"], accessible_only=True) != (1, 0)


def test_way_restriction_inherited_for_height_does_not_block_unrestricted_junction() -> (
    None
):
    assert is_step_free_node({"tags": {"wheelchair": "no"}, "osm_node_tags": {}})
    assert not is_step_free_node({"tags": {}, "osm_node_tags": {"wheelchair": "no"}})
