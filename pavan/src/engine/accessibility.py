"""Conservative filtering from explicit mapped mobility restrictions.

Step-free filtering is not an accessibility certification: widths, surfaces,
slopes, operating lifts, and temporary closures need independent validation.
"""

from __future__ import annotations

from typing import Any


def is_stair_edge(data: dict[str, Any]) -> bool:
    """Identify stair movement without interpreting layer renumbering as stairs."""
    return bool(
        data.get("is_steps")
        or data.get("highway") == "steps"
        or (
            data.get("is_vertical_transition")
            and not data.get("is_ramp")
            and not data.get("is_elevator")
            and not data.get("is_structure_continuity")
        )
    )


def is_step_free_edge(data: dict[str, Any]) -> bool:
    """Reject stairs and explicit wheelchair=no; missing tags remain unknown."""
    tags = data.get("tags", {})
    return (
        not is_stair_edge(data)
        and data.get("wheelchair", tags.get("wheelchair")) != "no"
    )


def is_step_free_node(data: dict[str, Any]) -> bool:
    """Honor node-only restrictions, excluding attributes inherited from a way."""
    tags = data.get("osm_node_tags", data.get("tags", {}))
    return data.get("wheelchair", tags.get("wheelchair")) != "no"
