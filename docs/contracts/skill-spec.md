# Pacific Declarative Skill Specification

Each skill resides in `skills/<skill-id>/` with 3 files:

1. `manifest.yaml`:
```yaml
id: string
name: string
version: "1.0.0"
description: string
scope: single | workspace | single_or_workspace
default_track: fast_chat | deep_skill_graph
vision_mode: low | on_demand | high
allowed_tools:
  - timeline_get_chapters
  - ...
artifact_renderer: structured_report | study_deck | comparison_matrix | markdown
critic_checklist:
  - string
exporters:
  - markdown_with_frames
  - obsidian_note
  - json_export
```

2. `SKILL.md`: Markdown instructions guiding Planner, Executor, and Critic.
3. `schema.json`: JSON Schema (Draft 2020-12 / Draft-07 compatible) defining `content_json` for the frontend renderer.
