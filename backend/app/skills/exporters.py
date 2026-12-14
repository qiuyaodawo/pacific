from __future__ import annotations

import json
from typing import Any
from uuid import UUID

from app.domain.models import ArtifactRecord, MediaAsset


def _format_ms(ms: int) -> str:
    total_sec = max(0, ms // 1000)
    minutes, seconds = divmod(total_sec, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:02d}:{seconds:02d}"


def _render_value_md(value: Any, indent: int = 0) -> list[str]:
    prefix = "  " * indent
    lines: list[str] = []
    if isinstance(value, dict):
        for k, v in value.items():
            if isinstance(v, (dict, list)):
                lines.append(f"{prefix}- **{k}**:")
                lines.extend(_render_value_md(v, indent + 1))
            else:
                lines.append(f"{prefix}- **{k}**: {v}")
    elif isinstance(value, list):
        for item in value:
            if isinstance(item, dict):
                parts = [f"{k}={v}" for k, v in item.items() if not isinstance(v, (dict, list))]
                summary = ", ".join(parts) if parts else "Item"
                lines.append(f"{prefix}- {summary}")
                for k, v in item.items():
                    if isinstance(v, (dict, list)):
                        lines.append(f"{prefix}  - **{k}**:")
                        lines.extend(_render_value_md(v, indent + 2))
            else:
                lines.append(f"{prefix}- {item}")
    else:
        lines.append(f"{prefix}{value}")
    return lines


def _render_citations_md(
    artifact: ArtifactRecord, media_map: dict[UUID, MediaAsset] | None = None
) -> list[str]:
    if not artifact.citations_json:
        return []
    lines = ["## Citations & Evidence", ""]
    for idx, cit in enumerate(artifact.citations_json, start=1):
        media_id_str = str(cit.get("media_id", ""))
        title = media_id_str
        if media_map:
            try:
                uid = UUID(media_id_str)
                if uid in media_map:
                    title = media_map[uid].title
            except ValueError:
                pass
        start_ms = int(cit.get("start_ms", 0))
        end_ms = int(cit.get("end_ms", start_ms))
        source = cit.get("source", "transcript")
        claim = cit.get("claim_text", "")
        evidence = cit.get("evidence_text", "")
        lines.append(
            f"{idx}. **{title}** `[{_format_ms(start_ms)} - {_format_ms(end_ms)}]` ({source})"
        )
        if claim:
            lines.append(f"   - Claim: {claim}")
        if evidence:
            lines.append(f"   - Evidence: {evidence}")
    lines.append("")
    return lines


class MarkdownWithFramesExporter:
    """Exports an ArtifactRecord to rich Markdown with timestamps and frame/citation references."""

    id: str = "markdown_with_frames"
    name: str = "Markdown with Frames"
    mime_type: str = "text/markdown"

    def export(
        self, artifact: ArtifactRecord, media_map: dict[UUID, MediaAsset] | None = None
    ) -> tuple[str, str]:
        content = artifact.content_json or {}
        title = str(content.get("title") or f"{artifact.skill_id} (v{artifact.version})")
        lines: list[str] = [
            f"# {title}",
            "",
            f"- **Skill**: `{artifact.skill_id}`",
            f"- **Renderer**: `{artifact.renderer_type}`",
            f"- **Version**: {artifact.version}",
            "",
        ]

        if "summary" in content:
            lines.extend(["## Summary", "", str(content["summary"]), ""])

        for key, val in content.items():
            if key in ("title", "summary"):
                continue
            lines.append(f"## {key.replace('_', ' ').title()}")
            lines.append("")
            lines.extend(_render_value_md(val))
            lines.append("")

        lines.extend(_render_citations_md(artifact, media_map))
        filename = f"{artifact.skill_id}-v{artifact.version}.md"
        return filename, "\n".join(lines).strip() + "\n"


class ObsidianNoteExporter:
    """Exports an ArtifactRecord as an Obsidian-flavored Markdown note with YAML frontmatter."""

    id: str = "obsidian_note"
    name: str = "Obsidian Note"
    mime_type: str = "text/markdown"

    def export(
        self, artifact: ArtifactRecord, media_map: dict[UUID, MediaAsset] | None = None
    ) -> tuple[str, str]:
        content = artifact.content_json or {}
        title = str(content.get("title") or f"{artifact.skill_id} v{artifact.version}")
        lines: list[str] = [
            "---",
            f'title: "{title.replace(chr(34), chr(39))}"',
            f"skill_id: {artifact.skill_id}",
            f"renderer_type: {artifact.renderer_type}",
            f"artifact_id: {artifact.id}",
            f"version: {artifact.version}",
            "tags:",
            "  - pacific-video",
            f"  - {artifact.skill_id}",
            "---",
            "",
            f"# {title}",
            "",
        ]

        if "summary" in content:
            lines.extend(["> [!summary] Overview", f"> {content['summary']}", ""])

        if media_map:
            lines.append("## Linked Media")
            lines.append("")
            for asset in media_map.values():
                lines.append(f"- [[{asset.title}]] (`{asset.id}`)")
            lines.append("")

        for key, val in content.items():
            if key in ("title", "summary"):
                continue
            lines.append(f"## {key.replace('_', ' ').title()}")
            lines.append("")
            lines.extend(_render_value_md(val))
            lines.append("")

        lines.extend(_render_citations_md(artifact, media_map))
        filename = f"{artifact.skill_id}-v{artifact.version}.obsidian.md"
        return filename, "\n".join(lines).strip() + "\n"


class JsonExporter:
    """Exports an ArtifactRecord as formatted JSON."""

    id: str = "json_export"
    name: str = "JSON Export"
    mime_type: str = "application/json"

    def export(
        self, artifact: ArtifactRecord, media_map: dict[UUID, MediaAsset] | None = None
    ) -> tuple[str, str]:
        payload = artifact.model_dump(mode="json")
        if media_map:
            payload["media_titles"] = {str(k): v.title for k, v in media_map.items()}
        filename = f"{artifact.skill_id}-v{artifact.version}.json"
        return filename, json.dumps(payload, indent=2, ensure_ascii=False)
