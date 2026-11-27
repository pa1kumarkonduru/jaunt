"""Map-matching domain services and backwards-compatible function facades."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import accumulate, groupby, pairwise
from math import exp, log
from typing import Literal, Protocol, Sequence, TypeAlias

from .config import ConfidenceSettings, MatchingSettings, settings
from .geo import metres
from .graph import Edge, Graph, same_physical_geometry
from .models import Observation

Algorithm: TypeAlias = Literal["nearest", "hmm", "hmm_uncertain"]
Coordinate: TypeAlias = tuple[float, float]


@dataclass(frozen=True, slots=True)
class Candidate:
    """A GPS observation projected onto one directed pedestrian-network edge."""

    edge: Edge
    point: Coordinate
    fraction: float
    distance: float
    emission: float


CandidateLayers: TypeAlias = list[list[Candidate]]
MatchChoices: TypeAlias = list[Candidate | None]


class CandidateProvider(Protocol):
    def build_layers(
        self, graph: Graph, observations: Sequence[Observation]
    ) -> CandidateLayers: ...


class SpatialCandidateProvider:
    """Produces a bounded, accuracy-aware candidate lattice."""

    def __init__(self, policy: MatchingSettings = settings.matching):
        self.policy = policy

    def build(self, graph: Graph, observation: Observation) -> list[Candidate]:
        accuracy = observation.accuracy_m or self.policy.default_accuracy_m
        radius = min(
            self.policy.max_candidate_radius_m,
            max(self.policy.min_candidate_radius_m, accuracy * 3),
        )
        sigma = max(self.policy.min_emission_sigma_m, accuracy)
        return [
            Candidate(
                edge,
                point,
                fraction,
                distance,
                -0.5 * (distance / sigma) ** 2 - log(sigma),
            )
            for edge, point, fraction, distance in graph.candidates(
                (observation.latitude, observation.longitude), radius
            )
        ]

    def build_layers(
        self, graph: Graph, observations: Sequence[Observation]
    ) -> CandidateLayers:
        return [self.build(graph, observation) for observation in observations]


class TransitionScorer:
    """Scores directed-network continuity between two candidate states."""

    def __init__(self, policy: MatchingSettings = settings.matching):
        self.policy = policy

    def network_distance(self, graph: Graph, start: Candidate, end: Candidate) -> float:
        if start.edge.id == end.edge.id:
            return (
                (end.fraction - start.fraction) * start.edge.length
                if end.fraction >= start.fraction
                else float("inf")
            )
        return (
            (1 - start.fraction) * start.edge.length
            + graph.shortest(start.edge.v, end.edge.u)
            + end.fraction * end.edge.length
        )

    def score(
        self,
        graph: Graph,
        start: Candidate,
        end: Candidate,
        start_observation: Observation,
        end_observation: Observation,
    ) -> float:
        observed = metres(
            (start_observation.latitude, start_observation.longitude),
            (end_observation.latitude, end_observation.longitude),
        )
        network = self.network_distance(graph, start, end)
        if network == float("inf"):
            return self.policy.disconnected_transition_score
        seconds = (
            (end_observation.timestamp - start_observation.timestamp).total_seconds()
            if start_observation.timestamp and end_observation.timestamp
            else self.policy.fallback_interval_seconds
        )
        speed = network / max(1, seconds)
        return (
            -abs(network - observed) / self.policy.route_mismatch_scale_m
            - max(0, speed - self.policy.plausible_walk_speed_mps)
            * self.policy.excessive_speed_penalty
        )


class PathSelector(Protocol):
    def select(
        self, graph: Graph, observations: Sequence[Observation], layers: CandidateLayers
    ) -> MatchChoices: ...


class NearestPathSelector:
    def select(
        self, graph: Graph, observations: Sequence[Observation], layers: CandidateLayers
    ) -> MatchChoices:
        return [
            min(layer, key=lambda candidate: candidate.distance) if layer else None
            for layer in layers
        ]


class ViterbiPathSelector:
    """Forced-match Viterbi over the candidate lattice."""

    def __init__(self, transitions: TransitionScorer):
        self.transitions = transitions

    def select(
        self, graph: Graph, observations: Sequence[Observation], layers: CandidateLayers
    ) -> MatchChoices:
        scores: list[list[float]] = []
        back_pointers: list[list[int | None]] = []
        for index, layer in enumerate(layers):
            if not layer:
                scores.append([])
                back_pointers.append([])
                continue
            row: list[float] = []
            pointers: list[int | None] = []
            for candidate in layer:
                if index == 0 or not scores[index - 1]:
                    row.append(candidate.emission)
                    pointers.append(None)
                    continue
                values = [
                    scores[index - 1][previous_index]
                    + self.transitions.score(
                        graph,
                        previous,
                        candidate,
                        observations[index - 1],
                        observations[index],
                    )
                    for previous_index, previous in enumerate(layers[index - 1])
                ]
                best = max(range(len(values)), key=values.__getitem__)
                row.append(candidate.emission + values[best])
                pointers.append(best)
            scores.append(row)
            back_pointers.append(pointers)
        return self._backtrack(layers, scores, back_pointers)

    @staticmethod
    def _backtrack(
        layers: CandidateLayers,
        scores: list[list[float]],
        back_pointers: list[list[int | None]],
    ) -> MatchChoices:
        output: MatchChoices = [None] * len(layers)
        last: int | None = None
        for index in range(len(layers) - 1, -1, -1):
            if not scores[index]:
                last = None
                continue
            if last is None:
                last = max(range(len(scores[index])), key=scores[index].__getitem__)
            output[index] = layers[index][last]
            last = back_pointers[index][last]
        return output


class UncertainViterbiPathSelector:
    """Viterbi selector with an explicit unmatched state."""

    def __init__(
        self,
        transitions: TransitionScorer,
        policy: MatchingSettings = settings.matching,
    ):
        self.transitions = transitions
        self.policy = policy

    def select(
        self, graph: Graph, observations: Sequence[Observation], layers: CandidateLayers
    ) -> MatchChoices:
        scores: list[list[float]] = []
        back_pointers: list[list[int | None]] = []
        for index, layer in enumerate(layers):
            states: list[Candidate | None] = [*layer, None]
            row: list[float] = []
            pointers: list[int | None] = []
            for state in states:
                emission = (
                    self.policy.unmatched_emission_score
                    if state is None
                    else state.emission
                )
                if index == 0:
                    row.append(emission)
                    pointers.append(None)
                    continue
                previous_states: list[Candidate | None] = [*layers[index - 1], None]
                values = [
                    scores[index - 1][previous_index]
                    + self._transition(
                        graph,
                        previous,
                        state,
                        observations[index - 1],
                        observations[index],
                    )
                    for previous_index, previous in enumerate(previous_states)
                ]
                best = max(range(len(values)), key=values.__getitem__)
                row.append(emission + values[best])
                pointers.append(best)
            scores.append(row)
            back_pointers.append(pointers)
        output: MatchChoices = [None] * len(layers)
        if not scores:
            return output
        last = max(range(len(scores[-1])), key=scores[-1].__getitem__)
        for index in range(len(layers) - 1, -1, -1):
            output[index] = ([*layers[index], None])[last]
            last = back_pointers[index][last] if index else 0
        return output

    def _transition(
        self,
        graph: Graph,
        previous: Candidate | None,
        current: Candidate | None,
        previous_observation: Observation,
        observation: Observation,
    ) -> float:
        if previous is None and current is None:
            return self.policy.unmatched_stay_transition_score
        if previous is None or current is None:
            return self.policy.matched_unmatched_transition_score
        return self.transitions.score(
            graph, previous, current, previous_observation, observation
        )


class MatchingService:
    """Coordinates candidate creation and interchangeable selection strategies."""

    def __init__(
        self,
        candidates: CandidateProvider | None = None,
        transitions: TransitionScorer | None = None,
    ):
        self.candidates = candidates or SpatialCandidateProvider()
        self.transitions = transitions or TransitionScorer()
        self.selectors: dict[Algorithm, PathSelector] = {
            "nearest": NearestPathSelector(),
            "hmm": ViterbiPathSelector(self.transitions),
            "hmm_uncertain": UncertainViterbiPathSelector(
                self.transitions, self.transitions.policy
            ),
        }

    def match(
        self, graph: Graph, observations: Sequence[Observation], algorithm: Algorithm
    ) -> tuple[MatchChoices, CandidateLayers]:
        layers = self.candidates.build_layers(graph, observations)
        return self.selectors[algorithm].select(graph, observations, layers), layers


class ConfidenceEvaluator:
    """Explains heuristic confidence independently of path selection."""

    def __init__(self, policy: ConfidenceSettings = settings.confidence):
        self.policy = policy

    def evaluate(
        self,
        candidate: Candidate | None,
        layer: list[Candidate],
        previous_exists: bool,
        transition_quality: float | None = None,
    ) -> tuple[str, float, list[str]]:
        if candidate is None:
            reason = (
                "nearby candidates exist, but evidence was insufficient for a reliable match"
                if layer
                else "no candidate edge within accuracy-aware radius"
            )
            return "UNMATCHED", 0.0, [reason]
        ambiguity = (
            layer[1].distance - candidate.distance
            if len(layer) > 1
            else self.policy.default_ambiguity_m
        )
        score = (
            self.policy.distance_weight
            * exp(-candidate.distance / self.policy.distance_decay_m)
            + self.policy.ambiguity_weight
            * min(1, ambiguity / self.policy.distance_decay_m)
            + self.policy.continuity_weight * previous_exists
        )
        reasons: list[str] = []
        if ambiguity < self.policy.ambiguous_candidate_gap_m:
            score -= self.policy.ambiguity_penalty
            reasons.append("competing candidates are geometrically ambiguous")
        if (
            len(layer) > 1
            and ambiguity < self.policy.parallel_edge_gap_m
            and not same_physical_geometry(layer[0].edge, layer[1].edge)
        ):
            score -= self.policy.parallel_edge_penalty
            reasons.append("parallel-edge ambiguity between distinct physical edges")
        if (
            transition_quality is not None
            and transition_quality < self.policy.inconsistent_transition_threshold
        ):
            score -= self.policy.inconsistent_transition_penalty
            reasons.append("network transition is inconsistent with observed movement")
        score = max(0, min(1, score))
        level = (
            "HIGH"
            if score >= self.policy.high_threshold
            else "MEDIUM" if score >= self.policy.medium_threshold else "LOW"
        )
        if level != "HIGH" and not reasons:
            reasons.append("candidate offset or limited separation")
        return level, round(score, 3), reasons


class RouteReconstructor:
    """Rebuild directed route segments from snapped points and source OSM geometry."""

    def reconstruct(
        self,
        graph: Graph,
        choices: Sequence[Candidate | None],
        gap_flags: Sequence[bool] | None = None,
    ) -> list[list[list[float]]]:
        segments = []
        for index, (start, end) in enumerate(pairwise(choices), start=1):
            if (
                start is None
                or end is None
                or (gap_flags is not None and gap_flags[index])
            ):
                continue
            points = self._transition_points(graph, start, end)
            coordinates = [
                [longitude, latitude] for (latitude, longitude), _ in groupby(points)
            ]
            if len(coordinates) >= 2:
                segments.append(coordinates)
        return segments

    @staticmethod
    def _transition_points(
        graph: Graph, start: Candidate, end: Candidate
    ) -> list[Coordinate]:
        if start.edge.id == end.edge.id:
            if start.fraction > end.fraction:
                return []
            return [
                start.point,
                *_interior_vertices(start.edge, start.fraction, end.fraction),
                end.point,
            ]

        middle = graph.path_coordinates(start.edge.v, end.edge.u)
        if middle is None:
            return []
        return [
            start.point,
            *_interior_vertices(start.edge, start.fraction, 1),
            start.edge.b,
            *middle,
            end.edge.a,
            *_interior_vertices(end.edge, 0, end.fraction),
            end.point,
        ]


def _interior_vertices(
    edge: Edge, start_fraction: float, end_fraction: float
) -> list[Coordinate]:
    """Select the source vertices strictly between two snapped positions."""
    if len(edge.geometry) <= 2 or start_fraction >= end_fraction:
        return []
    distances = list(
        accumulate((metres(a, b) for a, b in pairwise(edge.geometry)), initial=0.0)
    )
    length = distances[-1]
    if length == 0:
        return []
    return [
        point
        for point, distance in zip(edge.geometry[1:-1], distances[1:-1])
        if start_fraction < distance / length < end_fraction
    ]


_service = MatchingService()
_confidence = ConfidenceEvaluator()
_reconstructor = RouteReconstructor()


# Compatibility facades keep existing API, evaluation, and integration callers stable.
def build_candidates(graph: Graph, observation: Observation) -> list[Candidate]:
    return _service.candidates.build_layers(graph, [observation])[0]


def network_distance(graph: Graph, start: Candidate, end: Candidate) -> float:
    return _service.transitions.network_distance(graph, start, end)


def transition(
    graph: Graph,
    start: Candidate,
    end: Candidate,
    start_observation: Observation,
    end_observation: Observation,
) -> float:
    return _service.transitions.score(
        graph, start, end, start_observation, end_observation
    )


def match(
    graph: Graph, observations: Sequence[Observation], algorithm: Algorithm
) -> tuple[MatchChoices, CandidateLayers]:
    return _service.match(graph, observations, algorithm)


def reconstruct(
    graph: Graph,
    choices: Sequence[Candidate | None],
    gap_flags: Sequence[bool] | None = None,
) -> list[list[list[float]]]:
    return _reconstructor.reconstruct(graph, choices, gap_flags)


def confidence(
    candidate: Candidate | None,
    layer: list[Candidate],
    previous_exists: bool,
    transition_quality: float | None = None,
) -> tuple[str, float, list[str]]:
    return _confidence.evaluate(candidate, layer, previous_exists, transition_quality)
