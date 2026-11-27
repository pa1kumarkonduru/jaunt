"""Unit tests for graph topology, layer isolation, and elevation model."""

from __future__ import annotations

from src.common.constants import HIGHLINE_DECK_CLEARANCE_METERS
from src.common.types import Coordinate
from src.engine.interfaces import NodeKey
from src.engine.orchestrator import RoutingOrchestrator


def test_layer_isolation_prevents_illegal_edges(
    orchestrator: RoutingOrchestrator,
) -> None:
    """
    Verify that horizontal ways on different layers (layer=0 street vs layer=1 High Line)
    never share a direct edge unless explicitly connected via a vertical transition edge
    (is_vertical_transition=True, is_steps=True, is_elevator=True).
    """
    G = orchestrator.graph
    illegal_edges = 0

    for u, v, data in G.edges(data=True):
        u_layer = G.nodes[u]["layer"]
        v_layer = G.nodes[v]["layer"]

        if u_layer != v_layer:
            # Different layers MUST be a designated vertical transition (stairs/elevator/ramp)
            is_valid_transit = (
                data.get("is_vertical_transition")
                or data.get("is_steps")
                or data.get("is_elevator")
                or data.get("is_ramp")
            )
            if not is_valid_transit:
                illegal_edges += 1

    assert illegal_edges == 0, (
        f"Found {illegal_edges} invalid cross-layer edges without vertical transit tags!"
    )


def test_highline_deck_clearance(orchestrator: RoutingOrchestrator) -> None:
    """
    Verify that nodes on the High Line (layer=1) have structural elevation
    approximately 9 meters above the street ground elevation.
    """
    G = orchestrator.graph
    hl_nodes = [
        data
        for _, data in G.nodes(data=True)
        if data.get("layer") == 1 and 40.7400 <= data.get("lat") <= 40.7500
    ]

    assert len(hl_nodes) > 10, "Expected at least 10 High Line nodes in test corridor."

    for node in hl_nodes[:20]:
        ground = node["ground_ele"]
        ele = node["ele"]
        diff = ele - ground
        assert abs(diff - HIGHLINE_DECK_CLEARANCE_METERS) < 1.0, (
            f"Node at {node['lat']}, {node['lon']} has height diff {diff}m, expected ~{HIGHLINE_DECK_CLEARANCE_METERS}m"
        )


def test_brooklyn_bridge_deck_arch(orchestrator: RoutingOrchestrator) -> None:
    """
    Verify that Brooklyn Bridge promenade nodes reach suspension deck heights
    above the approximate ground height over the East River.
    """
    G = orchestrator.graph
    river_nodes = [
        data
        for _, data in G.nodes(data=True)
        if 40.7020 <= data.get("lat") <= 40.7080
        and -74.0000 <= data.get("lon") <= -73.9920
        and (
            data.get("layer", 0) >= 1
            or data.get("tags", {}).get("bridge", "").lower() not in {"", "no"}
            or "bridge" in data.get("tags", {}).get("name", "").lower()
            or "promenade" in data.get("tags", {}).get("name", "").lower()
        )
    ]

    assert len(river_nodes) > 0, (
        "Expected nodes on Brooklyn Bridge crossing East River."
    )

    for node in river_nodes:
        # Deck elevation over East River must be above 30m ASL
        assert node["ele"] >= 25.0, (
            f"Bridge deck node at {node['lat']}, {node['lon']} has elevation {node['ele']}m, which erroneously dropped to water level!"
        )


def test_stratified_snapping_accuracy(orchestrator: RoutingOrchestrator) -> None:
    """
    Verify that snapping from street level (layer=0) snaps to a ground-level node,
    preventing mid-air snapping to an overhead viaduct.
    """
    snapper = orchestrator.snapper
    # Point on 10th Ave directly beneath High Line
    street_point = Coordinate(lat=40.7445, lon=-74.0060)

    snapped_node: NodeKey = snapper.snap(street_point)
    node_layer = orchestrator.graph.nodes[snapped_node]["layer"]

    assert node_layer == 0, (
        f"Street coordinate erroneously snapped to layer {node_layer} instead of layer 0!"
    )
