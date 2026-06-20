from __future__ import annotations

from dataclasses import dataclass
import math
import uuid
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from app.config import get_settings
from app.export.native_engines import render_native_layers
from app.fonts.routes import font_supports_cjk
from app.layout.service import LayoutService
from app.shared.errors import ValidationAppError
from app.shared.models import FontSettings, LayoutRequest, PlacedChar, Template

MM_TO_PT = 72 / 25.4


def parse_hex_color(value: str, fallback: tuple[int, int, int] = (48, 52, 59)) -> tuple[int, int, int]:
    raw = (value or "").strip()
    if raw.startswith("#"):
        raw = raw[1:]
    if len(raw) != 6:
        return fallback
    try:
        return int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16)
    except ValueError:
        return fallback


def tint_ink(base: tuple[int, int, int], ink: int) -> tuple[int, int, int]:
    factor = max(0.45, min(1.35, ink / 58))
    return tuple(max(0, min(255, round(channel * factor))) for channel in base)


def is_pure_black(value: str) -> bool:
    return parse_hex_color(value, fallback=(1, 1, 1)) == (0, 0, 0)


@dataclass(frozen=True)
class RenderProfile:
    ink_shift: int = 0
    alpha: int = 236
    blur_scale: float = 1.0
    texture_strength: float = 4.0
    texture_threshold: int = 155
    texture_fade: float = 0.93
    x_warp: float = 1.0
    y_warp: float = 1.0
    shear: float = 1.0
    stroke_width: int = 0


RENDER_PROFILES: dict[str, RenderProfile] = {
    "paperhand": RenderProfile(),
    "handright": RenderProfile(
        alpha=232,
        blur_scale=0.85,
        texture_strength=3.2,
        texture_threshold=162,
        texture_fade=0.95,
        x_warp=0.78,
        y_warp=0.82,
        shear=0.55,
    ),
    "handwritten_js": RenderProfile(
        ink_shift=-2,
        alpha=228,
        blur_scale=1.08,
        texture_strength=5.2,
        texture_threshold=148,
        texture_fade=0.9,
        x_warp=1.36,
        y_warp=1.22,
        shear=1.48,
    ),
    "text_to_handwriting": RenderProfile(
        ink_shift=3,
        alpha=242,
        blur_scale=1.2,
        texture_strength=6.0,
        texture_threshold=145,
        texture_fade=0.88,
        x_warp=0.72,
        y_warp=0.64,
        shear=0.42,
        stroke_width=1,
    ),
}


class ExportService:
    def __init__(self):
        self.settings = get_settings()

    def output_path(self, filename: str) -> Path:
        path = self.settings.output_dir / filename
        if not path.exists():
            raise ValidationAppError("Output file does not exist.")
        return path

    def export(self, request: LayoutRequest, include_background: bool) -> dict:
        template = request.template
        width_pt = template.paper_size_mm.width * MM_TO_PT
        height_pt = template.paper_size_mm.height * MM_TO_PT
        filename = f"{'preview' if include_background else 'print'}-{uuid.uuid4().hex}.pdf"
        output = self.settings.output_dir / filename
        output.parent.mkdir(parents=True, exist_ok=True)
        pdf = canvas.Canvas(str(output), pagesize=(width_pt, height_pt))
        font_settings = request.options.font or template.font
        font_paths = self._font_variants(font_settings)
        native_layers = render_native_layers(request, font_paths, include_background)

        if native_layers is not None:
            for index, layer in enumerate(native_layers, start=1):
                if include_background and template.asset_url:
                    self._draw_background(pdf, template, width_pt, height_pt)
                pdf.drawImage(ImageReader(layer), 0, 0, width=width_pt, height=height_pt, mask="auto")
                if request.options.include_page_number:
                    pdf.setFillColorRGB(0.1, 0.1, 0.1)
                    pdf.setFont("Helvetica", 10)
                    pdf.drawCentredString(width_pt * 0.86, height_pt * 0.035, str(index))
                pdf.showPage()
            pdf.save()
            return {
                "filename": filename,
                "url": f"/outputs/{filename}",
                "download_url": f"/api/export/download/{filename}",
                "pages": len(native_layers),
                "include_background": include_background,
            }

        layout = LayoutService().layout(request)

        for page in layout.pages:
            if include_background and template.asset_url:
                self._draw_background(pdf, template, width_pt, height_pt)
            for placed in page.chars:
                self._draw_char(pdf, placed, template, font_paths, font_settings, width_pt, height_pt)
            if request.options.include_page_number:
                pdf.setFillColorRGB(0.1, 0.1, 0.1)
                pdf.setFont("Helvetica", 10)
                pdf.drawCentredString(width_pt * 0.86, height_pt * 0.035, str(page.page))
            pdf.showPage()
        pdf.save()
        return {
            "filename": filename,
            "url": f"/outputs/{filename}",
            "download_url": f"/api/export/download/{filename}",
            "pages": len(layout.pages),
            "include_background": include_background,
        }

    def _draw_background(self, pdf: canvas.Canvas, template: Template, width_pt: float, height_pt: float) -> None:
        background_url = template.rectified_asset_url or template.asset_url
        asset_path = self.settings.assets_dir / Path(background_url or "").name
        if asset_path.exists():
            pdf.drawImage(ImageReader(str(asset_path)), 0, 0, width=width_pt, height=height_pt, preserveAspectRatio=False)

    def _draw_char(
        self,
        pdf: canvas.Canvas,
        placed: PlacedChar,
        template: Template,
        font_paths: list[str],
        settings: FontSettings,
        width_pt: float,
        height_pt: float,
    ) -> None:
        cal = template.calibration
        center_x = placed.x * width_pt
        center_y = height_pt - placed.y * height_pt
        origin_x = width_pt / 2
        origin_y = height_pt / 2

        x = origin_x + (center_x - origin_x) * cal.scale_x + cal.offset_x_mm * MM_TO_PT
        y = origin_y + (center_y - origin_y) * cal.scale_y - cal.offset_y_mm * MM_TO_PT
        if cal.rotation_deg:
            angle = math.radians(cal.rotation_deg)
            dx, dy = x - origin_x, y - origin_y
            x = origin_x + dx * math.cos(angle) - dy * math.sin(angle)
            y = origin_y + dx * math.sin(angle) + dy * math.cos(angle)

        cell_w = placed.width * width_pt
        cell_h = placed.height * height_pt
        inner_cell = max(0.001, min(placed.width, placed.height))
        visual_scale = max(0.58, min(0.9, placed.font_size / inner_cell if placed.font_size else settings.size_ratio))
        font_size_px = max(40, int(min(cell_w, cell_h) * 4.5))
        variant = placed.font_variant % len(font_paths)
        font_path = font_paths[variant]
        profile = RENDER_PROFILES.get(settings.simulation_method, RENDER_PROFILES["paperhand"])
        force_solid_black = is_pure_black(settings.ink_color)
        ink = placed.ink - 3 if variant == 1 else placed.ink + 4 if variant == 2 else placed.ink
        ink += profile.ink_shift
        color = (0, 0, 0) if force_solid_black else tint_ink(parse_hex_color(settings.ink_color), max(0, min(255, ink)))
        visual_scale += 0.015 if variant == 1 else -0.01 if variant == 2 else 0
        warp_key = (placed.row * 131 + placed.col * 37 + ord(placed.char[0])) % 17
        x_scale = 1 + ((0.96 + (warp_key % 5) * 0.02) - 1) * profile.x_warp
        y_scale = 1 + ((0.98 + ((warp_key // 5) % 3) * 0.015) - 1) * profile.y_warp
        shear = ((warp_key % 7) - 3) * 0.008 * profile.shear
        glyph = self._glyph_image(
            placed.char,
            font_path,
            font_size_px,
            color,
            settings.blur_radius * profile.blur_scale,
            x_scale,
            y_scale,
            shear,
            profile,
            force_solid_black,
        )
        target_w = min(cell_w * 0.96, cell_w * (visual_scale / 0.74))
        target_h = min(cell_h * 0.96, cell_h * (visual_scale / 0.74))
        glyph_ratio = glyph.width / max(glyph.height, 1)
        box_ratio = target_w / max(target_h, 1)
        if glyph_ratio > box_ratio:
            draw_w = target_w
            draw_h = target_w / glyph_ratio
        else:
            draw_h = target_h
            draw_w = target_h * glyph_ratio
        pdf.saveState()
        pdf.translate(x + cell_w / 2, y - cell_h / 2)
        pdf.rotate(placed.rotation)
        pdf.drawImage(ImageReader(glyph), -draw_w / 2, -draw_h / 2, width=draw_w, height=draw_h, mask="auto")
        pdf.restoreState()

    def _glyph_image(
        self,
        char: str,
        font_path: str,
        size: int,
        ink: tuple[int, int, int],
        blur: float,
        x_scale: float,
        y_scale: float,
        shear: float,
        profile: RenderProfile,
        force_solid_black: bool = False,
    ) -> Image.Image:
        canvas_size = max(size * 2, 64)
        image = Image.new("RGBA", (canvas_size, canvas_size), (255, 255, 255, 0))
        draw = ImageDraw.Draw(image)
        font = ImageFont.truetype(font_path, size)
        bbox = draw.textbbox((0, 0), char, font=font)
        x = (canvas_size - (bbox[2] - bbox[0])) / 2 - bbox[0]
        y = (canvas_size - (bbox[3] - bbox[1])) / 2 - bbox[1]
        alpha_value = 255 if force_solid_black else profile.alpha
        draw.text(
            (x, y),
            char,
            fill=(*ink, alpha_value),
            font=font,
            stroke_width=profile.stroke_width,
            stroke_fill=(*ink, 255 if force_solid_black else max(0, profile.alpha - 28)),
        )
        alpha = image.getchannel("A")
        if not force_solid_black:
            texture = Image.effect_noise((canvas_size, canvas_size), profile.texture_strength).convert("L").filter(ImageFilter.GaussianBlur(0.55))
            alpha = Image.composite(
                alpha,
                alpha.point(lambda p: max(0, int(p * profile.texture_fade))),
                texture.point(lambda p: p > profile.texture_threshold and 255),
            )
            image.putalpha(alpha)
        if blur:
            image = image.filter(ImageFilter.GaussianBlur(radius=blur))
        bbox = image.getbbox()
        if not bbox:
            return image
        padding = max(4, int(size * 0.1))
        left = max(0, bbox[0] - padding)
        top = max(0, bbox[1] - padding)
        right = min(canvas_size, bbox[2] + padding)
        bottom = min(canvas_size, bbox[3] + padding)
        image = image.crop((left, top, right, bottom))
        if x_scale != 1 or y_scale != 1:
            scaled_size = (max(1, int(image.width * x_scale)), max(1, int(image.height * y_scale)))
            image = image.resize(scaled_size, Image.Resampling.BICUBIC)
        if shear:
            x_shift = abs(shear) * image.height
            new_width = int(image.width + x_shift)
            offset = x_shift if shear > 0 else 0
            image = image.transform(
                (new_width, image.height),
                Image.Transform.AFFINE,
                (1, -shear, offset, 0, 1, 0),
                Image.Resampling.BICUBIC,
            )
        return image

    def _font_variants(self, settings: FontSettings) -> list[str]:
        selected_variants = [Path(path) for path in settings.font_variant_paths if self._is_usable_font(Path(path))]
        if selected_variants:
            return [str(path) for path in selected_variants]
        project_variants = [
            self.settings.fonts_dir / "LXGWWenKai-Regular.ttf",
            self.settings.fonts_dir / "LXGWWenKai-Light.ttf",
            self.settings.fonts_dir / "LXGWWenKai-Medium.ttf",
        ]
        handwriting_mix = [
            self.settings.fonts_dir / "LXGWWenKai-Regular.ttf",
            self.settings.fonts_dir / "MaShanZheng-Regular.ttf",
            self.settings.fonts_dir / "LongCang-Regular.ttf",
        ]
        if not settings.font_path and all(path.exists() for path in handwriting_mix):
            return [str(path) for path in handwriting_mix]
        if settings.font_path and all(path.exists() for path in project_variants):
            selected = Path(settings.font_path)
            if selected.name in {path.name for path in project_variants}:
                return [str(path) for path in project_variants]
        if settings.font_path and self._is_usable_font(Path(settings.font_path)):
            return [settings.font_path]
        candidates = [
            self.settings.fonts_dir / "MaShanZheng-Regular.ttf",
            self.settings.fonts_dir / "LongCang-Regular.ttf",
            self.settings.fonts_dir / "ZhiMangXing-Regular.ttf",
            Path("C:/Windows/Fonts/STXINGKA.TTF"),
            Path("C:/Windows/Fonts/FZSTK.TTF"),
            Path("C:/Windows/Fonts/simkai.ttf"),
            Path("C:/Windows/Fonts/STKAITI.TTF"),
        ]
        for path in candidates:
            if self._is_usable_font(path):
                return [str(path)]
        raise ValidationAppError("No usable local Chinese font was found.")

    def _is_usable_font(self, path: Path) -> bool:
        if not path.exists():
            return False
        try:
            ImageFont.truetype(str(path), 24)
        except Exception:
            return False
        return font_supports_cjk(path)
