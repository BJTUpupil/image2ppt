from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator

from image2ppt.types import FitMode, SlideSize


DEFAULT_SLIDE_WIDTH = 1600
DEFAULT_SLIDE_HEIGHT = 900
DEFAULT_DIFF_THRESHOLD = 3.0
DEFAULT_MAX_REPAIR_ITERATIONS = 2


class ConfigModel(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class RepairPolicy(ConfigModel):
    max_iterations: int = Field(default=DEFAULT_MAX_REPAIR_ITERATIONS, ge=0, le=20)
    diff_threshold: float = Field(default=DEFAULT_DIFF_THRESHOLD, ge=0.0)


class PipelineSettings(ConfigModel):
    target_size: SlideSize | None = None
    fit: FitMode = FitMode.STRETCH
    repair: RepairPolicy = Field(default_factory=RepairPolicy)

    @field_validator("fit", mode="before")
    @classmethod
    def normalize_fit(cls, value: str | FitMode) -> FitMode:
        return FitMode(value)


def default_slide_size() -> SlideSize:
    return SlideSize(width=DEFAULT_SLIDE_WIDTH, height=DEFAULT_SLIDE_HEIGHT)


def parse_slide_size(value: str | None) -> SlideSize | None:
    if value is None or value == "":
        return None
    cleaned = value.lower().replace("*", "x")
    parts = cleaned.split("x")
    if len(parts) != 2:
        raise ValueError("target size must look like WIDTHxHEIGHT, for example 1600x900")
    width = int(parts[0])
    height = int(parts[1])
    return SlideSize(width=width, height=height)
