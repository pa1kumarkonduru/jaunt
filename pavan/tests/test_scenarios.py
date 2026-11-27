"""Integration tests verifying the 5 mandatory benchmark scenarios."""

from __future__ import annotations

from src.common.types import Coordinate, RouteOptions, RoutingMode
from src.engine.orchestrator import RoutingOrchestrator


def test_scenario_1_highline_full_walk(
    orchestrator: RoutingOrchestrator, scenarios_data: list[dict]
) -> None:
    """
    Scenario 1: Full traverse of the High Line from Gansevoort St to 30th St.
    Verifies endpoints remain on the named deck, with elevated segment labels
    and natural-language structural cues.
    """
    sc = next(s for s in scenarios_data if s["id"] == "scenario_1_highline_full")
    orig = Coordinate(lat=sc["origin"]["lat"], lon=sc["origin"]["lon"])
    dest = Coordinate(lat=sc["destination"]["lat"], lon=sc["destination"]["lon"])

    options = RouteOptions(
        origin_surface=sc.get("origin_surface"),
        destination_surface=sc.get("destination_surface"),
    )
    res = orchestrator.route(
        orig, dest, mode=RoutingMode.ELEVATION_AWARE, options=options
    )

    assert 1000.0 <= res.distance_meters <= 2200.0
    assert any(
        point.segment_type.value == "elevated-path" for point in res.elevation_profile
    )

    # Both endpoints are on the deck, so this scenario should not imply an entry.
    seg_types = [s.type.value for s in res.segments]
    assert "elevated-path" in seg_types, (
        f"Expected 'elevated-path' in segments: {seg_types}"
    )
    assert "stairs" not in seg_types, (
        f"Deck-to-deck route unexpectedly used stairs: {seg_types}"
    )

    # Verify cues contain vertical ascent instruction
    cue_types = [c.cue_type.value for c in res.navigation_cues]
    assert any("elevated" in ct for ct in cue_types), (
        f"Expected elevated cues: {cue_types}"
    )


def test_scenario_2_highline_mid_route_entry(
    orchestrator: RoutingOrchestrator, scenarios_data: list[dict]
) -> None:
    """
    Scenario 2: Mid-Route Entry from 10th Ave & 20th St to High Line & 26th St.
    Verifies that the router directs pedestrian to a legitimate vertical access point (e.g. 23rd St stairs)
    rather than allowing illegal ghost ingress midway between streets.
    """
    sc = next(s for s in scenarios_data if s["id"] == "scenario_2_highline_midentry")
    orig = Coordinate(lat=sc["origin"]["lat"], lon=sc["origin"]["lon"])
    dest = Coordinate(lat=sc["destination"]["lat"], lon=sc["destination"]["lon"])

    options = RouteOptions(
        origin_surface=sc.get("origin_surface"),
        destination_surface=sc.get("destination_surface"),
    )
    res = orchestrator.route(
        orig, dest, mode=RoutingMode.ELEVATION_AWARE, options=options
    )

    access_segs = [
        s for s in res.segments if s.type.value in {"stairs", "ramp", "elevator"}
    ]
    assert access_segs, (
        "Route must traverse a mapped vertical access feature to enter the High Line."
    )
    assert res.total_ascent_meters >= 7.0


def test_scenario_3_brooklyn_bridge_crossing(
    orchestrator: RoutingOrchestrator, scenarios_data: list[dict]
) -> None:
    """
    Scenario 3: Crossing the Brooklyn Bridge from Manhattan (City Hall) to Brooklyn (Cadman Plaza).
    Verifies that elevation-aware routing uses the prototype bridge profile,
    while the planar baseline uses approximate ground height over the river.
    """
    sc = next(s for s in scenarios_data if s["id"] == "scenario_3_brooklyn_bridge")
    orig = Coordinate(lat=sc["origin"]["lat"], lon=sc["origin"]["lon"])
    dest = Coordinate(lat=sc["destination"]["lat"], lon=sc["destination"]["lon"])

    options = RouteOptions(
        origin_surface=sc.get("origin_surface"),
        destination_surface=sc.get("destination_surface"),
    )
    comparison = orchestrator.compare(orig, dest, options=options)

    r_3d = comparison["elevation_aware"]
    r_2d = comparison["standard_2d"]

    # 3D Elevation-Aware peak deck elevation must be above 35.0m
    max_3d_ele = max(p["elevation"] for p in r_3d["elevation_profile"])
    assert max_3d_ele >= 35.0, (
        f"Expected peak deck elevation >= 35.0m, got {max_3d_ele}m"
    )

    # The planar baseline ignores structure and reports near-water ground height.
    min_2d_ele = min(p["elevation"] for p in r_2d["elevation_profile"])
    assert min_2d_ele <= 1.0, (
        f"Expected near-water ground height (<=1.0m), got {min_2d_ele}m"
    )

    # Comparison metrics should detect the near-water baseline anomaly.
    assert comparison["comparison_metrics"]["has_sea_level_drop_in_2d"] is True


def test_scenario_4_ground_route_avoiding_viaduct(
    orchestrator: RoutingOrchestrator, scenarios_data: list[dict]
) -> None:
    """
    Scenario 4: Walking along 10th Avenue directly beneath the High Line viaduct.
    Verifies that the elevation-aware router remains strictly at street level (layer=0),
    avoiding unnecessary stair climbs.
    """
    sc = next(s for s in scenarios_data if s["id"] == "scenario_4_ground_avoidance")
    orig = Coordinate(lat=sc["origin"]["lat"], lon=sc["origin"]["lon"])
    dest = Coordinate(lat=sc["destination"]["lat"], lon=sc["destination"]["lon"])

    # Prefer street continuity without forcing onto elevated structures
    options = RouteOptions(
        prefer_elevated=False,
        origin_surface=sc.get("origin_surface"),
        destination_surface=sc.get("destination_surface"),
    )
    res = orchestrator.route(
        orig, dest, mode=RoutingMode.ELEVATION_AWARE, options=options
    )

    # Must stay on street level
    stairs_segs = [s for s in res.segments if s.type.value == "stairs"]
    assert len(stairs_segs) == 0, (
        f"Ground-level route should not climb stairs: {stairs_segs}"
    )
    assert all(p.layer == 0 for p in res.elevation_profile), (
        "Ground route should remain at layer 0."
    )


def test_scenario_5_accessible_step_free_routing(
    orchestrator: RoutingOrchestrator, scenarios_data: list[dict]
) -> None:
    """
    Scenario 5: Accessible routing with accessible=True.
    Verifies that stairs are strictly prohibited and routes use step-free alternatives.
    """
    sc = next(
        s for s in scenarios_data if s["id"] == "scenario_5_edge_case_accessibility"
    )
    orig = Coordinate(lat=sc["origin"]["lat"], lon=sc["origin"]["lon"])
    dest = Coordinate(lat=sc["destination"]["lat"], lon=sc["destination"]["lon"])

    options = RouteOptions(
        accessible=True,
        origin_surface=sc.get("origin_surface"),
        destination_surface=sc.get("destination_surface"),
    )
    res = orchestrator.route(
        orig, dest, mode=RoutingMode.ELEVATION_AWARE, options=options
    )

    stairs_segs = [s for s in res.segments if s.type.value == "stairs"]
    assert len(stairs_segs) == 0, "Accessible route must contain zero stairs segments."
