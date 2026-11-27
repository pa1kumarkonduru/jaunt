"""Optional external pedestrian routing with validated provider contracts."""

from __future__ import annotations

import logging
import math
import re
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import httpx

from src.common.config import settings
from src.common.constants import WALKING_SPEED_MPS
from src.common.geo import haversine_distance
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
from src.engine.elevation_model import ElevationModel
from src.engine.interfaces import BaseRouter

logger = logging.getLogger(__name__)


class ORSClientError(Exception):
    """An external provider could not supply a valid walking route."""


class ORSClient(BaseRouter):
    """Use ORS when configured, otherwise the public foot-routing service.

    External results do not pass through the local vertical-access graph. Their
    geometry is retained; provider terrain heights are never treated as proof of
    an elevated surface or used to establish its connectivity.
    """

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        osm_routing_url: str | None = None,
        user_agent: str | None = None,
        timeout: float = 20.0,
    ) -> None:
        self.base_url = base_url or settings.ors_base_url
        self.api_key = api_key if api_key is not None else settings.ors_api_key
        self.osm_routing_url = osm_routing_url or settings.osm_routing_api_url
        self.user_agent = user_agent or settings.user_agent
        self.timeout = timeout
        self.elevation_model = ElevationModel()

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key and self.api_key.strip())

    def calculate_route(
        self,
        origin: Coordinate,
        destination: Coordinate,
        options: RouteOptions | None = None,
    ) -> RouteResult:
        try:
            return self._calculate_route(origin, destination, options)
        except (
            TypeError,
            KeyError,
            IndexError,
            AttributeError,
            ValueError,
            OverflowError,
        ):
            raise ORSClientError(
                "Routing provider returned an invalid route response."
            ) from None

    def _calculate_route(
        self,
        origin: Coordinate,
        destination: Coordinate,
        options: RouteOptions | None = None,
    ) -> RouteResult:
        if options and options.avoid_elevated:
            raise ORSClientError(
                "External routing cannot guarantee the avoid_elevated constraint."
            )
        if self.is_configured:
            try:
                return self._route_via_ors(origin, destination, options)
            except ORSClientError:
                if options and options.accessible:
                    raise ORSClientError(
                        "Accessible routing through the configured ORS service failed; "
                        "the public fallback cannot guarantee a step-free route."
                    ) from None
                # Do not log provider bodies, credentials, URLs, or exception text.
                logger.warning(
                    "ORS request failed; trying the public pedestrian router."
                )
                return self._route_via_osm_foot(origin, destination, options)

        if options and options.accessible:
            raise ORSClientError(
                "Step-free routing requires a local step-free path or a configured ORS API key; "
                "the public fallback cannot guarantee a step-free route."
            )
        return self._route_via_osm_foot(origin, destination, options)

    def _route_via_ors(
        self,
        origin: Coordinate,
        destination: Coordinate,
        options: RouteOptions | None = None,
    ) -> RouteResult:
        if not self.is_configured:
            raise ORSClientError("OpenRouteService requires a configured API key.")
        headers = {
            "Authorization": self.api_key.strip(),
            "Content-Type": "application/json",
            "User-Agent": self.user_agent,
            "Accept": "application/geo+json",
        }
        body: dict[str, Any] = {
            "coordinates": [
                [origin.lon, origin.lat],
                [destination.lon, destination.lat],
            ],
            "elevation": True,
            "extra_info": ["waytype", "steepness", "surface"],
        }
        if options and options.accessible:
            body["options"] = {"avoid_features": ["steps"]}

        # ORS selects GeoJSON in the endpoint path, not a JSON body format field.
        url_parts = urlsplit(self.base_url)
        path = url_parts.path.rstrip("/")
        if re.search(r"/v2/directions/[^/]+$", path):
            path += "/geojson"
        url = urlunsplit(url_parts._replace(path=path))
        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.post(url, json=body, headers=headers)
                if response.status_code != 200:
                    raise ORSClientError(
                        f"ORS routing service returned HTTP {response.status_code}."
                    )
                data = response.json()
        except ORSClientError:
            raise
        except (httpx.HTTPError, ValueError):
            raise ORSClientError(
                "ORS routing service was unavailable or returned invalid JSON."
            ) from None
        return self._parse_ors_response(data, origin, destination, options)

    def _route_via_osm_foot(
        self,
        origin: Coordinate,
        destination: Coordinate,
        options: RouteOptions | None = None,
    ) -> RouteResult:
        if options and options.accessible:
            raise ORSClientError(
                "The public foot-routing fallback does not guarantee step-free routing."
            )
        url = f"{self.osm_routing_url}/{origin.lon},{origin.lat};{destination.lon},{destination.lat}"
        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.get(
                    url,
                    params={
                        "overview": "full",
                        "geometries": "geojson",
                        "steps": "true",
                    },
                    headers={
                        "User-Agent": self.user_agent,
                        "Accept": "application/json",
                    },
                )
                if response.status_code != 200:
                    raise ORSClientError(
                        f"Public pedestrian router returned HTTP {response.status_code}."
                    )
                data = response.json()
        except ORSClientError:
            raise
        except (httpx.HTTPError, ValueError):
            raise ORSClientError(
                "Public pedestrian router was unavailable or returned invalid JSON."
            ) from None

        if (
            not isinstance(data, dict)
            or data.get("code", "Ok") != "Ok"
            or not data.get("routes")
        ):
            raise ORSClientError(
                "No pedestrian walking routes found for the requested locations."
            )
        route = data["routes"][0]
        geometry = route.get("geometry", {})
        coordinates = self._parse_coordinates(geometry)
        # Translate OSRM maneuver locations into the same coordinate-index
        # contract as ORS; all elevations remain explicitly approximate ground.
        raw_steps = [
            step for leg in route.get("legs", []) for step in leg.get("steps", [])
        ]
        translated_steps = []
        cursor = 0
        for index, step in enumerate(raw_steps):
            maneuver = step.get("maneuver", {})
            step_geometry = step.get("geometry", {}).get("coordinates", [])
            location = maneuver.get("location")
            start_point = step_geometry[0] if step_geometry else location
            start_index = self._nearest_index(coordinates, start_point, cursor)
            if step_geometry:
                end_index = self._nearest_index(
                    coordinates, step_geometry[-1], start_index
                )
            elif index + 1 < len(raw_steps):
                next_location = raw_steps[index + 1].get("maneuver", {}).get("location")
                end_index = self._nearest_index(coordinates, next_location, start_index)
            else:
                end_index = len(coordinates) - 1
            cursor = start_index
            name = step.get("name") or "Walkway"
            maneuver_type = maneuver.get("type", "turn")
            modifier = maneuver.get("modifier", "")
            if maneuver_type == "depart":
                instruction = f"Head on {name}."
            elif maneuver_type == "arrive":
                instruction = f"Arrive at destination on {name}."
            elif modifier:
                instruction = f"Turn {modifier} onto {name}."
            else:
                instruction = f"Continue onto {name}."
            translated_steps.append(
                {
                    "name": name,
                    "instruction": instruction,
                    "distance": step.get("distance", 0.0),
                    "way_points": [start_index, end_index],
                    "type": 10
                    if maneuver_type == "arrive"
                    else 11
                    if maneuver_type == "depart"
                    else 6,
                }
            )
        result = self._parse_ors_response(
            {
                "features": [
                    {
                        "geometry": geometry,
                        "properties": {
                            "summary": {
                                "distance": route.get("distance"),
                                "duration": route.get("duration"),
                            },
                            "segments": [{"steps": translated_steps}],
                        },
                    }
                ]
            },
            origin,
            destination,
            options,
        )
        result.engine_used = "public_osrm_foot"
        result.metadata.update(
            {
                "provider": "Public OpenStreetMap pedestrian router (OSRM)",
                "elevation_source": "hand-authored ground approximation; no structure heights inferred",
            }
        )
        return result

    @staticmethod
    def _number(value: Any, default: float | None = None) -> float:
        try:
            numeric = float(default if value is None else value)
        except (TypeError, ValueError, OverflowError):
            raise ORSClientError(
                "Routing provider returned an invalid numeric value."
            ) from None
        if not math.isfinite(numeric):
            raise ORSClientError(
                "Routing provider returned a non-finite numeric value."
            )
        return numeric

    def _parse_coordinates(self, geometry: Any) -> list[Coordinate]:
        if (
            not isinstance(geometry, dict)
            or geometry.get("type", "LineString") != "LineString"
        ):
            raise ORSClientError("Routing provider did not return LineString geometry.")
        raw = geometry.get("coordinates", [])
        if not isinstance(raw, list) or len(raw) < 2:
            raise ORSClientError(
                "Routing provider returned fewer than two route coordinates."
            )
        coordinates = []
        for point in raw:
            if not isinstance(point, (list, tuple)) or len(point) < 2:
                raise ORSClientError("Routing provider returned malformed coordinates.")
            lon, lat = self._number(point[0]), self._number(point[1])
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise ORSClientError(
                    "Routing provider returned out-of-range coordinates."
                )
            elevation = (
                self._number(point[2])
                if len(point) > 2
                else self.elevation_model.get_ground_elevation(lat, lon)
            )
            coordinates.append(Coordinate(lat=lat, lon=lon, ele=elevation))
        return coordinates

    @staticmethod
    def _range_indices(value: Any, count: int) -> tuple[int, int]:
        if (
            not isinstance(value, (list, tuple))
            or len(value) < 2
            or any(type(index) is not int for index in value[:2])
            or not 0 <= value[0] <= value[1] < count
        ):
            raise ORSClientError(
                "Routing provider returned an invalid geometry index range."
            )
        return value[0], value[1]

    @staticmethod
    def _classify_text(text: str) -> SegmentType:
        text = text.lower()
        if re.search(r"\b(stairs?|stairway|staircase|steps)\b", text):
            return SegmentType.STAIRS
        if re.search(r"\b(elevator|lift)\b", text):
            return SegmentType.ELEVATOR
        if re.search(r"\bramp\b", text):
            return SegmentType.RAMP
        if re.search(r"\b(tunnel|underpass)\b", text):
            return SegmentType.UNDERPASS
        if "high line" in text or "highline" in text:
            return SegmentType.ELEVATED_PATH
        if re.search(r"\b(bridge|viaduct)\b", text):
            return SegmentType.BRIDGE
        return SegmentType.STREET

    @staticmethod
    def _nearest_index(coordinates: list[Coordinate], point: Any, start: int) -> int:
        if not isinstance(point, (list, tuple)) or len(point) < 2:
            return start
        try:
            coordinate = Coordinate(lat=float(point[1]), lon=float(point[0]))
            if not math.isfinite(coordinate.lat) or not math.isfinite(coordinate.lon):
                return start
        except (TypeError, ValueError, OverflowError):
            return start
        return min(
            range(start, len(coordinates)),
            key=lambda index: haversine_distance(coordinates[index], coordinate),
        )

    def _parse_ors_response(
        self,
        data: dict[str, Any],
        origin: Coordinate,
        destination: Coordinate,
        options: RouteOptions | None,
    ) -> RouteResult:
        try:
            return self._parse_route_feature(data, origin, destination, options)
        except (
            TypeError,
            KeyError,
            IndexError,
            AttributeError,
            ValueError,
            OverflowError,
        ):
            raise ORSClientError(
                "Routing provider returned an invalid route response."
            ) from None

    def _parse_route_feature(
        self,
        data: dict[str, Any],
        origin: Coordinate,
        destination: Coordinate,
        options: RouteOptions | None,
    ) -> RouteResult:
        if not isinstance(data, dict) or not data.get("features"):
            raise ORSClientError(
                "No routes returned by OpenRouteService for the given points."
            )
        feature = data["features"][0]
        properties = feature.get("properties", {})
        geometry = feature.get("geometry", {})
        coordinates = self._parse_coordinates(geometry)
        count = len(coordinates)
        edge_lengths = [
            haversine_distance(a, b) for a, b in zip(coordinates, coordinates[1:])
        ]
        geometric_distance = sum(edge_lengths)
        summary = properties.get("summary", {})
        distance = self._number(summary.get("distance"), geometric_distance)
        duration = self._number(summary.get("duration"), distance / WALKING_SPEED_MPS)
        if min(distance, duration) < 0:
            raise ORSClientError(
                "Routing provider returned negative distance or duration."
            )
        if geometric_distance == 0.0 and distance > 0.0:
            raise ORSClientError(
                "Routing provider returned a nonzero distance with empty route length."
            )
        scale = distance / geometric_distance if geometric_distance else 1.0
        edge_distances = [length * scale for length in edge_lengths]
        edge_types = [SegmentType.STREET] * (count - 1)
        edge_names = ["Pedestrian Route"] * (count - 1)
        steps = [
            step
            for segment in properties.get("segments", [])
            for step in segment.get("steps", [])
        ]
        indexed_steps = []
        for step in steps:
            start, end = self._range_indices(
                step.get("way_points", [0, count - 1]), count
            )
            name = step.get("name") or "Pedestrian Route"
            kind = self._classify_text(f"{name} {step.get('instruction', '')}")
            for index in range(start, end):
                edge_types[index], edge_names[index] = kind, name
            indexed_steps.append((step, start, end, kind))

        waytypes = properties.get("extras", {}).get("waytype", {}).get("values", [])
        waytype_coverage: set[int] = set()
        for value in waytypes:
            start, end = self._range_indices(value, count)
            if len(value) < 3:
                raise ORSClientError(
                    "Routing provider returned a malformed waytype range."
                )
            waytype_coverage.update(range(start, end))
            if value[2] == 8:
                edge_types[start:end] = [SegmentType.STAIRS] * (end - start)
        if options and options.accessible:
            if any(kind == SegmentType.STAIRS for kind in edge_types):
                raise ORSClientError(
                    "ORS returned stairs despite the step-free request."
                )
            if len(waytype_coverage) != count - 1:
                raise ORSClientError(
                    "ORS omitted waytype data needed to verify the step-free response."
                )

        edge_changes = [b.ele - a.ele for a, b in zip(coordinates, coordinates[1:])]
        ascent = self._number(
            summary.get("ascent"), sum(max(0.0, value) for value in edge_changes)
        )
        descent = self._number(
            summary.get("descent"), sum(max(0.0, -value) for value in edge_changes)
        )
        if min(ascent, descent) < 0:
            raise ORSClientError(
                "Routing provider returned negative ascent or descent."
            )
        segments = []
        start = 0
        for end in range(1, count):
            if end < count - 1 and (edge_types[end], edge_names[end]) == (
                edge_types[start],
                edge_names[start],
            ):
                continue
            segments.append(
                RouteSegment(
                    type=edge_types[start],
                    name=edge_names[start],
                    distance=sum(edge_distances[start:end]),
                    ascent=sum(max(0.0, change) for change in edge_changes[start:end]),
                    descent=sum(
                        max(0.0, -change) for change in edge_changes[start:end]
                    ),
                    start_coord=coordinates[start],
                    end_coord=coordinates[end],
                )
            )
            start = end

        profile = []
        accumulated = 0.0
        for index, coordinate in enumerate(coordinates):
            if index:
                accumulated += edge_distances[index - 1]
            kind = edge_types[min(index, count - 2)]
            profile.append(ElevationPoint(accumulated, coordinate.ele, 0, kind))

        cues = []
        for step, start, end, kind in indexed_steps:
            has_stairs = any(
                value == SegmentType.STAIRS for value in edge_types[start:end]
            )
            change = coordinates[end].ele - coordinates[start].ele
            cue_type = CueType.DEPART if not cues else CueType.TURN
            if step.get("type") == 10:
                cue_type = CueType.ARRIVE
            elif has_stairs:
                cue_type = (
                    CueType.LEVEL_CHANGE_ASCENT
                    if change > 0
                    else CueType.LEVEL_CHANGE_DESCENT
                    if change < 0
                    else CueType.TURN
                )
            elif kind in {SegmentType.BRIDGE, SegmentType.ELEVATED_PATH}:
                cue_type = CueType.ELEVATED_CONTINUE
            instruction = (
                step.get("instruction")
                or f"Continue along {step.get('name') or 'the pedestrian path'}."
            )
            cues.append(
                NavigationCue(
                    instruction=instruction,
                    cue_type=cue_type,
                    distance_to_next=sum(edge_distances[start:end]),
                    elevation_change=change,
                    location=coordinates[start],
                )
            )
        if not cues:
            cues.append(
                NavigationCue(
                    "Follow the pedestrian route.",
                    CueType.DEPART,
                    distance,
                    location=coordinates[0],
                )
            )
        if cues[-1].cue_type != CueType.ARRIVE:
            cues.append(
                NavigationCue(
                    "Arrive at your walking destination.",
                    CueType.ARRIVE,
                    0.0,
                    location=coordinates[-1],
                )
            )

        stair_runs = []
        start = None
        for index, kind in enumerate(edge_types + [SegmentType.STREET]):
            if kind == SegmentType.STAIRS and start is None:
                start = index
            elif kind != SegmentType.STAIRS and start is not None:
                stair_runs.append((start, index))
                start = None
        estimated_steps = 0
        for start, end in stair_runs:
            vertical_travel = sum(abs(value) for value in edge_changes[start:end])
            estimated_steps += (
                max(1, round(vertical_travel / 0.18))
                if vertical_travel > 0.5
                else max(1, round(sum(edge_distances[start:end]) / 0.3))
            )
        bridge_names = sorted(
            {
                "Brooklyn Bridge"
                if "brooklyn bridge" in segment.name.lower()
                else segment.name
                for segment in segments
                if segment.type == SegmentType.BRIDGE
            }
        )
        heights_present = all(len(point) > 2 for point in geometry["coordinates"])
        return RouteResult(
            mode=RoutingMode.OPENROUTESERVICE,
            distance_meters=distance,
            duration_seconds=duration,
            total_ascent_meters=ascent,
            total_descent_meters=descent,
            coordinates=coordinates,
            elevation_profile=profile,
            segments=segments,
            navigation_cues=cues,
            no_of_bridges=len(bridge_names),
            bridge_names=bridge_names,
            no_of_steps=estimated_steps,
            stairs_segments_count=len(stair_runs),
            engine_used="openrouteservice",
            metadata={
                "provider": "OpenRouteService",
                "profile": "foot-walking",
                "elevation_source": "provider elevation coordinates"
                if heights_present
                else "hand-authored ground approximation",
                "waytype_analysis": bool(waytypes),
                "steps_count_is_estimate": True,
                "classification_source": "provider waytype and maneuver text; inferred where tags unavailable",
                "vertical_connectivity_verified": False,
                "structural_elevation_verified": False,
                "layer_source": "unknown; external profile layers default to zero and do not establish street level",
                "accessibility": "provider reports no mapped stairs"
                if options and options.accessible
                else "not assessed",
                "snap": {
                    "origin_distance_meters": round(
                        haversine_distance(origin, coordinates[0]), 2
                    ),
                    "destination_distance_meters": round(
                        haversine_distance(destination, coordinates[-1]), 2
                    ),
                },
            },
        )
