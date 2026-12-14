from __future__ import annotations

import asyncio
from uuid import uuid4

from hypothesis import given, settings
from hypothesis import strategies as st

from app.domain.models import ClaimCitation, MediaAsset, TranscriptSegment
from app.runtimes.verifier import ClaimVerifier
from tests.test_agent_skills.conftest import InMemoryTimelineRepo


def _make_repo_with_transcript(duration_ms: int = 50_000) -> tuple[InMemoryTimelineRepo, object]:
    repo = InMemoryTimelineRepo()
    ws_id = uuid4()
    mid = uuid4()
    repo.media[mid] = MediaAsset(
        id=mid,
        workspace_id=ws_id,
        source_type="local_file",
        source_uri="/tmp/sample.mp4",
        content_hash="h1",
        title="Sample",
        duration_ms=duration_ms,
        ingest_status="ready",
    )
    repo.transcripts[mid] = [
        TranscriptSegment(
            id=1,
            media_id=mid,
            start_ms=0,
            end_ms=duration_ms,
            content="Transformer self attention computes scaled dot product weights.",
        )
    ]
    return repo, mid


@given(
    bad_start=st.integers(min_value=-100_000, max_value=-1),
    bad_end=st.integers(min_value=0, max_value=50_000),
)
@settings(max_examples=25)
def test_claim_verifier_rejects_negative_start(bad_start: int, bad_end: int) -> None:
    repo, mid = _make_repo_with_transcript(50_000)
    verifier = ClaimVerifier()
    claim = ClaimCitation(
        media_id=mid,
        start_ms=bad_start,
        end_ms=bad_end,
        source="transcript",
        evidence_text="Transformer self attention",
        claim_text="Attention uses dot product",
    )
    report = asyncio.run(verifier.verify_claims(repo, [claim]))
    assert report.passed is False
    assert report.verified_claims == 0
    assert len(report.issues) == 1


@given(
    start_ms=st.integers(min_value=0, max_value=50_000),
    overshoot=st.integers(min_value=1, max_value=100_000),
)
@settings(max_examples=25)
def test_claim_verifier_rejects_end_past_duration(start_ms: int, overshoot: int) -> None:
    duration_ms = 50_000
    repo, mid = _make_repo_with_transcript(duration_ms)
    verifier = ClaimVerifier()
    claim = ClaimCitation(
        media_id=mid,
        start_ms=start_ms,
        end_ms=duration_ms + overshoot,
        source="transcript",
        evidence_text="Transformer self attention",
        claim_text="Attention uses dot product",
    )
    report = asyncio.run(verifier.verify_claims(repo, [claim]))
    assert report.passed is False
    assert report.verified_claims == 0


@given(
    a=st.integers(min_value=0, max_value=50_000),
    b=st.integers(min_value=0, max_value=50_000),
)
@settings(max_examples=25)
def test_claim_verifier_accepts_bounded_grounded_citations(a: int, b: int) -> None:
    start_ms, end_ms = min(a, b), max(a, b)
    repo, mid = _make_repo_with_transcript(50_000)
    verifier = ClaimVerifier()
    claim = ClaimCitation(
        media_id=mid,
        start_ms=start_ms,
        end_ms=end_ms,
        source="transcript",
        evidence_text="scaled dot product",
        claim_text="Self attention uses scaled dot product",
    )
    report = asyncio.run(verifier.verify_claims(repo, [claim]))
    assert report.passed is True
    assert report.verified_claims == 1
    assert report.issues == []


def test_claim_verifier_rejects_unknown_media_and_empty_evidence() -> None:
    repo, mid = _make_repo_with_transcript(50_000)
    verifier = ClaimVerifier()

    unknown_claim = ClaimCitation(
        media_id=uuid4(),
        start_ms=0,
        end_ms=1000,
        source="transcript",
        evidence_text="Transformer",
        claim_text="Unknown media",
    )
    empty_ev_claim = ClaimCitation(
        media_id=mid,
        start_ms=0,
        end_ms=1000,
        source="transcript",
        evidence_text="   ",
        claim_text="Empty evidence",
    )
    report = asyncio.run(verifier.verify_claims(repo, [unknown_claim, empty_ev_claim]))
    assert report.passed is False
    assert report.total_claims == 2
    assert report.verified_claims == 0
    assert len(report.issues) == 2
