"""Centralised, typed runtime policy for the JAUNT application.

Environment variables are deliberately limited to deployment concerns. Algorithm
and API policy live here so they are reviewable, versioned, and injected into
the services that use them instead of being scattered as magic numbers.
"""

from dataclasses import dataclass, field
from pathlib import Path
import os


@dataclass(frozen=True)
class ApiSettings:
    prefix: str = "/api"
    health_path: str = "/health"
    cors_origins: tuple[str, ...] = ("http://localhost:5173",)
    title: str = "JAUNT pedestrian map matching"
    version: str = "0.2.0"


@dataclass(frozen=True)
class MatchingSettings:
    min_candidate_radius_m: float = 25.0
    max_candidate_radius_m: float = 120.0
    default_accuracy_m: float = 15.0
    min_emission_sigma_m: float = 5.0
    max_candidates_per_observation: int = 8
    route_mismatch_scale_m: float = 25.0
    plausible_walk_speed_mps: float = 3.2
    excessive_speed_penalty: float = 4.0
    fallback_interval_seconds: float = 10.0
    disconnected_transition_score: float = -1e9
    unmatched_emission_score: float = -4.5
    unmatched_stay_transition_score: float = -1.5
    matched_unmatched_transition_score: float = -3.5


@dataclass(frozen=True)
class ConfidenceSettings:
    distance_weight: float = 0.45
    ambiguity_weight: float = 0.30
    continuity_weight: float = 0.10
    distance_decay_m: float = 20.0
    default_ambiguity_m: float = 40.0
    ambiguous_candidate_gap_m: float = 3.0
    parallel_edge_gap_m: float = 8.0
    ambiguity_penalty: float = 0.20
    parallel_edge_penalty: float = 0.15
    inconsistent_transition_threshold: float = -4.0
    inconsistent_transition_penalty: float = 0.25
    medium_threshold: float = 0.45
    high_threshold: float = 0.75


@dataclass(frozen=True)
class ProgressSettings:
    min_route_points: int = 2
    projection_rounding_decimals: int = 1
    jitter_hysteresis_m: float = 4.0
    backtrack_threshold_m: float = 12.0
    off_route_threshold_m: float = 30.0


@dataclass(frozen=True)
class ResponseSettings:
    observation_gap_seconds: float = 90.0
    coordinate_precision: int = 2
    score_precision: int = 3
    processing_precision: int = 2
    no_route_reason: str = "No intended route supplied"
    confidence_note: str = (
        "Heuristic score; it is not a calibrated probability of correctness."
    )


@dataclass(frozen=True)
class EvaluationSettings:
    reference_densify_step_m: float = 8.0


@dataclass(frozen=True)
class UploadSettings:
    max_bytes: int = 5 * 1024 * 1024
    allowed_extensions: tuple[str, ...] = ("csv", "gpx")


@dataclass(frozen=True)
class Settings:
    """Application settings resolved once during process start-up."""

    data_dir: Path
    default_algorithm: str = "nearest"
    default_region: str = "manhattan"
    regions: tuple[str, ...] = ("manhattan", "singapore-cbd", "singapore-amk")
    algorithms: tuple[str, ...] = ("nearest", "hmm", "hmm_uncertain")
    api: ApiSettings = field(default_factory=ApiSettings)
    matching: MatchingSettings = field(default_factory=MatchingSettings)
    confidence: ConfidenceSettings = field(default_factory=ConfidenceSettings)
    progress: ProgressSettings = field(default_factory=ProgressSettings)
    response: ResponseSettings = field(default_factory=ResponseSettings)
    evaluation: EvaluationSettings = field(default_factory=EvaluationSettings)
    uploads: UploadSettings = field(default_factory=UploadSettings)

    # Compatibility properties for callers during the configuration migration.
    @property
    def max_upload_bytes(self) -> int:
        return self.uploads.max_bytes

    @property
    def cors_origins(self) -> tuple[str, ...]:
        return self.api.cors_origins

    @property
    def api_title(self) -> str:
        return self.api.title

    @property
    def api_version(self) -> str:
        return self.api.version


def load_settings() -> Settings:
    configured_data_dir = os.environ.get("JAUNT_DATA_DIR")
    data_dir = (
        Path(configured_data_dir)
        if configured_data_dir
        else Path(__file__).resolve().parent.parent.parent / "data"
    )
    return Settings(data_dir=data_dir)


settings = load_settings()
