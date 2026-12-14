from __future__ import annotations

from app.core.protocols import TimelineRepository
from app.domain.models import ClaimCitation, ClaimVerificationReport, VisualObservation
from app.mcp_server.tools import verify_claims_against_repo


class ClaimVerifier:
    """Deterministic verifier ensuring every ClaimCitation is bounded and grounded."""

    async def verify_claims(
        self,
        repo: TimelineRepository,
        claims: list[ClaimCitation],
        visual_observations: list[VisualObservation] | None = None,
    ) -> ClaimVerificationReport:
        return await verify_claims_against_repo(
            repo=repo,
            claims=claims,
            visual_observations=visual_observations,
        )
