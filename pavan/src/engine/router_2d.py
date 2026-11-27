"""Planar-cost baseline using the same real pedestrian topology as the aware router."""

from __future__ import annotations

import logging

import networkx as nx

from src.common.constants import WALKING_SPEED_MPS
from src.common.geo import (
    bearing_to_turn_instruction,
    calculate_bearing,
    haversine_distance,
)
from src.common.types import (
    Coordinate,
    CueType,
    ElevationPoint,
    NavigationCue,
    RouteOptions,
    RouteResult,
    RouteSegment,
    RoutingMode,
    SegmentType,
)
from src.engine.accessibility import is_step_free_edge, is_step_free_node
from src.engine.errors import RouteUnavailableError, SnapError
from src.engine.interfaces import BaseRouter, IElevationProvider, NodeKey
from src.engine.routing_constraints import is_elevated_edge, is_elevated_node
from src.engine.spatial_snapper import SpatialSnapper

logger = logging.getLogger(__name__)


class Standard2DRouter(BaseRouter):
    """
    Provides an intentionally simplified 2D baseline for this prototype:
    - Uses flat Euclidean snapping (snapping coordinates to nearest node regardless of vertical layer).
    - Preserves mapped connectivity, with planar rather than structural costs.
    - Evaluates elevation from the prototype's ground-height approximation,
      ignoring bridge decks and elevated structures.
    - Generates conventional 2D turn instructions without vertical/level awareness.
    """

    def __init__(
        self,
        graph: nx.MultiDiGraph,
        snapper: SpatialSnapper,
        elevation_provider: IElevationProvider,
    ) -> None:
        self.graph = graph
        self.snapper = snapper
        self.elevation_provider = elevation_provider

    def calculate_route(
        self,
        origin: Coordinate,
        destination: Coordinate,
        options: RouteOptions | None = None,
        ors_api_key: str | None = None,
    ) -> RouteResult:
        """Compute standard 2D walking route."""
        options = options or RouteOptions()

        # 1. Planar 2D snapping (ignores vertical layer separation)
        start_node: NodeKey = (
            self.snapper.snap(
                origin,
                preferred_layer=options.origin_layer,
                preferred_surface=options.origin_surface,
                accessible_only=options.accessible,
                endpoint="standard_2d.origin",
            )
            if options.origin_layer is not None or options.origin_surface is not None
            else self.snapper.snap_2d(
                origin,
                accessible_only=options.accessible,
                endpoint="standard_2d.origin",
            )
        )
        end_node: NodeKey = (
            self.snapper.snap(
                destination,
                preferred_layer=options.destination_layer,
                preferred_surface=options.destination_surface,
                accessible_only=options.accessible,
                endpoint="standard_2d.destination",
            )
            if options.destination_layer is not None
            or options.destination_surface is not None
            else self.snapper.snap_2d(
                destination,
                accessible_only=options.accessible,
                endpoint="standard_2d.destination",
            )
        )

        if options.avoid_elevated and any(
            is_elevated_node(self.graph.nodes[node]) for node in (start_node, end_node)
        ):
            raise SnapError(
                "The selected endpoint is elevated but avoid_elevated is enabled. Select a street endpoint."
            )

        def edge_cost(data: dict) -> float | None:
            if options.avoid_elevated and is_elevated_edge(data):
                return None
            if options.accessible and not is_step_free_edge(data):
                return None
            return float(data.get("distance", 1.0))

        def edge_weight(u: NodeKey, v: NodeKey, edge_attrs: dict) -> float | None:
            if options.accessible and not all(
                is_step_free_node(self.graph.nodes[node]) for node in (u, v)
            ):
                return None
            weights = [edge_cost(data) for data in edge_attrs.values()]
            allowed = [weight for weight in weights if weight is not None]
            return min(allowed) if allowed else None

        # 2. Planar Dijkstra shortest path minimizing 2D distance
        try:
            path = nx.shortest_path(
                self.graph,
                source=start_node,
                target=end_node,
                weight=edge_weight,
            )
        except (nx.NetworkXNoPath, nx.NodeNotFound):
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
                f"No 2D path in local graph between {start_node} and {end_node}. "
                "Querying dynamic live pedestrian routing engine for true walking network path..."
            )
            from src.engine.ors_client import ORSClient

            live_client = ORSClient(api_key=ors_api_key) if ors_api_key else ORSClient()
            try:
                full_route = live_client.calculate_route(origin, destination, options)
            except Exception as exc:
                if options.accessible:
                    raise RouteUnavailableError(
                        "No connected local step-free route was found. Configure a valid ORS API key "
                        "for live step-free routing; the public fallback cannot guarantee accessibility."
                    ) from exc
                raise RouteUnavailableError(
                    "No connected local walking route was found and the live routing fallback is unavailable."
                ) from exc
            # Adapt the entire result, not just its profile: otherwise geometry,
            # ascent totals, segment labels, and cues contradict the baseline.
            baseline_coords = [
                Coordinate(
                    point.lat,
                    point.lon,
                    self.elevation_provider.get_ground_elevation(point.lat, point.lon),
                )
                for point in full_route.coordinates
            ]
            if not baseline_coords:
                raise RouteUnavailableError(
                    "The external routing provider returned an empty route."
                )
            if len(baseline_coords) == 1:
                baseline_coords.append(baseline_coords[0])
            distances = [0.0]
            for previous, current in zip(baseline_coords, baseline_coords[1:]):
                distances.append(distances[-1] + haversine_distance(previous, current))
            # Preserve the provider's measured length while making profile
            # distances align with every geometry position.
            scale = (
                full_route.distance_meters / distances[-1] if distances[-1] > 0 else 0.0
            )
            elev_profile_2d = [
                ElevationPoint(distance * scale, point.ele, 0, SegmentType.STREET)
                for distance, point in zip(distances, baseline_coords)
            ]
            ascent = sum(
                max(0.0, right.ele - left.ele)
                for left, right in zip(baseline_coords, baseline_coords[1:])
            )
            descent = sum(
                max(0.0, left.ele - right.ele)
                for left, right in zip(baseline_coords, baseline_coords[1:])
            )
            full_route.mode = RoutingMode.STANDARD_2D
            full_route.coordinates = baseline_coords
            full_route.elevation_profile = elev_profile_2d
            full_route.total_ascent_meters = ascent
            full_route.total_descent_meters = descent
            full_route.duration_seconds = full_route.distance_meters / WALKING_SPEED_MPS
            full_route.segments = [
                RouteSegment(
                    SegmentType.STREET,
                    "Street Route (2D Baseline)",
                    full_route.distance_meters,
                    ascent,
                    descent,
                    baseline_coords[0],
                    baseline_coords[-1],
                )
            ]
            full_route.navigation_cues = self._generate_2d_cues(baseline_coords)
            full_route.no_of_bridges = full_route.no_of_steps = (
                full_route.stairs_segments_count
            ) = 0
            full_route.bridge_names = []
            full_route.metadata.update(
                {
                    "elevation_source": "ground_height_approximation",
                    "elevation_is_approximate": True,
                    "layer_awareness": False,
                    "fallback_reason": "local_graph_disconnected",
                }
            )
            return full_route

        # 3. Extract path coordinates and ground-level elevation
        coordinates: list[Coordinate] = []
        elevation_profile: list[ElevationPoint] = []
        edge_data_list: list[dict] = []

        total_distance = 0.0
        total_ascent = 0.0
        total_descent = 0.0

        for i, node_key in enumerate(path):
            node_data = self.graph.nodes[node_key]
            lat = node_data["lat"]
            lon = node_data["lon"]
            # Ground-height lookup ignores bridge decks / High Line viaduct.
            bare_earth_ele = self.elevation_provider.get_ground_elevation(lat, lon)
            coord = Coordinate(lat=lat, lon=lon, ele=bare_earth_ele)
            coordinates.append(coord)

            if i > 0:
                prev_coord = coordinates[i - 1]
                step_dist = haversine_distance(prev_coord, coord)
                total_distance += step_dist

                v_diff = coord.ele - prev_coord.ele
                if v_diff > 0:
                    total_ascent += v_diff
                else:
                    total_descent += abs(v_diff)

                # Get edge data
                u = path[i - 1]
                v = node_key
                edge_dict = self.graph.get_edge_data(u, v) or {}
                allowed_edges = [
                    (edge_cost(data), data)
                    for data in edge_dict.values()
                    if edge_cost(data) is not None
                ]
                if not allowed_edges:
                    raise RouteUnavailableError(
                        "The selected route contains an edge that cannot be traversed."
                    )
                edge_cost_value, e_data = min(allowed_edges, key=lambda item: item[0])
                # Planar reporting ignores vertical rise, but still counts the
                # connector's nominal walking length when endpoints coincide.
                total_distance += max(
                    0.0, float(e_data.get("distance", step_dist)) - step_dist
                )
                edge_data_list.append(e_data)

            elevation_profile.append(
                ElevationPoint(
                    distance=total_distance,
                    elevation=bare_earth_ele,
                    layer=0,  # 2D routers assume single planar layer
                    segment_type=SegmentType.STREET,
                )
            )

        # Include short connectors from requested coordinates to the snapped
        # network nodes and preserve the exact request endpoints in the geometry.
        network_coordinates = list(coordinates)
        start_node_coord = network_coordinates[0]
        end_node_coord = network_coordinates[-1]
        origin_coord = Coordinate(
            origin.lat,
            origin.lon,
            self.elevation_provider.get_ground_elevation(origin.lat, origin.lon),
        )
        destination_coord = Coordinate(
            destination.lat,
            destination.lon,
            self.elevation_provider.get_ground_elevation(
                destination.lat, destination.lon
            ),
        )
        start_connector = haversine_distance(origin_coord, start_node_coord)
        end_connector = haversine_distance(end_node_coord, destination_coord)
        for point in elevation_profile:
            point.distance += start_connector
        if start_connector > 0.0:
            coordinates.insert(0, origin_coord)
            elevation_profile.insert(
                0,
                ElevationPoint(0.0, origin_coord.ele, 0, SegmentType.STREET),
            )
            start_delta = start_node_coord.ele - origin_coord.ele
            total_ascent += max(0.0, start_delta)
            total_descent += max(0.0, -start_delta)
        else:
            coordinates[0] = origin_coord
        total_distance += start_connector + end_connector
        if end_connector > 0.0:
            coordinates.append(destination_coord)
            end_delta = destination_coord.ele - end_node_coord.ele
            total_ascent += max(0.0, end_delta)
            total_descent += max(0.0, -end_delta)
            elevation_profile.append(
                ElevationPoint(
                    total_distance, destination_coord.ele, 0, SegmentType.STREET
                )
            )
        else:
            coordinates[-1] = destination_coord
            if elevation_profile:
                elevation_profile[-1].elevation = destination_coord.ele

        duration_seconds = total_distance / WALKING_SPEED_MPS

        # 4. Standard 2D generic segments
        segments = [
            RouteSegment(
                type=SegmentType.STREET,
                name="Street Route (2D Baseline)",
                distance=total_distance,
                ascent=total_ascent,
                descent=total_descent,
                start_coord=coordinates[0],
                end_coord=coordinates[-1],
            )
        ]

        # 5. Standard 2D turn cues
        cues = self._generate_2d_cues(coordinates)

        if len(coordinates) == 1:
            coordinates.append(coordinates[0])
            elevation_profile.append(
                ElevationPoint(
                    total_distance,
                    coordinates[-1].ele,
                    0,
                    SegmentType.STREET,
                )
            )

        return RouteResult(
            mode=RoutingMode.STANDARD_2D,
            distance_meters=total_distance,
            duration_seconds=duration_seconds,
            total_ascent_meters=total_ascent,
            total_descent_meters=total_descent,
            coordinates=coordinates,
            elevation_profile=elevation_profile,
            segments=segments,
            navigation_cues=cues,
            no_of_bridges=0,
            bridge_names=[],
            no_of_steps=0,
            stairs_segments_count=0,
            engine_used="standard_2d",
            metadata={
                "snapping_method": "planar_2d",
                "elevation_source": "ground_height_approximation",
                "elevation_is_approximate": True,
                "layer_awareness": False,
                "origin_snap_distance_meters": round(start_connector, 1),
                "destination_snap_distance_meters": round(end_connector, 1),
                "endpoint_connectors_verified": False,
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

    def _generate_2d_cues(self, coords: list[Coordinate]) -> list[NavigationCue]:
        """Generate standard planar 2D cues."""
        if not coords:
            return []
        if len(coords) < 2:
            return [
                NavigationCue(
                    instruction="Arrive at destination",
                    cue_type=CueType.ARRIVE,
                    distance_to_next=0.0,
                )
            ]

        cues: list[NavigationCue] = [
            NavigationCue(
                instruction="Head forward on street",
                cue_type=CueType.DEPART,
                distance_to_next=50.0,
                location=coords[0],
            )
        ]

        # Sample turns along route
        stride = max(1, len(coords) // 4)
        for i in range(stride, len(coords) - stride, stride):
            b1 = calculate_bearing(coords[i - stride], coords[i])
            b2 = calculate_bearing(coords[i], coords[i + stride])
            phrase, modifier = bearing_to_turn_instruction(b1, b2)
            if modifier != "straight":
                cues.append(
                    NavigationCue(
                        instruction=f"{phrase.capitalize()}",
                        cue_type=CueType.TURN,
                        distance_to_next=haversine_distance(
                            coords[i], coords[i + stride]
                        ),
                        location=coords[i],
                    )
                )

        cues.append(
            NavigationCue(
                instruction="You have arrived at your destination.",
                cue_type=CueType.ARRIVE,
                distance_to_next=0.0,
                location=coords[-1],
            )
        )
        return cues
