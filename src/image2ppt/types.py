from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True, validate_assignment=True)


class FitMode(StrEnum):
    STRETCH = "stretch"
    CONTAIN = "contain"
    COVER = "cover"


class TextAlign(StrEnum):
    LEFT = "left"
    CENTER = "center"
    RIGHT = "right"


class SvgAssetType(StrEnum):
    COMPOSITE = "composite_svg"


class SvgInsertMode(StrEnum):
    SINGLE_OBJECT = "single_svg_object"


class SvgTextMode(StrEnum):
    TEXT = "text"
    PATH_FOR_FINAL = "path_for_final"


class SvgQualityGrade(StrEnum):
    A = "A"
    B = "B"
    C = "C"
    D = "D"


class SlideSize(StrictModel):
    width: int = Field(gt=0)
    height: int = Field(gt=0)


class Bounds(StrictModel):
    x: float = Field(ge=0)
    y: float = Field(ge=0)
    width: float = Field(gt=0)
    height: float = Field(gt=0)


class Background(StrictModel):
    color: str = "#FFFFFF"

    @field_validator("color")
    @classmethod
    def validate_color(cls, value: str) -> str:
        return normalize_hex_color(value)


class ElementBase(StrictModel):
    id: str = Field(min_length=1)
    bbox: Bounds
    opacity: float = Field(default=1.0, ge=0.0, le=1.0)


class ImageElement(ElementBase):
    type: Literal["image"] = "image"
    source: str = Field(min_length=1)
    fit: FitMode = FitMode.STRETCH


class CompositeSvgElement(ElementBase):
    type: Literal["compositeSvg"] = "compositeSvg"
    asset_key: str = Field(min_length=1)
    svg_source: str = Field(min_length=1)
    preview_source: str = Field(min_length=1)
    preserve_aspect_ratio: bool = True
    insert_mode: Literal["single_svg_object"] = "single_svg_object"

    @field_validator("asset_key")
    @classmethod
    def validate_asset_key(cls, value: str) -> str:
        return validate_svg_asset_key(value)


class RectElement(ElementBase):
    type: Literal["rect"] = "rect"
    fill: str = "#FFFFFF"
    stroke: str | None = None
    stroke_width: float = Field(default=0.0, ge=0.0)
    radius: float = Field(default=0.0, ge=0.0)

    @field_validator("fill", "stroke")
    @classmethod
    def validate_optional_color(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return normalize_hex_color(value)


class TextElement(ElementBase):
    type: Literal["text"] = "text"
    text: str
    color: str = "#111111"
    font_family: str = "Arial"
    font_size: float = Field(default=24.0, gt=0.0)
    bold: bool = False
    align: TextAlign = TextAlign.LEFT

    @field_validator("color")
    @classmethod
    def validate_text_color(cls, value: str) -> str:
        return normalize_hex_color(value)


SlideElement = Annotated[
    Union[ImageElement, CompositeSvgElement, RectElement, TextElement],
    Field(discriminator="type"),
]


class Slide(StrictModel):
    id: str = Field(min_length=1)
    background: Background = Field(default_factory=Background)
    elements: list[SlideElement] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_unique_elements(self) -> "Slide":
        seen: set[str] = set()
        for element in self.elements:
            if element.id in seen:
                raise ValueError(f"duplicate element id in slide {self.id}: {element.id}")
            seen.add(element.id)
        return self


class PresentationSpec(StrictModel):
    version: Literal["image2ppt.spec.v1"] = "image2ppt.spec.v1"
    slide_size: SlideSize
    slides: list[Slide] = Field(min_length=1)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_unique_slides(self) -> "PresentationSpec":
        seen: set[str] = set()
        for slide in self.slides:
            if slide.id in seen:
                raise ValueError(f"duplicate slide id: {slide.id}")
            seen.add(slide.id)
        return self


class SourceImageMetadata(StrictModel):
    path: str
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    average_color: str
    median_color: str

    @field_validator("average_color", "median_color")
    @classmethod
    def validate_metadata_color(cls, value: str) -> str:
        return normalize_hex_color(value)


class DiffMetrics(StrictModel):
    reference: str
    candidate: str
    diff_image: str
    reference_size: SlideSize
    candidate_size: SlideSize
    mean_abs_error: float = Field(ge=0.0)
    root_mean_square_error: float = Field(ge=0.0)
    p95_abs_error: float = Field(ge=0.0)
    max_abs_error: int = Field(ge=0)
    changed_pixel_ratio: float = Field(ge=0.0, le=1.0)
    threshold: float = Field(ge=0.0)
    passed: bool


class RepairAction(StrictModel):
    iteration: int = Field(ge=0)
    action: str
    target: str
    detail: str


class RepairIteration(StrictModel):
    iteration: int = Field(ge=0)
    metrics: DiffMetrics
    actions: list[RepairAction] = Field(default_factory=list)


class RepairLog(StrictModel):
    iterations: list[RepairIteration] = Field(default_factory=list)
    final_passed: bool = False


class SvgAssetBrief(StrictModel):
    asset_key: str
    title: str
    domain: list[str] = Field(default_factory=list)
    scenario: list[str] = Field(default_factory=list)
    layout_type: str = "general"
    description: str = ""
    view_box: str = "0 0 1600 900"
    style: dict[str, Any] = Field(default_factory=dict)
    tags: list[str] = Field(default_factory=list)

    @field_validator("asset_key")
    @classmethod
    def validate_brief_asset_key(cls, value: str) -> str:
        return validate_svg_asset_key(value)


class SvgAssetSpec(StrictModel):
    asset_key: str
    asset_type: Literal["composite_svg"] = "composite_svg"
    title: str
    view_box: str = "0 0 1600 900"
    width: int = Field(default=1600, gt=0)
    height: int = Field(default=900, gt=0)
    layout_type: str = "general"
    content: dict[str, Any] = Field(default_factory=dict)
    style: dict[str, Any] = Field(default_factory=dict)
    insert_mode: Literal["single_svg_object"] = "single_svg_object"
    text_mode: SvgTextMode = SvgTextMode.TEXT

    @field_validator("asset_key")
    @classmethod
    def validate_spec_asset_key(cls, value: str) -> str:
        return validate_svg_asset_key(value)


class SvgLicense(StrictModel):
    asset_key: str
    source: str = "local-created"
    author: str = "image2ppt"
    license: str = "local-created"
    notes: str = ""

    @field_validator("asset_key")
    @classmethod
    def validate_license_asset_key(cls, value: str) -> str:
        return validate_svg_asset_key(value)


class SvgValidationIssue(StrictModel):
    code: str
    message: str
    severity: Literal["blocking", "warning"]


class SvgValidationReport(StrictModel):
    asset_key: str
    pass_: bool = Field(alias="pass")
    score: float = Field(ge=0.0, le=1.0)
    grade: SvgQualityGrade
    blocking_issues: list[SvgValidationIssue] = Field(default_factory=list)
    warnings: list[SvgValidationIssue] = Field(default_factory=list)
    fix_suggestions: list[str] = Field(default_factory=list)

    @field_validator("asset_key")
    @classmethod
    def validate_report_asset_key(cls, value: str) -> str:
        return validate_svg_asset_key(value)


class SvgManifest(StrictModel):
    asset_key: str
    asset_type: Literal["composite_svg"] = "composite_svg"
    title: str
    domain: list[str] = Field(default_factory=list)
    scenario: list[str] = Field(default_factory=list)
    layout_type: str = "general"
    tags: list[str] = Field(default_factory=list)
    style: dict[str, Any] = Field(default_factory=dict)
    aspect_ratio: str = "16:9"
    view_box: str = "0 0 1600 900"
    ppt_insert_mode: Literal["single_svg_object"] = "single_svg_object"
    text_mode: SvgTextMode = SvgTextMode.TEXT
    editable_in_ppt: bool = False
    regeneration_supported: bool = True
    source_file: str = "source.svg"
    clean_file: str = "clean.svg"
    preview_file: str = "preview.png"
    version: str = "v1"
    license: str = "local-created"
    validation_passed: bool = False

    @field_validator("asset_key")
    @classmethod
    def validate_manifest_asset_key(cls, value: str) -> str:
        return validate_svg_asset_key(value)


class SvgPatchOperation(StrictModel):
    op: Literal["setViewBox", "moveGroup", "setStrokeWidth", "replaceText", "removeUnsafeElement"]
    value: str | int | float | None = None
    target_id: str | None = None
    selector: str | None = None
    dx: float | None = None
    dy: float | None = None


class SvgAssetIndexEntry(StrictModel):
    asset_key: str
    title: str
    asset_dir: str
    clean_file: str
    preview_file: str
    tags: list[str] = Field(default_factory=list)
    validation_passed: bool = False

    @field_validator("asset_key")
    @classmethod
    def validate_index_asset_key(cls, value: str) -> str:
        return validate_svg_asset_key(value)


def normalize_hex_color(value: str) -> str:
    if not isinstance(value, str):
        raise TypeError("color must be a string")
    text = value.strip()
    if text.startswith("#"):
        text = text[1:]
    if len(text) != 6:
        raise ValueError("color must be #RRGGBB")
    try:
        int(text, 16)
    except ValueError as exc:
        raise ValueError("color must be #RRGGBB") from exc
    return f"#{text.upper()}"


def validate_svg_asset_key(value: str) -> str:
    if not isinstance(value, str):
        raise TypeError("asset_key must be a string")
    text = value.strip()
    parts = text.split(".")
    if len(parts) < 3:
        raise ValueError("asset_key must look like domain.object.v1 or domain.object.structure.v1")
    if not parts[-1].startswith("v") or not parts[-1][1:].isdigit():
        raise ValueError("asset_key must end with a version like v1")
    allowed = set("abcdefghijklmnopqrstuvwxyz0123456789_-")
    for part in parts:
        if not part:
            raise ValueError("asset_key segments cannot be empty")
        if any(char not in allowed for char in part):
            raise ValueError("asset_key uses only lowercase letters, digits, underscore, and hyphen")
    return text
