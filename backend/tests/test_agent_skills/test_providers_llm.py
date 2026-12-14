from __future__ import annotations

import math
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from google.genai import errors
from PIL import Image

from app.providers.llm.demo import DemoModelProvider
from app.providers.llm.google_genai import GoogleGenAIModelProvider
from app.skills.registry import SkillRegistry


def _cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


async def test_demo_provider_trigram_embeddings_rank_overlapping_terms_higher(
    demo_provider: DemoModelProvider,
) -> None:
    vecs = await demo_provider.embed_texts(
        [
            "gradient descent optimization loss function",
            "gradient descent learning rate loss",
            "kubernetes pod autoscaling yaml deployment",
        ]
    )
    assert len(vecs) == 3
    assert all(len(v) == 768 for v in vecs)
    for v in vecs:
        norm = math.sqrt(sum(x * x for x in v))
        assert abs(norm - 1.0) < 1e-6

    sim_related = _cosine(vecs[0], vecs[1])
    sim_unrelated = _cosine(vecs[0], vecs[2])
    assert sim_related > sim_unrelated


async def test_demo_provider_structured_output_satisfies_all_skill_schemas(
    demo_provider: DemoModelProvider,
    skill_registry: SkillRegistry,
) -> None:
    for manifest in skill_registry.list_manifests():
        skill = skill_registry.get(manifest.id)
        out = await demo_provider.generate_structured(
            prompt="Analyze video about distributed consensus.",
            schema=skill.output_schema,
        )
        ok, errs = skill_registry.validate_artifact(manifest.id, out)
        assert ok is True, f"{manifest.id} schema validation failed: {errs}"


async def test_demo_provider_inspect_images_reads_real_jpeg_dimensions(
    demo_provider: DemoModelProvider,
    tmp_path: Path,
) -> None:
    img_path = tmp_path / "frame_1000.jpg"
    Image.new("RGB", (640, 360), color=(20, 120, 200)).save(img_path, format="JPEG")

    obs = await demo_provider.inspect_images(
        image_paths=[img_path],
        question="What is on the screen?",
        timestamps_ms=[1000],
    )
    assert "640x360" in obs
    assert "1000ms" in obs


async def test_google_genai_retries_429_and_surfaces_402() -> None:
    provider = GoogleGenAIModelProvider(api_key="test-key", max_retries=2, base_delay=0.01)

    mock_client = MagicMock()
    err_429 = errors.APIError(429, {"error": {"message": "Rate limited"}})
    ok_resp = MagicMock(text="Recovered text")
    mock_client.models.generate_content.side_effect = [err_429, ok_resp]
    provider._client = mock_client

    out = await provider.generate_text("hello")
    assert out == "Recovered text"
    assert mock_client.models.generate_content.call_count == 2

    err_402 = errors.APIError(402, {"error": {"message": "Quota depleted"}})
    mock_client.models.generate_content.side_effect = err_402
    with pytest.raises(RuntimeError, match="402"):
        await provider.generate_text("hello")
