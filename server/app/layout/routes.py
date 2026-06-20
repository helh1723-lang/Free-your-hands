from __future__ import annotations

import uuid

from fastapi import APIRouter

from app.config import get_settings
from app.export.native_engines import render_native_layers
from app.export.service import ExportService
from app.shared.models import LayoutRequest
from app.layout.service import LayoutService

router = APIRouter(prefix="/api/layout", tags=["layout"])


@router.post("/preview")
def preview_layout(payload: LayoutRequest):
    return LayoutService().layout(payload).model_dump(mode="json")


@router.post("/native-preview")
def native_preview(payload: LayoutRequest):
    settings = get_settings()
    font_settings = payload.options.font or payload.template.font
    font_paths = ExportService()._font_variants(font_settings)
    layers = render_native_layers(payload, font_paths, include_background=False) or []
    urls: list[str] = []
    for index, layer in enumerate(layers, start=1):
        filename = f"native-preview-{uuid.uuid4().hex}-{index}.png"
        output = settings.output_dir / filename
        layer.save(output)
        urls.append(f"/outputs/{filename}")
    return {"urls": urls, "pages": len(urls)}
