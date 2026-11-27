"""FastAPI dependency injection providers adhering to Dependency Inversion Principle (DIP)."""

from __future__ import annotations

import logging
import threading
from pathlib import Path

from src.common.config import settings
from src.engine.orchestrator import RoutingOrchestrator

logger = logging.getLogger(__name__)

_ORCHESTRATOR_INSTANCE: RoutingOrchestrator | None = None
_INIT_LOCK = threading.Lock()


def get_orchestrator() -> RoutingOrchestrator:
    """Thread-safe singleton dependency provider for RoutingOrchestrator."""
    global _ORCHESTRATOR_INSTANCE
    if _ORCHESTRATOR_INSTANCE is None:
        with _INIT_LOCK:
            if _ORCHESTRATOR_INSTANCE is None:
                logger.info(
                    f"Initializing RoutingOrchestrator singleton (live fetch: {settings.enable_live_osm_fetch})..."
                )
                if settings.enable_live_osm_fetch:
                    try:
                        _ORCHESTRATOR_INSTANCE = RoutingOrchestrator.from_live_osm()
                        logger.info(
                            "RoutingOrchestrator initialized successfully from live OSM map data."
                        )
                        return _ORCHESTRATOR_INSTANCE
                    except Exception as e:
                        logger.warning(
                            f"Live OSM fetch encountered issue: {e}. Falling back to cached data."
                        )

                # Fallback to local files if offline
                data_dir = Path(__file__).resolve().parents[2] / "data/raw"
                hl_file = data_dir / "high_line.osm"
                bb_file = data_dir / "brooklyn_bridge.osm"
                _ORCHESTRATOR_INSTANCE = RoutingOrchestrator.from_osm_files(
                    hl_file, bb_file
                )
                logger.info("RoutingOrchestrator singleton initialized successfully.")
    return _ORCHESTRATOR_INSTANCE
