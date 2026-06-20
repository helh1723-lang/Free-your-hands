from __future__ import annotations

from io import BytesIO
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

from app.config import get_settings
from app.main import app


def test_upload_asset_accepts_readable_image():
    buffer = BytesIO()
    Image.new("RGB", (24, 32), "white").save(buffer, format="PNG")
    buffer.seek(0)

    response = TestClient(app).post(
        "/api/assets/upload",
        files={"file": ("paper.png", buffer, "image/png")},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["id"]
    assert payload["width"] == 24
    assert payload["height"] == 32
    assert Path(get_settings().assets_dir, payload["filename"]).exists()
