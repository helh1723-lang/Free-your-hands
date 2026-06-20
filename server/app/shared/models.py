from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


TemplateType = Literal["grid", "double_grid", "lined", "plain"]
HandwritingSimulationMethod = Literal["paperhand", "handright", "handwritten_js", "text_to_handwriting"]
TextAlign = Literal["left", "center", "right"]


class Point(BaseModel):
    x: float
    y: float


class SizeMm(BaseModel):
    width: float = Field(gt=10)
    height: float = Field(gt=10)


class Rect(BaseModel):
    x: float
    y: float
    width: float = Field(gt=0)
    height: float = Field(gt=0)


class Calibration(BaseModel):
    printer_name: str = "default"
    offset_x_mm: float = 0
    offset_y_mm: float = 0
    scale_x: float = Field(default=1, gt=0)
    scale_y: float = Field(default=1, gt=0)
    rotation_deg: float = 0


class FontSettings(BaseModel):
    simulation_method: HandwritingSimulationMethod = "paperhand"
    font_path: str | None = None
    font_variant_paths: list[str] = Field(default_factory=list)
    size_ratio: float = Field(default=0.74, gt=0.2, le=1.2)
    jitter_x: float = Field(default=0.045, ge=0, le=0.3)
    jitter_y: float = Field(default=0.05, ge=0, le=0.3)
    jitter_size: float = Field(default=0.035, ge=0, le=0.3)
    jitter_rotation: float = Field(default=2.2, ge=0, le=12)
    ink_min: int = Field(default=46, ge=0, le=255)
    ink_max: int = Field(default=68, ge=0, le=255)
    blur_radius: float = Field(default=0.08, ge=0, le=1.5)
    char_spacing: float = Field(default=1.0, ge=0.5, le=1.5)
    line_spacing: float = Field(default=1.0, ge=0.75, le=1.35)
    chaos: float = Field(default=0.45, ge=0, le=1)
    line_wave: float = Field(default=0.06, ge=0, le=0.35)
    line_slant: float = Field(default=1.2, ge=0, le=8)
    line_start_jitter: float = Field(default=0.04, ge=0, le=0.4)
    ink_color: str = "#30343b"
    paper_texture: Literal["none", "subtle", "fiber"] = "subtle"
    pressure_variation: float = Field(default=0.45, ge=0, le=1)


class GridDetectionSettings(BaseModel):
    threshold_mode: Literal["adaptive", "otsu", "manual"] = "adaptive"
    adaptive_method: Literal["mean", "gaussian"] = "mean"
    block_size: int = Field(default=31, ge=3, le=151)
    c_value: int = Field(default=12, ge=-30, le=40)
    manual_threshold: int = Field(default=150, ge=0, le=255)
    blur_radius: int = Field(default=3, ge=0, le=15)
    horizontal_kernel_ratio: float = Field(default=0.032, ge=0.004, le=0.2)
    vertical_kernel_ratio: float = Field(default=0.032, ge=0.004, le=0.2)
    projection_threshold: float = Field(default=0.28, ge=0.05, le=0.85)
    cluster_gap_ratio: float = Field(default=0.006, ge=0.001, le=0.04)
    snap_tolerance: float = Field(default=0.035, ge=0.005, le=0.12)


class GridSpec(BaseModel):
    rows: int = Field(default=18, ge=1, le=80)
    cols: int = Field(default=20, ge=1, le=100)
    horizontal_lines: list[float] = Field(default_factory=list)
    vertical_lines: list[float] = Field(default_factory=list)
    row_bands: list[list[float]] = Field(default_factory=list)


class LinedSpec(BaseModel):
    rows: int = Field(default=18, ge=1, le=120)
    baselines: list[float] = Field(default_factory=list)


class PlainSpec(BaseModel):
    start_x: float = 0.08
    start_y: float = 0.12
    line_height: float = 0.045
    chars_per_line: int = Field(default=20, ge=1, le=100)
    rows_per_page: int = Field(default=18, ge=1, le=100)


class Template(BaseModel):
    id: str
    name: str
    type: TemplateType
    paper_size_mm: SizeMm
    asset_id: str | None = None
    asset_url: str | None = None
    rectified_asset_url: str | None = None
    image_width: int | None = None
    image_height: int | None = None
    corners: list[Point] = Field(default_factory=list)
    writing_area: Rect
    writing_quad: list[Point] = Field(default_factory=list)
    grid: GridSpec | None = None
    lined: LinedSpec | None = None
    plain: PlainSpec | None = None
    safe_margin_ratio: float = Field(default=0.13, ge=0, le=0.4)
    no_write_zones: list[Rect] = Field(default_factory=list)
    font: FontSettings = Field(default_factory=FontSettings)
    calibration: Calibration = Field(default_factory=Calibration)
    created_at: str
    updated_at: str


class LayoutOptions(BaseModel):
    indent_cells: int = Field(default=2, ge=0, le=20)
    first_line_indent_cells: int | None = Field(default=None, ge=0, le=40)
    continuation_indent_cells: int = Field(default=0, ge=0, le=40)
    text_align: TextAlign = "left"
    preserve_text_spacing: bool = True
    include_page_number: bool = False
    seed: int = 20260615
    font: FontSettings | None = None


class LayoutRequest(BaseModel):
    template: Template
    text: str
    options: LayoutOptions = Field(default_factory=LayoutOptions)


class PlacedChar(BaseModel):
    char: str
    page: int
    row: int
    col: int
    x: float
    y: float
    width: float
    height: float
    rotation: float = 0
    font_size: float = 0
    ink: int = 40
    font_variant: int = 0
    cell_quad: list[Point] = Field(default_factory=list)


class LayoutPage(BaseModel):
    page: int
    chars: list[PlacedChar]


class LayoutResponse(BaseModel):
    pages: list[LayoutPage]
    total_chars: int
    capacity_per_page: int
    overflow_pages: int
