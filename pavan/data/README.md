# Bundled geographic data and provenance

The default local router reads `raw/high_line.osm` and `raw/brooklyn_bridge.osm`. These are genuine OSM 0.6 XML map extracts with nodes, ways, relations, element versions, and edit timestamps. Their headers identify the OpenStreetMap cgimap server. The files already existed in this workspace: their original download time, request logs, and HTTP response headers are **not recorded**, so this audit does not claim a reproducible historical acquisition time. Element edit timestamps are not download timestamps.

Audit date: 27 November 2026. Counts below describe raw XML elements before pedestrian filtering.

| Extract | Bytes | Nodes | Ways | Relations | Latest included element edit (UTC) |
|---|---:|---:|---:|---:|---|
| `raw/high_line.osm` | 24,354,185 | 41,750 | 8,090 | 734 | 2026-11-23 21:25:35 |
| `raw/brooklyn_bridge.osm` | 13,517,540 | 41,467 | 6,508 | 520 | 2026-11-23 15:37:25 |

SHA-256:

```text
208562490b8c548034f5e62acdd2eecd2bc5bd2a7ec01ed3f3c121a1d0ba60b0  raw/high_line.osm
df45bd78526820dd60ee12239d6f91292bdcb21b67ce4ed1cbf04cb56777b340  raw/brooklyn_bridge.osm
```

The embedded bounds, in `south,west,north,east` order, are `40.735,-74.015,40.758,-73.998` and `40.700,-74.006,40.714,-73.989`. OSM map extracts include full ways touching the bounding box, so individual nodes can lie outside it. Both files have **zero missing node references within ways**. Relations can reference members outside an extract; the local router does not assemble relation geometry or apply relation-level restrictions.

## Evidence checked in the bundled files

| OSM element | Observed evidence | Engineering implication |
|---|---|---|
| [High Line way 277885758](https://www.openstreetmap.org/way/277885758) | `highway=footway`, `bridge=yes`, `layer=2`, `foot=yes` | Use walking geometry with a structure identity; layer 2 does not mean two storeys or a fixed height. |
| [High Line way 277885765](https://www.openstreetmap.org/way/277885765) | `layer=1`, `bridge=covered`, `covered=building_passage` | A named structure can span different relative layers without a physical level change. |
| [Steps way 181375637](https://www.openstreetmap.org/way/181375637) | Public `highway=steps`, `incline=up`, `ramp=no`; endpoints 1918048635 and 371247801 near 30th Street | A mapped access feature, not a connection inferred from an overhead crossing. |
| [High Line relation 7141751](https://www.openstreetmap.org/relation/7141751) | `type=multipolygon`, park/bridge/building-part attributes, `opening_hours` | Area context and hours are present, but are not a walkable route or surveyed deck profile. Hours are not enforced by this prototype. |
| [Promenade way 32922945](https://www.openstreetmap.org/way/32922945) | `highway=footway`, `name=Brooklyn Bridge Promenade`, no `layer` or `bridge` | Missing vertical tags must not erase the named structure. |
| [Promenade way 375157261](https://www.openstreetmap.org/way/375157261) | `bridge=yes`, `layer=4`, `foot=yes`, `surface=wood` | A single fixed numeric bridge layer is unreliable across the corridor. |
| [Steps way 39513382](https://www.openstreetmap.org/way/39513382) | `highway=steps`, `incline=up`, public access, misspelled `Brookyln Bridge Promenade`; endpoints 2350521004 and 11678027438 | Navigation logic must not depend solely on exact structure-name spelling. |
| [Vehicle way 46177152](https://www.openstreetmap.org/way/46177152) | `highway=trunk`, `bridge=yes`, `layer=3`, `foot=no` | Reject for walking despite the Brooklyn Bridge name. |
| [Relation 3007378](https://www.openstreetmap.org/relation/3007378) | `type=route`, `route=bicycle` | Does not establish pedestrian connectivity. |

The links show live OSM objects, which may change. The hashes identify the audited local versions. OSM supplies network evidence, not proof that an entrance is open or an elevator works today. The [Brooklyn Bridge Park visitor page](https://brooklynbridgepark.org/places-to-see/brooklyn-bridge/) independently identifies the Tillary/Boerum approach and Washington/Cadman Plaza East–Prospect staircase. NYC's [accessibility resources](https://www.nyc.gov/site/mopd/resources/nyc-parks.page) point to the High Line operator for current entrances. The operator's visitor/elevator pages could not be read by the research browser because they presented a verification screen; current elevator counts/status were therefore not asserted.

## Refresh and elevation provenance

`scripts/download_osm_data.py` can fetch current bounding-box extracts from the configured official [OSM map API](https://wiki.openstreetmap.org/wiki/API_v0.6#Retrieving_map_data_by_bounding_box:_GET_/api/0.6/map). It writes to `CACHE_DIR`, not the frozen raw files; update deliberately and rerun the regression suite before replacing the bundled snapshot. Live refresh is optional and not necessary for local routes. Existing `cache/live_*.osm` files are separate snapshots with different hashes and are not the frozen default.

No DEM, LiDAR point cloud, or surveyed structure elevations are bundled. Ground heights and bridge/deck profiles come from the explicitly approximate formulas in `src/engine/elevation_model.py` and constants in `src/common/constants.py`. Explicit finite OSM `ele` values take precedence where present, but are not automatically surveyed or datum-verified. The assumed 9 m High Line offset and bridge control points are illustrative modelling choices, not measurements established by this audit. Sea-level wording in the API describes the intended convention; the synthetic model has no verified geodetic datum or numerical accuracy guarantee.

## Attribution and license

Geographic data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), made available under the [Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Preserve attribution and applicable database-license obligations when redistributing these extracts or a derived graph. Public basemap tiles are a separate online dependency, not part of the bundled data.
