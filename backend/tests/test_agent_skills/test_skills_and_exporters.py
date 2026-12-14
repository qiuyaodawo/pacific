from __future__ import annotations

import json
from uuid import uuid4

from app.domain.models import ArtifactRecord, MediaAsset
from app.skills.exporters import (
    JsonExporter,
    MarkdownWithFramesExporter,
    ObsidianNoteExporter,
)
from app.skills.registry import SkillRegistry


def test_skill_registry_loads_and_reloads_all_three_skills(skill_registry: SkillRegistry) -> None:
    manifests = skill_registry.list_manifests()
    ids = {m.id for m in manifests}
    assert ids == {"course-study-notes", "multi-video-comparison", "tech-debug-screencast"}

    course = skill_registry.get("course-study-notes")
    assert course.manifest.artifact_renderer == "study_deck"
    assert "Course Study Notes" in course.instructions

    debug = skill_registry.get("tech-debug-screencast")
    assert debug.manifest.vision_mode == "high"
    assert debug.manifest.artifact_renderer == "structured_report"

    cmp_skill = skill_registry.get("multi-video-comparison")
    assert cmp_skill.manifest.scope == "workspace"
    assert cmp_skill.manifest.artifact_renderer == "comparison_matrix"

    reloaded = skill_registry.reload()
    assert len(reloaded) == 3


def test_skill_registry_validates_artifact_schema(skill_registry: SkillRegistry) -> None:
    valid_payload = {
        "title": "Optimization Notes",
        "summary": "Covers gradient descent.",
        "concepts": [
            {
                "term": "Learning Rate",
                "definition": "Step size parameter.",
                "media_id": str(uuid4()),
                "timestamp_ms": 5000,
            }
        ],
        "flashcards": [
            {
                "front": "What does gradient descent minimize?",
                "back": "The loss function.",
                "media_id": str(uuid4()),
                "start_ms": 1000,
                "end_ms": 10000,
            }
        ],
        "quiz_questions": [
            {
                "question": "Which parameter controls step size?",
                "options": ["Learning rate", "Batch norm"],
                "answer_index": 0,
                "explanation": "Learning rate scales the gradient update.",
            }
        ],
    }
    ok, errs = skill_registry.validate_artifact("course-study-notes", valid_payload)
    assert ok is True
    assert errs == []

    bad_payload = {"title": "Missing required fields"}
    ok_bad, errs_bad = skill_registry.validate_artifact("course-study-notes", bad_payload)
    assert ok_bad is False
    assert len(errs_bad) >= 1


def test_exporters_produce_expected_formats() -> None:
    media_id = uuid4()
    artifact = ArtifactRecord(
        session_id=uuid4(),
        skill_id="course-study-notes",
        renderer_type="study_deck",
        version=2,
        content_json={"title": "Lecture Deck", "summary": "Key takeaways"},
        citations_json=[
            {
                "media_id": str(media_id),
                "start_ms": 1000,
                "end_ms": 5000,
                "source": "transcript",
                "claim_text": "Loss decreases",
                "evidence_text": "Gradient descent minimizes loss",
            }
        ],
    )
    media_map = {
        media_id: MediaAsset(
            id=media_id,
            workspace_id=uuid4(),
            source_type="local_file",
            source_uri="/tmp/v.mp4",
            content_hash="h",
            title="ML Lecture 1",
            duration_ms=10000,
        )
    }

    md_exp = MarkdownWithFramesExporter()
    fn, md_content = md_exp.export(artifact, media_map)
    assert fn == "course-study-notes-v2.md"
    assert "# Lecture Deck" in md_content
    assert "ML Lecture 1" in md_content

    obs_exp = ObsidianNoteExporter()
    obs_fn, obs_content = obs_exp.export(artifact, media_map)
    assert obs_fn == "course-study-notes-v2.obsidian.md"
    assert "---" in obs_content
    assert "[[ML Lecture 1]]" in obs_content

    json_exp = JsonExporter()
    j_fn, j_content = json_exp.export(artifact, media_map)
    assert j_fn == "course-study-notes-v2.json"
    parsed = json.loads(j_content)
    assert parsed["skill_id"] == "course-study-notes"
    assert parsed["media_titles"][str(media_id)] == "ML Lecture 1"
