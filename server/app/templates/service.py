from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from app.config import get_settings
from app.shared.errors import ValidationAppError
from app.shared.models import GridDetectionSettings, GridSpec, Point, Rect, Template
from app.templates.repository import TemplateRepository


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class TemplateService:
    def __init__(self, repository: TemplateRepository | None = None):
        self.repository = repository or TemplateRepository()

    def list(self) -> list[Template]:
        return self.repository.list()

    def create(self, template: Template) -> Template:
        now = utc_now()
        data = template.model_copy(
            update={
                "id": template.id or uuid.uuid4().hex,
                "created_at": template.created_at or now,
                "updated_at": now,
            }
        )
        return self.repository.save(data)

    def update(self, template_id: str, patch: dict) -> Template:
        current = self.repository.get(template_id)
        merged = current.model_dump(mode="json")
        merged.update({key: value for key, value in patch.items() if value is not None})
        merged["id"] = template_id
        merged["updated_at"] = utc_now()
        updated = Template.model_validate(merged)
        return self.repository.save(updated)

    def delete(self, template_id: str) -> None:
        self.repository.delete(template_id)

    def get(self, template_id: str) -> Template:
        return self.repository.get(template_id)

    def detect_grid(
        self,
        template_id: str,
        rows: int | None = None,
        cols: int | None = None,
        settings: GridDetectionSettings | None = None,
    ) -> Template:
        template = self.repository.get(template_id)
        row_count = rows or (template.grid.rows if template.grid else 18)
        col_count = cols or (template.grid.cols if template.grid else 20)
        working = self._working_image(template)
        height, width = working.shape[:2]
        effective_area = self._effective_writing_area(template)
        area_px = self._normalized_rect_to_pixels(effective_area, width, height)
        horizontal, vertical, row_bands, _ = self._detect_lines(
            working, area_px, row_count, col_count, settings or GridDetectionSettings(), template.type == "double_grid"
        )
        grid = GridSpec(rows=row_count, cols=col_count, horizontal_lines=horizontal, vertical_lines=vertical, row_bands=row_bands)
        return self.update(
            template_id,
            {"grid": grid.model_dump(mode="json"), "type": template.type, "writing_area": effective_area.model_dump(mode="json")},
        )

    def preview_grid_detection(
        self,
        template_id: str,
        rows: int | None = None,
        cols: int | None = None,
        settings: GridDetectionSettings | None = None,
    ) -> dict:
        template = self.repository.get(template_id)
        row_count = rows or (template.grid.rows if template.grid else 18)
        col_count = cols or (template.grid.cols if template.grid else 20)
        working = self._working_image(template)
        height, width = working.shape[:2]
        effective_area = self._effective_writing_area(template)
        area_px = self._normalized_rect_to_pixels(effective_area, width, height)
        horizontal, vertical, row_bands, diagnostics = self._detect_lines(
            working, area_px, row_count, col_count, settings or GridDetectionSettings(), template.type == "double_grid"
        )
        debug_url = self._write_grid_debug_image(working, area_px, horizontal, vertical, row_bands, template_id)
        return {
            "rows": row_count,
            "cols": col_count,
            "horizontal_lines": horizontal,
            "vertical_lines": vertical,
            "row_bands": row_bands,
            "debug_url": debug_url,
            "diagnostics": diagnostics,
        }

    def rectified_image(self, template_id: str) -> dict:
        template = self.repository.get(template_id)
        if template.asset_url is None:
            raise ValidationAppError("Template has no source image.")

        asset_name = Path(template.asset_url).name
        image_path = get_settings().assets_dir / asset_name
        if not image_path.exists():
            raise ValidationAppError("Template source image is missing.")
        image = cv2.imdecode(np.fromfile(str(image_path), dtype=np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise ValidationAppError("Template image is not readable.")

        working = self._rectify_with_corners(image, template.corners)
        output_name = f"rectified-{template.id}.jpg"
        output_path = get_settings().assets_dir / output_name
        ok, encoded = cv2.imencode(".jpg", working, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
        if not ok:
            raise ValidationAppError("Failed to encode rectified image.")
        encoded.tofile(str(output_path))
        height, width = working.shape[:2]
        url = f"/assets/{output_name}"
        self.update(template_id, {"rectified_asset_url": url})
        return {"url": url, "width": width, "height": height}

    def estimate_paper(self, asset_url: str) -> dict:
        image_path = get_settings().assets_dir / Path(asset_url).name
        if not image_path.exists():
            raise ValidationAppError("Asset not found.")
        image = cv2.imdecode(np.fromfile(str(image_path), dtype=np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise ValidationAppError("Asset is not a readable image.")
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        blur = cv2.GaussianBlur(gray, (5, 5), 0)
        _, threshold = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        contours, _ = cv2.findContours(threshold, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            h, w = image.shape[:2]
            return self._default_geometry(w, h)
        contour = max(contours, key=cv2.contourArea)
        peri = cv2.arcLength(contour, True)
        approx = cv2.approxPolyDP(contour, 0.02 * peri, True)
        h, w = image.shape[:2]
        if len(approx) == 4:
            corners = self._order_points(approx.reshape(4, 2), w, h)
        else:
            return self._default_geometry(w, h)
        return {
            "corners": [Point(x=float(x), y=float(y)).model_dump() for x, y in corners],
            "writing_area": Rect(x=0.14, y=0.18, width=0.72, height=0.74).model_dump(),
        }

    def _working_image(self, template: Template) -> np.ndarray:
        if template.asset_url is None:
            raise ValidationAppError("Template has no source image.")
        image_path = get_settings().assets_dir / Path(template.asset_url).name
        if not image_path.exists():
            raise ValidationAppError("Template source image is missing.")
        image = cv2.imdecode(np.fromfile(str(image_path), dtype=np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise ValidationAppError("Template image is not readable.")
        return self._rectify_with_corners(image, template.corners)

    def _default_geometry(self, width: int, height: int) -> dict:
        return {
            "corners": [
                {"x": 0, "y": 0},
                {"x": width, "y": 0},
                {"x": width, "y": height},
                {"x": 0, "y": height},
            ],
            "writing_area": {"x": 0.14, "y": 0.18, "width": 0.72, "height": 0.74},
            "writing_quad": [
                {"x": 0.14, "y": 0.18},
                {"x": 0.86, "y": 0.18},
                {"x": 0.86, "y": 0.92},
                {"x": 0.14, "y": 0.92},
            ],
        }

    def _effective_writing_area(self, template: Template) -> Rect:
        if len(template.writing_quad) == 4:
            xs = [self._normalized_value(point.x) for point in template.writing_quad]
            ys = [self._normalized_value(point.y) for point in template.writing_quad]
            left = max(0.0, min(xs))
            top = max(0.0, min(ys))
            right = min(1.0, max(xs))
            bottom = min(1.0, max(ys))
            return Rect(x=left, y=top, width=max(0.01, right - left), height=max(0.01, bottom - top))
        return template.writing_area

    def _normalized_value(self, value: float) -> float:
        return value if value <= 1 else value / 1000

    def _order_points(self, pts: np.ndarray, width: int, height: int) -> list[tuple[float, float]]:
        sums = pts.sum(axis=1)
        diffs = np.diff(pts, axis=1).reshape(-1)
        ordered = np.zeros((4, 2), dtype="float32")
        ordered[0] = pts[np.argmin(sums)]
        ordered[2] = pts[np.argmax(sums)]
        ordered[1] = pts[np.argmin(diffs)]
        ordered[3] = pts[np.argmax(diffs)]
        return [(float(x), float(y)) for x, y in ordered]

    def _normalized_rect_to_pixels(self, rect: Rect, width: int, height: int) -> tuple[int, int, int, int]:
        return (
            max(0, int(rect.x * width)),
            max(0, int(rect.y * height)),
            min(width, int((rect.x + rect.width) * width)),
            min(height, int((rect.y + rect.height) * height)),
        )

    def _rectify_with_corners(self, image: np.ndarray, corners: list[Point]) -> np.ndarray:
        if len(corners) != 4:
            return image
        height, width = image.shape[:2]
        source = []
        for point in corners:
            x = point.x * width if point.x <= 1 else point.x
            y = point.y * height if point.y <= 1 else point.y
            source.append([x, y])
        ordered = np.array(self._order_points(np.array(source, dtype="float32"), width, height), dtype="float32")
        top_width = np.linalg.norm(ordered[1] - ordered[0])
        bottom_width = np.linalg.norm(ordered[2] - ordered[3])
        left_height = np.linalg.norm(ordered[3] - ordered[0])
        right_height = np.linalg.norm(ordered[2] - ordered[1])
        target_width = max(100, int(max(top_width, bottom_width)))
        target_height = max(100, int(max(left_height, right_height)))
        target = np.array(
            [[0, 0], [target_width - 1, 0], [target_width - 1, target_height - 1], [0, target_height - 1]],
            dtype="float32",
        )
        matrix = cv2.getPerspectiveTransform(ordered, target)
        return cv2.warpPerspective(image, matrix, (target_width, target_height))

    def _detect_lines(
        self,
        image: np.ndarray,
        area: tuple[int, int, int, int],
        rows: int,
        cols: int,
        settings: GridDetectionSettings,
        double_grid: bool = False,
    ) -> tuple[list[float], list[float], list[list[float]], dict]:
        x1, y1, x2, y2 = area
        crop = image[y1:y2, x1:x2]
        if crop.size == 0:
            raise ValidationAppError("Writing area is outside the image.")

        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        if settings.blur_radius:
            kernel = settings.blur_radius if settings.blur_radius % 2 == 1 else settings.blur_radius + 1
            gray = cv2.GaussianBlur(gray, (kernel, kernel), 0)
        binary = self._threshold_grid_image(gray, settings)
        h, w = binary.shape[:2]

        horizontal_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (max(8, int(w * settings.horizontal_kernel_ratio)), 1))
        vertical_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(8, int(h * settings.vertical_kernel_ratio))))
        horizontal_img = cv2.morphologyEx(binary, cv2.MORPH_OPEN, horizontal_kernel)
        vertical_img = cv2.morphologyEx(binary, cv2.MORPH_OPEN, vertical_kernel)

        raw_horizontal = self._projection_lines(
            horizontal_img,
            axis=1,
            settings=settings,
            cluster_gap_ratio=settings.cluster_gap_ratio * (0.35 if double_grid else 1.0),
        )
        raw_vertical = self._projection_lines(vertical_img, axis=0, settings=settings)
        row_bands: list[list[float]] = []
        if double_grid:
            row_bands = self._double_row_bands(raw_horizontal, rows, settings.snap_tolerance)
            horizontal = [band[0] for band in row_bands] + ([row_bands[-1][1]] if row_bands else [])
            if len(horizontal) != rows + 1:
                horizontal = self._snap_lines(raw_horizontal, expected=rows + 1, tolerance=settings.snap_tolerance)
        else:
            horizontal = self._snap_lines(raw_horizontal, expected=rows + 1, tolerance=settings.snap_tolerance)
        vertical = self._snap_lines(raw_vertical, expected=cols + 1, tolerance=settings.snap_tolerance)

        diagnostics = {
            "raw_horizontal_count": len(raw_horizontal),
            "raw_vertical_count": len(raw_vertical),
            "used_horizontal_count": len(horizontal),
            "used_vertical_count": len(vertical),
            "row_band_count": len(row_bands),
        }
        return horizontal, vertical, row_bands, diagnostics

    def _threshold_grid_image(self, gray: np.ndarray, settings: GridDetectionSettings) -> np.ndarray:
        if settings.threshold_mode == "manual":
            _, binary = cv2.threshold(gray, settings.manual_threshold, 255, cv2.THRESH_BINARY_INV)
            return binary
        if settings.threshold_mode == "otsu":
            _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
            return binary
        block_size = settings.block_size if settings.block_size % 2 == 1 else settings.block_size + 1
        method = cv2.ADAPTIVE_THRESH_GAUSSIAN_C if settings.adaptive_method == "gaussian" else cv2.ADAPTIVE_THRESH_MEAN_C
        return cv2.adaptiveThreshold(gray, 255, method, cv2.THRESH_BINARY_INV, block_size, settings.c_value)

    def _projection_lines(
        self,
        binary: np.ndarray,
        axis: int,
        settings: GridDetectionSettings,
        cluster_gap_ratio: float | None = None,
    ) -> list[float]:
        size = binary.shape[0] if axis == 1 else binary.shape[1]
        projection = binary.sum(axis=axis)
        threshold = max(float(projection.max()) * settings.projection_threshold, 1.0)
        candidates = np.where(projection > threshold)[0]
        clusters: list[list[int]] = []
        gap = max(1, int(size * (cluster_gap_ratio if cluster_gap_ratio is not None else settings.cluster_gap_ratio)))
        for value in candidates:
            if not clusters or value - clusters[-1][-1] > gap:
                clusters.append([int(value)])
            else:
                clusters[-1].append(int(value))
        centers = [float(np.mean(cluster)) / max(size - 1, 1) for cluster in clusters]
        return centers

    def _snap_lines(self, raw_lines: list[float], expected: int, tolerance: float) -> list[float]:
        targets = [i / (expected - 1) for i in range(expected)]
        if not raw_lines:
            return targets
        snapped: list[float] = []
        raw = sorted(raw_lines)
        for target in targets:
            nearest = min(raw, key=lambda value: abs(value - target))
            snapped.append(float(nearest if abs(nearest - target) <= tolerance else target))
        snapped[0] = 0.0 if snapped[0] > tolerance else snapped[0]
        snapped[-1] = 1.0 if 1.0 - snapped[-1] > tolerance else snapped[-1]
        for index in range(1, len(snapped)):
            if snapped[index] <= snapped[index - 1]:
                snapped[index] = min(1.0, snapped[index - 1] + 1 / max(expected * 8, 1))
        return snapped

    def _double_row_bands(self, raw_lines: list[float], rows: int, tolerance: float) -> list[list[float]]:
        raw = sorted(value for value in raw_lines if 0 <= value <= 1)
        if len(raw) >= rows * 2:
            sequence = self._best_double_line_sequence(raw, rows)
            return [[float(sequence[index]), float(sequence[index + 1])] for index in range(0, rows * 2, 2)]
        if len(raw) < rows * 2:
            step = 1 / rows
            inset = min(0.42, max(0.08, tolerance))
            return [[i * step, i * step + step * (1 - inset)] for i in range(rows)]
        pairs: list[list[float]] = []
        expected_step = 1 / rows
        for row in range(rows):
            target_top = row * expected_step
            target_bottom = min(1.0, target_top + expected_step * 0.72)
            top_candidates = [line for line in raw if abs(line - target_top) <= expected_step * 0.45]
            top = min(top_candidates, key=lambda line: abs(line - target_top)) if top_candidates else target_top
            bottom_candidates = [line for line in raw if top < line <= min(1.0, top + expected_step * 0.95)]
            if bottom_candidates:
                bottom = max(bottom_candidates, key=lambda line: min(line - top, expected_step))
                if bottom - top > expected_step * 0.9:
                    bottom = min(bottom_candidates, key=lambda line: abs(line - target_bottom))
            else:
                bottom = target_bottom
            if bottom <= top:
                bottom = min(1.0, top + expected_step * 0.72)
            pairs.append([float(top), float(bottom)])
        return pairs

    def _best_double_line_sequence(self, raw: list[float], rows: int) -> list[float]:
        needed = rows * 2
        if len(raw) == needed:
            return raw
        best_start = 0
        best_score = -1e9
        for start in range(0, len(raw) - needed + 1):
            sequence = raw[start : start + needed]
            band_gaps = [sequence[index + 1] - sequence[index] for index in range(0, needed, 2)]
            separator_gaps = [sequence[index + 2] - sequence[index + 1] for index in range(0, needed - 2, 2)]
            if min(band_gaps) <= 0:
                continue
            mean_band = float(np.mean(band_gaps))
            mean_separator = float(np.mean(separator_gaps)) if separator_gaps else 0.0
            regularity = float(np.std(band_gaps)) + (float(np.std(separator_gaps)) if separator_gaps else 0.0)
            coverage = sequence[-1] - sequence[0]
            score = mean_band * 4.0 - mean_separator * 1.6 + coverage * 0.8 - regularity * 8.0
            if score > best_score:
                best_score = score
                best_start = start
        return raw[best_start : best_start + needed]

    def _write_grid_debug_image(
        self,
        image: np.ndarray,
        area: tuple[int, int, int, int],
        horizontal: list[float],
        vertical: list[float],
        row_bands: list[list[float]],
        template_id: str,
    ) -> str:
        x1, y1, x2, y2 = area
        debug = image.copy()
        horizontal_to_draw = [value for band in row_bands for value in band] if row_bands else horizontal
        for line in horizontal_to_draw:
            y = int(y1 + (y2 - y1) * line)
            cv2.line(debug, (x1, y), (x2, y), (0, 160, 255), 2)
        for line in vertical:
            x = int(x1 + (x2 - x1) * line)
            cv2.line(debug, (x, y1), (x, y2), (255, 120, 0), 2)
        cv2.rectangle(debug, (x1, y1), (x2, y2), (40, 40, 255), 3)
        output_name = f"grid-debug-{template_id}.jpg"
        output_path = get_settings().assets_dir / output_name
        ok, encoded = cv2.imencode(".jpg", debug, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
        if not ok:
            raise ValidationAppError("Failed to encode grid debug image.")
        encoded.tofile(str(output_path))
        return f"/assets/{output_name}"
