from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import APIRouter
from reportlab.pdfgen import canvas

from app.config import get_settings
from app.export.service import MM_TO_PT
from app.shared.models import Calibration, SizeMm
from app.templates.service import TemplateService

router = APIRouter(prefix="/api/calibration", tags=["calibration"])


@router.post("/export")
def export_calibration_page(paper_size_mm: SizeMm):
    width_pt = paper_size_mm.width * MM_TO_PT
    height_pt = paper_size_mm.height * MM_TO_PT
    filename = f"calibration-{uuid.uuid4().hex}.pdf"
    output = get_settings().output_dir / filename
    output.parent.mkdir(parents=True, exist_ok=True)
    pdf = canvas.Canvas(str(output), pagesize=(width_pt, height_pt))
    pdf.setLineWidth(0.5)
    pdf.setFont("Helvetica", 8)
    margin = 10 * MM_TO_PT
    for x, y, label in [
        (margin, margin, "BL"),
        (width_pt - margin, margin, "BR"),
        (margin, height_pt - margin, "TL"),
        (width_pt - margin, height_pt - margin, "TR"),
        (width_pt / 2, height_pt / 2, "CENTER"),
    ]:
        pdf.line(x - 8, y, x + 8, y)
        pdf.line(x, y - 8, x, y + 8)
        pdf.drawString(x + 4, y + 4, label)
    pdf.drawCentredString(width_pt / 2, margin / 2, "PaperHand calibration - print at 100% actual size")
    pdf.save()
    return {"filename": filename, "url": f"/outputs/{filename}", "download_url": f"/api/export/download/{filename}"}


@router.patch("/templates/{template_id}")
def update_template_calibration(template_id: str, calibration: Calibration):
    return TemplateService().update(template_id, {"calibration": calibration.model_dump(mode="json")}).model_dump(mode="json")
