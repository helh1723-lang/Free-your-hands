from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path
from typing import Any


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def copy_upload(source, target_dir: Path, suffix: str) -> tuple[str, Path]:
    target_dir.mkdir(parents=True, exist_ok=True)
    asset_id = uuid.uuid4().hex
    target = target_dir / f"{asset_id}{suffix.lower()}"
    with target.open("wb") as fh:
        shutil.copyfileobj(source, fh)
    return asset_id, target


def public_path(path: Path, mount: str) -> str:
    return f"/{mount}/{path.name}"
