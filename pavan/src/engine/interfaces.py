"""Abstract base classes and interfaces enforcing SOLID principles (OCP, LSP, ISP, DIP)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from src.common.types import (
    Coordinate,
    NavigationCue,
    RouteOptions,
    RouteResult,
    RouteSegment,
    SegmentType,
)

NodeKey = tuple[int, int]  # (osm_node_id, layer)


class BaseRouter(ABC):
    """
    Abstract Base Class for routing engines (Open/Closed & Liskov Substitution).
    Both 2D and 3D elevation-aware routers implement this contract.
    """

    @abstractmethod
    def calculate_route(
        self,
        origin: Coordinate,
        destination: Coordinate,
        options: RouteOptions | None = None,
    ) -> RouteResult:
        """Calculate walking route between origin and destination."""


class IElevationProvider(ABC):
    """
    Interface for elevation lookup and structural height synthesis.
    """

    @abstractmethod
    def get_ground_elevation(self, lat: float, lon: float) -> float:
        """Get approximate ground elevation in meters above sea level."""

    @abstractmethod
    def get_structural_elevation(
        self,
        lat: float,
        lon: float,
        layer: int,
        tags: dict[str, Any] | None = None,
    ) -> float:
        """Estimate pedestrian surface elevation, including structure offsets."""


class ISpatialSnapper(ABC):
    """
    Interface for snapping geographic coordinates to graph nodes.
    """

    @abstractmethod
    def snap(
        self,
        coord: Coordinate,
        preferred_layer: int | None = None,
        preferred_surface: str | None = None,
        accessible_only: bool = False,
        endpoint: str = "endpoint",
    ) -> NodeKey:
        """Snap to a node, optionally constrained to a raw layer or named surface."""


class ISegmentClassifier(ABC):
    """
    Interface for semantic classification of traversed edges.
    """

    @abstractmethod
    def classify_edge(
        self,
        u: NodeKey,
        v: NodeKey,
        edge_data: dict[str, Any],
    ) -> SegmentType:
        """Classify a single graph edge into a SegmentType."""

    @abstractmethod
    def build_segments(
        self,
        node_path: list[NodeKey],
        edge_data_list: list[dict[str, Any]],
        node_coords: list[Coordinate],
    ) -> list[RouteSegment]:
        """Aggregate contiguous edges into classified RouteSegments."""


class ICueGenerator(ABC):
    """
    Interface for generating natural-language navigation instructions.
    """

    @abstractmethod
    def generate_cues(
        self,
        node_path: list[NodeKey],
        coordinates: list[Coordinate],
        segments: list[RouteSegment],
        edge_data_list: list[dict[str, Any]],
    ) -> list[NavigationCue]:
        """Generate chronological turn-by-turn and vertical navigation cues."""
