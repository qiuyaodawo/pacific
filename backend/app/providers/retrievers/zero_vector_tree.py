from __future__ import annotations

from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import MediaAssetORM, SemanticChapterORM
from app.domain.models import RetrievalHit, RetrievalQuery, SemanticChapter
from app.providers.retrievers.pg_hierarchical_hybrid import lexical_bm25_score


class ZeroVectorTreeRetriever:
    """Zero-vector chapter tree + lexical search baseline retriever."""

    id: str = "zero_vector_tree"
    name: str = "Zero-Vector Chapter Tree"
    description: str = (
        "Baseline retriever using hierarchical chapter summaries and lexical BM25 overlap without vectors."
    )

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def index_chapters(
        self,
        media_id: UUID,
        chapters: list[SemanticChapter],
        embeddings: list[list[float]] | None = None,
    ) -> int:
        async with self._session_factory() as session:
            await session.execute(
                delete(SemanticChapterORM).where(SemanticChapterORM.media_id == media_id)
            )
            rows = [
                SemanticChapterORM(
                    media_id=media_id,
                    start_ms=ch.start_ms,
                    end_ms=ch.end_ms,
                    title=ch.title,
                    summary=ch.summary,
                    keywords=list(ch.keywords),
                    embedding=None,
                )
                for ch in chapters
            ]
            session.add_all(rows)
            await session.commit()
            return len(rows)

    async def search(self, query: RetrievalQuery) -> list[RetrievalHit]:
        async with self._session_factory() as session:
            filters = [MediaAssetORM.workspace_id == query.workspace_id]
            if query.media_ids:
                filters.append(SemanticChapterORM.media_id.in_(query.media_ids))
            if query.start_ms is not None:
                filters.append(SemanticChapterORM.end_ms >= query.start_ms)
            if query.end_ms is not None:
                filters.append(SemanticChapterORM.start_ms <= query.end_ms)

            stmt = (
                select(SemanticChapterORM, MediaAssetORM.title)
                .join(MediaAssetORM, SemanticChapterORM.media_id == MediaAssetORM.id)
                .where(*filters)
                .order_by(SemanticChapterORM.start_ms.asc())
            )
            rows = (await session.execute(stmt)).all()
            if not rows:
                return []

            scored: list[tuple[float, SemanticChapterORM, str]] = []
            for ch_row, media_title in rows:
                doc = f"{ch_row.title} {ch_row.summary} {' '.join(ch_row.keywords or [])}"
                score = lexical_bm25_score(query.query, doc)
                scored.append((score, ch_row, media_title))

            scored.sort(key=lambda item: (-item[0], item[1].start_ms, item[1].id))
            hits: list[RetrievalHit] = []
            for score, ch_row, media_title in scored[: query.top_k]:
                hits.append(
                    RetrievalHit(
                        media_id=ch_row.media_id,
                        media_title=media_title,
                        chapter_id=ch_row.id,
                        start_ms=ch_row.start_ms,
                        end_ms=ch_row.end_ms,
                        title=ch_row.title,
                        summary=ch_row.summary,
                        snippet=ch_row.summary[:220],
                        score=score,
                        strategy=self.id,
                    )
                )
            return hits
