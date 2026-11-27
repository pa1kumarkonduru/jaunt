from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field, field_validator

class Observation(BaseModel):
    id: str
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    timestamp: datetime | None = None
    accuracy_m: float | None = Field(default=None, gt=0, le=10000)
    heading: float | None = Field(default=None, ge=0, lt=360)

class RoutePoint(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)

class MatchRequest(BaseModel):
    region: str = "manhattan"
    # Default is nearest: real AMK annotated eval shows baseline HMM does not improve route distance.
    algorithm: Literal["nearest", "hmm", "hmm_uncertain"] = "nearest"
    observations: list[Observation] = Field(min_length=1, max_length=10000)
    intended_route: list[RoutePoint] | None = None

    @field_validator("observations")
    @classmethod
    def unique_ids(cls, values):
        if len({v.id for v in values}) != len(values): raise ValueError("observation ids must be unique")
        dated=[v for v in values if v.timestamp]
        if dated and len(dated)==len(values): return sorted(values,key=lambda v:v.timestamp)
        return values

class CoverageRequest(BaseModel):
    region: str
    observations: list[Observation] = Field(min_length=1, max_length=10000)

class EvaluationRequest(MatchRequest):
    reference_points: list[RoutePoint] = Field(min_length=1)
