"""Regressions for pedestrian access and conflicting vertical OSM evidence."""

from __future__ import annotations

import networkx as nx
import pytest

from src.common.types import Coordinate, RouteSegment, SegmentType
from src.engine.cue_generator import CueGenerator
from src.engine.elevation_model import ElevationModel
from src.engine.graph_builder import GraphBuilder
from src.engine.osm_parser import OSMNode, OSMParser, OSMWay
from src.engine.segment_classifier import SegmentClassifier


@pytest.mark.parametrize(
    "highway", ["residential", "service", "pedestrian", "cycleway"]
)
def test_vehicle_oneway_does_not_block_pedestrians(highway: str) -> None:
    way = OSMParser._way_from_tags(10, [1, 2], {"highway": highway, "oneway": "yes"})

    assert way is not None
    assert way.forward_allowed and way.backward_allowed


def test_explicit_pedestrian_oneway_still_applies_to_streets() -> None:
    way = OSMParser._way_from_tags(
        10, [1, 2], {"highway": "residential", "oneway": "yes", "oneway:foot": "-1"}
    )

    assert way is not None
    assert not way.forward_allowed and way.backward_allowed


def test_stair_ramp_channel_does_not_change_stair_classification() -> None:
    way = OSMParser._way_from_tags(
        10, [1, 2], {"highway": "steps", "ramp": "yes", "ramp:bicycle": "yes"}
    )

    assert way is not None
    assert way.is_steps and not way.is_ramp
    # Classification remains safe even for conflicting data from another importer.
    assert (
        SegmentClassifier().classify_edge(
            (1, 0), (2, 0), {"highway": "steps", "is_steps": True, "is_ramp": True}
        )
        == SegmentType.STAIRS
    )


@pytest.mark.parametrize("access_tags", [{"foot": "no"}, {"access": "private"}])
def test_restricted_node_cannot_be_used_as_through_access(
    access_tags: dict[str, str],
) -> None:
    nodes = {
        1: OSMNode(1, 40.0, -74.0),
        2: OSMNode(2, 40.0001, -74.0, access_tags),
        3: OSMNode(3, 40.0002, -74.0),
    }
    graph = GraphBuilder(ElevationModel()).build_graph(
        nodes, {10: OSMWay(10, [1, 2, 3], highway="footway")}
    )

    assert not graph.has_node((2, 0))
    assert not nx.has_path(graph, (1, 0), (3, 0))


def test_private_elevator_does_not_create_public_level_access() -> None:
    nodes = {
        1: OSMNode(
            1, 40.0, -74.0, {"highway": "elevator", "level": "0;1", "access": "private"}
        ),
        2: OSMNode(2, 40.0001, -74.0),
    }
    graph = GraphBuilder(ElevationModel()).build_graph(
        nodes, {10: OSMWay(10, [1, 2], highway="footway")}
    )

    assert not graph.has_node((1, 0))
    assert not graph.has_node((1, 1))


def test_pedestrian_specific_node_access_overrides_general_restriction() -> None:
    nodes = {
        1: OSMNode(1, 40.0, -74.0, {"access": "private", "foot": "yes"}),
        2: OSMNode(2, 40.0001, -74.0),
    }
    graph = GraphBuilder(ElevationModel()).build_graph(
        nodes, {10: OSMWay(10, [1, 2], highway="footway")}
    )

    assert graph.has_edge((1, 0), (2, 0))


def test_node_elevation_takes_precedence_over_way_elevation() -> None:
    nodes = {
        1: OSMNode(1, 40.0, -74.0, {"ele": "12.5"}),
        2: OSMNode(2, 40.0001, -74.0),
    }
    graph = GraphBuilder(ElevationModel()).build_graph(
        nodes, {10: OSMWay(10, [1, 2], tags={"ele": "4"}, highway="footway")}
    )

    assert graph.nodes[(1, 0)]["ele"] == pytest.approx(12.5)
    assert graph.nodes[(2, 0)]["ele"] == pytest.approx(4.0)


@pytest.mark.parametrize(
    ("edge", "expected"),
    [
        ({"layer": 1, "name": "Station Walkway"}, SegmentType.ELEVATED_PATH),
        ({"layer": 0, "name": "Riverside Promenade"}, SegmentType.STREET),
        ({"layer": 0, "highway": "corridor"}, SegmentType.STREET),
        (
            {"layer": -1, "name": "Brooklyn Bridge Passage", "is_tunnel": True},
            SegmentType.UNDERPASS,
        ),
    ],
)
def test_classification_uses_surface_evidence(
    edge: dict, expected: SegmentType
) -> None:
    assert SegmentClassifier().classify_edge((1, 0), (2, 0), edge) == expected


def _segment(
    kind: SegmentType, name: str, start: Coordinate, end: Coordinate
) -> RouteSegment:
    return RouteSegment(
        type=kind,
        name=name,
        distance=20.0,
        ascent=max(0.0, end.ele - start.ele),
        descent=max(0.0, start.ele - end.ele),
        start_coord=start,
        end_coord=end,
    )


def test_elevator_descent_cue_names_the_destination_surface() -> None:
    coordinates = [
        Coordinate(40.0, -74.0, 15.0),
        Coordinate(40.0001, -74.0, 15.0),
        Coordinate(40.0001, -74.0, 5.0),
        Coordinate(40.0002, -74.0, 5.0),
    ]
    segments = [
        _segment(
            SegmentType.ELEVATED_PATH, "High Line", coordinates[0], coordinates[1]
        ),
        _segment(
            SegmentType.ELEVATOR, "West Street Lift", coordinates[1], coordinates[2]
        ),
        _segment(SegmentType.STREET, "West Street", coordinates[2], coordinates[3]),
    ]
    cues = CueGenerator().generate_cues([], coordinates, segments, [])
    elevator_instruction = next(
        cue.instruction for cue in cues if "Take the elevator" in cue.instruction
    )

    assert "down to street level" in elevator_instruction
    assert "down to the High Line" not in elevator_instruction


@pytest.mark.parametrize("kind", [SegmentType.ELEVATED_PATH, SegmentType.BRIDGE])
def test_generic_structure_cue_does_not_invent_a_nyc_landmark(
    kind: SegmentType,
) -> None:
    coordinates = [Coordinate(40.0, -74.0, 15.0), Coordinate(40.0001, -74.0, 10.0)]
    segment = _segment(kind, "Station Walkway", *coordinates)
    cues = CueGenerator().generate_cues([], coordinates, [segment], [])

    assert "Station Walkway" in cues[0].instruction
    assert all(
        "High Line" not in cue.instruction and "Brooklyn Bridge" not in cue.instruction
        for cue in cues
    )
    assert "climbs" not in cues[0].instruction


def test_elevator_without_height_evidence_does_not_invent_direction() -> None:
    coordinates = [Coordinate(40.0, -74.0, 5.0), Coordinate(40.0, -74.0, 5.0)]
    segment = _segment(SegmentType.ELEVATOR, "Station Lift", *coordinates)

    cues = CueGenerator().generate_cues([], coordinates, [segment], [])
    instruction = next(
        cue.instruction for cue in cues if "Take the elevator" in cue.instruction
    )

    assert "elevator to the next level" in instruction
    assert "elevator up" not in instruction and "elevator down" not in instruction
