"""Physical and structural constants for elevation modeling and routing."""

from __future__ import annotations

from src.common.types import BoundingBox

# Structural Clearances & Physical Constants
HIGHLINE_DECK_CLEARANCE_METERS: float = (
    9.0  # Rail viaduct is ~30 feet above street level
)
HIGHLINE_SURFACE_OFFSET: float = 9.0

# Brooklyn Bridge Structural Profile Constants
BROOKLYN_BRIDGE_MAX_CLEARANCE_METERS: float = (
    40.5  # Clearance over high water (approx 133 feet)
)
BROOKLYN_BRIDGE_ANCHORAGE_ELEVATION_METERS: float = (
    15.0  # Manhattan & Brooklyn ramp/anchorage level
)
BROOKLYN_BRIDGE_TOWER_DECK_ELEVATION_METERS: float = 40.5
BROOKLYN_BRIDGE_MIDSPAN_ELEVATION_METERS: float = 38.5

# Pedestrian Speed & Effort Penalties
WALKING_SPEED_MPS: float = 1.35  # ~4.8 km/h default walking speed
STAIR_ASCENT_SPEED_MPS: float = 0.5  # ~1.8 km/h climbing speed
STAIR_DESCENT_SPEED_MPS: float = 0.8  # ~2.9 km/h descending speed
DEFAULT_STAIR_PENALTY_MULTIPLIER: float = 3.0  # Effort cost multiplier for stairs
LAYER_HOP_ILLEGAL_PENALTY: float = 10000.0  # Cost penalty for invalid cross-layer hops

# Geographical Corridors Bounding Boxes
HIGHLINE_BBOX = BoundingBox(
    min_lat=40.7350,
    min_lon=-74.0150,
    max_lat=40.7580,
    max_lon=-73.9980,
)

BROOKLYN_BRIDGE_BBOX = BoundingBox(
    min_lat=40.7000,
    min_lon=-74.0060,
    max_lat=40.7140,
    max_lon=-73.9890,
)
