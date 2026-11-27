"""Common domain types, enums, and data structures for Jaunt navigation."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class SegmentType(str, Enum):
    """Classification types for route segments."""

    STREET = "street"
    STAIRS = "stairs"
    RAMP = "ramp"
    ELEVATED_PATH = "elevated-path"
    BRIDGE = "bridge"
    UNDERPASS = "underpass"
    ELEVATOR = "elevator"


class CueType(str, Enum):
    """Semantic cue types for navigation instructions."""

    DEPART = "depart"
    ARRIVE = "arrive"
    TURN = "turn"
    LEVEL_CHANGE_ASCENT = "level_change_ascent"
    LEVEL_CHANGE_DESCENT = "level_change_descent"
    ELEVATED_CONTINUE = "elevated_continue"
    UNDERPASS = "underpass"


class RoutingMode(str, Enum):
    """Available routing operational modes."""

    STANDARD_2D = "standard_2d"
    ELEVATION_AWARE = "elevation_aware"
    OPENROUTESERVICE = "openrouteservice"


@dataclass(frozen=True)
class Coordinate:
    """Geographic coordinate with optional elevation in meters above sea level."""

    lat: float
    lon: float
    ele: float | None = None

    def to_tuple(self) -> tuple[float, float]:
        """Return (lat, lon) tuple."""
        return (self.lat, self.lon)

    def to_geojson_coord(self) -> list[float]:
        """Return [lon, lat] or [lon, lat, ele] format conforming to GeoJSON standards."""
        if self.ele is not None:
            return [round(self.lon, 6), round(self.lat, 6), round(self.ele, 2)]
        return [round(self.lon, 6), round(self.lat, 6)]


@dataclass(frozen=True)
class BoundingBox:
    """Geographic bounding box."""

    min_lat: float
    min_lon: float
    max_lat: float
    max_lon: float

    def contains(self, coord: Coordinate) -> bool:
        """Check if coordinate is inside bounding box."""
        return (
            self.min_lat <= coord.lat <= self.max_lat
            and self.min_lon <= coord.lon <= self.max_lon
        )


@dataclass
class RouteOptions:
    """User routing preferences and configuration."""

    prefer_elevated: bool = True
    accessible: bool = False  # Avoids stairs if True
    stair_penalty: float = 3.0  # Effort weight multiplier for stairs
    origin_layer: int | None = None
    destination_layer: int | None = None
    origin_surface: str | None = None
    destination_surface: str | None = None
    avoid_elevated: bool = False


@dataclass
class ElevationPoint:
    """Point along the route with accumulated distance and elevation data."""

    distance: float  # Meters from start
    elevation: float  # Meters above sea level
    layer: int
    segment_type: SegmentType

    def to_dict(self) -> dict[str, Any]:
        return {
            "distance": round(self.distance, 1),
            "elevation": round(self.elevation, 2),
            "layer": self.layer,
            "segment_type": self.segment_type.value,
        }


@dataclass
class RouteSegment:
    """Classified section of a completed route."""

    type: SegmentType
    name: str
    distance: float  # In meters
    ascent: float  # In meters
    descent: float  # In meters
    start_coord: Coordinate
    end_coord: Coordinate

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": self.type.value,
            "name": self.name,
            "distance": round(self.distance, 1),
            "ascent": round(self.ascent, 1),
            "descent": round(self.descent, 1),
            "start_coord": self.start_coord.to_geojson_coord(),
            "end_coord": self.end_coord.to_geojson_coord(),
        }


@dataclass
class NavigationCue:
    """Natural-language turn-by-turn or vertical navigation instruction."""

    instruction: str
    cue_type: CueType
    distance_to_next: float  # In meters
    elevation_change: float = 0.0  # In meters (positive=ascent, negative=descent)
    location: Coordinate | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "instruction": self.instruction,
            "cue_type": self.cue_type.value,
            "distance_to_next": round(self.distance_to_next, 1),
            "elevation_change": round(self.elevation_change, 1),
            "location": self.location.to_geojson_coord() if self.location else None,
        }


@dataclass
class RouteResult:
    """Complete computed route result."""

    mode: RoutingMode
    distance_meters: float
    duration_seconds: float
    total_ascent_meters: float
    total_descent_meters: float
    coordinates: list[Coordinate]
    elevation_profile: list[ElevationPoint]
    segments: list[RouteSegment]
    navigation_cues: list[NavigationCue]
    no_of_bridges: int = 0
    bridge_names: list[str] = field(default_factory=list)
    no_of_steps: int = 0
    stairs_segments_count: int = 0
    engine_used: str = "elevation_aware"
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode.value,
            "distance_meters": round(self.distance_meters, 1),
            "duration_seconds": round(self.duration_seconds, 0),
            "total_ascent_meters": round(self.total_ascent_meters, 1),
            "total_descent_meters": round(self.total_descent_meters, 1),
            "no_of_bridges": self.no_of_bridges,
            "bridge_names": self.bridge_names,
            "no_of_steps": self.no_of_steps,
            "stairs_segments_count": self.stairs_segments_count,
            "engine_used": self.engine_used,
            "geometry": {
                "type": "LineString",
                "coordinates": [c.to_geojson_coord() for c in self.coordinates],
            },
            "elevation_profile": [p.to_dict() for p in self.elevation_profile],
            "segments": [s.to_dict() for s in self.segments],
            "navigation_cues": [c.to_dict() for c in self.navigation_cues],
            "metadata": self.metadata,
        }
