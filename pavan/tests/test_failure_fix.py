"""Regression test: street-level requests stay on the street-level network."""

from __future__ import annotations

from src.common.types import Coordinate, RouteOptions, RoutingMode
from src.engine.orchestrator import RoutingOrchestrator


def test_failure_mode_vertical_cross_snapping_reproduced_and_fixed(
    orchestrator: RoutingOrchestrator,
) -> None:
    """
    The baseline's global nearest-node snap is intentionally not used by the
    elevation-aware router. This regression verifies the stratified snap and an
    end-to-end ground route; `test_routing_edge_cases` separately verifies that
    a shared node without an explicit access way cannot connect layers.
    """
    # Point on 10th Avenue directly underneath High Line viaduct
    underneath_point = Coordinate(lat=40.7445, lon=-74.0062)

    # Verify that elevation-aware snapping keeps a street coordinate on layer 0.
    snap_3d_node = orchestrator.snapper.snap(underneath_point)
    snap_3d_layer = orchestrator.graph.nodes[snap_3d_node]["layer"]

    assert snap_3d_layer == 0, (
        f"FIX VERIFICATION FAILED: Elevation-aware snapper snapped to layer {snap_3d_layer} instead of layer 0!"
    )

    # End-to-end route verification:
    # Routing along 10th Avenue from W 20th St to W 24th St
    orig = Coordinate(lat=40.7445, lon=-74.0062)
    dest = Coordinate(lat=40.7468, lon=-74.0048)

    route_3d = orchestrator.route(
        orig,
        dest,
        mode=RoutingMode.ELEVATION_AWARE,
        options=RouteOptions(prefer_elevated=False),
    )

    # In the fixed elevation-aware route, pedestrian stays on street level (0 stairs)
    stairs_in_fixed_route = [s for s in route_3d.segments if s.type.value == "stairs"]
    assert len(stairs_in_fixed_route) == 0, (
        f"Route should remain on street with 0 stairs, but contained: {stairs_in_fixed_route}"
    )
    assert route_3d.total_ascent_meters < 3.0, (
        f"Street route should not have significant ascent, but got {route_3d.total_ascent_meters}m"
    )
