"""Offline GraphML pedestrian-network loading and metric candidate operations."""

from dataclasses import dataclass
from functools import lru_cache
import networkx as nx
from shapely import wkt
from shapely.geometry import LineString, Point
from shapely.strtree import STRtree
from .geo import metres, project

from .config import settings

ROOT = settings.data_dir


@dataclass(frozen=True)
class Edge:
    id: str
    u: str
    v: str
    geometry: tuple[tuple[float, float], ...]

    @property
    def a(self):
        return self.geometry[0]

    @property
    def b(self):
        return self.geometry[-1]

    @property
    def length(self):
        return sum(metres(a, b) for a, b in zip(self.geometry, self.geometry[1:]))


def same_physical_geometry(a: Edge, b: Edge):
    """Exact GraphML geometry equivalence, allowing only reversed direction."""
    return a.geometry == b.geometry or a.geometry == tuple(reversed(b.geometry))


class Graph:
    def __init__(self, edges):
        self.edges = edges
        self.by_id = {e.id: e for e in edges}
        self.net = nx.MultiDiGraph()
        self._geometries = [
            LineString([(lon, lat) for lat, lon in e.geometry]) for e in edges
        ]
        self._spatial_index = STRtree(self._geometries)
        for e in edges:
            self.net.add_edge(e.u, e.v, key=e.id, weight=e.length, edge_id=e.id)

    def candidates(self, p, radius, max_n=None):
        max_n = max_n or settings.matching.max_candidates_per_observation
        found = []
        point = Point(p[1], p[0])
        degree_radius = radius / 110000
        indexes = self._spatial_index.query(point.buffer(degree_radius))
        for index in indexes:
            edge = self.edges[int(index)]
            total = edge.length
            walked = 0
            best = None
            for a, b in zip(edge.geometry, edge.geometry[1:]):
                q, t, d = project(p, a, b)
                segment = metres(a, b)
                item = (d, q, (walked + t * segment) / total if total else 0)
                if best is None or item[0] < best[0]:
                    best = item
                walked += segment
            if best and best[0] <= radius:
                found.append((edge, best[1], best[2], best[0]))
        return sorted(found, key=lambda x: x[3])[:max_n]

    def shortest(self, a, b):
        try:
            return nx.shortest_path_length(self.net, a, b, weight="weight")
        except nx.NetworkXNoPath:
            return float("inf")

    def path_coordinates(self, a, b):
        """Network geometry only: returns None instead of an invented straight line."""
        try:
            nodes = nx.shortest_path(self.net, a, b, weight="weight")
        except nx.NetworkXNoPath:
            return None
        output = []
        for u, v in zip(nodes, nodes[1:]):
            choices = self.net[u][v]
            _, data = min(choices.items(), key=lambda item: item[1]["weight"])
            edge = self.by_id[data["edge_id"]]
            coords = list(edge.geometry if edge.u == u else reversed(edge.geometry))
            output.extend(coords if not output else coords[1:])
        return output


def _coords(data, udata, vdata):
    raw = data.get("geometry")
    if raw:
        geom = wkt.loads(raw) if isinstance(raw, str) else raw
        return tuple((float(y), float(x)) for x, y in geom.coords)
    return (
        (float(udata["y"]), float(udata["x"])),
        (float(vdata["y"]), float(vdata["x"])),
    )


@lru_cache
def load_region(name):
    path = ROOT / f"{name}.graphml"
    if not path.exists():
        raise FileNotFoundError(name)
    raw = nx.read_graphml(path, force_multigraph=True)
    edges = []
    for u, v, key, data in raw.edges(keys=True, data=True):
        if (
            str(data.get("foot", "")).lower() == "no"
            or str(data.get("access", "")).lower() == "private"
        ):
            continue
        edges.append(
            Edge(
                f"{u}:{v}:{key}",
                str(u),
                str(v),
                _coords(data, raw.nodes[u], raw.nodes[v]),
            )
        )
    return Graph(edges)


def demo_graph():
    o = (1.2830, 103.8500)
    step = 0.0007
    es = []
    for i in range(4):
        for j in range(4):
            a = (o[0] + i * step, o[1] + j * step)
            if i < 3:
                b = (o[0] + (i + 1) * step, o[1] + j * step)
                es.extend(
                    (
                        Edge(f"v{i}{j}", f"{i}-{j}", f"{i+1}-{j}", (a, b)),
                        Edge(f"v{i}{j}r", f"{i+1}-{j}", f"{i}-{j}", (b, a)),
                    )
                )
            if j < 3:
                b = (o[0] + i * step, o[1] + (j + 1) * step)
                es.extend(
                    (
                        Edge(f"h{i}{j}", f"{i}-{j}", f"{i}-{j+1}", (a, b)),
                        Edge(f"h{i}{j}r", f"{i}-{j+1}", f"{i}-{j}", (b, a)),
                    )
                )
    return Graph(es)
