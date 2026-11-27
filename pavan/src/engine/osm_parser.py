"""OSM Feature Extractor: parses nodes, ways, and vertical metadata from OSM data."""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.common.types import Coordinate

logger = logging.getLogger(__name__)


def pedestrian_access_allowed(tags: dict[str, str]) -> bool:
    """Apply pedestrian-specific access before a general access restriction."""
    access = tags.get("access:foot", tags.get("foot", tags.get("access", "")))
    return access.strip().lower() not in {"no", "private"}


@dataclass
class OSMNode:
    """Parsed OpenStreetMap node."""

    id: int
    lat: float
    lon: float
    tags: dict[str, str] = field(default_factory=dict)

    def to_coordinate(self, ele: float | None = None) -> Coordinate:
        return Coordinate(lat=self.lat, lon=self.lon, ele=ele)


@dataclass
class OSMWay:
    """Parsed OpenStreetMap way with vertical classification flags."""

    id: int
    nodes: list[int]
    tags: dict[str, str] = field(default_factory=dict)
    name: str = ""
    highway: str = ""
    layer: int = 0
    is_steps: bool = False
    is_bridge: bool = False
    is_tunnel: bool = False
    is_elevator: bool = False
    is_ramp: bool = False
    incline: str | None = None
    step_count: int | None = None
    forward_allowed: bool = True
    backward_allowed: bool = True


class OSMParser:
    """Parses raw OSM XML or Overpass JSON data into typed OSMNode and OSMWay domain models."""

    PEDESTRIAN_HIGHWAY_TYPES = {
        "footway",
        "pedestrian",
        "steps",
        "path",
        "corridor",
        "elevator",
        "platform",
        "living_street",
        "residential",
        "service",
        "secondary",
        "tertiary",
        "primary",
        "cycleway",
        "crossing",
    }

    def __init__(self) -> None:
        self.nodes: dict[int, OSMNode] = {}
        self.ways: dict[int, OSMWay] = {}

    @staticmethod
    def _way_from_tags(
        way_id: int, node_refs: list[int], tags: dict[str, str]
    ) -> OSMWay | None:
        """Build a pedestrian way, honoring explicit foot-access restrictions."""
        highway = tags.get("highway", "")
        if not pedestrian_access_allowed(tags):
            return None
        if (
            highway not in OSMParser.PEDESTRIAN_HIGHWAY_TYPES
            and "foot" not in tags
            and "footway" not in tags
        ):
            return None

        layer_val = 0
        layer_tag = tags.get("layer")
        level_tag = tags.get("level", "")
        if layer_tag is not None:
            try:
                numeric_layer = float(layer_tag)
                if not math.isfinite(numeric_layer) or not numeric_layer.is_integer():
                    raise ValueError("layer is not an integer")
                layer_val = int(numeric_layer)
            except (ValueError, TypeError):
                logger.warning(
                    "Skipping way %s with unsupported layer tag %r", way_id, layer_tag
                )
                return None
        elif level_tag:
            if ";" in level_tag:
                if highway != "elevator":
                    logger.warning(
                        "Skipping way %s with ambiguous multi-level tag %r",
                        way_id,
                        level_tag,
                    )
                    return None
            else:
                try:
                    numeric_level = float(level_tag)
                    if (
                        not math.isfinite(numeric_level)
                        or not numeric_level.is_integer()
                    ):
                        raise ValueError("level is not an integer")
                    layer_val = int(numeric_level)
                except (ValueError, TypeError):
                    logger.warning(
                        "Skipping way %s with unsupported level tag %r",
                        way_id,
                        level_tag,
                    )
                    return None

        is_steps = highway == "steps" or tags.get("footway") == "steps"
        is_elevator = highway == "elevator" or tags.get("elevator") == "yes"
        # A ramp on a stairway may be only a bicycle/luggage channel. Keep the
        # staircase as stairs; a separately mapped ramp is its own walking way.
        is_ramp = not is_steps and (
            tags.get("footway") == "ramp"
            or tags.get("ramp") == "yes"
            or (
                tags.get("wheelchair") == "yes"
                and "ramp" in tags.get("description", "").lower()
            )
        )
        bridge_value = tags.get("bridge", "").lower()
        is_bridge = bool(bridge_value and bridge_value != "no")
        is_tunnel = (
            tags.get("tunnel") in {"yes", "building_passage", "covered"}
            or tags.get("covered") == "yes"
        )

        step_count = None
        if is_steps and "step_count" in tags:
            try:
                parsed_count = int(tags["step_count"])
                if parsed_count > 0:
                    step_count = parsed_count
            except (ValueError, TypeError):
                pass

        # Generic road one-way restrictions govern vehicles, not pedestrians.
        # Retain the existing conservative interpretation on dedicated walking
        # ways, where generic oneway can describe pedestrian circulation.
        road_types = {
            "living_street",
            "residential",
            "service",
            "pedestrian",
            "primary",
            "secondary",
            "tertiary",
            "unclassified",
            "road",
            "primary_link",
            "secondary_link",
            "tertiary_link",
            "cycleway",
        }
        generic_oneway = "no" if highway in road_types else tags.get("oneway", "no")
        one_way = tags.get("oneway:foot", generic_oneway).strip().lower()
        forward_allowed = one_way not in {"-1", "reverse"}
        backward_allowed = one_way not in {"yes", "1", "true"}
        if tags.get("foot:forward", "").lower() == "no":
            forward_allowed = False
        if tags.get("foot:backward", "").lower() == "no":
            backward_allowed = False

        # Explicit foot direction tags take precedence over the generic one-way tag.
        if tags.get("foot:forward", "").lower() in {"yes", "designated", "permissive"}:
            forward_allowed = True
        if tags.get("foot:backward", "").lower() in {"yes", "designated", "permissive"}:
            backward_allowed = True

        return OSMWay(
            id=way_id,
            nodes=node_refs,
            tags=tags,
            name=tags.get("name", tags.get("ref", "")),
            highway=highway,
            layer=layer_val,
            is_steps=is_steps,
            is_bridge=is_bridge,
            is_tunnel=is_tunnel,
            is_elevator=is_elevator,
            is_ramp=is_ramp,
            incline=tags.get("incline"),
            step_count=step_count,
            forward_allowed=forward_allowed,
            backward_allowed=backward_allowed,
        )

    def parse_xml_file(
        self, filepath: str | Path
    ) -> tuple[dict[int, OSMNode], dict[int, OSMWay]]:
        """Parse native OpenStreetMap XML file."""
        import xml.etree.ElementTree as ET

        tree = ET.parse(filepath)
        root = tree.getroot()

        # Parse nodes
        for node_el in root.findall("node"):
            node_id = int(node_el.attrib["id"])
            lat = float(node_el.attrib["lat"])
            lon = float(node_el.attrib["lon"])
            tags = {t.attrib["k"]: t.attrib["v"] for t in node_el.findall("tag")}
            self.nodes[node_id] = OSMNode(id=node_id, lat=lat, lon=lon, tags=tags)

        # Parse ways
        for way_el in root.findall("way"):
            way_id = int(way_el.attrib["id"])
            tags = {t.attrib["k"]: t.attrib["v"] for t in way_el.findall("tag")}
            node_refs = [int(nd.attrib["ref"]) for nd in way_el.findall("nd")]

            way = self._way_from_tags(way_id, node_refs, tags)
            if way is not None:
                self.ways[way_id] = way

        return self.nodes, self.ways

    def parse_json(
        self, data: dict[str, Any]
    ) -> tuple[dict[int, OSMNode], dict[int, OSMWay]]:
        """Parse raw Overpass JSON dictionary."""
        elements = data.get("elements", [])

        # Pass 1: Parse all nodes
        for el in elements:
            if el.get("type") == "node":
                node_id = el["id"]
                self.nodes[node_id] = OSMNode(
                    id=node_id,
                    lat=el["lat"],
                    lon=el["lon"],
                    tags=el.get("tags", {}),
                )

        # Pass 2: Parse ways
        for el in elements:
            if el.get("type") == "way":
                way_id = el["id"]
                tags = el.get("tags", {})
                way = self._way_from_tags(way_id, el.get("nodes", []), tags)
                if way is not None:
                    self.ways[way_id] = way

        return self.nodes, self.ways
