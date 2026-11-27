"""Spatial Snapper: provides fast nearest-neighbor snapping with layer and access point awareness."""

from __future__ import annotations

import logging
import math
from typing import Any

import networkx as nx
import numpy as np
from scipy.spatial import cKDTree

from src.common.geo import haversine_distance
from src.common.log_context import route_request_id
from src.common.types import Coordinate
from src.engine.accessibility import is_step_free_edge, is_step_free_node
from src.engine.errors import SnapError
from src.engine.interfaces import ISpatialSnapper, NodeKey

logger = logging.getLogger(__name__)
AUTO_SURFACE_ADVANTAGE_METERS = 4.0


class SpatialSnapper(ISpatialSnapper):
    """
    Snaps geographic coordinates to graph nodes.
    Supports both:
    1. Stratified Elevation-Aware Snapping: checks layer constraints and access points,
       preventing vertical cross-snapping.
    2. Planar 2D Snapping: snaps to closest 2D node regardless of layer (simulating baseline 2D routers).
    """

    def __init__(
        self, graph: nx.MultiDiGraph, max_snap_distance_meters: float = 75.0
    ) -> None:
        self.graph = graph
        self.max_snap_distance_meters = max_snap_distance_meters
        self._build_indices()

    def _build_indices(self) -> None:
        """Build cKDTree spatial indices over graph nodes."""
        self.all_keys: list[NodeKey] = list(self.graph.nodes())
        if not self.all_keys:
            raise ValueError("Cannot initialize SpatialSnapper with an empty graph.")

        coords_2d = [
            (self.graph.nodes[k]["lat"], self.graph.nodes[k]["lon"])
            for k in self.all_keys
        ]
        self.all_coords = np.array(coords_2d)
        self.global_tree = cKDTree(self.all_coords)

        # Build layer-specific indices
        self.layer_keys: dict[int, list[NodeKey]] = {}
        self.layer_trees: dict[int, cKDTree] = {}

        for k in self.all_keys:
            layer = self.graph.nodes[k]["layer"]
            self.layer_keys.setdefault(layer, []).append(k)

        for layer, keys in self.layer_keys.items():
            l_coords = np.array(
                [(self.graph.nodes[k]["lat"], self.graph.nodes[k]["lon"]) for k in keys]
            )
            self.layer_trees[layer] = cKDTree(l_coords)

        self.surface_keys: dict[str, list[NodeKey]] = {}
        self.surface_trees: dict[str, cKDTree] = {}
        for key in self.all_keys:
            surface = self.graph.nodes[key].get(
                "surface", "street" if self.graph.nodes[key]["layer"] == 0 else "other"
            )
            self.surface_keys.setdefault(surface, []).append(key)
        for surface, keys in self.surface_keys.items():
            surface_coords = np.array(
                [
                    (self.graph.nodes[key]["lat"], self.graph.nodes[key]["lon"])
                    for key in keys
                ]
            )
            self.surface_trees[surface] = cKDTree(surface_coords)

        # Identify vertical transition / access nodes
        self.access_keys: list[NodeKey] = []
        for u, v, data in self.graph.edges(data=True):
            if (
                (
                    data.get("is_vertical_transition")
                    and not data.get("is_structure_continuity")
                )
                or data.get("is_steps")
                or data.get("is_elevator")
            ):
                self.access_keys.append(u)
                self.access_keys.append(v)
        self.access_keys = list(set(self.access_keys))

        # In accessible mode, do not snap to an isolated stair/elevator-only node
        # when there is no step-free way onward from that node.
        self.accessible_keys: set[NodeKey] = set()
        for key in self.all_keys:
            if not is_step_free_node(self.graph.nodes[key]):
                continue
            incident_edges = list(self.graph.edges(key, data=True)) + list(
                self.graph.in_edges(key, data=True)
            )
            for source, target, data in incident_edges:
                if is_step_free_edge(data) and all(
                    is_step_free_node(self.graph.nodes[node])
                    for node in (source, target)
                ):
                    self.accessible_keys.add(key)
                    break

        self.accessible_layer_keys: dict[int, list[NodeKey]] = {}
        self.accessible_layer_trees: dict[int, cKDTree] = {}
        accessible_global_keys = [
            key for key in self.all_keys if key in self.accessible_keys
        ]
        self.accessible_global_tree = (
            cKDTree(
                [
                    (self.graph.nodes[key]["lat"], self.graph.nodes[key]["lon"])
                    for key in accessible_global_keys
                ]
            )
            if accessible_global_keys
            else None
        )
        self.accessible_global_keys = accessible_global_keys
        for layer, keys in self.layer_keys.items():
            accessible_keys = [key for key in keys if key in self.accessible_keys]
            if accessible_keys:
                self.accessible_layer_keys[layer] = accessible_keys
                self.accessible_layer_trees[layer] = cKDTree(
                    [
                        (self.graph.nodes[key]["lat"], self.graph.nodes[key]["lon"])
                        for key in accessible_keys
                    ]
                )

        if self.access_keys:
            access_coords = np.array(
                [
                    (self.graph.nodes[k]["lat"], self.graph.nodes[k]["lon"])
                    for k in self.access_keys
                ]
            )
            self.access_tree = cKDTree(access_coords)
        else:
            self.access_tree = None

    def snap_2d(
        self,
        coord: Coordinate,
        accessible_only: bool = False,
        endpoint: str = "endpoint",
    ) -> NodeKey:
        """
        Baseline 2D planar snapping: finds the nearest node strictly by 2D Euclidean distance,
        completely ignoring layer separation (simulates traditional naive routers).
        """
        if accessible_only:
            if self.accessible_global_tree is None:
                raise SnapError(
                    "No step-free network nodes are available in the local graph."
                )
            node_key = self._nearest_from_tree(
                coord,
                self.accessible_global_tree,
                self.accessible_global_keys,
                "step-free walking network",
                endpoint=endpoint,
            )
            return self._log_snap_result(coord, node_key, endpoint, "2d_step_free")
        node_key = self._nearest_from_tree(
            coord,
            self.global_tree,
            self.all_keys,
            "walking network",
            endpoint=endpoint,
        )
        return self._log_snap_result(coord, node_key, endpoint, "2d_nearest")

    def _nearest_from_tree(
        self,
        coord: Coordinate,
        tree: cKDTree,
        keys: list[NodeKey],
        label: str,
        eligible: set[NodeKey] | None = None,
        endpoint: str = "endpoint",
    ) -> NodeKey:
        """Return the closest candidate in meters, rejecting distant locations."""
        candidate, distance = self._closest_candidate_from_tree(
            coord, tree, keys, label, eligible
        )
        if distance > self.max_snap_distance_meters:
            logger.warning(
                "route_trace id=%s stage=snap_rejected endpoint=%s coordinate=(%.6f,%.6f) "
                "network=%s distance_m=%.1f snap_limit_m=%.1f",
                route_request_id.get(),
                endpoint,
                coord.lat,
                coord.lon,
                label,
                distance,
                self.max_snap_distance_meters,
            )
            raise SnapError(
                f"Requested coordinate is {distance:.0f} m from the nearest {label} node; "
                f"the snap limit is {self.max_snap_distance_meters:.0f} m."
            )
        return candidate

    def _log_snap_result(
        self,
        coord: Coordinate,
        node_key: NodeKey,
        endpoint: str,
        selection_method: str,
        requested_surface: str | None = None,
        requested_layer: int | None = None,
    ) -> NodeKey:
        """Log the resolved graph node and return it unchanged."""
        node_data = self.graph.nodes[node_key]
        distance = haversine_distance(
            coord,
            Coordinate(node_data["lat"], node_data["lon"]),
        )
        logger.info(
            "route_trace id=%s stage=snap_completed endpoint=%s method=%s coordinate=(%.6f,%.6f) "
            "requested_surface=%s requested_layer=%s node=%s resolved_surface=%s resolved_layer=%s snap_distance_m=%.1f",
            route_request_id.get(),
            endpoint,
            selection_method,
            coord.lat,
            coord.lon,
            requested_surface or "auto",
            requested_layer if requested_layer is not None else "auto",
            node_key,
            node_data.get("surface", "unknown"),
            node_data.get("layer", "unknown"),
            distance,
        )
        return node_key

    def _closest_candidate_from_tree(
        self,
        coord: Coordinate,
        tree: cKDTree,
        keys: list[NodeKey],
        label: str,
        eligible: set[NodeKey] | None = None,
    ) -> tuple[NodeKey, float]:
        """Return the closest indexed graph node and its geodesic distance."""
        k = min(max(10, len(keys) // 100), len(keys))
        _, indices = tree.query([coord.lat, coord.lon], k=k)
        indices = np.atleast_1d(indices)
        candidates = [keys[int(idx)] for idx in indices if int(idx) < len(keys)]
        if eligible is not None:
            candidates = [key for key in candidates if key in eligible]
        if not candidates:
            raise SnapError(
                f"No {label} node is available near the requested coordinate."
            )

        candidate = min(
            candidates,
            key=lambda key: haversine_distance(
                coord,
                Coordinate(self.graph.nodes[key]["lat"], self.graph.nodes[key]["lon"]),
            ),
        )
        distance = haversine_distance(
            coord,
            Coordinate(
                self.graph.nodes[candidate]["lat"], self.graph.nodes[candidate]["lon"]
            ),
        )
        return candidate, distance

    def nearby_surfaces(
        self,
        coord: Coordinate,
        accessible_only: bool = False,
    ) -> list[dict[str, Any]]:
        """Return each selectable surface and its nearest-node distance from a coordinate."""
        surfaces: list[dict[str, Any]] = []
        for surface, all_keys in sorted(self.surface_keys.items()):
            if surface == "other":
                continue
            keys = [
                key
                for key in all_keys
                if not accessible_only or key in self.accessible_keys
            ]
            if not keys:
                surfaces.append(
                    {
                        "id": surface,
                        "label": surface.replace("_", " ").title(),
                        "node_count": len(all_keys),
                        "nearest_distance_meters": None,
                        "selectable": False,
                    }
                )
                continue

            tree = self.surface_trees[surface]
            if accessible_only:
                tree = cKDTree(
                    [
                        (self.graph.nodes[key]["lat"], self.graph.nodes[key]["lon"])
                        for key in keys
                    ]
                )
            _, distance = self._closest_candidate_from_tree(
                coord, tree, keys, f"{surface} surface"
            )
            surfaces.append(
                {
                    "id": surface,
                    "label": surface.replace("_", " ").title(),
                    "node_count": len(keys),
                    "nearest_distance_meters": round(distance, 1),
                    "selectable": distance <= self.max_snap_distance_meters,
                }
            )

        def sort_key(surface: dict[str, Any]) -> tuple[bool, float, str]:
            distance = surface["nearest_distance_meters"]
            return (
                distance is None,
                distance if distance is not None else float("inf"),
                surface["id"],
            )

        return sorted(surfaces, key=sort_key)

    def _auto_surface_candidate(
        self,
        coord: Coordinate,
        accessible_only: bool,
        endpoint: str,
    ) -> NodeKey | None:
        """Pick a nearby named surface only when it clearly beats street-level snapping."""
        surface_candidates: dict[str, tuple[float, NodeKey]] = {}
        for surface, all_keys in self.surface_keys.items():
            if surface == "other":
                continue
            keys = [
                key
                for key in all_keys
                if not accessible_only or key in self.accessible_keys
            ]
            if not keys:
                continue
            tree = self.surface_trees[surface]
            if accessible_only:
                tree = cKDTree(
                    [
                        (self.graph.nodes[key]["lat"], self.graph.nodes[key]["lon"])
                        for key in keys
                    ]
                )
            candidate, distance = self._closest_candidate_from_tree(
                coord,
                tree,
                keys,
                f"{surface.replace('_', ' ')} surface",
            )
            surface_candidates[surface] = (distance, candidate)

        street_candidate = surface_candidates.get("street")
        candidate_summary = (
            ",".join(
                f"{surface}:{distance:.1f}m"
                for surface, (distance, _) in sorted(surface_candidates.items())
            )
            or "none"
        )
        structure_candidates = [
            (distance, surface, candidate)
            for surface, (distance, candidate) in surface_candidates.items()
            if surface != "street" and distance <= self.max_snap_distance_meters
        ]
        if not structure_candidates:
            logger.info(
                "route_trace id=%s stage=auto_surface_decision endpoint=%s candidates=%s selected=street reason=no_nearby_named_surface",
                route_request_id.get(),
                endpoint,
                candidate_summary,
            )
            return None

        distance, surface, candidate = min(structure_candidates)
        street_distance = street_candidate[0] if street_candidate else float("inf")
        if distance + AUTO_SURFACE_ADVANTAGE_METERS < street_distance:
            logger.info(
                "route_trace id=%s stage=auto_surface_decision endpoint=%s candidates=%s selected=%s reason=clear_distance_win",
                route_request_id.get(),
                endpoint,
                candidate_summary,
                surface,
            )
            return candidate
        logger.info(
            "route_trace id=%s stage=auto_surface_decision endpoint=%s candidates=%s selected=street reason=ambiguous_distance",
            route_request_id.get(),
            endpoint,
            candidate_summary,
        )
        return None

    def snap(
        self,
        coord: Coordinate,
        preferred_layer: int | None = None,
        preferred_surface: str | None = None,
        accessible_only: bool = False,
        endpoint: str = "endpoint",
    ) -> NodeKey:
        """
        Elevation-aware stratified snapping:
        1. If preferred_layer is specified, queries the matching layer index.
        2. If not specified, uses altitude when available. Otherwise it selects a
           named structure only when its nearest node clearly beats street-level
           distance; ambiguous overlaps stay on the street network.
        """
        if preferred_surface is not None:
            if preferred_layer is not None:
                raise SnapError(
                    "Choose either a named surface or a raw OSM layer, not both."
                )
            keys = self.surface_keys.get(preferred_surface, [])
            if accessible_only:
                keys = [key for key in keys if key in self.accessible_keys]
            if not keys:
                raise SnapError(
                    f"The local graph has no nodes on the requested {preferred_surface} surface."
                )
            surface_label = preferred_surface.replace("_", " ")
            tree = self.surface_trees.get(preferred_surface)
            if accessible_only:
                tree = cKDTree(
                    [
                        (self.graph.nodes[key]["lat"], self.graph.nodes[key]["lon"])
                        for key in keys
                    ]
                )
            if tree is None:
                raise SnapError(
                    f"The local graph has no nodes on the requested {preferred_surface} surface."
                )
            try:
                node_key = self._nearest_from_tree(
                    coord,
                    tree,
                    keys,
                    f"{surface_label} surface",
                    endpoint=endpoint,
                )
                return self._log_snap_result(
                    coord,
                    node_key,
                    endpoint,
                    "explicit_surface",
                    requested_surface=preferred_surface,
                )
            except SnapError as exc:
                if "from the nearest" in str(exc):
                    raise SnapError(
                        f"{exc} Check that this coordinate is on the selected surface."
                    ) from exc
                raise

        if preferred_layer is not None:
            if accessible_only:
                layer_tree = self.accessible_layer_trees.get(preferred_layer)
                layer_keys = self.accessible_layer_keys.get(preferred_layer, [])
            else:
                layer_tree = self.layer_trees.get(preferred_layer)
                layer_keys = self.layer_keys.get(preferred_layer, [])
            if layer_tree is None:
                raise SnapError(
                    f"The local graph has no nodes on requested layer {preferred_layer}."
                )
            node_key = self._nearest_from_tree(
                coord,
                layer_tree,
                layer_keys,
                f"layer {preferred_layer}",
                endpoint=endpoint,
            )
            return self._log_snap_result(
                coord,
                node_key,
                endpoint,
                "explicit_layer",
                requested_layer=preferred_layer,
            )

        # Absolute elevation is not a layer number: a street may be above 10 m
        # ASL, while an elevated path may have layer=0. Rank nearby mapped
        # surfaces against their actual model heights instead of a global cutoff.
        if coord.ele is not None:
            candidates = []
            for key in self.all_keys:
                if accessible_only and key not in self.accessible_keys:
                    continue
                node = self.graph.nodes[key]
                horizontal = haversine_distance(
                    coord, Coordinate(node["lat"], node["lon"])
                )
                if horizontal > self.max_snap_distance_meters:
                    continue
                elevation = node.get("ele")
                if elevation is None or not math.isfinite(elevation):
                    continue
                candidates.append(
                    (math.hypot(horizontal, elevation - coord.ele), horizontal, key)
                )
            if candidates:
                _, _, node_key = min(candidates)
                return self._log_snap_result(
                    coord, node_key, endpoint, "elevation_hint"
                )

        # With no explicit surface or altitude, prefer a named structure only
        # when its nearest available graph node is clearly closer than street
        # level. If the surfaces overlap or nearly tie, keep the safer street
        # default and let the user choose a surface explicitly.
        auto_surface_node = self._auto_surface_candidate(
            coord, accessible_only, endpoint
        )
        if auto_surface_node is not None:
            return self._log_snap_result(
                coord, auto_surface_node, endpoint, "auto_named_surface"
            )

        # Coordinates without elevation are treated as street-level. The API also
        # accepts an explicit origin_layer/destination_layer to disambiguate a deck.
        ground_tree = (
            self.accessible_layer_trees.get(0)
            if accessible_only
            else self.layer_trees.get(0)
        )
        ground_keys = (
            self.accessible_layer_keys.get(0, [])
            if accessible_only
            else self.layer_keys.get(0, [])
        )
        if ground_tree is not None:
            node_key = self._nearest_from_tree(
                coord,
                ground_tree,
                ground_keys,
                "street-level walking network",
                endpoint=endpoint,
            )
            return self._log_snap_result(coord, node_key, endpoint, "auto_street")

        if accessible_only:
            accessible_keys = [
                key for key in self.all_keys if key in self.accessible_keys
            ]
            if not accessible_keys:
                raise SnapError(
                    "No step-free network nodes are available in the local graph."
                )
            tree = cKDTree(
                [
                    (self.graph.nodes[key]["lat"], self.graph.nodes[key]["lon"])
                    for key in accessible_keys
                ]
            )
            node_key = self._nearest_from_tree(
                coord,
                tree,
                accessible_keys,
                "step-free walking network",
                endpoint=endpoint,
            )
            return self._log_snap_result(coord, node_key, endpoint, "auto_step_free")
        node_key = self._nearest_from_tree(
            coord,
            self.global_tree,
            self.all_keys,
            "walking network",
            endpoint=endpoint,
        )
        return self._log_snap_result(coord, node_key, endpoint, "auto_nearest")

    def find_nearest_access_point(self, coord: Coordinate) -> NodeKey | None:
        """Find the nearest vertical access point (stairs/elevator) to the given coordinate."""
        if self.access_tree is None or not self.access_keys:
            return None
        _, idx = self.access_tree.query([coord.lat, coord.lon])
        return self.access_keys[idx]
