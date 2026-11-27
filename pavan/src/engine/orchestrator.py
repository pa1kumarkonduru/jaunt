"""Routing Orchestrator: coordinates 2D and 3D routers, comparison analysis, and graph caching."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import networkx as nx

from src.common.types import Coordinate, RouteOptions, RouteResult, RoutingMode
from src.engine.cue_generator import CueGenerator
from src.engine.elevation_model import ElevationModel
from src.engine.errors import RouteUnavailableError, SnapError
from src.engine.graph_builder import GraphBuilder
from src.engine.ors_client import ORSClient, ORSClientError
from src.engine.osm_parser import OSMNode, OSMParser, OSMWay
from src.engine.router_2d import Standard2DRouter
from src.engine.router_elevation import ElevationAwareRouter
from src.engine.segment_classifier import SegmentClassifier
from src.engine.spatial_snapper import SpatialSnapper

logger = logging.getLogger(__name__)


class RoutingOrchestrator:
    """
    Coordinates 2D, 3D elevation-aware, and OpenRouteService (ORS) routing engines.
    Follows Dependency Inversion Principle (DIP): API handlers depend solely on this orchestrator.
    """

    def __init__(
        self,
        graph: nx.MultiDiGraph,
        snapper: SpatialSnapper,
        router_2d: Standard2DRouter,
        router_elevation: ElevationAwareRouter,
        ors_client: ORSClient | None = None,
    ) -> None:
        self.graph = graph
        self.snapper = snapper
        self.router_2d = router_2d
        self.router_elevation = router_elevation
        self.ors_client = ors_client or ORSClient()

    @classmethod
    def from_live_osm(
        cls,
        force_refresh: bool = False,
    ) -> RoutingOrchestrator:
        """
        Dynamically fetches live OpenStreetMap data over the network using configured
        endpoints in settings. Zero hardcoded URLs or offline file dependencies.
        """
        from src.common.config import settings
        from src.common.types import BoundingBox
        from src.engine.osm_ingestor import OSMDataIngestor

        ingestor = OSMDataIngestor()

        # Parse bounding boxes from configuration
        hl_parts = [float(x.strip()) for x in settings.highline_bbox_str.split(",")]
        hl_bbox = BoundingBox(
            min_lat=hl_parts[0],
            min_lon=hl_parts[1],
            max_lat=hl_parts[2],
            max_lon=hl_parts[3],
        )

        bb_parts = [
            float(x.strip()) for x in settings.brooklyn_bridge_bbox_str.split(",")
        ]
        bb_bbox = BoundingBox(
            min_lat=bb_parts[0],
            min_lon=bb_parts[1],
            max_lat=bb_parts[2],
            max_lon=bb_parts[3],
        )

        hl_file = ingestor.fetch_bbox_xml(
            hl_bbox, "live_high_line.osm", force_live=force_refresh
        )
        bb_file = ingestor.fetch_bbox_xml(
            bb_bbox, "live_brooklyn_bridge.osm", force_live=force_refresh
        )

        return cls.from_osm_files(hl_file, bb_file)

    @classmethod
    def from_osm_files(
        cls,
        hl_file: str | Path = "data/raw/high_line.osm",
        bb_file: str | Path = "data/raw/brooklyn_bridge.osm",
    ) -> RoutingOrchestrator:
        """Factory method: loads OSM files, builds 3D MultiDiGraph, and initializes routers."""
        elev_model = ElevationModel()
        parser = OSMParser()

        all_nodes: dict[int, OSMNode] = {}
        all_ways: dict[int, OSMWay] = {}

        # 1. Parse High Line extract
        hl_path = Path(hl_file)
        if hl_path.exists():
            logger.info(f"Parsing High Line extract from {hl_path}...")
            hl_nodes, hl_ways = parser.parse_xml_file(hl_path)
            all_nodes.update(hl_nodes)
            all_ways.update(hl_ways)
        else:
            logger.warning(f"High Line extract {hl_path} not found.")

        # 2. Parse Brooklyn Bridge extract
        bb_path = Path(bb_file)
        if bb_path.exists():
            logger.info(f"Parsing Brooklyn Bridge extract from {bb_path}...")
            bb_nodes, bb_ways = parser.parse_xml_file(bb_path)
            all_nodes.update(bb_nodes)
            all_ways.update(bb_ways)
        else:
            logger.warning(f"Brooklyn Bridge extract {bb_path} not found.")

        # 3. Build Graph
        builder = GraphBuilder(elevation_provider=elev_model)
        graph = builder.build_graph(all_nodes, all_ways)

        # 4. Initialize Spatial Snapper
        snapper = SpatialSnapper(graph)

        # 5. Initialize Components
        classifier = SegmentClassifier()
        cue_gen = CueGenerator()

        router_2d = Standard2DRouter(
            graph=graph,
            snapper=snapper,
            elevation_provider=elev_model,
        )

        router_elevation = ElevationAwareRouter(
            graph=graph,
            snapper=snapper,
            elevation_provider=elev_model,
            classifier=classifier,
            cue_generator=cue_gen,
        )

        return cls(
            graph=graph,
            snapper=snapper,
            router_2d=router_2d,
            router_elevation=router_elevation,
        )

    def calculate_ors_route(
        self,
        origin: Coordinate,
        destination: Coordinate,
        options: RouteOptions | None = None,
        api_key: str | None = None,
    ) -> RouteResult:
        """
        Calculate route using the configured external provider and report provider
        failures clearly. The client may use a public walking-router fallback.
        """
        client = ORSClient(api_key=api_key) if api_key else self.ors_client
        try:
            return client.calculate_route(origin, destination, options)
        except ORSClientError as exc:
            if options and options.accessible and not client.is_configured:
                raise RouteUnavailableError(str(exc)) from exc
            raise RouteUnavailableError(
                f"External routing service failed: {exc}"
            ) from exc
        except Exception as exc:
            raise RouteUnavailableError(
                f"External routing service failed: {exc}"
            ) from exc

    def route(
        self,
        origin: Coordinate,
        destination: Coordinate,
        mode: RoutingMode = RoutingMode.ELEVATION_AWARE,
        options: RouteOptions | None = None,
        ors_api_key: str | None = None,
    ) -> RouteResult:
        """Route using the requested operational mode."""
        if mode == RoutingMode.OPENROUTESERVICE:
            if options and options.avoid_elevated:
                raise SnapError(
                    "avoid_elevated is only supported by the local routing modes."
                )
            if options and any(
                (
                    options.origin_layer is not None,
                    options.destination_layer is not None,
                    options.origin_surface is not None,
                    options.destination_surface is not None,
                )
            ):
                raise SnapError(
                    "Explicit surface selection is only supported by the local routing modes."
                )
            return self.calculate_ors_route(
                origin, destination, options, api_key=ors_api_key
            )
        elif mode == RoutingMode.STANDARD_2D:
            return self.router_2d.calculate_route(
                origin, destination, options, ors_api_key=ors_api_key
            )
        return self.router_elevation.calculate_route(
            origin, destination, options, ors_api_key=ors_api_key
        )

    def compare(
        self,
        origin: Coordinate,
        destination: Coordinate,
        options: RouteOptions | None = None,
        baseline_options: RouteOptions | None = None,
    ) -> dict[str, Any]:
        """Compute both standard 2D and elevation-aware routes and return comparative metrics."""
        options = options or RouteOptions()

        r_2d = self.router_2d.calculate_route(
            origin, destination, baseline_options or options
        )
        r_3d = self.router_elevation.calculate_route(origin, destination, options)

        # Compute differences
        dist_diff = r_3d.distance_meters - r_2d.distance_meters
        ascent_diff = r_3d.total_ascent_meters - r_2d.total_ascent_meters
        duration_diff = r_3d.duration_seconds - r_2d.duration_seconds

        # Check whether the ground-height baseline drops to near-water values
        # while the structural profile remains elevated.
        has_sea_level_drop = any(
            p.elevation <= 1.0 for p in r_2d.elevation_profile
        ) and any(p.elevation >= 15.0 for p in r_3d.elevation_profile)

        # Detect if High Line route entered via stairs
        stairs_segments = [s for s in r_3d.segments if s.type.value == "stairs"]

        summary = (
            f"2D baseline: {r_2d.distance_meters:.0f}m; elevation-aware: {r_3d.distance_meters:.0f}m. "
            f"The local vertical-access graph gives "
            f"{len(stairs_segments)} stair segments and {round(r_3d.total_ascent_meters, 1)}m ascent. "
        )
        if has_sea_level_drop:
            summary += "The planar baseline follows the ground-height approximation near the East River, while elevation-aware routing uses the prototype's approximate bridge-deck profile."

        return {
            "origin": origin.to_geojson_coord(),
            "destination": destination.to_geojson_coord(),
            "standard_2d": r_2d.to_dict(),
            "elevation_aware": r_3d.to_dict(),
            "comparison_metrics": {
                "distance_diff_meters": round(dist_diff, 1),
                "ascent_diff_meters": round(ascent_diff, 1),
                "duration_diff_seconds": round(duration_diff, 0),
                "has_sea_level_drop_in_2d": has_sea_level_drop,
                "stairs_count_elevation_aware": len(stairs_segments),
                "summary": summary,
            },
        }
