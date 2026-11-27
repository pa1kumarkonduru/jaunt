"""One-time OSM acquisition. Never used at matching runtime.

The deliberately small bounding boxes keep the bundled artefacts reviewable.  OSMnx
preserves geometry/OSM tags in GraphML; matching projects these graphs to UTM at load.
"""
from datetime import UTC, datetime
from pathlib import Path
import argparse
import hashlib, json
import osmnx as ox

# The primary public endpoint intermittently returns capacity timeouts. This
# public, global OSM Overpass mirror serves the same OSM data and keeps
# acquisition reproducible without affecting runtime matching (which is offline).
ox.settings.overpass_url = "https://maps.mail.ru/osm/tools/overpass/api"

AREAS = {
    # west, south, east, north: bounded pedestrian test areas, not whole cities
    "manhattan": (-74.0105, 40.7040, -74.0015, 40.7120),
    "singapore-cbd": (103.8480, 1.2800, 103.8575, 1.2880),
    # Bounded Ang Mo Kio walking area centred on the first real-world recording
    # (5 Ang Mo Kio Ave 2A).  This is a separate region, not an assertion that
    # the smaller Raffles Place dataset covers all of Singapore.
    # The bounded real-world recording area plus a 200–250 m margin. Keeping
    # this deliberately tight avoids claiming city-wide Singapore coverage.
    "singapore-amk": (103.8680, 1.3760, 103.8730, 1.3800),
}
CUSTOM_FILTER = ('["highway"]["area"!~"yes"]'
                 '["highway"!~"motorway|motorway_link|trunk|trunk_link|construction|proposed|abandoned|platform|raceway"]'
                 '["foot"!~"no"]["access"!~"private"]')
parser = argparse.ArgumentParser()
parser.add_argument("--region", choices=AREAS, action="append", help="Acquire only this region (repeatable)")
args = parser.parse_args()
root = Path(__file__).resolve().parents[1] / "data"
root.mkdir(exist_ok=True)
manifest_path = root / "manifest.json"
manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {"source": "OpenStreetMap via Overpass API", "license": "ODbL 1.0; © OpenStreetMap contributors", "areas": {}}
manifest["generated_at_utc"] = datetime.now(UTC).isoformat()
for name in (args.region or AREAS):
    west, south, east, north = AREAS[name]
    graph = ox.graph_from_bbox((west, south, east, north), network_type="walk", custom_filter=CUSTOM_FILTER, simplify=True, retain_all=True)
    path = root / f"{name}.graphml"
    ox.save_graphml(graph, filepath=path)
    manifest["areas"][name] = {"bbox_wgs84": [west, south, east, north], "nodes": len(graph), "edges": len(graph.edges), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
print(json.dumps(manifest, indent=2))
