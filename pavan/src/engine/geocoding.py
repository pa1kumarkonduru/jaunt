"""Geocoding Service: provides address search and reverse geocoding via configured API (Nominatim)."""

from __future__ import annotations

import logging
import math
import threading
import time
from collections import OrderedDict
from typing import Any
from urllib.parse import urlsplit

import httpx

from src.common.config import settings
from src.common.constants import BROOKLYN_BRIDGE_BBOX, HIGHLINE_BBOX

logger = logging.getLogger(__name__)
_NOMINATIM_LOCK = threading.Lock()
_NOMINATIM_LAST_REQUEST: float | None = None


class GeocodingUnavailableError(Exception):
    """An explicit remote address search could not return a valid response."""


class GeocodingService:
    """
    Handles address geocoding and reverse geocoding.
    Follows Single Responsibility Principle (SRP).
    Endpoints and User-Agent are loaded strictly from settings (no hardcoded URLs).
    """

    def __init__(
        self,
        search_url: str | None = None,
        reverse_url: str | None = None,
        user_agent: str | None = None,
    ) -> None:
        self.search_url = search_url or settings.geocoding_api_url
        self.reverse_url = reverse_url or settings.reverse_geocoding_api_url
        self.user_agent = user_agent or settings.user_agent
        self._search_cache: OrderedDict[
            tuple[str, int], tuple[float, list[dict[str, Any]]]
        ] = OrderedDict()
        self._search_lock = threading.Lock()

    @staticmethod
    def _get(
        url: str, params: dict[str, Any], headers: dict[str, str]
    ) -> httpx.Response:
        """Serialize public Nominatim requests at no more than one per second."""
        global _NOMINATIM_LAST_REQUEST

        def request() -> httpx.Response:
            with httpx.Client(timeout=10.0) as client:
                return client.get(url, params=params, headers=headers)

        if urlsplit(url).hostname != "nominatim.openstreetmap.org":
            return request()
        with _NOMINATIM_LOCK:
            now = time.monotonic()
            if _NOMINATIM_LAST_REQUEST is not None:
                remaining = 1.0 - (now - _NOMINATIM_LAST_REQUEST)
                if remaining > 0:
                    time.sleep(remaining)
            _NOMINATIM_LAST_REQUEST = time.monotonic()
            return request()

    def search(self, query: str, limit: int = 5) -> list[dict[str, Any]]:
        """
        Search for addresses or landmarks matching the query string.
        Returns a list of dicts with display_name, lat, lon.
        """
        if not query or len(query.strip()) < 2:
            return []
        limit = max(1, min(limit, 10))
        cache_key = (query.strip().casefold(), limit)
        with self._search_lock:
            cached = self._search_cache.get(cache_key)
            if cached and time.monotonic() - cached[0] < 300.0:
                self._search_cache.move_to_end(cache_key)
                return [dict(item) for item in cached[1]]
            results = self._search_remote(query, limit)
            self._search_cache[cache_key] = (
                time.monotonic(),
                [dict(item) for item in results],
            )
            self._search_cache.move_to_end(cache_key)
            while len(self._search_cache) > 128:
                self._search_cache.popitem(last=False)
            return results

    def _search_remote(self, query: str, limit: int) -> list[dict[str, Any]]:
        headers = {
            "User-Agent": self.user_agent,
            "Accept": "application/json",
        }
        params = {
            "q": query.strip(),
            "format": "json",
            "limit": max(1, min(limit, 10)),
            "addressdetails": 1,
            "accept-language": "en",
            "viewbox": ",".join(
                str(value)
                for value in (
                    min(HIGHLINE_BBOX.min_lon, BROOKLYN_BRIDGE_BBOX.min_lon),
                    max(HIGHLINE_BBOX.max_lat, BROOKLYN_BRIDGE_BBOX.max_lat),
                    max(HIGHLINE_BBOX.max_lon, BROOKLYN_BRIDGE_BBOX.max_lon),
                    min(HIGHLINE_BBOX.min_lat, BROOKLYN_BRIDGE_BBOX.min_lat),
                )
            ),
            "bounded": 0,
        }

        try:
            resp = self._get(self.search_url, params=params, headers=headers)
            if resp.status_code == 200:
                data = resp.json()
                if not isinstance(data, list):
                    raise GeocodingUnavailableError(
                        "Address search returned an invalid response."
                    )
                results = []
                for item in data:
                    if not isinstance(item, dict):
                        continue
                    try:
                        lat, lon = float(item["lat"]), float(item["lon"])
                    except (KeyError, TypeError, ValueError, OverflowError):
                        continue
                    if not (
                        math.isfinite(lat)
                        and math.isfinite(lon)
                        and -90 <= lat <= 90
                        and -180 <= lon <= 180
                    ):
                        continue
                    results.append(
                        {
                            "display_name": str(item.get("display_name", "")),
                            "lat": lat,
                            "lon": lon,
                            "type": str(item.get("type", "location")),
                        }
                    )
                if data and not results:
                    raise GeocodingUnavailableError(
                        "Address search returned no valid locations."
                    )
                return results[: max(1, min(limit, 10))]
            else:
                logger.warning("Geocoding service returned HTTP %s.", resp.status_code)
                raise GeocodingUnavailableError(
                    "Online address search is unavailable. Try a local suggestion or select a point on the map."
                )
        except (httpx.HTTPError, ValueError):
            logger.error("Geocoding service was unavailable or returned invalid JSON.")
            raise GeocodingUnavailableError(
                "Online address search is unavailable. Try a local suggestion or select a point on the map."
            ) from None

    def reverse(self, lat: float, lon: float) -> str:
        """
        Reverse geocodes coordinates to a human-readable address.
        """
        if not (
            math.isfinite(lat)
            and math.isfinite(lon)
            and -90 <= lat <= 90
            and -180 <= lon <= 180
        ):
            raise ValueError(
                "Reverse geocoding requires valid finite latitude and longitude."
            )
        headers = {
            "User-Agent": self.user_agent,
            "Accept": "application/json",
        }
        params = {
            "lat": lat,
            "lon": lon,
            "format": "json",
        }

        try:
            resp = self._get(self.reverse_url, params=params, headers=headers)
            if resp.status_code == 200:
                data = resp.json()
                if isinstance(data, dict) and isinstance(data.get("display_name"), str):
                    return data["display_name"]
        except (httpx.HTTPError, ValueError):
            logger.warning(
                "Reverse geocoding service was unavailable or returned invalid JSON."
            )

        return f"{lat:.5f}, {lon:.5f}"
