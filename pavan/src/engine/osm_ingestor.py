"""Fetch optional live extracts without replacing valid caches with error pages."""

from __future__ import annotations

import logging
import os
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import httpx

from src.common.config import settings
from src.common.types import BoundingBox

logger = logging.getLogger(__name__)


class OSMDataIngestor:
    """Refresh OSM XML atomically and retain a valid offline fallback."""

    def __init__(
        self,
        api_base_url: str | None = None,
        overpass_url: str | None = None,
        user_agent: str | None = None,
        api_key: str | None = None,
        cache_dir: Path | str | None = None,
    ) -> None:
        self.api_base_url = api_base_url or settings.osm_api_base_url
        self.overpass_url = overpass_url or settings.overpass_api_url
        self.user_agent = user_agent or settings.user_agent
        self.api_key = api_key if api_key is not None else settings.osm_api_key
        self.cache_dir = Path(cache_dir or settings.cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _valid_xml(content: bytes) -> bool:
        try:
            root = ET.fromstring(content)
            return (
                root.tag == "osm"
                and root.find("node") is not None
                and root.find("way") is not None
            )
        except (ET.ParseError, ValueError):
            return False

    @classmethod
    def _valid_file(cls, path: Path) -> bool:
        try:
            return cls._valid_xml(path.read_bytes())
        except OSError:
            return False

    def fetch_bbox_xml(
        self, bbox: BoundingBox, filename: str, force_live: bool = False
    ) -> Path:
        # This is also used by refresh scripts; a filename must never escape the
        # configured cache directory, even if supplied by a future API caller.
        if not filename or Path(filename).name != filename or filename in {".", ".."}:
            raise ValueError("OSM cache filename must be a single filename.")
        cache_path = self.cache_dir / filename
        if not force_live and self._valid_file(cache_path):
            return cache_path
        headers = {"User-Agent": self.user_agent, "Accept": "application/xml"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        params = {
            "bbox": f"{bbox.min_lon},{bbox.min_lat},{bbox.max_lon},{bbox.max_lat}"
        }
        try:
            with httpx.Client(timeout=60.0) as client:
                response = client.get(self.api_base_url, params=params, headers=headers)
                if response.status_code == 200 and self._valid_xml(response.content):
                    # A unique sibling temporary file prevents concurrent readers
                    # from seeing a partially downloaded or written XML document.
                    temporary_path = None
                    try:
                        with tempfile.NamedTemporaryFile(
                            dir=self.cache_dir, prefix=filename + ".", delete=False
                        ) as temporary:
                            temporary_path = Path(temporary.name)
                            temporary.write(response.content)
                            temporary.flush()
                            os.fsync(temporary.fileno())
                        temporary_path.replace(cache_path)
                    finally:
                        if temporary_path is not None:
                            temporary_path.unlink(missing_ok=True)
                    return cache_path
                logger.warning(
                    "Live OSM refresh returned HTTP %s or invalid XML; retaining offline data.",
                    response.status_code,
                )
        except (httpx.HTTPError, OSError):
            # Exceptions can contain URL query credentials; keep them out of logs.
            logger.warning("Live OSM refresh failed; retaining offline data.")
        if self._valid_file(cache_path):
            return cache_path
        # Startup's live_ prefix identifies refreshed versions of bundled files.
        raw_name = filename.removeprefix("live_")
        raw_fallback = Path(__file__).resolve().parents[2] / "data" / "raw" / raw_name
        if self._valid_file(raw_fallback):
            return raw_fallback
        raise RuntimeError(
            "Failed to fetch valid OSM map data and no valid fallback cache is available."
        )
