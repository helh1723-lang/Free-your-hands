from __future__ import annotations

from dataclasses import dataclass
import math
import random

from app.shared.errors import ValidationAppError
from app.shared.models import FontSettings, LayoutPage, LayoutRequest, LayoutResponse, PlacedChar, Point, Rect, Template
from app.layout.formatting import format_text_lines


@dataclass(frozen=True)
class HandwritingStyle:
    slant_deg: float
    size_bias: float
    ink_base: float
    ink_span: float
    rhythm_phase: float


@dataclass(frozen=True)
class SimulationProfile:
    jitter_x: float = 1.0
    jitter_y: float = 1.0
    jitter_size: float = 1.0
    rotation: float = 1.0
    line_start: float = 1.0
    line_wave: float = 1.0
    line_slant: float = 1.0
    rhythm_row: float = 0.73
    rhythm_col: float = 0.41
    size_min: float = 0.56
    size_max: float = 0.86
    punctuation_shift: float = 1.0
    char_spacing: float = 1.0
    line_spacing: float = 1.0


SIMULATION_PROFILES: dict[str, SimulationProfile] = {
    "paperhand": SimulationProfile(),
    "handright": SimulationProfile(
        jitter_x=0.86,
        jitter_y=0.9,
        jitter_size=1.25,
        rotation=0.62,
        line_start=0.82,
        line_wave=0.72,
        line_slant=0.7,
        rhythm_row=0.82,
        rhythm_col=0.34,
        size_min=0.58,
        size_max=0.89,
        punctuation_shift=0.86,
    ),
    "handwritten_js": SimulationProfile(
        jitter_x=1.28,
        jitter_y=1.2,
        jitter_size=1.34,
        rotation=1.48,
        line_start=1.12,
        line_wave=1.24,
        line_slant=1.18,
        rhythm_row=0.67,
        rhythm_col=0.57,
        size_min=0.54,
        size_max=0.91,
        punctuation_shift=1.06,
    ),
    "text_to_handwriting": SimulationProfile(
        jitter_x=0.92,
        jitter_y=0.7,
        jitter_size=0.92,
        rotation=0.72,
        line_start=0.56,
        line_wave=1.38,
        line_slant=0.46,
        rhythm_row=0.9,
        rhythm_col=0.27,
        size_min=0.59,
        size_max=0.84,
        punctuation_shift=0.9,
        char_spacing=0.94,
        line_spacing=1.03,
    ),
}


class LayoutService:
    LOWER_LEFT_PUNCTUATION = set("，。、,.")
    CJK_PUNCTUATION = set("，。、；：！？,.!?;:")

    def layout(self, request: LayoutRequest) -> LayoutResponse:
        template = request.template
        font_settings = request.options.font or template.font
        if template.type in {"grid", "double_grid"}:
            pages = self._layout_grid(template, request, request.options.seed, font_settings)
            capacity = (template.grid.rows if template.grid else 18) * (template.grid.cols if template.grid else 20)
        elif template.type == "lined":
            pages = self._layout_lined(template, request, request.options.seed, font_settings)
            rows = template.lined.rows if template.lined else 18
            capacity = rows * 28
        else:
            pages = self._layout_plain(template, request, request.options.seed, font_settings)
            plain = template.plain
            capacity = (plain.rows_per_page if plain else 18) * (plain.chars_per_line if plain else 20)
        return LayoutResponse(
            pages=pages,
            total_chars=sum(len(page.chars) for page in pages),
            capacity_per_page=capacity,
            overflow_pages=max(0, len(pages) - 1),
        )

    def _layout_grid(
        self, template: Template, request: LayoutRequest, seed: int, settings: FontSettings
    ) -> list[LayoutPage]:
        if template.grid is None:
            raise ValidationAppError("Grid template has no grid specification.")
        rows, cols = template.grid.rows, template.grid.cols
        h_lines = template.grid.horizontal_lines or [i / rows for i in range(rows + 1)]
        v_lines = template.grid.vertical_lines or [i / cols for i in range(cols + 1)]
        if len(h_lines) != rows + 1 or len(v_lines) != cols + 1:
            h_lines = [i / rows for i in range(rows + 1)]
            v_lines = [i / cols for i in range(cols + 1)]
        pages: list[LayoutPage] = [LayoutPage(page=1, chars=[])]
        page = 1
        row = 0
        rng = random.Random(seed)
        style = self._style(settings, seed)

        for line in format_text_lines(request.text, cols, request.options):
            if line == "":
                page, row = self._advance_row(pages, page, row, rows)
                continue
            for col, char in enumerate(line[:cols]):
                if char == " ":
                    continue
                cell, cell_quad = self._cell_from_grid(template, h_lines, v_lines, row, col)
                pages[-1].chars.append(self._placed_char(char, page, row, col, cell, cell_quad, rng, settings, style))
            page, row = self._advance_row(pages, page, row, rows)
        return [page for page in pages if page.chars]

    def _layout_lined(
        self, template: Template, request: LayoutRequest, seed: int, settings: FontSettings
    ) -> list[LayoutPage]:
        rows = template.lined.rows if template.lined else 18
        cols = max(12, math.floor(rows * template.writing_area.width / max(template.writing_area.height, 0.01)))
        proxy = template.model_copy(
            update={"type": "grid", "grid": {"rows": rows, "cols": cols, "horizontal_lines": [], "vertical_lines": []}}
        )
        return self._layout_grid(proxy, request.model_copy(update={"template": proxy}), seed, settings)

    def _layout_plain(
        self, template: Template, request: LayoutRequest, seed: int, settings: FontSettings
    ) -> list[LayoutPage]:
        plain = template.plain
        rows = plain.rows_per_page if plain else 18
        cols = plain.chars_per_line if plain else 20
        proxy = template.model_copy(
            update={"type": "grid", "grid": {"rows": rows, "cols": cols, "horizontal_lines": [], "vertical_lines": []}}
        )
        return self._layout_grid(proxy, request.model_copy(update={"template": proxy}), seed, settings)

    def _advance_row(
        self, pages: list[LayoutPage], page: int, row: int, rows: int
    ) -> tuple[int, int]:
        row += 1
        if row >= rows:
            page += 1
            row = 0
            pages.append(LayoutPage(page=page, chars=[]))
        return page, row

    def _cell_from_grid(
        self, template: Template, h_lines: list[float], v_lines: list[float], row: int, col: int
    ) -> tuple[Rect, list[Point]]:
        quad = self._effective_writing_quad(template)
        row_top = h_lines[row]
        row_bottom = h_lines[row + 1]
        if template.type == "double_grid" and template.grid and len(template.grid.row_bands) > row:
            band = template.grid.row_bands[row]
            if len(band) == 2 and band[1] > band[0]:
                row_top, row_bottom = band[0], band[1]
        top_left = self._interpolate_quad(quad, v_lines[col], row_top)
        top_right = self._interpolate_quad(quad, v_lines[col + 1], row_top)
        bottom_right = self._interpolate_quad(quad, v_lines[col + 1], row_bottom)
        bottom_left = self._interpolate_quad(quad, v_lines[col], row_bottom)
        cell_quad = [top_left, top_right, bottom_right, bottom_left]
        xs = [point.x for point in cell_quad]
        ys = [point.y for point in cell_quad]
        left = max(0.0, min(xs))
        top = max(0.0, min(ys))
        right = min(1.0, max(xs))
        bottom = min(1.0, max(ys))
        return Rect(x=left, y=top, width=max(0.001, right - left), height=max(0.001, bottom - top)), cell_quad

    def _effective_writing_quad(self, template: Template) -> list[Point]:
        if len(template.writing_quad) == 4:
            return template.writing_quad
        area = template.writing_area
        return [
            Point(x=area.x, y=area.y),
            Point(x=area.x + area.width, y=area.y),
            Point(x=area.x + area.width, y=area.y + area.height),
            Point(x=area.x, y=area.y + area.height),
        ]

    def _interpolate_quad(self, quad: list[Point], u: float, v: float) -> Point:
        tl, tr, br, bl = quad
        top_x = tl.x + (tr.x - tl.x) * u
        top_y = tl.y + (tr.y - tl.y) * u
        bottom_x = bl.x + (br.x - bl.x) * u
        bottom_y = bl.y + (br.y - bl.y) * u
        return Point(x=top_x + (bottom_x - top_x) * v, y=top_y + (bottom_y - top_y) * v)

    def _effective_writing_area(self, template: Template) -> Rect:
        if len(template.writing_quad) == 4:
            xs = [point.x for point in template.writing_quad]
            ys = [point.y for point in template.writing_quad]
            left = max(0.0, min(xs))
            top = max(0.0, min(ys))
            right = min(1.0, max(xs))
            bottom = min(1.0, max(ys))
            return Rect(x=left, y=top, width=max(0.01, right - left), height=max(0.01, bottom - top))
        return template.writing_area

    def _style(self, settings: FontSettings, seed: int) -> HandwritingStyle:
        rng = random.Random(seed ^ 0x5EED5EED)
        ink_min = min(settings.ink_min, settings.ink_max)
        ink_max = max(settings.ink_min, settings.ink_max)
        ink_base = (ink_min + ink_max) / 2
        # Old templates used a very wide ink range. Preserve the midpoint but
        # clamp the span so one page reads as one pen, not mixed font weights.
        ink_span = min((ink_max - ink_min) / 2, 11)
        return HandwritingStyle(
            slant_deg=(rng.random() - 0.5) * min(settings.jitter_rotation, 3.0),
            size_bias=(rng.random() - 0.5) * min(settings.jitter_size, 0.06),
            ink_base=ink_base,
            ink_span=ink_span,
            rhythm_phase=rng.random() * math.tau,
        )

    def _placed_char(
        self,
        char: str,
        page: int,
        row: int,
        col: int,
        cell: Rect,
        cell_quad: list[Point],
        rng: random.Random,
        settings: FontSettings,
        style: HandwritingStyle,
    ) -> PlacedChar:
        profile = SIMULATION_PROFILES.get(settings.simulation_method, SIMULATION_PROFILES["paperhand"])
        safe = 0.14
        chaos = settings.chaos
        jitter_x_ratio = min(settings.jitter_x * profile.jitter_x * (0.45 + chaos), 0.09)
        jitter_y_ratio = min(settings.jitter_y * profile.jitter_y * (0.45 + chaos), 0.095)
        jitter_size_ratio = min(settings.jitter_size * profile.jitter_size * (0.45 + chaos), 0.095)
        jitter_rotation = min(settings.jitter_rotation * profile.rotation * (0.45 + chaos), 5.8)
        rhythm = math.sin(style.rhythm_phase + row * profile.rhythm_row + col * profile.rhythm_col)
        small_noise = lambda: rng.random() - 0.5
        row_start = math.sin(style.rhythm_phase + row * 1.37) * settings.line_start_jitter * profile.line_start * cell.width
        row_wave = math.sin(style.rhythm_phase + row * 0.91 + col * 0.72) * settings.line_wave * profile.line_wave * cell.height
        row_slant = ((col % 20) - 9.5) / 20 * (settings.line_slant * profile.line_slant / 8) * cell.height * 0.18
        jitter_x = (small_noise() * 0.75 + rhythm * 0.25) * cell.width * jitter_x_ratio + row_start
        jitter_y = (small_noise() * 0.72 + rhythm * 0.28) * cell.height * jitter_y_ratio + row_wave + row_slant
        size_ratio = settings.size_ratio + style.size_bias + rhythm * jitter_size_ratio * 0.28
        size_ratio += small_noise() * jitter_size_ratio * 0.55
        size_ratio = max(profile.size_min, min(profile.size_max, size_ratio))
        punctuation_offset_x = 0.0
        punctuation_offset_y = 0.0
        punctuation_rotation_scale = 1.0
        is_punctuation = char in self.CJK_PUNCTUATION
        if is_punctuation:
            size_ratio *= 0.38 if char in self.LOWER_LEFT_PUNCTUATION else 0.48
            punctuation_rotation_scale = 0.45
        font_size = min(cell.width, cell.height) * size_ratio
        ink = style.ink_base + rhythm * style.ink_span * 0.45 + small_noise() * style.ink_span * 0.55
        if is_punctuation:
            font_variant = 0
        else:
            variant_count = max(1, len(settings.font_variant_paths) or 3)
            font_variant = rng.randrange(variant_count)
        box_w = cell.width * min(0.9, max(0.42, (1 - safe * 2) / (settings.char_spacing * profile.char_spacing)))
        box_h = cell.height * min(0.9, max(0.42, (1 - safe * 2) / (settings.line_spacing * profile.line_spacing)))
        if is_punctuation:
            box_w = cell.width * (0.28 if char in self.LOWER_LEFT_PUNCTUATION else 0.34)
            box_h = cell.height * (0.3 if char in self.LOWER_LEFT_PUNCTUATION else 0.36)
            font_size = min(box_w, box_h) * 0.82
            punctuation_offset_x = cell.width * 0.07 * profile.punctuation_shift
            punctuation_offset_y = cell.height * (0.64 if char in self.LOWER_LEFT_PUNCTUATION else 0.52) * profile.punctuation_shift
        base_x = cell.x + (cell.width - box_w) / 2 + jitter_x + punctuation_offset_x
        base_y = cell.y + (cell.height - box_h) / 2 + jitter_y + punctuation_offset_y
        if is_punctuation:
            base_x = cell.x + punctuation_offset_x + jitter_x * 0.18
            base_y = cell.y + punctuation_offset_y + jitter_y * 0.18
        min_x = cell.x + cell.width * 0.03
        min_y = cell.y + cell.height * 0.03
        max_x = cell.x + cell.width - box_w - cell.width * 0.03
        max_y = cell.y + cell.height - box_h - cell.height * 0.03
        placed_x = max(min_x, min(max_x, base_x))
        placed_y = max(min_y, min(max_y, base_y))
        return PlacedChar(
            char=char,
            page=page,
            row=row,
            col=col,
            x=placed_x,
            y=placed_y,
            width=box_w,
            height=box_h,
            rotation=(style.slant_deg + small_noise() * jitter_rotation) * punctuation_rotation_scale,
            font_size=font_size,
            ink=max(0, min(255, round(ink))),
            font_variant=font_variant,
            cell_quad=cell_quad,
        )
