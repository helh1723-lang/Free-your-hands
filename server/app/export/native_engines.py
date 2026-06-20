from __future__ import annotations

import json
import math
import random
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from app.config import get_settings
from app.layout.formatting import format_text_lines
from app.shared.errors import ValidationAppError
from app.shared.models import FontSettings, LayoutRequest, Rect, Template


PX_PER_MM = 8


def render_native_layers(request: LayoutRequest, font_paths: list[str], include_background: bool) -> list[Image.Image] | None:
    settings = request.options.font or request.template.font
    if settings.simulation_method == "handright":
        return HandrightEngine(request, settings, font_paths).render(request.options.seed)
    if settings.simulation_method == "handwritten_js":
        return HandwrittenJsEngine(request, settings).render()
    if settings.simulation_method == "text_to_handwriting":
        return TextToHandwritingEngine(request, settings, font_paths, include_background).render(request.options.seed)
    return None


def page_size_px(template: Template) -> tuple[int, int]:
    return (
        max(400, round(template.paper_size_mm.width * PX_PER_MM)),
        max(400, round(template.paper_size_mm.height * PX_PER_MM)),
    )


def area_px(area: Rect, width: int, height: int) -> tuple[int, int, int, int]:
    left = round(area.x * width)
    top = round(area.y * height)
    right = round((area.x + area.width) * width)
    bottom = round((area.y + area.height) * height)
    return left, top, max(left + 1, right), max(top + 1, bottom)


def parse_color(value: str, fallback: tuple[int, int, int] = (48, 52, 59)) -> tuple[int, int, int]:
    match = re.fullmatch(r"#?([0-9a-fA-F]{6})", (value or "").strip())
    if not match:
        return fallback
    raw = match.group(1)
    return int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16)


def is_pure_black(value: str) -> bool:
    return parse_color(value, fallback=(1, 1, 1)) == (0, 0, 0)


def handwritten_js_ink_color(value: str) -> str | None:
    r, g, b = parse_color(value, fallback=(0, 0, 0))
    if r > 130 and r > g * 1.35 and r > b * 1.35:
        return "red"
    if b > 110 and b > r * 1.25 and b > g * 1.15:
        return "blue"
    return None


def load_font(font_paths: list[str], size: int) -> ImageFont.FreeTypeFont:
    candidates = [Path(path) for path in font_paths]
    candidates.extend(
        [
            get_settings().fonts_dir / "LXGWWenKai-Regular.ttf",
            get_settings().fonts_dir / "MaShanZheng-Regular.ttf",
            Path("C:/Windows/Fonts/simkai.ttf"),
        ]
    )
    for path in candidates:
        if not path.exists():
            continue
        try:
            return ImageFont.truetype(str(path), size)
        except Exception:
            continue
    raise ValidationAppError("No usable local font was found for native handwriting rendering.")


def strip_white_to_alpha(image: Image.Image, threshold: int = 245) -> Image.Image:
    rgba = image.convert("RGBA")
    pixels = rgba.load()
    for y in range(rgba.height):
        for x in range(rgba.width):
            r, g, b, a = pixels[x, y]
            if r >= threshold and g >= threshold and b >= threshold:
                pixels[x, y] = (255, 255, 255, 0)
            else:
                darkness = 255 - max(r, g, b)
                pixels[x, y] = (r, g, b, max(a, min(255, darkness * 3)))
    return rgba


def crop_alpha(image: Image.Image) -> Image.Image:
    bbox = image.getbbox()
    return image.crop(bbox) if bbox else image


def fit_into_area(source: Image.Image, template: Template) -> Image.Image:
    page_w, page_h = page_size_px(template)
    left, top, right, bottom = area_px(template.writing_area, page_w, page_h)
    box_w, box_h = right - left, bottom - top
    source = crop_alpha(source.convert("RGBA"))
    if source.width > 1 and source.height > 1:
        ratio = min(box_w / source.width, box_h / source.height)
        source = source.resize((max(1, round(source.width * ratio)), max(1, round(source.height * ratio))), Image.Resampling.LANCZOS)
    layer = Image.new("RGBA", (page_w, page_h), (255, 255, 255, 0))
    layer.alpha_composite(source, (left + max(0, (box_w - source.width) // 2), top + max(0, (box_h - source.height) // 2)))
    return layer


def template_grid_size(template: Template) -> tuple[int, int]:
    rows = template.grid.rows if template.grid else template.plain.rows_per_page if template.plain else template.lined.rows if template.lined else 18
    cols = template.grid.cols if template.grid else template.plain.chars_per_line if template.plain else 28
    return rows, cols


def formatted_text_for_native(request: LayoutRequest) -> str:
    _rows, cols = template_grid_size(request.template)
    return "\n".join(format_text_lines(request.text, cols, request.options))


class HandrightEngine:
    def __init__(self, request: LayoutRequest, settings: FontSettings, font_paths: list[str]):
        self.request = request
        self.template = request.template
        self.settings = settings
        self.font_paths = font_paths

    def render(self, seed: int) -> list[Image.Image]:
        vendor = Path(__file__).resolve().parents[2] / "vendor"
        if str(vendor) not in sys.path:
            sys.path.insert(0, str(vendor))
        try:
            from handright import Feature, Template as HandrightTemplate, handwrite
        except Exception as exc:
            raise ValidationAppError("Handright engine is unavailable. Install handright into server/vendor.") from exc

        page_w, page_h = page_size_px(self.template)
        left, top, right, bottom = area_px(self.template.writing_area, page_w, page_h)
        rows, cols = template_grid_size(self.template)
        cell_w = max(1, (right - left) / max(cols, 1))
        cell_h = max(1, (bottom - top) / max(rows, 1))
        font_size = max(12, round(min(cell_w, cell_h) * self.settings.size_ratio * 0.84))
        font = load_font(self.font_paths, font_size)
        color = parse_color(self.settings.ink_color)
        alpha = 255 if is_pure_black(self.settings.ink_color) else 235
        line_spacing = max(font_size + 2, round(cell_h))
        word_spacing = round(max(-font_size * 0.35, cell_w * self.settings.char_spacing - font_size))
        vertical_pad = max(0, (line_spacing - font_size) * 0.48)
        top_margin = round(max(0, top + vertical_pad - (line_spacing - font_size)))
        template = HandrightTemplate(
            background=Image.new("RGBA", (page_w, page_h), (255, 255, 255, 0)),
            font=font,
            fill=(*color, alpha),
            left_margin=round(left + cell_w * 0.08),
            top_margin=top_margin,
            right_margin=page_w - right,
            bottom_margin=page_h - bottom,
            word_spacing=word_spacing,
            line_spacing=line_spacing,
            line_spacing_sigma=max(0.0, min(self.settings.line_wave * cell_h, cell_h * 0.025)),
            font_size_sigma=max(0.0, min(self.settings.jitter_size * font_size * (0.45 + self.settings.chaos * 0.35), font_size * 0.055)),
            word_spacing_sigma=max(0.0, min(self.settings.jitter_x * cell_w * (0.45 + self.settings.chaos * 0.35), cell_w * 0.025)),
            perturb_x_sigma=0.0,
            perturb_y_sigma=0.0,
            perturb_theta_sigma=0.0,
            features={Feature.GRID_LAYOUT},
        )
        return [image.convert("RGBA") for image in handwrite(formatted_text_for_native(self.request), template, seed=seed)]


class HandwrittenJsEngine:
    def __init__(self, request: LayoutRequest, settings: FontSettings):
        self.request = request
        self.template = request.template
        self.settings = settings

    def render(self) -> list[Image.Image]:
        cleaned = formatted_text_for_native(self.request)
        if any(ord(char) > 127 for char in cleaned):
            raise ValidationAppError("HANDWRITTEN.js only supports English text. Use Handright or PaperHand for Chinese content.")
        node = shutil.which("node")
        if not node:
            raise ValidationAppError("Node.js is required for the HANDWRITTEN.js engine.")
        with tempfile.TemporaryDirectory(prefix="paperhand-handwritten-") as tmp:
            payload = {
                "text": cleaned,
                "outputDir": tmp,
                "ruled": False,
            }
            ink_color = handwritten_js_ink_color(self.settings.ink_color)
            if ink_color:
                payload["inkColor"] = ink_color
            runner = Path(__file__).with_name("handwritten_js_runner.cjs")
            result = subprocess.run(
                [node, str(runner)],
                input=json.dumps(payload, ensure_ascii=False),
                text=True,
                capture_output=True,
                timeout=60,
            )
            if result.returncode != 0:
                raise ValidationAppError(f"HANDWRITTEN.js failed: {result.stderr.strip() or result.stdout.strip()}")
            pages = []
            for path in sorted(Path(tmp).glob("page-*.png")):
                pages.append(fit_into_area(strip_white_to_alpha(Image.open(path)), self.template))
            return pages


class TextToHandwritingEngine:
    def __init__(self, request: LayoutRequest, settings: FontSettings, font_paths: list[str], include_texture: bool):
        self.request = request
        self.template = request.template
        self.settings = settings
        self.font_paths = font_paths
        self.include_texture = include_texture

    def render(self, seed: int) -> list[Image.Image]:
        page_w, page_h = page_size_px(self.template)
        left, top, right, bottom = area_px(self.template.writing_area, page_w, page_h)
        rows, cols = template_grid_size(self.template)
        cell_w = max(1, (right - left) / max(cols, 1))
        cell_h = max(1, (bottom - top) / max(rows, 1))
        font_size = max(12, round(min(cell_w, cell_h) * self.settings.size_ratio * 1.18))
        font = load_font(self.font_paths, font_size)
        color = parse_color(self.settings.ink_color)
        solid_black = is_pure_black(self.settings.ink_color)
        rng = random.Random(seed ^ 0x71E771E7)
        pages: list[Image.Image] = []
        layer = self._new_layer(page_w, page_h, rng)
        draw = ImageDraw.Draw(layer)
        x = left
        y = top
        line_height = max(font_size + 4, round(cell_h * self.settings.line_spacing))
        max_x = right
        max_y = bottom - line_height
        for char in formatted_text_for_native(self.request):
            if char == "\n":
                x = left + rng.uniform(-cell_w * 0.18, cell_w * 0.18) * self.settings.line_start_jitter
                y += line_height
                if y > max_y:
                    pages.append(layer)
                    layer = self._new_layer(page_w, page_h, rng)
                    draw = ImageDraw.Draw(layer)
                    y = top
                continue
            if char == " ":
                x += cell_w * self.settings.char_spacing
                continue
            bbox = draw.textbbox((0, 0), char, font=font)
            char_w = max(1, bbox[2] - bbox[0])
            if x + char_w > max_x:
                x = left + rng.uniform(-cell_w * 0.18, cell_w * 0.18) * self.settings.line_start_jitter
                y += line_height
            if y > max_y:
                pages.append(layer)
                layer = self._new_layer(page_w, page_h, rng)
                draw = ImageDraw.Draw(layer)
                y = top
            pressure = 0.72 + rng.random() * 0.28 * self.settings.pressure_variation
            alpha = 255 if solid_black else round(190 + 55 * pressure)
            jitter_x = rng.uniform(-cell_w, cell_w) * self.settings.jitter_x * 0.65
            jitter_y = rng.uniform(-cell_h, cell_h) * self.settings.jitter_y * 0.45
            draw.text((x + jitter_x, y + jitter_y), char, fill=(*color, alpha), font=font)
            if not solid_black and self.settings.pressure_variation > 0.45 and rng.random() < self.settings.pressure_variation:
                draw.text((x + jitter_x + 0.55, y + jitter_y), char, fill=(*color, max(0, alpha - 60)), font=font)
            x += char_w * self.settings.char_spacing + rng.uniform(-cell_w, cell_w) * self.settings.chaos * 0.08
        pages.append(layer)
        return [page.filter(ImageFilter.GaussianBlur(self.settings.blur_radius * 0.45)) for page in pages if page.getbbox()]

    def _new_layer(self, width: int, height: int, rng: random.Random) -> Image.Image:
        layer = Image.new("RGBA", (width, height), (255, 255, 255, 0))
        if not self.include_texture or self.settings.paper_texture == "none":
            return layer
        texture = Image.effect_noise((width, height), 8 if self.settings.paper_texture == "fiber" else 4).convert("L")
        alpha = texture.point(lambda value: 10 if value > 165 else 0)
        paper = Image.new("RGBA", (width, height), (245, 242, 232, 0))
        paper.putalpha(alpha)
        layer.alpha_composite(paper)
        if self.settings.paper_texture == "fiber":
            draw = ImageDraw.Draw(layer)
            for _ in range(max(16, width // 18)):
                y = rng.randrange(height)
                draw.line((0, y, width, y + rng.randrange(-2, 3)), fill=(190, 180, 160, 8), width=1)
        return layer
