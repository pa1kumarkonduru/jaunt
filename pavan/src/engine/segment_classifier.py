"""Segment Classifier: categorizes route edges into semantic pedestrian segment types."""

from __future__ import annotations

import logging
from typing import Any

from src.common.types import Coordinate, RouteSegment, SegmentType
from src.engine.interfaces import ISegmentClassifier, NodeKey

logger = logging.getLogger(__name__)


class SegmentClassifier(ISegmentClassifier):
    """
    Classifies traversed route edges into semantic categories:
    - street, stairs, ramp, elevated-path, bridge, underpass.
    Aggregates contiguous edges of the same type into cohesive RouteSegments.
    """

    def classify_edge(
        self,
        u: NodeKey,
        v: NodeKey,
        edge_data: dict[str, Any],
    ) -> SegmentType:
        """Classify a single edge using OSM attributes and geometric properties."""
        name = edge_data.get("name", "").lower()
        highway = edge_data.get("highway", "")
        layer = edge_data.get("layer", 0)

        if edge_data.get("is_structure_continuity"):
            return (
                SegmentType.ELEVATED_PATH
                if edge_data.get("structure") == "high_line"
                else SegmentType.BRIDGE
            )

        # Access-method flags take precedence over the generic transition flag.
        if edge_data.get("is_elevator") or highway == "elevator":
            return SegmentType.ELEVATOR

        # 1. Stairs / Steps
        if (
            edge_data.get("is_steps")
            or highway == "steps"
            or (
                edge_data.get("is_vertical_transition") and not edge_data.get("is_ramp")
            )
        ):
            return SegmentType.STAIRS

        if edge_data.get("is_ramp") or edge_data.get("footway") == "ramp":
            return SegmentType.RAMP

        # Explicit passage tags describe the walking surface, even when the
        # road/path name also happens to contain a bridge's name.
        if edge_data.get("is_tunnel") or layer < 0:
            return SegmentType.UNDERPASS

        # The named High Line is an elevated park despite bridge=viaduct.
        if "high line" in name or "highline" in name:
            return SegmentType.ELEVATED_PATH

        # 4. Elevated Bridge Promenade (e.g. Brooklyn Bridge)
        if (
            "brooklyn bridge" in name
            or edge_data.get("is_bridge")
            or "bridge" in name
            or (
                "promenade" in name
                and 40.6990 <= edge_data.get("lat", 0) <= 40.7130
                and -74.0060 <= edge_data.get("lon", 0) <= -73.9890
            )
        ):
            return SegmentType.BRIDGE

        if layer > 0:
            return SegmentType.ELEVATED_PATH

        # 6. Default Street-Level Walkway
        return SegmentType.STREET

    def build_segments(
        self,
        node_path: list[NodeKey],
        edge_data_list: list[dict[str, Any]],
        node_coords: list[Coordinate],
    ) -> list[RouteSegment]:
        """Group sequential edges into contiguous, classified RouteSegments."""
        if not edge_data_list or len(node_path) < 2:
            return []

        segments: list[RouteSegment] = []

        curr_type = self.classify_edge(node_path[0], node_path[1], edge_data_list[0])
        curr_name = (
            edge_data_list[0].get("name") or curr_type.value.replace("-", " ").title()
        )
        curr_dist = edge_data_list[0].get("distance_3d") or edge_data_list[0].get(
            "distance", 0.0
        )

        vert_diff = edge_data_list[0].get("vertical_diff", 0.0)
        curr_ascent = max(0.0, vert_diff)
        curr_descent = max(0.0, -vert_diff)

        start_coord = node_coords[0]

        for i in range(1, len(edge_data_list)):
            u = node_path[i]
            v = node_path[i + 1]
            e_data = edge_data_list[i]

            e_type = self.classify_edge(u, v, e_data)
            e_name = e_data.get("name") or e_type.value.replace("-", " ").title()
            e_dist = e_data.get("distance_3d") or e_data.get("distance", 0.0)
            e_vdiff = e_data.get("vertical_diff", 0.0)

            # If segment continues with same type and name
            if e_type == curr_type and (e_name == curr_name or not curr_name):
                curr_dist += e_dist
                curr_ascent += max(0.0, e_vdiff)
                curr_descent += max(0.0, -e_vdiff)
            else:
                # Close current segment
                segments.append(
                    RouteSegment(
                        type=curr_type,
                        name=curr_name or curr_type.value.replace("-", " ").title(),
                        distance=curr_dist,
                        ascent=curr_ascent,
                        descent=curr_descent,
                        start_coord=start_coord,
                        end_coord=node_coords[i],
                    )
                )
                # Start new segment
                curr_type = e_type
                curr_name = e_name
                curr_dist = e_dist
                curr_ascent = max(0.0, e_vdiff)
                curr_descent = max(0.0, -e_vdiff)
                start_coord = node_coords[i]

        # Append final segment
        segments.append(
            RouteSegment(
                type=curr_type,
                name=curr_name or curr_type.value.replace("-", " ").title(),
                distance=curr_dist,
                ascent=curr_ascent,
                descent=curr_descent,
                start_coord=start_coord,
                end_coord=node_coords[-1],
            )
        )

        return segments
