"""Script to download authentic OSM pedestrian data for High Line and Brooklyn Bridge."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.common.config import settings
from src.common.types import BoundingBox
from src.engine.osm_ingestor import OSMDataIngestor
from src.engine.osm_parser import OSMParser

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger("download_osm_data")


def main() -> None:
    logger.info("Initializing OSM Data Ingestion for Jaunt Navigation...")
    ingestor = OSMDataIngestor()

    # 1. High Line Corridor (configured via ENV)
    hl_parts = [float(x.strip()) for x in settings.highline_bbox_str.split(",")]
    hl_bbox = BoundingBox(
        min_lat=hl_parts[0],
        min_lon=hl_parts[1],
        max_lat=hl_parts[2],
        max_lon=hl_parts[3],
    )
    logger.info(
        f"Fetching High Line corridor live OSM data from {settings.osm_api_base_url}..."
    )
    hl_file = ingestor.fetch_bbox_xml(hl_bbox, "high_line.osm", force_live=True)
    hl_parser = OSMParser()
    hl_nodes, hl_ways = hl_parser.parse_xml_file(hl_file)
    hl_stairs = sum(1 for w in hl_ways.values() if w.is_steps)
    hl_elevated = sum(1 for w in hl_ways.values() if w.layer >= 1)
    logger.info(
        f"High Line corridor parsed: {len(hl_nodes)} nodes, {len(hl_ways)} pedestrian ways "
        f"({hl_stairs} stairs ways, {hl_elevated} elevated ways)."
    )

    # 2. Brooklyn Bridge Corridor (configured via ENV)
    bb_parts = [float(x.strip()) for x in settings.brooklyn_bridge_bbox_str.split(",")]
    bb_bbox = BoundingBox(
        min_lat=bb_parts[0],
        min_lon=bb_parts[1],
        max_lat=bb_parts[2],
        max_lon=bb_parts[3],
    )
    logger.info(
        f"Fetching Brooklyn Bridge corridor live OSM data from {settings.osm_api_base_url}..."
    )
    bb_file = ingestor.fetch_bbox_xml(bb_bbox, "brooklyn_bridge.osm", force_live=True)
    bb_parser = OSMParser()
    bb_nodes, bb_ways = bb_parser.parse_xml_file(bb_file)
    bb_bridges = sum(1 for w in bb_ways.values() if w.is_bridge or w.layer >= 1)
    logger.info(
        f"Brooklyn Bridge corridor parsed: {len(bb_nodes)} nodes, {len(bb_ways)} pedestrian ways "
        f"({bb_bridges} bridge/elevated ways)."
    )

    logger.info("OSM Data Ingestion completed successfully.")


if __name__ == "__main__":
    main()
