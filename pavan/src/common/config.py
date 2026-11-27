"""Application configuration managed via Pydantic Settings and .env file."""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized application settings. No APIs or endpoints are hardcoded in application logic."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Server Configuration
    host: str = Field(default="0.0.0.0", alias="HOST")
    port: int = Field(default=8000, alias="PORT")
    environment: str = Field(default="development", alias="ENVIRONMENT")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    # OpenRouteService (ORS) API Configuration (Configurable via ENV)
    ors_base_url: str = Field(
        default="https://api.openrouteservice.org/v2/directions/foot-walking",
        alias="ORS_BASE_URL",
        description="OpenRouteService foot-walking directions endpoint",
    )
    ors_api_key: str = Field(
        default="",
        alias="ORS_API_KEY",
        description="API Key for OpenRouteService (api.openrouteservice.org)",
    )

    # OpenStreetMap Foot Routing Service (Configurable via ENV - Zero API key required)
    osm_routing_api_url: str = Field(
        default="https://routing.openstreetmap.de/routed-foot/route/v1/walking",
        alias="OSM_ROUTING_API_URL",
        description="Public OpenStreetMap pedestrian routing endpoint (zero API key required)",
    )

    # Nominatim Geocoding API Configuration (Configurable via ENV - Zero API key required)
    geocoding_api_url: str = Field(
        default="https://nominatim.openstreetmap.org/search",
        alias="GEOCODING_API_URL",
        description="Nominatim geocoding search endpoint for address/place lookup",
    )
    reverse_geocoding_api_url: str = Field(
        default="https://nominatim.openstreetmap.org/reverse",
        alias="REVERSE_GEOCODING_API_URL",
        description="Nominatim reverse geocoding endpoint for coordinate lookup",
    )

    # OpenStreetMap API Endpoints (Configurable via ENV)
    # NOTE: Official OpenStreetMap 0.6 API and public Overpass endpoints do NOT require an API key.
    osm_api_base_url: str = Field(
        default="https://api.openstreetmap.org/api/0.6/map",
        alias="OSM_API_BASE_URL",
        description="Official OpenStreetMap 0.6 Map Data API",
    )
    overpass_api_url: str = Field(
        default="https://overpass-api.de/api/interpreter",
        alias="OVERPASS_API_URL",
        description="Overpass API endpoint fallback",
    )
    osm_api_key: str = Field(
        default="",
        alias="OSM_API_KEY",
        description="Optional API key for commercial/managed OSM proxy providers (e.g., Geoapify, Mapbox, Stadia)",
    )
    user_agent: str = Field(
        default="JauntPedestrianNavigation/1.0",
        alias="USER_AGENT",
        description="User-Agent required by OpenStreetMap API usage policies",
    )

    # Live OSM Data Fetching vs Fallback Cache
    enable_live_osm_fetch: bool = Field(
        default=False,
        alias="ENABLE_LIVE_OSM_FETCH",
        description="Whether to refresh OSM data over the network on startup; bundled extracts are the offline default",
    )
    cache_dir: str = Field(
        default="data/cache",
        alias="CACHE_DIR",
        description="Directory for caching downloaded live extracts",
    )

    # Web UI Tile Layer Endpoints (Configurable via ENV)
    map_tile_url: str = Field(
        default="https://tile.openstreetmap.org/{z}/{x}/{y}.png",
        alias="MAP_TILE_URL",
        description="Default OpenStreetMap standard tile layer (free, no API key required)",
    )
    map_tile_attribution: str = Field(
        default='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
        alias="MAP_TILE_ATTRIBUTION",
    )
    map_dark_tile_url: str = Field(
        default="https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}",
        alias="MAP_DARK_TILE_URL",
        description="Dark Canvas basemap (free, no watermark, no API key required)",
    )
    map_dark_tile_attribution: str = Field(
        default="Tiles &copy; Esri &mdash; Esri, DeLorme, NAVTEQ",
        alias="MAP_DARK_TILE_ATTRIBUTION",
    )

    # Corridor Bounding Boxes (min_lat, min_lon, max_lat, max_lon)
    highline_bbox_str: str = Field(
        default="40.7350,-74.0150,40.7580,-73.9980",
        alias="HIGHLINE_BBOX",
    )
    brooklyn_bridge_bbox_str: str = Field(
        default="40.7000,-74.0060,40.7140,-73.9890",
        alias="BROOKLYN_BRIDGE_BBOX",
    )


# Global singleton settings instance
settings = Settings()
