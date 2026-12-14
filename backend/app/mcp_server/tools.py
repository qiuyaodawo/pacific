from __future__ import annotations

import re
from typing import Any
from uuid import UUID

from app.core.protocols import RetrieverProvider, TimelineRepository
from app.domain.models import (
    ArtifactRecord,
    ClaimCitation,
    ClaimVerificationReport,
    RetrievalQuery,
    VisualObservation,
)
from app.mcp_server.vision import VisionInspector
from app.skills.registry import SkillRegistry

_TOKEN_RE = re.compile(r"[a-z0-9\u4e00-\u9fff]{2,}")


def _tokenize(text: str) -> set[str]:
    return set(_TOKEN_RE.findall(text.lower()))


def _text_overlaps(evidence: str, corpus: str) -> bool:
    ev_clean = evidence.strip().lower()
    if not ev_clean:
        return False
    corpus_lower = corpus.lower()
    if ev_clean in corpus_lower:
        return True
    ev_tokens = _tokenize(ev_clean)
    if not ev_tokens:
        return False
    corpus_tokens = _tokenize(corpus_lower)
    return len(ev_tokens & corpus_tokens) >= 1


async def verify_claims_against_repo(
    repo: TimelineRepository,
    claims: list[ClaimCitation],
    visual_observations: list[VisualObservation] | None = None,
) -> ClaimVerificationReport:
    """Deterministic rule verification of ClaimCitations against TimelineRepository."""
    issues: list[str] = []
    verified_count = 0

    for idx, claim in enumerate(claims):
        media = await repo.get_media(claim.media_id)
        if media is None:
            issues.append(f"Claim #{idx + 1}: unknown media_id '{claim.media_id}'.")
            continue

        if claim.start_ms < 0 or claim.end_ms < claim.start_ms or claim.end_ms > media.duration_ms:
            issues.append(
                f"Claim #{idx + 1}: timestamp range [{claim.start_ms}, {claim.end_ms}] "
                f"out of bounds [0, {media.duration_ms}] for media '{claim.media_id}'."
            )
            continue

        if not claim.evidence_text.strip():
            issues.append(f"Claim #{idx + 1}: empty evidence_text.")
            continue

        grounded = False

        if claim.source in ("transcript", "both"):
            segments = await repo.get_transcript_range(
                claim.media_id, claim.start_ms, claim.end_ms
            )
            if segments:
                combined = " ".join(seg.content for seg in segments)
                if _text_overlaps(claim.evidence_text, combined):
                    grounded = True

        if not grounded and claim.source in ("vision", "both"):
            obs_list: list[VisualObservation] = list(visual_observations or [])
            list_obs_fn = getattr(repo, "list_visual_observations", None)
            if callable(list_obs_fn):
                repo_obs = await list_obs_fn(claim.media_id)
                obs_list.extend(repo_obs)

            for obs in obs_list:
                if (
                    obs.media_id == claim.media_id
                    and obs.end_ms >= claim.start_ms
                    and obs.start_ms <= claim.end_ms
                    and _text_overlaps(claim.evidence_text, obs.observation_text)
                ):
                    grounded = True
                    break

        if grounded:
            verified_count += 1
        else:
            issues.append(
                f"Claim #{idx + 1}: no grounded {claim.source} evidence in "
                f"[{claim.start_ms}, {claim.end_ms}] for '{claim.claim_text[:60]}'."
            )

    return ClaimVerificationReport(
        passed=(len(issues) == 0),
        total_claims=len(claims),
        verified_claims=verified_count,
        issues=issues,
    )


class PacificToolbox:
    """Implements all 9 standard Pacific MCP tools over core Protocols."""

    def __init__(
        self,
        repo: TimelineRepository,
        retriever: RetrieverProvider,
        skill_registry: SkillRegistry,
        vision_inspector: VisionInspector,
        retriever_map: dict[str, RetrieverProvider] | None = None,
    ) -> None:
        self.repo = repo
        self.retriever = retriever
        self.skill_registry = skill_registry
        self.vision_inspector = vision_inspector
        self.retriever_map = retriever_map or {retriever.id: retriever}
        self._artifact_versions: dict[tuple[str, str], int] = {}

    async def workspace_list_media(self, workspace_id: str) -> list[dict[str, Any]]:
        assets = await self.repo.list_media(UUID(workspace_id))
        return [
            {
                "id": str(a.id),
                "title": a.title,
                "duration_ms": a.duration_ms,
                "ingest_status": a.ingest_status,
                "summary": a.metadata.get("l2_summary", ""),
            }
            for a in assets
        ]

    async def timeline_get_chapters(self, media_id: str) -> list[dict[str, Any]]:
        chapters = await self.repo.get_chapters(UUID(media_id))
        return [
            {
                "id": ch.id,
                "start_ms": ch.start_ms,
                "end_ms": ch.end_ms,
                "title": ch.title,
                "summary": ch.summary,
                "keywords": ch.keywords,
            }
            for ch in chapters
        ]

    async def timeline_search(
        self,
        workspace_id: str,
        query: str,
        media_ids: list[str] | None = None,
        start_ms: int | None = None,
        end_ms: int | None = None,
        top_k: int = 5,
        strategy: str | None = None,
    ) -> list[dict[str, Any]]:
        active_retriever = (
            self.retriever_map.get(strategy, self.retriever) if strategy else self.retriever
        )
        rq = RetrievalQuery(
            workspace_id=UUID(workspace_id),
            query=query,
            media_ids=[UUID(m) for m in media_ids] if media_ids else None,
            start_ms=start_ms,
            end_ms=end_ms,
            top_k=top_k,
        )
        hits = await active_retriever.search(rq)
        return [h.model_dump(mode="json") for h in hits]

    async def timeline_read_transcript(
        self, media_id: str, start_ms: int, end_ms: int
    ) -> list[dict[str, Any]]:
        segments = await self.repo.get_transcript_range(UUID(media_id), start_ms, end_ms)
        return [s.model_dump(mode="json") for s in segments]

    async def vision_list_keyframes(
        self, media_id: str, start_ms: int, end_ms: int
    ) -> list[dict[str, Any]]:
        mid = UUID(media_id)
        keyframes = await self.repo.list_keyframes(mid, start_ms=start_ms, end_ms=end_ms)
        return [
            {
                "timestamp_ms": kf.timestamp_ms,
                "thumb_url": f"/api/media/{mid}/keyframes/{kf.thumb_path.split('/')[-1]}",
                "scene_score": kf.scene_score,
            }
            for kf in keyframes
        ]

    async def vision_inspect_frames(
        self,
        media_id: str,
        start_ms: int,
        end_ms: int,
        question: str,
        max_frames: int = 4,
    ) -> dict[str, Any]:
        return await self.vision_inspector.inspect_frames(
            media_id=UUID(media_id),
            start_ms=start_ms,
            end_ms=end_ms,
            question=question,
            max_frames=max_frames,
        )

    async def skill_load(self, skill_id: str) -> dict[str, Any]:
        skill = self.skill_registry.get(skill_id)
        return {
            "manifest": skill.manifest.model_dump(mode="json"),
            "instructions": skill.instructions,
            "output_schema": skill.output_schema,
        }

    async def artifact_write_or_patch(
        self,
        session_id: str,
        skill_id: str,
        renderer_type: str,
        content_json: dict[str, Any],
        citations: list[dict[str, Any]],
    ) -> dict[str, Any]:
        try:
            valid, errors = self.skill_registry.validate_artifact(skill_id, content_json)
            if not valid:
                raise ValueError(f"Artifact schema validation failed for '{skill_id}': {errors}")
        except KeyError:
            pass

        key = (session_id, skill_id)
        version = self._artifact_versions.get(key, 0) + 1
        self._artifact_versions[key] = version

        record = ArtifactRecord(
            session_id=UUID(session_id),
            skill_id=skill_id,
            renderer_type=renderer_type,
            version=version,
            content_json=content_json,
            citations_json=citations,
        )
        saved = await self.repo.save_artifact(record)
        return saved.model_dump(mode="json")

    async def claim_verify_deterministic(
        self, media_id: str, claims: list[dict[str, Any]]
    ) -> dict[str, Any]:
        parsed: list[ClaimCitation] = []
        for raw in claims:
            item = dict(raw)
            if "media_id" not in item or not item["media_id"]:
                item["media_id"] = media_id
            parsed.append(ClaimCitation.model_validate(item))
        report = await verify_claims_against_repo(self.repo, parsed)
        return report.model_dump(mode="json")
