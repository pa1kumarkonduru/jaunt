"""Offline place suggestions derived from the loaded OSM walking network."""

from __future__ import annotations

import math
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

import networkx as nx

from src.common.constants import BROOKLYN_BRIDGE_BBOX, HIGHLINE_BBOX
from src.common.types import BoundingBox, Coordinate


def _normalize(value: str) -> str:
    value = "".join(
        char
        for char in unicodedata.normalize("NFKD", value.casefold())
        if not unicodedata.combining(char)
    )
    value = re.sub(r"\b(\d+)(?:st|nd|rd|th)\b", r"\1", value)
    aliases = {
        "ave": "avenue",
        "av": "avenue",
        "st": "street",
        "rd": "road",
        "blvd": "boulevard",
        "w": "west",
        "e": "east",
        "n": "north",
        "s": "south",
    }
    return " ".join(aliases.get(word, word) for word in re.findall(r"\w+", value))


@dataclass(frozen=True)
class _Place:
    name: str
    normalized: str
    lat: float
    lon: float
    kind: str
    surface: str | None


class PlaceSearchIndex:
    """A fixed, bounded gazetteer of genuine routable OSM vertex locations.

    Named ways appear once per semantic walking surface. A median location is
    selected from actual vertices, preserving network geometry and avoiding a
    manufactured centroid that could land inside a building or between levels.
    The index is rebuilt when the graph object changes.
    """

    def __init__(self, places: list[_Place]) -> None:
        self._places = tuple(places)

    @classmethod
    def from_graph(
        cls,
        graph: nx.MultiDiGraph,
        bounds: tuple[BoundingBox, ...] = (HIGHLINE_BBOX, BROOKLYN_BRIDGE_BBOX),
    ) -> PlaceSearchIndex:
        groups: dict[tuple[str, str | None], list[tuple[str, float, float, str]]] = (
            defaultdict(list)
        )
        for key, data in graph.nodes(data=True):
            try:
                lat, lon = float(data["lat"]), float(data["lon"])
            except (KeyError, TypeError, ValueError, OverflowError):
                continue
            if not (
                math.isfinite(lat)
                and math.isfinite(lon)
                and -90 <= lat <= 90
                and -180 <= lon <= 180
            ):
                continue
            point = Coordinate(lat, lon)
            if bounds and not any(box.contains(point) for box in bounds):
                continue
            if graph.degree(key) == 0:
                continue
            tags = data.get("tags", {})
            surface = data.get("surface")
            surface = (
                surface
                if surface in {"street", "high_line", "brooklyn_bridge"}
                else None
            )
            name = str(tags.get("name", "")).strip()
            # The cropped OSM graph can also contain foot-accessible ferry
            # relations/ways; those route labels are not local walking places.
            if not tags.get("highway") and not any(
                tags.get(key) for key in ("amenity", "tourism", "leisure", "shop")
            ):
                name = ""
            address = (
                " ".join(
                    str(tags.get(key, "")).strip()
                    for key in ("addr:housenumber", "addr:street")
                ).strip()
                if tags.get("addr:housenumber") and tags.get("addr:street")
                else ""
            )
            for label, kind in (
                (name, str(tags.get("highway", "place"))),
                (address, "address"),
            ):
                normalized = _normalize(label)
                if len(normalized) >= 2:
                    groups[(normalized, surface)].append((label, lat, lon, kind))

        places = []
        for (normalized, surface), candidates in sorted(
            groups.items(), key=lambda item: (item[0][0], item[0][1] or "")
        ):
            # Deduplicate overlapping extracts and choose a real, stable vertex.
            representative = sorted(
                set(candidates), key=lambda item: (item[1], item[2], item[0])
            )[len(set(candidates)) // 2]
            label, lat, lon, kind = representative
            places.append(_Place(label, normalized, lat, lon, kind, surface))
        return cls(places)

    def search(self, query: str, limit: int = 5) -> list[dict[str, Any]]:
        normalized = _normalize(query.strip())
        if len(normalized) < 2:
            return []
        tokens = normalized.split()
        matches = []
        for place in self._places:
            if place.normalized == normalized:
                score = 0
            elif place.normalized.startswith(normalized):
                score = 1
            elif normalized in place.normalized:
                score = 2
            elif normalized.replace(" ", "") in place.normalized.replace(" ", ""):
                score = 2
            elif all(
                any(word.startswith(token) for word in place.normalized.split())
                for token in tokens
            ):
                score = 3
            else:
                continue
            matches.append(
                (
                    score,
                    len(place.normalized),
                    place.normalized,
                    place.surface or "",
                    place,
                )
            )
        labels = {
            "high_line": "elevated walkway",
            "brooklyn_bridge": "bridge surface",
            "street": "street level",
        }
        return [
            {
                "display_name": f"{place.name}, {labels.get(place.surface, 'walking network')}, New York City",
                "lat": place.lat,
                "lon": place.lon,
                "type": place.kind,
                "source": "local_osm",
                "surface": place.surface,
            }
            for *_, place in sorted(matches)[: max(1, min(limit, 10))]
        ]
