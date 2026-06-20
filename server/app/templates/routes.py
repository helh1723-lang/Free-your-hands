from __future__ import annotations

import uuid

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.shared.models import (
    Calibration,
    FontSettings,
    GridDetectionSettings,
    GridSpec,
    LinedSpec,
    PlainSpec,
    Rect,
    SizeMm,
    Template,
    TemplateType,
)
from app.templates.service import TemplateService, utc_now

router = APIRouter(prefix="/api/templates", tags=["templates"])


class TemplateCreate(BaseModel):
    name: str
    type: TemplateType = "grid"
    paper_size_mm: SizeMm = Field(default_factory=lambda: SizeMm(width=210, height=297))
    asset_id: str | None = None
    asset_url: str | None = None
    rectified_asset_url: str | None = None
    image_width: int | None = None
    image_height: int | None = None
    corners: list[dict] = Field(default_factory=list)
    writing_area: Rect = Field(default_factory=lambda: Rect(x=0.14, y=0.18, width=0.72, height=0.74))
    writing_quad: list[dict] = Field(default_factory=list)
    grid: GridSpec | None = Field(default_factory=GridSpec)
    lined: LinedSpec | None = None
    plain: PlainSpec | None = None
    safe_margin_ratio: float = 0.13
    font: FontSettings = Field(default_factory=FontSettings)
    calibration: Calibration = Field(default_factory=Calibration)


class TemplatePatch(BaseModel):
    name: str | None = None
    type: TemplateType | None = None
    paper_size_mm: SizeMm | None = None
    asset_id: str | None = None
    asset_url: str | None = None
    rectified_asset_url: str | None = None
    image_width: int | None = None
    image_height: int | None = None
    corners: list[dict] | None = None
    writing_area: Rect | None = None
    writing_quad: list[dict] | None = None
    grid: GridSpec | None = None
    lined: LinedSpec | None = None
    plain: PlainSpec | None = None
    safe_margin_ratio: float | None = None
    font: FontSettings | None = None
    calibration: Calibration | None = None


class DetectRequest(BaseModel):
    rows: int = Field(default=18, ge=1, le=80)
    cols: int = Field(default=20, ge=1, le=100)
    settings: GridDetectionSettings = Field(default_factory=GridDetectionSettings)


class EstimateRequest(BaseModel):
    asset_url: str


@router.get("")
def list_templates():
    return [template.model_dump(mode="json") for template in TemplateService().list()]


@router.post("")
def create_template(payload: TemplateCreate):
    now = utc_now()
    template = Template(
        id=uuid.uuid4().hex,
        created_at=now,
        updated_at=now,
        **payload.model_dump(mode="json"),
    )
    return TemplateService().create(template).model_dump(mode="json")


@router.patch("/{template_id}")
def patch_template(template_id: str, payload: TemplatePatch):
    patch = payload.model_dump(mode="json", exclude_unset=True)
    return TemplateService().update(template_id, patch).model_dump(mode="json")


@router.patch("/{template_id}/calibration")
def patch_template_calibration(template_id: str, payload: Calibration):
    return TemplateService().update(template_id, {"calibration": payload.model_dump(mode="json")}).model_dump(mode="json")


@router.delete("/{template_id}")
def delete_template(template_id: str):
    TemplateService().delete(template_id)
    return {"status": "deleted"}


@router.post("/{template_id}/detect-grid")
def detect_grid(template_id: str, payload: DetectRequest):
    return TemplateService().detect_grid(template_id, payload.rows, payload.cols, payload.settings).model_dump(mode="json")


@router.post("/{template_id}/detect-grid-preview")
def detect_grid_preview(template_id: str, payload: DetectRequest):
    return TemplateService().preview_grid_detection(template_id, payload.rows, payload.cols, payload.settings)


@router.post("/{template_id}/rectified-image")
def rectified_image(template_id: str):
    return TemplateService().rectified_image(template_id)


@router.post("/estimate-paper")
def estimate_paper(payload: EstimateRequest):
    return TemplateService().estimate_paper(payload.asset_url)
