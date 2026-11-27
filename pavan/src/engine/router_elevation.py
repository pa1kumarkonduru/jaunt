"""Elevation-aware routing over the pedestrian graph's explicit access edges."""

from __future__ import annotations

import logging
import math

import networkx as nx

from src.common.constants import (
    DEFAULT_STAIR_PENALTY_MULTIPLIER,
    STAIR_ASCENT_SPEED_MPS,
    STAIR_DESCENT_SPEED_MPS,
    WALKING_SPEED_MPS,
)
from src.common.geo import calculate_3d_distance, haversine_distance
from src.common.types import (
    Coordinate,
    ElevationPoint,
    RouteOptions,
    RouteResult,
    RouteSegment,
    RoutingMode,
    SegmentType,
)
from src.engine.accessibility import is_stair_edge, is_step_free_edge, is_step_free_node
from src.engine.cue_generator import CueGenerator
from src.engine.errors import RouteUnavailableError, SnapError
from src.engine.interfaces import (
    BaseRouter,
    ICueGenerator,
    IElevationProvider,
    ISegmentClassifier,
    NodeKey,
)
from src.engine.routing_constraints import is_elevated_edge, is_elevated_node
from src.engine.segment_classifier import SegmentClassifier
from src.engine.spatial_snapper import SpatialSnapper

logger = logging.getLogger(__name__)


class ElevationAwareRouter(BaseRouter):
    """
    Elevation-aware 3D pedestrian routing engine:
    - Enforces layer isolation: prevents invalid cross-layer jumps between vertically separated paths.
    - Validates ingress/egress: entering elevated structures requires valid access points (stairs, ramps, elevators).
    - Incorporates approximate structural elevation profiles (High Line clearance, Brooklyn Bridge deck arch).
    - Classifies route segments (street, stairs, ramp, elevated-path, bridge, underpass).
    - Synthesizes rich natural-language vertical navigation cues.
    """

    def __init__(
        self,
        graph: nx.MultiDiGraph,
        snapper: SpatialSnapper,
        elevation_provider: IElevationProvider,
        classifier: ISegmentClassifier | None = None,
        cue_generator: ICueGenerator | None = None,
    ) -> None:
        self.graph = graph
        self.snapper = snapper
        self.elevation_provider = elevation_provider
        self.classifier = classifier or SegmentClassifier()
        self.cue_generator = cue_generator or CueGenerator()

    def calculate_route(
        self,
        origin: Coordinate,
        destination: Coordinate,
        options: RouteOptions | None = None,
        ors_api_key: str | None = None,
    ) -> RouteResult:
        """Compute elevation-aware walking route using 3D A* search."""
        options = options or RouteOptions()

        # 1. Stratified Elevation-Aware Snapping (respects vertical layers and access points)
        start_node: NodeKey = self.snapper.snap(
            origin,
            preferred_layer=options.origin_layer,
            preferred_surface=options.origin_surface,
            accessible_only=options.accessible,
            endpoint="elevation_aware.origin",
        )
        end_node: NodeKey = self.snapper.snap(
            destination,
            preferred_layer=options.destination_layer,
            preferred_surface=options.destination_surface,
            accessible_only=options.accessible,
            endpoint="elevation_aware.destination",
        )

        if options.avoid_elevated and any(
            is_elevated_node(self.graph.nodes[node]) for node in (start_node, end_node)
        ):
            raise SnapError(
                "The selected endpoint is elevated but avoid_elevated is enabled. Select a street endpoint."
            )

        # 2. Define 3D edge weight function with vertical effort and accessibility penalties
        stair_multiplier = (
            options.stair_penalty
            if options.stair_penalty is not None
            else DEFAULT_STAIR_PENALTY_MULTIPLIER
        )
        if not math.isfinite(stair_multiplier) or stair_multiplier <= 0:
            raise ValueError("stair_penalty must be a positive finite number.")

        def individual_edge_cost(data: dict) -> float | None:
            if options.avoid_elevated and is_elevated_edge(data):
                return None
            is_stairs = is_stair_edge(data)
            if options.accessible and not is_step_free_edge(data):
                return None

            cost = data.get("distance_3d") or data.get("distance", 1.0)
            if is_stairs:
                cost *= stair_multiplier
            if options.prefer_elevated and (
                data.get("layer", 0) >= 1 or data.get("is_bridge", False)
            ):
                cost *= 0.8
            return float(cost)

        def edge_weight(u: NodeKey, v: NodeKey, edge_attrs: dict) -> float | None:
            # NetworkX passes key -> attributes for MultiDiGraph edges. Keep the
            # selected edge's cost consistent with the metadata used below.
            if options.accessible and not all(
                is_step_free_node(self.graph.nodes[node]) for node in (u, v)
            ):
                return None
            costs = [individual_edge_cost(data) for data in edge_attrs.values()]
            valid_costs = [cost for cost in costs if cost is not None]
            return min(valid_costs) if valid_costs else None

        # 3. A* Search with Haversine distance heuristic
        def heuristic(u: NodeKey, target: NodeKey) -> float:
            u_coord = self.graph.nodes[u]["coord"]
            target_coord = self.graph.nodes[target]["coord"]
            # Elevated preference discounts edge costs by 20%; scale the
            # geometric lower bound accordingly so A* remains admissible.
            scale = min(1.0, stair_multiplier) * (
                0.8 if options.prefer_elevated else 1.0
            )
            return scale * haversine_distance(u_coord, target_coord)

        try:
            path = nx.astar_path(
                self.graph,
                source=start_node,
                target=end_node,
                heuristic=heuristic,
                weight=edge_weight,
            )
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            # An external router does not know this graph's layer or surface
            # identifiers. Falling back would silently discard caller intent.
            if any(
                (
                    options.origin_layer is not None,
                    options.destination_layer is not None,
                    options.origin_surface is not None,
                    options.destination_surface is not None,
                    options.avoid_elevated,
                )
            ):
                raise RouteUnavailableError(
                    "No connected local walking route satisfies the requested surface or layer constraints or elevated-path avoidance."
                ) from None
            logger.warning(
                f"No connected path in local graph between {start_node} and {end_node}. "
                "Trying the configured external walking-routing fallback..."
            )
            try:
                from src.engine.ors_client import ORSClient

                live_client = (
                    ORSClient(api_key=ors_api_key) if ors_api_key else ORSClient()
                )
                result = live_client.calculate_route(origin, destination, options)
                result.metadata.update(
                    {
                        "requested_mode": RoutingMode.ELEVATION_AWARE.value,
                        "local_vertical_constraints_enforced": False,
                        "fallback_reason": "local_graph_disconnected",
                    }
                )
                return result
            except Exception as exc:
                logger.warning(f"Live pedestrian routing unavailable ({exc}).")
                if options.accessible:
                    raise RouteUnavailableError(
                        "No connected local step-free route was found. Configure a valid ORS API key "
                        "for live step-free routing; the public fallback cannot guarantee accessibility."
                    ) from exc
                raise RouteUnavailableError(
                    "No connected local walking route was found and the live routing fallback is unavailable."
                ) from exc

        # 4. Extract path coordinates, structural elevations, and edge data
        coordinates: list[Coordinate] = []
        elevation_profile: list[ElevationPoint] = []
        edge_data_list: list[dict] = []

        total_distance = 0.0
        total_ascent = 0.0
        total_descent = 0.0
        duration_seconds = 0.0

        for i, node_key in enumerate(path):
            node_data = self.graph.nodes[node_key]
            layer = node_data["layer"]
            ele = node_data["ele"]
            coord = Coordinate(lat=node_data["lat"], lon=node_data["lon"], ele=ele)
            coordinates.append(coord)

            segment_type = SegmentType.STREET
            if i > 0:
                prev_coord = coordinates[i - 1]
                v_diff = coord.ele - prev_coord.ele
                if v_diff > 0:
                    total_ascent += v_diff
                else:
                    total_descent += abs(v_diff)

                # Fetch best edge between u and v
                u = path[i - 1]
                v = node_key
                edge_dict = self.graph.get_edge_data(u, v)
                step_dist = haversine_distance(prev_coord, coord)
                candidates = [
                    (individual_edge_cost(edata), edata)
                    for edata in (edge_dict or {}).values()
                ]
                candidates = [
                    (cost, data) for cost, data in candidates if cost is not None
                ]
                if not candidates:
                    raise RouteUnavailableError(
                        "The selected route contains an edge that cannot be traversed."
                    )
                _, best_edge = min(candidates, key=lambda item: item[0])
                edge_data_list.append(best_edge)

                edge_distance = float(
                    best_edge.get("distance_3d") or best_edge.get("distance", step_dist)
                )
                total_distance += edge_distance

                segment_type = self.classifier.classify_edge(u, v, best_edge)

                # Duration modeling: stair climb/descent is slower than flat walking
                if best_edge.get("is_elevator"):
                    duration_seconds += max(10.0, abs(v_diff) / WALKING_SPEED_MPS + 8.0)
                    speed = None
                elif best_edge.get("is_steps") or (
                    best_edge.get("is_vertical_transition")
                    and not best_edge.get("is_ramp")
                    and not best_edge.get("is_structure_continuity")
                ):
                    speed = (
                        STAIR_ASCENT_SPEED_MPS
                        if v_diff > 0
                        else STAIR_DESCENT_SPEED_MPS
                    )
                else:
                    speed = WALKING_SPEED_MPS
                if speed is not None:
                    duration_seconds += edge_distance / speed
            else:
                duration_seconds += 0.0

            elevation_profile.append(
                ElevationPoint(
                    distance=total_distance,
                    elevation=ele,
                    layer=layer,
                    segment_type=segment_type,
                )
            )

        # 5. Classify the mapped network, then add short endpoint connectors so
        # returned geometry begins and ends at the coordinates the caller gave.
        network_coordinates = list(coordinates)
        network_segments = self.classifier.build_segments(
            path, edge_data_list, network_coordinates
        )
        start_node_coord = network_coordinates[0]
        end_node_coord = network_coordinates[-1]
        origin_coord = Coordinate(
            origin.lat,
            origin.lon,
            start_node_coord.ele,
        )
        destination_coord = Coordinate(
            destination.lat,
            destination.lon,
            end_node_coord.ele,
        )
        start_connector = calculate_3d_distance(origin_coord, start_node_coord)
        end_connector = calculate_3d_distance(end_node_coord, destination_coord)
        start_layer = self.graph.nodes[start_node]["layer"]
        end_layer = self.graph.nodes[end_node]["layer"]
        # OSM layer is relative ordering, not a semantic classification: the
        # High Line itself contains layer=2 ways, and bridges can be layer=0.
        start_type = (
            network_segments[0].type if network_segments else SegmentType.STREET
        )
        end_type = network_segments[-1].type if network_segments else SegmentType.STREET
        elevation_profile[0].segment_type = start_type

        segments = list(network_segments)
        if start_connector > 0.0:
            coordinates.insert(0, origin_coord)
            for point in elevation_profile:
                point.distance += start_connector
            elevation_profile.insert(
                0, ElevationPoint(0.0, origin_coord.ele or 0.0, start_layer, start_type)
            )
            start_delta = start_node_coord.ele - origin_coord.ele
            total_ascent += max(0.0, start_delta)
            total_descent += max(0.0, -start_delta)
            duration_seconds += start_connector / WALKING_SPEED_MPS
            segments.insert(
                0,
                RouteSegment(
                    type=start_type,
                    name="Walk from origin to mapped path",
                    distance=start_connector,
                    ascent=max(0.0, start_delta),
                    descent=max(0.0, -start_delta),
                    start_coord=origin_coord,
                    end_coord=start_node_coord,
                ),
            )
            total_distance += start_connector
        else:
            coordinates[0] = origin_coord

        if end_connector > 0.0:
            coordinates.append(destination_coord)
            end_delta = destination_coord.ele - end_node_coord.ele
            total_ascent += max(0.0, end_delta)
            total_descent += max(0.0, -end_delta)
            duration_seconds += end_connector / WALKING_SPEED_MPS
            total_distance += end_connector
            elevation_profile.append(
                ElevationPoint(
                    total_distance, destination_coord.ele or 0.0, end_layer, end_type
                )
            )
            segments.append(
                RouteSegment(
                    type=end_type,
                    name="Walk from mapped path to destination",
                    distance=end_connector,
                    ascent=max(0.0, end_delta),
                    descent=max(0.0, -end_delta),
                    start_coord=end_node_coord,
                    end_coord=destination_coord,
                )
            )
        else:
            coordinates[-1] = destination_coord
            if elevation_profile:
                elevation_profile[-1].elevation = destination_coord.ele or 0.0

        # 6. Extract bridge and stair metrics
        bridge_segments = [s for s in network_segments if s.type == SegmentType.BRIDGE]
        bridge_names = sorted(
            list(
                set(
                    s.name
                    for s in bridge_segments
                    if s.name and s.name not in ("Bridge", "Walkway", "Elevated Path")
                )
            )
        )
        no_of_bridges = (
            len(bridge_names) if bridge_names else (1 if bridge_segments else 0)
        )

        stair_segments = [s for s in network_segments if s.type == SegmentType.STAIRS]
        stairs_segments_count = len(stair_segments)
        declared_steps: dict[int, int] = {}
        estimated_steps: dict[int, int] = {}
        for edge in edge_data_list:
            is_stairs = is_stair_edge(edge)
            if not is_stairs:
                continue
            way_id = int(edge.get("way_id", 0))
            if edge.get("step_count"):
                declared_steps[way_id] = max(
                    declared_steps.get(way_id, 0), int(edge["step_count"])
                )
            elif way_id not in declared_steps:
                length = float(edge.get("distance_3d") or edge.get("distance", 0.0))
                estimated_steps[way_id] = estimated_steps.get(way_id, 0) + max(
                    1, int(round(length / 0.3))
                )
        no_of_steps = sum(declared_steps.values()) + sum(
            count
            for way_id, count in estimated_steps.items()
            if way_id not in declared_steps
        )

        # 7. Generate natural-language 3D navigation cues
        cues = self.cue_generator.generate_cues(
            path, coordinates, segments, edge_data_list
        )

        # A valid GeoJSON LineString needs two positions, including a zero walk.
        if len(coordinates) == 1:
            coordinates.append(coordinates[0])
            elevation_profile.append(
                ElevationPoint(
                    total_distance,
                    coordinates[-1].ele or 0.0,
                    end_layer,
                    end_type,
                )
            )

        return RouteResult(
            mode=RoutingMode.ELEVATION_AWARE,
            distance_meters=total_distance,
            duration_seconds=duration_seconds,
            total_ascent_meters=total_ascent,
            total_descent_meters=total_descent,
            coordinates=coordinates,
            elevation_profile=elevation_profile,
            segments=segments,
            navigation_cues=cues,
            no_of_bridges=no_of_bridges,
            bridge_names=bridge_names,
            no_of_steps=no_of_steps,
            stairs_segments_count=stairs_segments_count,
            engine_used="dynamic_live_osm",
            metadata={
                "snapping_method": "stratified_elevation_aware",
                "elevation_source": "synthetic_structural_model",
                "elevation_is_approximate": True,
                "layer_awareness": True,
                "node_count": len(path),
                "origin_snap_distance_meters": round(start_connector, 1),
                "destination_snap_distance_meters": round(end_connector, 1),
                "endpoint_connectors_verified": False,
                "input_elevation_usage": "snapping_hint_only",
                "requested_origin": origin.to_geojson_coord(),
                "requested_destination": destination.to_geojson_coord(),
                "avoid_elevated": options.avoid_elevated,
                "traversed_layers": sorted(
                    {self.graph.nodes[node]["layer"] for node in path}
                ),
                "traversed_surfaces": sorted(
                    {self.graph.nodes[node].get("surface", "unknown") for node in path}
                ),
                "traversed_elevated_edges": sum(
                    is_elevated_edge(edge) for edge in edge_data_list
                ),
            },
        )
