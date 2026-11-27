"""Transforms domain matching output into the stable HTTP response contract."""

from dataclasses import dataclass
from typing import Sequence

from .config import ConfidenceSettings, ResponseSettings, settings
from .graph import Graph
from .matcher import CandidateLayers, MatchChoices, confidence, reconstruct, transition
from .models import MatchRequest, Observation
from .progress import estimate


@dataclass(frozen=True)
class MatchResultAssembler:
    """Keeps HTTP serialization outside the matching algorithm and API router."""

    policy: ResponseSettings = settings.response
    confidence_policy: ConfidenceSettings = settings.confidence

    def build(
        self,
        graph: Graph,
        request: MatchRequest,
        choices: MatchChoices,
        layers: CandidateLayers,
        processing_ms: float,
    ) -> dict:
        matches, gaps = self._per_observation_matches(
            graph, request.observations, choices, layers
        )
        valid_scores = [
            item["confidence_score"] for item in matches if item["status"] == "MATCHED"
        ]
        overall_confidence = (
            sum(valid_scores) / len(valid_scores) if valid_scores else 0
        )
        route = (
            [(point.latitude, point.longitude) for point in request.intended_route]
            if request.intended_route
            else None
        )
        return {
            "algorithm": request.algorithm,
            "observations": [
                observation.model_dump(mode="json")
                for observation in request.observations
            ],
            "matches": matches,
            "matched_geojson": {
                "type": "Feature",
                "properties": {"segmented": True},
                "geometry": {
                    "type": "MultiLineString",
                    "coordinates": reconstruct(graph, choices, gap_flags=gaps),
                },
            },
            "overall_confidence": round(
                overall_confidence, self.policy.score_precision
            ),
            "confidence_note": self.policy.confidence_note,
            "overall_classification": self._classification(
                overall_confidence, bool(valid_scores)
            ),
            "route_progress": (
                estimate(
                    route,
                    [choice.point if choice else None for choice in choices],
                    gaps,
                )
                if route
                else {"status": "UNAVAILABLE", "reason": self.policy.no_route_reason}
            ),
            "processing_ms": round(processing_ms, self.policy.processing_precision),
        }

    def _per_observation_matches(
        self,
        graph: Graph,
        observations: Sequence[Observation],
        choices: MatchChoices,
        layers: CandidateLayers,
    ) -> tuple[list[dict], list[bool]]:
        matches = []
        gaps = []
        for index, (observation, choice, layer) in enumerate(
            zip(observations, choices, layers)
        ):
            gap = self._has_gap(observations, index)
            previous = choices[index - 1] if index and not gap else None
            transition_quality = (
                transition(
                    graph, previous, choice, observations[index - 1], observation
                )
                if previous and choice
                else None
            )
            level, score, reasons = confidence(
                choice, layer, previous is not None, transition_quality
            )
            item = {
                "id": observation.id,
                "status": "MATCHED" if choice else "UNMATCHED",
                "confidence": level,
                "confidence_score": score,
                "reasons": reasons,
            }
            if choice:
                item |= {
                    "edge_id": choice.edge.id,
                    "latitude": choice.point[0],
                    "longitude": choice.point[1],
                    "offset_m": round(
                        choice.distance, self.policy.coordinate_precision
                    ),
                    "gap_before": gap,
                }
            matches.append(item)
            gaps.append(gap or not choice)
        return matches, gaps

    def _has_gap(self, observations: Sequence[Observation], index: int) -> bool:
        if index == 0:
            return False
        current, previous = observations[index], observations[index - 1]
        return bool(
            current.timestamp
            and previous.timestamp
            and (current.timestamp - previous.timestamp).total_seconds()
            > self.policy.observation_gap_seconds
        )

    def _classification(self, score: float, has_matches: bool) -> str:
        if not has_matches:
            return "UNMATCHED"
        if score >= self.confidence_policy.high_threshold:
            return "HIGH"
        if score >= self.confidence_policy.medium_threshold:
            return "MEDIUM"
        return "LOW"
