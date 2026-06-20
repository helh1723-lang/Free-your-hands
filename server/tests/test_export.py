from __future__ import annotations

from pathlib import Path

from app.export.native_engines import render_native_layers
from app.export.service import ExportService, MM_TO_PT, RENDER_PROFILES
from app.shared.models import GridSpec, LayoutRequest, Rect, SizeMm, Template
from app.templates.service import utc_now


def make_template() -> Template:
    now = utc_now()
    return Template(
        id="pdf-template",
        name="PDF",
        type="grid",
        paper_size_mm=SizeMm(width=100, height=150),
        writing_area=Rect(x=0.1, y=0.1, width=0.8, height=0.8),
        grid=GridSpec(rows=2, cols=3, horizontal_lines=[], vertical_lines=[]),
        created_at=now,
        updated_at=now,
    )


def test_mm_to_points():
    assert round(25.4 * MM_TO_PT, 2) == 72.0


def test_print_pdf_export_creates_file():
    payload = LayoutRequest(template=make_template(), text="测试文字")
    result = ExportService().export(payload, include_background=False)
    path = Path("..") / "outputs" / result["filename"]
    assert result["pages"] >= 1
    assert path.exists()
    assert path.stat().st_size > 1000


def test_non_default_simulation_method_exports_pdf():
    payload = LayoutRequest(
        template=make_template(),
        text="mode",
        options={"font": {"simulation_method": "text_to_handwriting"}},
    )
    result = ExportService().export(payload, include_background=False)
    path = Path("..") / "outputs" / result["filename"]
    assert result["pages"] >= 1
    assert path.exists()
    assert path.stat().st_size > 1000


def test_handright_simulation_exports_pdf():
    payload = LayoutRequest(
        template=make_template(),
        text="测试 Handright 整页引擎",
        options={"font": {"simulation_method": "handright"}},
    )
    result = ExportService().export(payload, include_background=False)
    path = Path("..") / "outputs" / result["filename"]
    assert result["pages"] >= 1
    assert path.exists()
    assert path.stat().st_size > 1000


def test_handright_native_layer_stays_inside_writing_area():
    template = make_template()
    template.grid = GridSpec(rows=4, cols=6, horizontal_lines=[], vertical_lines=[])
    payload = LayoutRequest(
        template=template,
        text="测试，标点。\n第二行内容\n第三行内容\n第四行",
        options={"font": {"simulation_method": "handright"}, "first_line_indent_cells": 0},
    )
    font_paths = ExportService()._font_variants(payload.options.font or template.font)
    layers = render_native_layers(payload, font_paths, include_background=False)
    assert layers
    bbox = layers[0].getchannel("A").getbbox()
    assert bbox is not None
    width, height = layers[0].size
    left = round(template.writing_area.x * width)
    top = round(template.writing_area.y * height)
    right = round((template.writing_area.x + template.writing_area.width) * width)
    bottom = round((template.writing_area.y + template.writing_area.height) * height)
    assert bbox[0] >= left
    assert bbox[1] >= top
    assert bbox[2] <= right
    assert bbox[3] <= bottom


def test_paperhand_pure_black_glyph_uses_opaque_alpha():
    service = ExportService()
    font_path = service._font_variants(make_template().font)[0]
    glyph = service._glyph_image(
        "A",
        font_path,
        80,
        (0, 0, 0),
        0,
        1,
        1,
        0,
        RENDER_PROFILES["paperhand"],
        force_solid_black=True,
    )
    extrema = glyph.getchannel("A").getextrema()
    assert extrema[1] == 255


def test_handwritten_js_simulation_exports_english_pdf():
    payload = LayoutRequest(
        template=make_template(),
        text="Hello from handwritten js",
        options={"font": {"simulation_method": "handwritten_js"}},
    )
    result = ExportService().export(payload, include_background=False)
    path = Path("..") / "outputs" / result["filename"]
    assert result["pages"] == 1
    assert path.exists()
    assert path.stat().st_size > 1000
