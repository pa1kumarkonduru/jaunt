# Geographic data status

Bounded GraphML walking graphs were acquired on 2026-11-24 via Overpass using OSMnx 2.0.6: Lower Manhattan (1,400 nodes, 4,254 directed edges), Singapore CBD/Raffles Place (496 nodes, 1,444 directed edges), and the bounded Ang Mo Kio real-recording area (81 nodes, 234 directed edges). Exact WGS84 bounds and SHA-256 checksums are in `manifest.json`. They are OSM data © OpenStreetMap contributors, ODbL 1.0.

The loader filters `foot=no` and `access=private`, preserves edge geometries, and uses geodesic metric distances. Sidewalk, crossing, indoor and grade-separation completeness remain limitations. `demo-grid` is exclusively a deterministic unit-test fixture.

## Real-world input

`real/2026-11-24-ang-mo-kio-walk.gpx` is the original user-supplied Guru Maps recording, preserved unchanged for repeatable import and matching checks. Its SHA-256 is `54b7526238108ef0b773d99a72f1ab0e6f4a330544f33be07702a90802389ec0`. It contains 254 timestamped observations in the bounded Ang Mo Kio region. It has no independently documented reference geometry, so it is not ground truth and must not be used to derive accuracy claims from matcher output.

`real/2026-11-25-amk-counterclockwise-partial.gpx` is the second, 845-observation Guru Maps recording. Its SHA-256 is `ab6efdf116e5197a008f867576c98d4813a8946fa2e6234a9552c8efe1daee92`. The recorder independently annotated the intended counterclockwise partial loop in `real/2026-11-25-amk-counterclockwise-partial-reference.json` before evaluation. The resulting route-distance evidence is in `real/2026-11-25-amk-reference-evaluation.json`; it is explicitly an approximate map annotation, not labelled-edge truth.
