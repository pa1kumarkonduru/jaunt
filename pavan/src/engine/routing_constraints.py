"""Explicit route-wide surface restrictions shared by local routers."""

from __future__ import annotations

from typing import Any

from src.common.types import SegmentType
from src.engine.segment_classifier import SegmentClassifier

_CLASSIFIER = SegmentClassifier()


def _is_underpass(data: dict[str, Any]) -> bool:
    tags = data.get("tags", {})
    return bool(
        data.get("is_tunnel")
        or data.get("layer", 0) < 0
        or tags.get("tunnel", "no") not in ("no", "false", "0", "")
    )


def is_elevated_edge(data: dict[str, Any]) -> bool:
    """Identify elevated walking edges while retaining tagged underpasses."""
    if _is_underpass(data):
        return False
    return bool(
        data.get("layer", 0) > 0
        or data.get("is_bridge")
        or data.get("structure") in {"high_line", "brooklyn_bridge"}
        or _CLASSIFIER.classify_edge((0, 0), (0, 0), data)
        in {SegmentType.ELEVATED_PATH, SegmentType.BRIDGE}
    )


def is_elevated_node(data: dict[str, Any]) -> bool:
    """Prevent an explicit avoidance request from starting on an elevated deck."""
    if _is_underpass(data):
        return False
    return bool(
        data.get("layer", 0) > 0
        or data.get("surface") in {"high_line", "brooklyn_bridge"}
    )
