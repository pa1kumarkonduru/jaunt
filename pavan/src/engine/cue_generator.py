"""Cue Generator: generates natural-language 3D pedestrian navigation cues."""

from __future__ import annotations

import logging
from typing import Any

from src.common.geo import bearing_to_turn_instruction, calculate_bearing
from src.common.types import (
    Coordinate,
    CueType,
    NavigationCue,
    RouteSegment,
    SegmentType,
)
from src.engine.interfaces import ICueGenerator, NodeKey

logger = logging.getLogger(__name__)


class CueGenerator(ICueGenerator):
    """
    Transforms route geometry, vertical transitions, and segment classifications
    into natural-language audio navigation instructions.
    """

    def generate_cues(
        self,
        node_path: list[NodeKey],
        coordinates: list[Coordinate],
        segments: list[RouteSegment],
        edge_data_list: list[dict[str, Any]],
    ) -> list[NavigationCue]:
        """Generate chronological list of turn-by-turn and vertical navigation cues."""
        if not coordinates:
            return []
        if len(coordinates) == 1:
            return [
                NavigationCue(
                    instruction="You have arrived at your destination.",
                    cue_type=CueType.ARRIVE,
                    distance_to_next=0.0,
                    location=coordinates[0],
                )
            ]

        cues: list[NavigationCue] = []

        # 1. Departure Cue
        first_seg = segments[0] if segments else None
        first_bearing = calculate_bearing(coordinates[0], coordinates[1])
        cardinal = self._bearing_to_cardinal(first_bearing)
        start_name = first_seg.name if first_seg and first_seg.name else "path"

        if first_seg and first_seg.type == SegmentType.ELEVATED_PATH:
            dep_instruction = (
                f"Head {cardinal} along {self._structure_name(first_seg)}."
            )
            cue_type = CueType.ELEVATED_CONTINUE
        elif first_seg and first_seg.type == SegmentType.BRIDGE:
            dep_instruction = f"Head {cardinal} along {self._structure_name(first_seg)}.{self._slope_description(first_seg)}"
            cue_type = CueType.ELEVATED_CONTINUE
        else:
            dep_instruction = f"Head {cardinal} on {start_name}."
            cue_type = CueType.DEPART

        cues.append(
            NavigationCue(
                instruction=dep_instruction,
                cue_type=cue_type,
                distance_to_next=first_seg.distance if first_seg else 20.0,
                location=coordinates[0],
            )
        )

        # 2. Iterate through segments to produce semantic structural and vertical transition cues
        for i, seg in enumerate(segments):
            seg_len = seg.distance
            seg_start_coord = seg.start_coord

            # Check if this segment represents a vertical transition
            if seg.type == SegmentType.STAIRS:
                if seg.ascent > 2.0 and seg.ascent >= seg.descent:
                    ascent_ft = int(round(seg.ascent * 3.28084))
                    target = self._transition_destination(segments, i, ascending=True)
                    instruction = f"Take the stairs up to {target} at {seg.name} (climb {ascent_ft} ft / {round(seg.ascent, 1)} m)."
                    cue_type = CueType.LEVEL_CHANGE_ASCENT
                else:
                    if seg.descent > 2.0:
                        target = self._transition_destination(
                            segments, i, ascending=False
                        )
                        instruction = f"Descend the stairs at {seg.name} to {target}."
                        cue_type = CueType.LEVEL_CHANGE_DESCENT
                    else:
                        instruction = f"Continue along the stairs at {seg.name}."
                        cue_type = CueType.TURN

                cues.append(
                    NavigationCue(
                        instruction=instruction,
                        cue_type=cue_type,
                        distance_to_next=seg_len,
                        elevation_change=seg.ascent - seg.descent,
                        location=seg_start_coord,
                    )
                )

            elif seg.type == SegmentType.RAMP:
                if seg.descent > seg.ascent:
                    target = self._transition_destination(segments, i, ascending=False)
                    instruction = (
                        f"Follow the pedestrian ramp down to {target} at {seg.name}."
                    )
                    cue_type = CueType.LEVEL_CHANGE_DESCENT
                else:
                    instruction = f"Follow the pedestrian ramp at {seg.name}.{self._slope_description(seg)}"
                    cue_type = (
                        CueType.LEVEL_CHANGE_ASCENT
                        if seg.ascent > 2.0
                        else CueType.TURN
                    )
                cues.append(
                    NavigationCue(
                        instruction=instruction,
                        cue_type=cue_type,
                        distance_to_next=seg_len,
                        elevation_change=seg.ascent - seg.descent,
                        location=seg_start_coord,
                    )
                )

            elif seg.type == SegmentType.ELEVATOR:
                change = seg.ascent - seg.descent
                ascending = True if change > 0.0 else False if change < 0.0 else None
                direction = (
                    " up"
                    if ascending is True
                    else " down"
                    if ascending is False
                    else ""
                )
                target = self._transition_destination(segments, i, ascending=ascending)
                cues.append(
                    NavigationCue(
                        instruction=f"Take the elevator{direction} to {target} at {seg.name}.",
                        cue_type=(
                            CueType.LEVEL_CHANGE_ASCENT
                            if ascending is True
                            else CueType.LEVEL_CHANGE_DESCENT
                            if ascending is False
                            else CueType.TURN
                        ),
                        distance_to_next=seg_len,
                        elevation_change=seg.ascent - seg.descent,
                        location=seg_start_coord,
                    )
                )

            elif seg.type == SegmentType.STREET and seg.name.startswith("Walk from"):
                cues.append(
                    NavigationCue(
                        instruction=f"{seg.name}.",
                        cue_type=CueType.TURN,
                        distance_to_next=seg_len,
                        location=seg_start_coord,
                    )
                )

            elif seg.type == SegmentType.BRIDGE:
                if i > 0 and segments[i - 1].type != SegmentType.BRIDGE:
                    instruction = f"Continue onto {self._structure_name(seg)}.{self._slope_description(seg)}"
                    cues.append(
                        NavigationCue(
                            instruction=instruction,
                            cue_type=CueType.ELEVATED_CONTINUE,
                            distance_to_next=seg_len,
                            location=seg_start_coord,
                        )
                    )

            elif seg.type == SegmentType.ELEVATED_PATH:
                if i > 0 and segments[i - 1].type != SegmentType.ELEVATED_PATH:
                    instruction = f"Continue along {self._structure_name(seg)} above street level."
                    cues.append(
                        NavigationCue(
                            instruction=instruction,
                            cue_type=CueType.ELEVATED_CONTINUE,
                            distance_to_next=seg_len,
                            location=seg_start_coord,
                        )
                    )

            elif seg.type == SegmentType.UNDERPASS:
                instruction = f"Continue along {seg.name}, passing beneath the elevated structure."
                cues.append(
                    NavigationCue(
                        instruction=instruction,
                        cue_type=CueType.UNDERPASS,
                        distance_to_next=seg_len,
                        location=seg_start_coord,
                    )
                )

            # Turn cues at segment intersections if bearing changes significantly
            if i < len(segments) - 1:
                next_seg = segments[i + 1]
                # Compare bearings around junction
                if seg.end_coord != next_seg.start_coord:
                    continue

                b1 = calculate_bearing(seg.start_coord, seg.end_coord)
                b2 = calculate_bearing(next_seg.start_coord, next_seg.end_coord)
                turn_phrase, modifier = bearing_to_turn_instruction(b1, b2)

                if modifier not in {"straight"}:
                    turn_name = next_seg.name or next_seg.type.value.replace("-", " ")
                    instruction = f"{turn_phrase.capitalize()} onto {turn_name}."
                    cues.append(
                        NavigationCue(
                            instruction=instruction,
                            cue_type=CueType.TURN,
                            distance_to_next=next_seg.distance,
                            location=seg.end_coord,
                        )
                    )

        # 3. Final Arrival Cue
        dest_coord = coordinates[-1]
        cues.append(
            NavigationCue(
                instruction="You have arrived at your destination.",
                cue_type=CueType.ARRIVE,
                distance_to_next=0.0,
                location=dest_coord,
            )
        )

        return cues

    @staticmethod
    def _bearing_to_cardinal(bearing: float) -> str:
        """Convert compass bearing in degrees to cardinal direction string."""
        dirs = [
            "north",
            "northeast",
            "east",
            "southeast",
            "south",
            "southwest",
            "west",
            "northwest",
        ]
        idx = int((bearing + 22.5) / 45.0) % 8
        return dirs[idx]

    @staticmethod
    def _structure_name(segment: RouteSegment) -> str:
        """Use route semantics rather than assuming every bridge is in NYC."""
        name = segment.name.strip()
        if "high line" in name.lower() or "highline" in name.lower():
            return "the High Line elevated walkway"
        if "brooklyn bridge" in name.lower():
            return "the Brooklyn Bridge pedestrian promenade"
        if name.lower() not in {"", "bridge", "elevated path", "elevated-path"}:
            return name
        return (
            "the bridge promenade"
            if segment.type == SegmentType.BRIDGE
            else "the elevated walkway"
        )

    @staticmethod
    def _slope_description(segment: RouteSegment) -> str:
        if segment.ascent > 2.0 and segment.descent > 2.0:
            return " The route includes climbs and descents."
        if segment.descent > 2.0:
            return " The path descends ahead."
        if segment.ascent > 2.0:
            return " The path climbs gradually ahead."
        return ""

    @classmethod
    def _transition_destination(
        cls, segments: list[RouteSegment], index: int, ascending: bool | None
    ) -> str:
        """Name the surface after an access segment, not the one being left."""
        for segment in segments[index + 1 :]:
            if segment.type in {
                SegmentType.STAIRS,
                SegmentType.RAMP,
                SegmentType.ELEVATOR,
            }:
                continue
            if segment.type in {SegmentType.ELEVATED_PATH, SegmentType.BRIDGE}:
                return cls._structure_name(segment)
            if segment.type in {SegmentType.STREET, SegmentType.UNDERPASS}:
                return "street level"
        if ascending is None:
            return "the next level"
        return "the elevated path" if ascending else "street level"
