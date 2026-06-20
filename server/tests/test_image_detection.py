from __future__ import annotations

import shutil
from pathlib import Path

from app.config import get_settings
from app.shared.models import GridSpec, Rect, SizeMm, Template
from app.templates.repository import TemplateRepository
from app.templates.service import TemplateService, utc_now


def test_current_photo_grid_fallback_generates_360_cells(tmp_path):
    source = Path.cwd().parent / "当前稿纸照片.jpg"
    if not source.exists():
        return
    settings = get_settings()
    settings.ensure_directories()
    target = settings.assets_dir / "test-current-paper.jpg"
    shutil.copyfile(source, target)
    now = utc_now()
    template = Template(
        id="current-paper-test",
        name="Current",
        type="grid",
        paper_size_mm=SizeMm(width=210, height=297),
        asset_url=f"/assets/{target.name}",
        image_width=3000,
        image_height=4000,
        writing_area=Rect(x=0.14, y=0.18, width=0.72, height=0.74),
        grid=GridSpec(rows=18, cols=20),
        created_at=now,
        updated_at=now,
    )
    repo = TemplateRepository(settings.templates_dir)
    service = TemplateService(repo)
    repo.save(template)
    detected = service.detect_grid(template.id, 18, 20)
    assert detected.grid is not None
    assert detected.grid.rows * detected.grid.cols == 360
    assert len(detected.grid.horizontal_lines) == 19
    assert len(detected.grid.vertical_lines) == 21


def test_double_grid_line_pairing_keeps_row_bands():
    service = TemplateService()
    raw_lines = []
    rows = 18
    for row in range(rows):
        base = row / rows
        raw_lines.extend([base + 0.002, base + 0.039])
    bands = service._double_row_bands(raw_lines, rows, 0.02)
    assert len(bands) == rows
    assert bands[0] == [raw_lines[0], raw_lines[1]]
    assert bands[1] == [raw_lines[2], raw_lines[3]]
