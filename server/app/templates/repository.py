from __future__ import annotations

from pathlib import Path

from app.config import get_settings
from app.shared.errors import NotFoundError
from app.shared.files import read_json, write_json
from app.shared.models import Template


class TemplateRepository:
    def __init__(self, base_dir: Path | None = None):
        self.base_dir = base_dir or get_settings().templates_dir
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _path(self, template_id: str) -> Path:
        return self.base_dir / f"{template_id}.json"

    def list(self) -> list[Template]:
        templates = []
        for path in sorted(self.base_dir.glob("*.json")):
            templates.append(Template.model_validate(read_json(path)))
        return templates

    def get(self, template_id: str) -> Template:
        path = self._path(template_id)
        if not path.exists():
            raise NotFoundError("template", template_id)
        return Template.model_validate(read_json(path))

    def save(self, template: Template) -> Template:
        write_json(self._path(template.id), template.model_dump(mode="json"))
        return template

    def delete(self, template_id: str) -> None:
        path = self._path(template_id)
        if not path.exists():
            raise NotFoundError("template", template_id)
        path.unlink()
