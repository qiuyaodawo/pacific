from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import jsonschema
import yaml

from app.core.config import get_settings
from app.domain.models import SkillDefinition, SkillManifest

logger = logging.getLogger(__name__)


class SkillRegistry:
    """Scans declarative skill directories (manifest.yaml, SKILL.md, schema.json) and validates artifacts."""

    def __init__(self, skills_dir: Path | None = None) -> None:
        self.skills_dir = skills_dir or get_settings().pacific_skills_dir
        self._skills: dict[str, SkillDefinition] = {}
        self.reload()

    def reload(self) -> list[SkillManifest]:
        loaded: dict[str, SkillDefinition] = {}
        if self.skills_dir.exists() and self.skills_dir.is_dir():
            for entry in sorted(self.skills_dir.iterdir()):
                if not entry.is_dir():
                    continue
                manifest_path = entry / "manifest.yaml"
                skill_md_path = entry / "SKILL.md"
                schema_path = entry / "schema.json"
                if not (manifest_path.exists() and skill_md_path.exists() and schema_path.exists()):
                    continue
                raw_manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8")) or {}
                manifest = SkillManifest.model_validate(raw_manifest)
                instructions = skill_md_path.read_text(encoding="utf-8")
                output_schema = json.loads(schema_path.read_text(encoding="utf-8"))
                loaded[manifest.id] = SkillDefinition(
                    manifest=manifest,
                    instructions=instructions,
                    output_schema=output_schema,
                )
        else:
            logger.warning("Skills directory does not exist: %s", self.skills_dir)

        self._skills = loaded
        return self.list_manifests()

    def get(self, skill_id: str) -> SkillDefinition:
        if skill_id not in self._skills:
            available = ", ".join(sorted(self._skills.keys()))
            raise KeyError(f"Skill '{skill_id}' not found. Available: [{available}]")
        return self._skills[skill_id]

    def list_manifests(self) -> list[SkillManifest]:
        return [self._skills[k].manifest for k in sorted(self._skills.keys())]

    def validate_artifact(
        self, skill_id: str, content_json: dict[str, Any]
    ) -> tuple[bool, list[str]]:
        skill = self.get(skill_id)
        schema = skill.output_schema
        if not schema:
            return True, []

        validator_cls = jsonschema.validators.validator_for(schema)
        validator_cls.check_schema(schema)
        validator = validator_cls(schema)
        errors = sorted(validator.iter_errors(content_json), key=lambda e: list(e.path))
        if not errors:
            return True, []
        messages = [
            f"{'.'.join(str(p) for p in err.path) or '<root>'}: {err.message}"
            for err in errors
        ]
        return False, messages
