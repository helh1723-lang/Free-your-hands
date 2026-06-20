from __future__ import annotations

from pathlib import Path

import httpx


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    image_path = next(root.glob("*.jpg"))
    base = "http://127.0.0.1:8000"
    text = "吉林大学稿纸叠印测试。" * 48
    with httpx.Client(base_url=base, timeout=60) as client:
        health = client.get("/health")
        health.raise_for_status()
        health_payload = health.json()
        if health_payload.get("service") != "paperhand":
            raise RuntimeError(f"unexpected backend on port 8000: {health_payload}")
        with image_path.open("rb") as fh:
            upload = client.post("/api/assets/upload", files={"file": (image_path.name, fh, "image/jpeg")})
        upload.raise_for_status()
        asset = upload.json()
        estimate = client.post("/api/templates/estimate-paper", json={"asset_url": asset["url"]})
        estimate.raise_for_status()
        estimate_payload = estimate.json()
        template_payload = {
            "name": "Jilin University 18x20 smoke",
            "type": "grid",
            "paper_size_mm": {"width": 210, "height": 297},
            "asset_id": asset["id"],
            "asset_url": asset["url"],
            "image_width": asset["width"],
            "image_height": asset["height"],
            "corners": [
                {
                    "x": min(1, max(0, point["x"] / asset["width"] if point["x"] > 1 else point["x"])),
                    "y": min(1, max(0, point["y"] / asset["height"] if point["y"] > 1 else point["y"])),
                }
                for point in estimate_payload.get("corners", [])
            ],
            "writing_area": estimate_payload.get("writing_area", {"x": 0.14, "y": 0.18, "width": 0.72, "height": 0.74}),
            "writing_quad": [
                {"x": 0.14, "y": 0.18},
                {"x": 0.86, "y": 0.18},
                {"x": 0.86, "y": 0.92},
                {"x": 0.14, "y": 0.92},
            ],
            "grid": {"rows": 18, "cols": 20, "horizontal_lines": [], "vertical_lines": []},
            "safe_margin_ratio": 0.13,
            "no_write_zones": [],
            "font": {
                "font_path": None,
                "size_ratio": 0.72,
                "jitter_x": 0.08,
                "jitter_y": 0.08,
                "jitter_size": 0.08,
                "jitter_rotation": 3.5,
                "ink_min": 20,
                "ink_max": 95,
                "blur_radius": 0.18,
            },
            "calibration": {
                "printer_name": "default",
                "offset_x_mm": 0,
                "offset_y_mm": 0,
                "scale_x": 1,
                "scale_y": 1,
                "rotation_deg": 0,
            },
        }
        created = client.post("/api/templates", json=template_payload)
        created.raise_for_status()
        template = created.json()
        rectified = client.post(f"/api/templates/{template['id']}/rectified-image")
        rectified.raise_for_status()
        detected = client.post(f"/api/templates/{template['id']}/detect-grid", json={"rows": 18, "cols": 20})
        detected.raise_for_status()
        template = detected.json()
        options = {"indent_cells": 2, "include_page_number": True, "seed": 20260615, "font": None}
        layout = client.post("/api/layout/preview", json={"template": template, "text": text, "options": options})
        layout.raise_for_status()
        layout_payload = layout.json()
        preview = client.post("/api/export/preview-pdf", json={"template": template, "text": text, "options": options})
        preview.raise_for_status()
        printed = client.post("/api/export/print-pdf", json={"template": template, "text": text, "options": options})
        printed.raise_for_status()
    print(
        {
            "health": health.json(),
            "template_id": template["id"],
            "grid": [template["grid"]["rows"], template["grid"]["cols"]],
            "rectified_image": rectified.json()["url"],
            "layout_pages": len(layout_payload["pages"]),
            "preview_pdf": preview.json()["filename"],
            "print_pdf": printed.json()["filename"],
        }
    )


if __name__ == "__main__":
    main()
