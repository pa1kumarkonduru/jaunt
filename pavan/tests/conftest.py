"""Shared pytest fixtures adhering to DRY principles."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.api.app import app
from src.api.dependencies import get_orchestrator
from src.engine.orchestrator import RoutingOrchestrator


@pytest.fixture(scope="session")
def orchestrator() -> RoutingOrchestrator:
    """Build the same deterministic local graph used by the offline prototype."""
    return RoutingOrchestrator.from_osm_files(
        "data/raw/high_line.osm",
        "data/raw/brooklyn_bridge.osm",
    )


@pytest.fixture(scope="session")
def client(orchestrator: RoutingOrchestrator):
    """Use the bundled graph for API tests, independent of local .env settings."""
    app.dependency_overrides[get_orchestrator] = lambda: orchestrator
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_orchestrator, None)


@pytest.fixture(scope="session")
def scenarios_data() -> list[dict]:
    """Predefined benchmark scenarios fixture."""
    path = Path("data/scenarios.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)
