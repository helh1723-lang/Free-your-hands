from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import FileResponse

from app.export.service import ExportService
from app.shared.models import LayoutRequest

router = APIRouter(prefix="/api/export", tags=["export"])


@router.post("/preview-pdf")
def export_preview_pdf(payload: LayoutRequest):
    result = ExportService().export(payload, include_background=True)
    return result


@router.post("/print-pdf")
def export_print_pdf(payload: LayoutRequest):
    result = ExportService().export(payload, include_background=False)
    return result


@router.get("/download/{filename}")
def download(filename: str):
    return FileResponse(ExportService().output_path(filename), media_type="application/pdf", filename=filename)
