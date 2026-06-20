from __future__ import annotations

import os
import uuid
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


def _split_origins(value: str) -> list[str]:
    return [origin.strip() for origin in value.split(",") if origin.strip()]


@dataclass(frozen=True)
class Settings:
    host: str
    port: int
    data_dir: Path
    output_dir: Path
    cors_origins: list[str]
    log_level: str

    @property
    def templates_dir(self) -> Path:
        return self.data_dir / "templates"

    @property
    def assets_dir(self) -> Path:
        return self.data_dir / "assets"

    @property
    def fonts_dir(self) -> Path:
        return self.data_dir / "fonts"

    @property
    def jobs_dir(self) -> Path:
        return self.data_dir / "jobs"

    def ensure_directories(self) -> None:
        for path in [self.data_dir, self.output_dir, self.templates_dir, self.assets_dir, self.fonts_dir, self.jobs_dir]:
            path.mkdir(parents=True, exist_ok=True)

    def new_request_id(self) -> str:
        return uuid.uuid4().hex


@lru_cache
def get_settings() -> Settings:
    root = Path(__file__).resolve().parents[2]
    data_dir = Path(os.getenv("PAPERHAND_DATA_DIR", root / "data")).resolve()
    output_dir = Path(os.getenv("PAPERHAND_OUTPUT_DIR", root / "outputs")).resolve()
    return Settings(
        host=os.getenv("PAPERHAND_HOST", "127.0.0.1"),
        port=int(os.getenv("PAPERHAND_PORT", "8000")),
        data_dir=data_dir,
        output_dir=output_dir,
        cors_origins=_split_origins(
            os.getenv("PAPERHAND_CORS_ORIGINS", "http://127.0.0.1:5173,http://localhost:5173")
        ),
        log_level=os.getenv("PAPERHAND_LOG_LEVEL", "INFO"),
    )
