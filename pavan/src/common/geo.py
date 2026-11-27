"""Pure geometric calculations and formulas following DRY principles."""

from __future__ import annotations

import math

from src.common.types import Coordinate

EARTH_RADIUS_METERS = 6371000.0


def haversine_distance(c1: Coordinate, c2: Coordinate) -> float:
    """
    Calculate the great-circle distance between two coordinates in meters
    using the Haversine formula.
    """
    lat1_rad = math.radians(c1.lat)
    lat2_rad = math.radians(c2.lat)
    delta_lat = math.radians(c2.lat - c1.lat)
    delta_lon = math.radians(c2.lon - c1.lon)

    a = (
        math.sin(delta_lat / 2.0) ** 2
        + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(delta_lon / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return EARTH_RADIUS_METERS * c


def calculate_3d_distance(c1: Coordinate, c2: Coordinate) -> float:
    """
    Calculate Euclidean 3D distance taking both horizontal surface distance
    and vertical elevation difference into account.
    """
    horizontal_dist = haversine_distance(c1, c2)
    if c1.ele is None or c2.ele is None:
        return horizontal_dist
    vertical_diff = c2.ele - c1.ele
    return math.sqrt(horizontal_dist**2 + vertical_diff**2)


def calculate_bearing(c1: Coordinate, c2: Coordinate) -> float:
    """
    Calculate forward azimuth (bearing) from c1 to c2 in degrees [0, 360).
    """
    lat1 = math.radians(c1.lat)
    lat2 = math.radians(c2.lat)
    diff_lon = math.radians(c2.lon - c1.lon)

    x = math.sin(diff_lon) * math.cos(lat2)
    y = math.cos(lat1) * math.sin(lat2) - (
        math.sin(lat1) * math.cos(lat2) * math.cos(diff_lon)
    )

    initial_bearing = math.atan2(x, y)
    initial_bearing = math.degrees(initial_bearing)
    return (initial_bearing + 360.0) % 360.0


compass_bearing = calculate_bearing


def bearing_to_turn_instruction(
    initial_bearing: float, final_bearing: float
) -> tuple[str, str]:
    """
    Calculate the relative turn angle and return human instruction and modifier.
    Returns (instruction_phrase, modifier_key).
    """
    diff = (final_bearing - initial_bearing + 180.0) % 360.0 - 180.0

    if -20.0 <= diff <= 20.0:
        return ("continue straight", "straight")
    if 20.0 < diff <= 60.0:
        return ("turn slightly right", "slight_right")
    if 60.0 < diff <= 120.0:
        return ("turn right", "right")
    if 120.0 < diff <= 170.0:
        return ("turn sharp right", "sharp_right")
    if -60.0 <= diff < -20.0:
        return ("turn slightly left", "slight_left")
    if -120.0 <= diff < -60.0:
        return ("turn left", "left")
    if -170.0 <= diff < -120.0:
        return ("turn sharp left", "sharp_left")
    return ("make a U-turn", "u_turn")


def calculate_slope_percentage(c1: Coordinate, c2: Coordinate) -> float:
    """
    Calculate slope percentage grade (vertical rise / horizontal run * 100).
    Returns 0.0 if horizontal distance is negligible or elevation is missing.
    """
    h_dist = haversine_distance(c1, c2)
    if h_dist < 0.1 or c1.ele is None or c2.ele is None:
        return 0.0
    return ((c2.ele - c1.ele) / h_dist) * 100.0


def interpolate_coordinates(
    c1: Coordinate, c2: Coordinate, fraction: float
) -> Coordinate:
    """
    Linearly interpolate between two coordinates at given fraction [0.0, 1.0].
    """
    fraction = max(0.0, min(1.0, fraction))
    lat = c1.lat + (c2.lat - c1.lat) * fraction
    lon = c1.lon + (c2.lon - c1.lon) * fraction

    if c1.ele is not None and c2.ele is not None:
        ele = c1.ele + (c2.ele - c1.ele) * fraction
    elif c1.ele is not None:
        ele = c1.ele
    else:
        ele = c2.ele

    return Coordinate(lat=lat, lon=lon, ele=ele)
