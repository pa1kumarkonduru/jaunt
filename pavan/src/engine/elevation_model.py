"""Elevation Model: approximates ground terrain and structural deck elevations."""

from __future__ import annotations

import math
from typing import Any

from src.common.constants import (
    BROOKLYN_BRIDGE_ANCHORAGE_ELEVATION_METERS,
    BROOKLYN_BRIDGE_MAX_CLEARANCE_METERS,
    BROOKLYN_BRIDGE_MIDSPAN_ELEVATION_METERS,
    HIGHLINE_DECK_CLEARANCE_METERS,
)
from src.common.types import Coordinate
from src.engine.interfaces import IElevationProvider


class ElevationModel(IElevationProvider):
    """
    Synthesizes approximate pedestrian surface elevations for the prototype.
    Combines a hand-authored ground approximation with structural clearances for
    bridges and viaducts. This is illustrative and is not a DEM or surveyed data.
    """

    def __init__(self) -> None:
        # Landmarks for Brooklyn Bridge catenary calculation
        self.bb_manhattan_anchor = Coordinate(
            lat=40.7126, lon=-74.0048
        )  # City Hall / Frankfort
        self.bb_manhattan_tower = Coordinate(lat=40.7070, lon=-73.9968)
        self.bb_brooklyn_tower = Coordinate(lat=40.7032, lon=-73.9930)
        self.bb_brooklyn_anchor = Coordinate(
            lat=40.6995, lon=-73.9900
        )  # Cadman Plaza / DUMBO

        # High Line corridor bounds
        self.hl_min_lat = 40.7380
        self.hl_max_lat = 40.7550
        self.hl_min_lon = -74.0100
        self.hl_max_lon = -74.0000

    def get_ground_elevation(self, lat: float, lon: float) -> float:
        """
        Returns a coarse, hand-authored ground-height approximation for the demo.
        It is not a DEM and should not be interpreted as survey-grade terrain data.
        """
        # East River channel: sea level (0.0m - 1.5m)
        # If in East River between Manhattan and Brooklyn:
        if 40.7000 <= lat <= 40.7100 and -74.0000 <= lon <= -73.9920:
            # Water surface is 0.5m ASL
            return 0.5

        # Manhattan West Side (High Line zone): ~4.0m to 6.5m ASL
        if -74.0150 <= lon <= -74.0000 and 40.7300 <= lat <= 40.7600:
            # Slopes slightly up going north toward 34th St
            lat_progress = (lat - 40.7300) / 0.0300
            return 4.5 + lat_progress * 2.0

        # Lower Manhattan City Hall zone: ~8.0m to 12.0m ASL
        if 40.7100 <= lat <= 40.7180 and -74.0080 <= lon <= -74.0000:
            return 9.5

        # Brooklyn DUMBO / Cadman Plaza zone: ~5.0m to 16.0m ASL
        if 40.6950 <= lat <= 40.7050 and -74.0000 <= lon <= -73.9850:
            return 11.0

        # General baseline
        return 7.0

    def get_structural_elevation(
        self,
        lat: float,
        lon: float,
        layer: int,
        tags: dict[str, Any] | None = None,
    ) -> float:
        """
        Estimates pedestrian walking elevation, accounting for:
        1. High Line rail deck (~9.0m above street level).
        2. Brooklyn Bridge pedestrian promenade suspension deck curve.
        3. Stairs, ramps, and standard street sidewalks.
        """
        tags = tags or {}
        ground = self.get_ground_elevation(lat, lon)

        # Prefer an explicit surveyed OSM elevation when available. Accept common
        # meter suffixes, but leave malformed or non-metric values to the model.
        explicit_ele = tags.get("ele")
        if explicit_ele is not None:
            try:
                parsed_ele = float(
                    str(explicit_ele).strip().lower().removesuffix("m").strip()
                )
                if math.isfinite(parsed_ele):
                    return parsed_ele
            except (TypeError, ValueError):
                pass

        # 1. High Line elevated park (layer >= 1 or name/tags indicating High Line)
        is_high_line = layer >= 1 and (
            "high line" in tags.get("name", "").lower()
            or "highline" in tags.get("name", "").lower()
            or (
                self.hl_min_lat <= lat <= self.hl_max_lat
                and self.hl_min_lon <= lon <= self.hl_max_lon
                and layer == 1
            )
        )
        if is_high_line:
            # Elevated rail viaduct clearance is ~9.0 meters above street level
            return ground + HIGHLINE_DECK_CLEARANCE_METERS

        # 2. Brooklyn Bridge Pedestrian Promenade
        in_brooklyn_bridge_corridor = (
            40.6990 <= lat <= 40.7130 and -74.0060 <= lon <= -73.9890
        )
        has_bridge_tag = (
            bool(tags.get("bridge", "")) and tags.get("bridge", "").lower() != "no"
        )
        is_brooklyn_bridge = "brooklyn bridge" in tags.get("name", "").lower() or (
            in_brooklyn_bridge_corridor
            and (
                has_bridge_tag
                or layer >= 1
                or "promenade" in tags.get("name", "").lower()
            )
        )
        if is_brooklyn_bridge:
            # Model the deck profile from Manhattan anchorage up to towers and across midspan
            curr = Coordinate(lat=lat, lon=lon)
            # Project onto the bridge's approximate walking axis rather than using
            # radial distance from an anchorage (which gave different elevations
            # across the bridge width). Control points put the high points at the
            # towers and the lower point near midspan.
            axis = [
                self.bb_manhattan_anchor,
                self.bb_manhattan_tower,
                self.bb_brooklyn_tower,
                self.bb_brooklyn_anchor,
            ]
            progress, control_points = self._bridge_progress(curr, axis)
            if control_points:
                return round(self._interpolate_profile(progress, control_points), 2)

        # 3. Stairs or ramps connecting layers
        if tags.get("highway") == "steps" or tags.get("footway") == "ramp":
            if layer >= 1:
                return ground + (HIGHLINE_DECK_CLEARANCE_METERS * 0.5)
            return ground

        # 4. Standard ground level
        return ground

    @staticmethod
    def _bridge_progress(
        point: Coordinate,
        axis: list[Coordinate],
    ) -> tuple[float, list[tuple[float, float]]]:
        """Project a coordinate onto a local-meter polyline and return profile knots."""
        mean_lat = sum(c.lat for c in axis) / len(axis)
        meters_per_degree_lat = 111_132.0
        meters_per_degree_lon = 111_320.0 * math.cos(math.radians(mean_lat))

        def xy(coord: Coordinate) -> tuple[float, float]:
            return (
                coord.lon * meters_per_degree_lon,
                coord.lat * meters_per_degree_lat,
            )

        points = [xy(coord) for coord in axis]
        query = xy(point)
        lengths: list[float] = []
        for first, second in zip(points, points[1:]):
            lengths.append(math.dist(first, second))
        total_length = sum(lengths)
        if total_length <= 0:
            return 0.0, []

        cumulative = 0.0
        best_distance_squared = math.inf
        best_progress = 0.0
        cumulative_lengths = [0.0]
        for length in lengths:
            cumulative_lengths.append(cumulative_lengths[-1] + length)
        knots = [
            (
                cumulative_lengths[0] / total_length,
                BROOKLYN_BRIDGE_ANCHORAGE_ELEVATION_METERS,
            ),
            (
                cumulative_lengths[1] / total_length,
                BROOKLYN_BRIDGE_MAX_CLEARANCE_METERS,
            ),
            (
                (cumulative_lengths[1] + cumulative_lengths[2]) / (2.0 * total_length),
                BROOKLYN_BRIDGE_MIDSPAN_ELEVATION_METERS,
            ),
            (
                cumulative_lengths[2] / total_length,
                BROOKLYN_BRIDGE_MAX_CLEARANCE_METERS,
            ),
            (
                cumulative_lengths[3] / total_length,
                BROOKLYN_BRIDGE_ANCHORAGE_ELEVATION_METERS,
            ),
        ]
        for index, (first, second) in enumerate(zip(points, points[1:])):
            dx, dy = second[0] - first[0], second[1] - first[1]
            length_squared = dx * dx + dy * dy
            length = lengths[index]
            if length_squared == 0:
                fraction = 0.0
            else:
                fraction = max(
                    0.0,
                    min(
                        1.0,
                        ((query[0] - first[0]) * dx + (query[1] - first[1]) * dy)
                        / length_squared,
                    ),
                )
            projected = (first[0] + fraction * dx, first[1] + fraction * dy)
            distance_squared = (query[0] - projected[0]) ** 2 + (
                query[1] - projected[1]
            ) ** 2
            if distance_squared < best_distance_squared:
                best_distance_squared = distance_squared
                best_progress = (cumulative + fraction * length) / total_length
            cumulative += length
        return best_progress, knots

    @staticmethod
    def _interpolate_profile(
        progress: float, knots: list[tuple[float, float]]
    ) -> float:
        for (x0, y0), (x1, y1) in zip(knots, knots[1:]):
            if progress <= x1:
                span = x1 - x0
                if span <= 0:
                    return y1
                fraction = (progress - x0) / span
                return y0 + fraction * (y1 - y0)
        return knots[-1][1]
