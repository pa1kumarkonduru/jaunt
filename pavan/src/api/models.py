"""Pydantic v2 request and response schemas for Jaunt Navigation API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class CoordinateModel(BaseModel):
    """Geographic coordinate representation."""

    model_config = ConfigDict(allow_inf_nan=False)
    lat: float = Field(
        ..., description="Latitude in decimal degrees", ge=-90.0, le=90.0
    )
    lon: float = Field(
        ..., description="Longitude in decimal degrees", ge=-180.0, le=180.0
    )
    ele: float | None = Field(
        default=None, description="Optional elevation in meters above sea level"
    )


class EndpointConstraints(BaseModel):
    """Surface or raw layer constraints, independently selected at each endpoint."""

    origin_layer: int | None = Field(default=None, ge=-5, le=5)
    destination_layer: int | None = Field(default=None, ge=-5, le=5)
    origin_surface: str | None = Field(default=None, min_length=1, max_length=64)
    destination_surface: str | None = Field(default=None, min_length=1, max_length=64)

    @model_validator(mode="after")
    def validate_constraints(self) -> EndpointConstraints:
        for endpoint in ("origin", "destination"):
            surface = getattr(self, f"{endpoint}_surface")
            if surface is not None:
                if not surface.strip():
                    raise ValueError(f"{endpoint}_surface must not be blank")
                if getattr(self, f"{endpoint}_layer") is not None:
                    raise ValueError(
                        f"Specify either {endpoint}_surface or {endpoint}_layer, not both"
                    )
        return self


class BaselineOptions(EndpointConstraints):
    """Optional baseline endpoint overrides for comparing street and deck at one location."""

    model_config = ConfigDict(extra="forbid")
    avoid_elevated: bool = Field(
        default=False,
        description="Exclude elevated paths and bridges from this local baseline route",
    )


class RouteRequest(EndpointConstraints):
    """Request payload for route calculation."""

    origin: CoordinateModel = Field(..., description="Starting coordinate")
    destination: CoordinateModel = Field(
        ..., description="Ending destination coordinate"
    )
    mode: Literal["standard_2d", "elevation_aware", "openrouteservice"] = Field(
        default="elevation_aware",
        description="Routing algorithm mode: standard_2d, elevation_aware, or openrouteservice",
    )
    prefer_elevated: bool = Field(
        default=True,
        description="Whether to prefer scenic elevated walkways (High Line, bridge promenade)",
    )
    accessible: bool = Field(
        default=False,
        description="Whether to avoid stairs and require step-free accessible routing",
    )
    avoid_elevated: bool = Field(
        default=False,
        description="Exclude elevated paths and bridges from a local route",
    )
    ors_api_key: str | None = Field(
        default=None,
        max_length=512,
        repr=False,
        description="Optional OpenRouteService API key to override server configuration",
    )


class CompareRequest(EndpointConstraints):
    """Request payload for dual-mode comparison."""

    origin: CoordinateModel = Field(..., description="Starting coordinate")
    destination: CoordinateModel = Field(
        ..., description="Ending destination coordinate"
    )
    prefer_elevated: bool = Field(default=True)
    accessible: bool = Field(default=False)
    avoid_elevated: bool = Field(default=False)
    baseline_options: BaselineOptions | None = Field(
        default=None,
        description="Independent baseline endpoint constraints; e.g. street versus the elevated route's high_line surface. Omit to use the same constraints in both modes.",
    )


class ElevationPointModel(BaseModel):
    """Point along route elevation profile."""

    distance: float = Field(..., description="Distance from origin in meters")
    elevation: float = Field(..., description="Elevation in meters above sea level")
    layer: int = Field(
        ...,
        description="Relative OSM layer tag; it is not a structure identifier or absolute height",
    )
    segment_type: str = Field(..., description="Classification category")


class RouteSegmentModel(BaseModel):
    """Classified section of the route."""

    type: str = Field(
        ...,
        description="Segment type: street, stairs, ramp, elevator, elevated-path, bridge, underpass",
    )
    name: str = Field(..., description="Name of roadway or structure")
    distance: float = Field(..., description="Length of segment in meters")
    ascent: float = Field(..., description="Vertical ascent in meters")
    descent: float = Field(..., description="Vertical descent in meters")
    start_coord: list[float] | None = Field(default=None, description="[lon, lat, ele]")
    end_coord: list[float] | None = Field(default=None, description="[lon, lat, ele]")


class NavigationCueModel(BaseModel):
    """Natural-language turn-by-turn or vertical navigation instruction."""

    instruction: str = Field(
        ..., description="Human-readable turn-by-turn or level change cue"
    )
    cue_type: str = Field(
        ...,
        description="Category: depart, arrive, turn, level_change_ascent, level_change_descent, elevated_continue, underpass",
    )
    distance_to_next: float = Field(..., description="Distance to next cue in meters")
    elevation_change: float = Field(
        default=0.0, description="Elevation delta during this maneuver"
    )
    location: list[float] | None = Field(
        default=None, description="[lon, lat] of maneuver location"
    )


class GeoJSONGeometry(BaseModel):
    """Standard GeoJSON LineString geometry."""

    type: Literal["LineString"] = "LineString"
    coordinates: list[list[float]] = Field(
        ..., description="Array of [lon, lat, ele] coordinates"
    )


class RouteResponse(BaseModel):
    """Full walking route response."""

    mode: str = Field(..., description="Routing mode evaluated")
    distance_meters: float = Field(..., description="Total walking distance in meters")
    duration_seconds: float = Field(..., description="Estimated travel time in seconds")
    total_ascent_meters: float = Field(
        ..., description="Cumulative elevation gain in meters"
    )
    total_descent_meters: float = Field(
        ..., description="Cumulative elevation loss in meters"
    )
    no_of_bridges: int = Field(
        default=0, description="Total number of bridges crossed along route"
    )
    bridge_names: list[str] = Field(
        default_factory=list, description="Names of bridges crossed"
    )
    no_of_steps: int = Field(
        default=0, description="Total stair steps climbed or descended"
    )
    stairs_segments_count: int = Field(
        default=0, description="Number of stairs segments traversed"
    )
    engine_used: str = Field(
        default="elevation_aware",
        description="Provider identifier: standard_2d, dynamic_live_osm (legacy identifier for the local graph), openrouteservice, or public_osrm_foot",
    )
    geometry: GeoJSONGeometry = Field(..., description="GeoJSON LineString route path")
    elevation_profile: list[ElevationPointModel] = Field(
        ..., description="Sequential elevation points"
    )
    segments: list[RouteSegmentModel] = Field(
        ..., description="Classified route segments"
    )
    navigation_cues: list[NavigationCueModel] = Field(
        ..., description="Audio navigation instructions"
    )
    metadata: dict[str, Any] = Field(default_factory=dict)


class GeocodeItemModel(BaseModel):
    """Geocoding search result."""

    display_name: str = Field(
        ..., description="Full descriptive address or landmark name"
    )
    lat: float = Field(..., description="Latitude")
    lon: float = Field(..., description="Longitude")
    type: str | None = Field(
        default=None, description="Location type (e.g. tourism, highway, amenity)"
    )
    source: Literal["local_osm", "remote_geocoder"] = "remote_geocoder"
    surface: str | None = Field(
        default=None, description="Semantic local walking surface when known"
    )


class ConfigResponse(BaseModel):
    """Client configuration for dynamic frontend setup."""

    map_tile_url: str
    map_tile_attribution: str
    map_dark_tile_url: str
    map_dark_tile_attribution: str
    has_ors_key: bool
    ors_base_url: str
    geocoding_api_url: str


class ComparisonMetricsModel(BaseModel):
    """Metrics comparing traditional 2D and elevation-aware routing."""

    distance_diff_meters: float
    ascent_diff_meters: float
    duration_diff_seconds: float
    has_sea_level_drop_in_2d: bool
    stairs_count_elevation_aware: int
    summary: str


class CompareResponse(BaseModel):
    """Dual-mode comparison response."""

    origin: list[float]
    destination: list[float]
    standard_2d: RouteResponse
    elevation_aware: RouteResponse
    comparison_metrics: ComparisonMetricsModel


class ScenarioModel(EndpointConstraints):
    """Pre-defined evaluation scenario."""

    id: str
    title: str
    description: str
    category: str
    origin: CoordinateModel
    destination: CoordinateModel
    expected_difference: str
    baseline_options: BaselineOptions | None = None
    accessible: bool = False
    prefer_elevated: bool = True
