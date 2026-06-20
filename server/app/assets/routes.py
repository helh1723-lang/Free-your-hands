from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, UploadFile
from PIL import Image

from app.config import get_settings
from app.shared.errors import FileTypeError, ValidationAppError
from app.shared.files import copy_upload

router = APIRouter(prefix="/api/assets", tags=["assets"])

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}


@router.post("/upload")
def upload_asset(file: UploadFile):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in IMAGE_SUFFIXES:
        raise FileTypeError("Only JPG, PNG, and WEBP paper images are supported.")

    settings = get_settings()
    asset_id, target = copy_upload(file.file, settings.assets_dir, suffix)
    try:
        with Image.open(target) as image:
            width, height = image.size
    except Exception as exc:
        target.unlink(missing_ok=True)
        raise ValidationAppError("Uploaded file is not a readable image.") from exc

    return {
        "id": asset_id,
        "filename": target.name,
        "url": f"/assets/{target.name}",
        "width": width,
        "height": height,
    }
