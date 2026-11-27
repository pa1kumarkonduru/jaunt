"""Street endpoints alone do not enforce a street-only route in between."""

from __future__ import annotations

import networkx as nx
import pytest

from src.common.geo import haversine_distance
from src.common.types import Coordinate, RouteOptions, RoutingMode
from src.engine.elevation_model import ElevationModel
from src.engine.errors import RouteUnavailableError, SnapError
from src.engine.ors_client import ORSClient, ORSClientError
from src.engine.router_2d import Standard2DRouter
from src.engine.router_elevation import ElevationAwareRouter
from src.engine.spatial_snapper import SpatialSnapper


def _graph(layer=0, tunnel=False):
    graph = nx.MultiDiGraph()
    for node_id, latitude in [(1, 40.74), (2, 40.741), (3, 40.7405)]:
        coord = Coordinate(latitude, -74.008 if node_id != 3 else -74.009, 15.0)
        graph.add_node(
            (node_id, layer),
            coord=coord,
            lat=coord.lat,
            lon=coord.lon,
            ele=coord.ele,
            layer=layer,
            surface="street",
            tags={"tunnel": "yes"} if tunnel else {},
        )
    return graph


def _edge(graph, u, v, **attrs):
    distance = haversine_distance(graph.nodes[u]["coord"], graph.nodes[v]["coord"])
    graph.add_edge(
        u,
        v,
        distance=distance,
        distance_3d=distance,
        layer=u[1],
        highway="footway",
        **attrs,
    )


@pytest.mark.parametrize("router_type", [Standard2DRouter, ElevationAwareRouter])
def test_avoid_elevated_selects_street_detour_between_street_endpoints(router_type):
    graph = _graph()
    _edge(graph, (1, 0), (2, 0), name="High Line")
    _edge(graph, (1, 0), (3, 0), name="Street")
    _edge(graph, (3, 0), (2, 0), name="Street")
    router = router_type(graph, SpatialSnapper(graph), ElevationModel())

    result = router.calculate_route(
        graph.nodes[(1, 0)]["coord"],
        graph.nodes[(2, 0)]["coord"],
        RouteOptions(avoid_elevated=True),
    )

    assert result.metadata["traversed_elevated_edges"] == 0
    assert graph.nodes[(3, 0)]["coord"].to_tuple() in [
        point.to_tuple() for point in result.coordinates
    ]


@pytest.mark.parametrize("router_type", [Standard2DRouter, ElevationAwareRouter])
@pytest.mark.parametrize("layer,tunnel", [(-1, False), (1, True)])
def test_avoid_elevated_preserves_tagged_underpasses(router_type, layer, tunnel):
    graph = _graph(layer, tunnel)
    _edge(graph, (1, layer), (2, layer), is_tunnel=tunnel)
    router = router_type(graph, SpatialSnapper(graph), ElevationModel())

    result = router.calculate_route(
        graph.nodes[(1, layer)]["coord"],
        graph.nodes[(2, layer)]["coord"],
        RouteOptions(avoid_elevated=True, origin_layer=layer, destination_layer=layer),
    )

    assert result.metadata["traversed_elevated_edges"] == 0
    assert result.distance_meters > 0


@pytest.mark.parametrize("router_type", [Standard2DRouter, ElevationAwareRouter])
def test_no_ground_path_never_falls_back_and_discards_avoidance(
    router_type, monkeypatch
):
    graph = _graph()
    _edge(graph, (1, 0), (2, 0), name="High Line")
    router = router_type(graph, SpatialSnapper(graph), ElevationModel())
    monkeypatch.setattr(
        ORSClient, "calculate_route", lambda *args: pytest.fail("unsupported fallback")
    )

    with pytest.raises(RouteUnavailableError, match="elevated-path avoidance"):
        router.calculate_route(
            graph.nodes[(1, 0)]["coord"],
            graph.nodes[(2, 0)]["coord"],
            RouteOptions(avoid_elevated=True),
        )


@pytest.mark.parametrize("router_type", [Standard2DRouter, ElevationAwareRouter])
def test_elevated_zero_walk_is_rejected_when_avoiding_elevated(router_type):
    graph = _graph(layer=1)
    point = graph.nodes[(1, 1)]["coord"]
    router = router_type(graph, SpatialSnapper(graph), ElevationModel())

    with pytest.raises(SnapError, match="endpoint is elevated"):
        router.calculate_route(point, point, RouteOptions(avoid_elevated=True))


def test_external_engines_reject_unsupported_avoidance(orchestrator):
    point = Coordinate(40.74, -74.008)
    options = RouteOptions(avoid_elevated=True)
    with pytest.raises(SnapError, match="only supported by the local"):
        orchestrator.route(point, point, RoutingMode.OPENROUTESERVICE, options)
    with pytest.raises(ORSClientError, match="cannot guarantee"):
        ORSClient(api_key="unused").calculate_route(point, point, options)
