"""Graph Builder: constructs layer-isolated 3D MultiDiGraph from OSM data."""

from __future__ import annotations

import logging
import math
from typing import Any

import networkx as nx

from src.common.geo import calculate_3d_distance, haversine_distance
from src.common.types import Coordinate
from src.engine.interfaces import IElevationProvider, NodeKey
from src.engine.osm_parser import OSMNode, OSMWay, pedestrian_access_allowed

logger = logging.getLogger(__name__)


class GraphBuilder:
    """
    Constructs a layer-stratified 3D MultiDiGraph from parsed OSM nodes and ways.
    Enforces vertical topological isolation:
    - Nodes are keyed by (osm_node_id, layer).
    - Horizontal edges exist strictly within the same layer.
    - Vertical transit edges (stairs, ramps, elevators) explicitly link distinct layers.
    """

    def __init__(self, elevation_provider: IElevationProvider) -> None:
        self.elevation_provider = elevation_provider

    @staticmethod
    def _integer_levels(tags: dict[str, Any]) -> set[int]:
        """Read simple integer OSM level/layer lists without rounding floors."""
        raw_levels = tags.get("level", tags.get("layer", ""))
        result: set[int] = set()
        for raw_level in str(raw_levels).split(";"):
            try:
                numeric_level = float(raw_level.strip())
                if math.isfinite(numeric_level) and numeric_level.is_integer():
                    result.add(int(numeric_level))
            except (TypeError, ValueError):
                continue
        return result

    def build_graph(
        self,
        nodes: dict[int, OSMNode],
        ways: dict[int, OSMWay],
    ) -> nx.MultiDiGraph:
        """Build and return layer-stratified MultiDiGraph."""
        G = nx.MultiDiGraph()

        # Step 1: Identify which nodes belong to which layers and gather tags
        node_layers: dict[int, set[int]] = {}
        node_way_tags: dict[
            int, dict[int, dict[str, Any]]
        ] = {}  # node_id -> layer -> tags
        node_structures: dict[tuple[int, int], set[str]] = {}
        access_ways_at_node: dict[int, list[tuple[OSMWay, bool]]] = {}
        for way in ways.values():
            elevator_levels = (
                self._integer_levels(way.tags) if way.is_elevator else set()
            )
            for node_id in way.nodes:
                if node_id in nodes and pedestrian_access_allowed(nodes[node_id].tags):
                    way_layers = elevator_levels or {way.layer}
                    node_layers.setdefault(node_id, set()).update(way_layers)
                    layer_dict = node_way_tags.setdefault(node_id, {}).setdefault(
                        way.layer, {}
                    )
                    for key, value in way.tags.items():
                        layer_dict.setdefault(key, value)
                    lower_name = way.name.lower()
                    structures = node_structures.setdefault((node_id, way.layer), set())
                    if "high line" in lower_name or "highline" in lower_name:
                        structures.add("high_line")
                    in_bridge_area = (
                        40.7000 <= nodes[node_id].lat <= 40.7140
                        and -74.0060 <= nodes[node_id].lon <= -73.9890
                    )
                    if (
                        ("brook" in lower_name and "bridge" in lower_name)
                        or (in_bridge_area and "promenade" in lower_name)
                        or (in_bridge_area and way.is_bridge)
                    ):
                        structures.add("brooklyn_bridge")

            # A vertical link is only considered at the endpoints of an explicitly
            # tagged access way. Sharing a node across layers alone is not enough.
            if way.is_steps or way.is_ramp or way.is_elevator:
                if way.is_elevator and elevator_levels:
                    endpoints = [
                        (node_id, index == 0) for index, node_id in enumerate(way.nodes)
                    ]
                else:
                    endpoints = (
                        [(way.nodes[0], True), (way.nodes[-1], False)]
                        if way.nodes
                        else []
                    )
                for node_id, is_first_endpoint in endpoints:
                    if node_id in nodes and pedestrian_access_allowed(
                        nodes[node_id].tags
                    ):
                        access_ways_at_node.setdefault(node_id, []).append(
                            (way, is_first_endpoint)
                        )

        # Elevator nodes commonly list multiple served floors as `level=0;1`.
        # Materialize those stops as graph layers so an explicit elevator can
        # connect them even when the extract does not duplicate the OSM node.
        for node_id, osm_node in nodes.items():
            if not pedestrian_access_allowed(osm_node.tags):
                continue
            if (
                osm_node.tags.get("highway") != "elevator"
                and osm_node.tags.get("elevator") != "yes"
            ):
                continue
            node_layers.setdefault(node_id, set()).update(
                self._integer_levels(osm_node.tags)
            )

        # Step 2: Add nodes to graph
        for node_id, layers in node_layers.items():
            osm_node = nodes[node_id]
            for layer in layers:
                key: NodeKey = (node_id, layer)
                ground_ele = self.elevation_provider.get_ground_elevation(
                    osm_node.lat, osm_node.lon
                )
                # Combine node tags and way tags
                inherited_tags = node_way_tags.get(node_id, {}).get(layer, {})
                node_tags = dict(inherited_tags)
                # Node measurements describe this position more precisely than
                # a value inherited from a whole way (notably ele=*).
                node_tags.update(osm_node.tags)

                struct_ele = self.elevation_provider.get_structural_elevation(
                    osm_node.lat, osm_node.lon, layer, node_tags
                )

                G.add_node(
                    key,
                    osm_id=node_id,
                    lat=osm_node.lat,
                    lon=osm_node.lon,
                    layer=layer,
                    ele=struct_ele,
                    ground_ele=ground_ele,
                    coord=Coordinate(
                        lat=osm_node.lat, lon=osm_node.lon, ele=struct_ele
                    ),
                    tags=node_tags,
                    osm_node_tags=dict(osm_node.tags),
                    surface=(
                        "high_line"
                        if "high_line" in node_structures.get((node_id, layer), set())
                        else "brooklyn_bridge"
                        if "brooklyn_bridge"
                        in node_structures.get((node_id, layer), set())
                        else "street"
                        if layer == 0
                        else "other"
                    ),
                )

        # Step 3: Add horizontal edges along ways
        for way in ways.values():
            # Elevator ways model vertical service between tagged stops. Do not
            # turn their geometry into a horizontal walking edge.
            if way.is_elevator:
                continue
            layer = way.layer
            for i in range(len(way.nodes) - 1):
                u_id = way.nodes[i]
                v_id = way.nodes[i + 1]

                if u_id not in nodes or v_id not in nodes:
                    continue

                u_key: NodeKey = (u_id, layer)
                v_key: NodeKey = (v_id, layer)

                if not G.has_node(u_key) or not G.has_node(v_key):
                    continue

                u_coord = G.nodes[u_key]["coord"]
                v_coord = G.nodes[v_key]["coord"]

                h_dist = haversine_distance(u_coord, v_coord)
                dist_3d = calculate_3d_distance(u_coord, v_coord)
                vert_diff = v_coord.ele - u_coord.ele

                edge_attrs = {
                    "way_id": way.id,
                    "name": way.name,
                    "highway": way.highway,
                    "layer": layer,
                    "lat": (u_coord.lat + v_coord.lat) / 2.0,
                    "lon": (u_coord.lon + v_coord.lon) / 2.0,
                    "distance": h_dist,
                    "distance_3d": dist_3d,
                    "vertical_diff": vert_diff,
                    "is_steps": way.is_steps,
                    "is_bridge": way.is_bridge,
                    "is_tunnel": way.is_tunnel,
                    "is_elevator": way.is_elevator,
                    "is_ramp": way.is_ramp,
                    "step_count": way.step_count,
                    "is_vertical_transition": False,
                    "tags": way.tags,
                }

                # Preserve explicit pedestrian direction restrictions.
                if way.forward_allowed:
                    G.add_edge(u_key, v_key, **edge_attrs)
                if way.backward_allowed:
                    rev_attrs = dict(edge_attrs)
                    rev_attrs["vertical_diff"] = -vert_diff
                    G.add_edge(v_key, u_key, **rev_attrs)

        # Step 4: Add vertical transition edges only where a tagged access way
        # terminates at a node shared with another layer. Arbitrary shared nodes
        # remain disconnected across layers.
        for node_id, layers in node_layers.items():
            access_ways = access_ways_at_node.get(node_id, [])
            node_tags = nodes[node_id].tags
            node_is_elevator = (
                node_tags.get("highway") == "elevator"
                or node_tags.get("elevator") == "yes"
                or any(way.is_elevator for way, _ in access_ways)
            )
            if not access_ways and not node_is_elevator:
                continue
            if len(layers) < 2:
                continue

            # Node-tagged elevators are explicit access evidence too. They connect
            # the represented levels without being mislabeled as stairs. Preserve
            # this connection even when a separate stair or ramp way ends here.
            pairs = []
            if node_is_elevator:
                elevator_way = next(
                    (way for way, _ in access_ways if way.is_elevator),
                    OSMWay(
                        id=-node_id,
                        nodes=[node_id],
                        tags=node_tags,
                        name=node_tags.get("name", "Elevator"),
                        highway="elevator",
                        is_elevator=True,
                    ),
                )
                ordered_layers = sorted(layers)
                pairs.extend(
                    (low, high, elevator_way, True)
                    for idx, low in enumerate(ordered_layers)
                    for high in ordered_layers[idx + 1 :]
                )

            for way, is_first_endpoint in access_ways:
                if way.is_elevator:
                    continue
                access_layer = way.layer
                if access_layer in layers and (
                    way.forward_allowed or way.backward_allowed
                ):
                    other_layers = layers - {access_layer}
                    if len(other_layers) != 1:
                        logger.warning(
                            "Skipping ambiguous access node %s for way %s: layers=%s",
                            node_id,
                            way.id,
                            sorted(layers),
                        )
                        continue
                    pairs.extend(
                        (access_layer, other_layer, way, is_first_endpoint)
                        for other_layer in other_layers
                    )

            for access_layer, other_layer, way, is_first_endpoint in pairs:
                access_key: NodeKey = (node_id, access_layer)
                other_key: NodeKey = (node_id, other_layer)
                if not G.has_node(access_key) or not G.has_node(other_key):
                    continue

                access_coord = G.nodes[access_key]["coord"]
                other_coord = G.nodes[other_key]["coord"]
                vert_diff = other_coord.ele - access_coord.ele
                edge_layer = max(access_layer, other_layer)
                trans_attrs = {
                    "way_id": way.id,
                    "name": way.name
                    or ("Elevator" if way.is_elevator else "Pedestrian Access"),
                    "highway": "elevator"
                    if way.is_elevator
                    else ("steps" if way.is_steps else way.highway),
                    "layer": edge_layer,
                    # For access nodes represented by a single shared OSM node,
                    # preserve a small connector length instead of reporting a
                    # zero-distance stair/elevator transition.
                    "distance": 5.0,
                    "distance_3d": math.sqrt(25.0 + vert_diff**2),
                    "vertical_diff": vert_diff,
                    "is_steps": way.is_steps,
                    "is_bridge": False,
                    "is_tunnel": False,
                    "is_elevator": way.is_elevator,
                    "is_ramp": way.is_ramp,
                    "is_vertical_transition": True,
                    "step_count": way.step_count if way.is_steps else None,
                    "tags": way.tags,
                }
                allow_access_to_way = (
                    way.forward_allowed if is_first_endpoint else way.backward_allowed
                )
                allow_way_to_access = (
                    way.backward_allowed if is_first_endpoint else way.forward_allowed
                )
                if allow_access_to_way:
                    reverse_attrs = dict(trans_attrs)
                    reverse_attrs["vertical_diff"] = -vert_diff
                    G.add_edge(other_key, access_key, **reverse_attrs)
                if allow_way_to_access:
                    G.add_edge(access_key, other_key, **trans_attrs)

        # OSM sometimes assigns inconsistent `layer` values to adjacent ways on
        # one named promenade. Preserve an explicit shared OSM node as continuity
        # only when every representation names the same structure and no stairs,
        # ramp, or elevator at that node already describes access.
        for node_id, layers in node_layers.items():
            if len(layers) < 2 or access_ways_at_node.get(node_id):
                continue
            node_tags = nodes[node_id].tags
            if (
                node_tags.get("highway") == "elevator"
                or node_tags.get("elevator") == "yes"
            ):
                continue
            structure_sets = [
                node_structures.get((node_id, layer), set()) for layer in layers
            ]
            common_structures = (
                set.intersection(*(set(items) for items in structure_sets))
                if structure_sets
                else set()
            )
            if not common_structures:
                continue
            structure = sorted(common_structures)[0]
            for index, first_layer in enumerate(sorted(layers)):
                for second_layer in sorted(layers)[index + 1 :]:
                    first_key = (node_id, first_layer)
                    second_key = (node_id, second_layer)
                    if not G.has_node(first_key) or not G.has_node(second_key):
                        continue
                    first_ele = G.nodes[first_key]["ele"]
                    second_ele = G.nodes[second_key]["ele"]
                    if abs(second_ele - first_ele) > 1.0:
                        logger.warning(
                            "Skipping structure continuity at node %s: %s elevation mismatch %.1fm",
                            node_id,
                            structure,
                            abs(second_ele - first_ele),
                        )
                        continue
                    name = (
                        "High Line"
                        if structure == "high_line"
                        else "Brooklyn Bridge Promenade"
                    )
                    continuity_attrs = {
                        "way_id": 0,
                        "name": name,
                        "highway": "footway",
                        "layer": max(first_layer, second_layer),
                        "distance": 0.5,
                        "distance_3d": math.sqrt(0.25 + (second_ele - first_ele) ** 2),
                        "vertical_diff": second_ele - first_ele,
                        "is_steps": False,
                        "is_bridge": structure == "brooklyn_bridge",
                        "is_tunnel": False,
                        "is_elevator": False,
                        "is_ramp": False,
                        "is_vertical_transition": True,
                        "is_structure_continuity": True,
                        "structure": structure,
                        "tags": {},
                    }
                    G.add_edge(first_key, second_key, **continuity_attrs)
                    reverse_attrs = dict(continuity_attrs)
                    reverse_attrs["vertical_diff"] = first_ele - second_ele
                    G.add_edge(second_key, first_key, **reverse_attrs)

        logger.info(
            f"Constructed 3D MultiDiGraph with {G.number_of_nodes()} nodes and {G.number_of_edges()} edges."
        )
        return G
