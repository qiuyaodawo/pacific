from __future__ import annotations

import math
import re
from collections import Counter
from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.protocols import ModelProvider
from app.db.models import MediaAssetORM, SemanticChapterORM
from app.domain.models import RetrievalHit, RetrievalQuery, SemanticChapter

_TOKEN_RE = re.compile(r"[A-Za-z0-9_\u4e00-\u9fff]{2,}")


def _tokenize(text: str) -> list[str]:
    return [tok.lower() for tok in _TOKEN_RE.findall(text)]


def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    """Compute cosine similarity between two equal-length float vectors."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b, strict=True))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def lexical_bm25_score(
    query: str,
    document: str,
    avg_doc_len: float = 60.0,
    k1: float = 1.5,
    b: float = 0.75,
) -> float:
    """Compute a deterministic BM25-like lexical overlap score."""
    q_tokens = _tokenize(query)
    d_tokens = _tokenize(document)
    if not q_tokens or not d_tokens:
        return 0.0
    tf_map = Counter(d_tokens)
    dl = len(d_tokens)
    norm_factor = k1 * (1.0 - b + b * (dl / max(1.0, avg_doc_len)))
    score = 0.0
    for term in set(q_tokens):
        tf = tf_map.get(term, 0)
        if tf > 0:
            score += (tf * (k1 + 1.0)) / (tf + norm_factor)
    return score


def rrf_fuse(
    ranked_lists: list[list[tuple[int, float]]],
    k: int = 60,
) -> list[tuple[int, float]]:
    """Reciprocal Rank Fusion over multiple (item_id, score) ranked lists."""
    if k < 0:
        raise ValueError("k must be non-negative")
    fused: dict[int, float] = {}
    for lst in ranked_lists:
        # Sort deterministically by (-score, item_id) and deduplicate within each list
        ordered = sorted(lst, key=lambda pair: (-pair[1], pair[0]))
        seen: set[int] = set()
        rank = 0
        for item_id, _ in ordered:
            if item_id in seen:
                continue
            seen.add(item_id)
            rank += 1
            fused[item_id] = fused.get(item_id, 0.0) + (1.0 / (k + rank))
    return sorted(fused.items(), key=lambda pair: (-pair[1], pair[0]))


class PGHierarchicalHybridRetriever:
    """Hybrid vector + lexical retriever using pgvector/tsvector on PG and cosine+BM25 on SQLite."""

    id: str = "pg_hierarchical_hybrid"
    name: str = "PG Hierarchical Hybrid"
    description: str = (
        "Hierarchical chapter retriever combining 768-dim vector similarity and lexical search via RRF."
    )

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        model_provider: ModelProvider | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._model_provider = model_provider

    async def index_chapters(
        self,
        media_id: UUID,
        chapters: list[SemanticChapter],
        embeddings: list[list[float]] | None = None,
    ) -> int:
        if embeddings is None and self._model_provider is not None and chapters:
            texts = [
                f"{ch.title}\n{ch.summary}\n{' '.join(ch.keywords)}".strip()
                for ch in chapters
            ]
            embeddings = await self._model_provider.embed_texts(texts)

        if embeddings is not None and len(embeddings) != len(chapters):
            raise ValueError(
                f"embeddings length ({len(embeddings)}) != chapters length ({len(chapters)})"
            )

        async with self._session_factory() as session:
            await session.execute(
                delete(SemanticChapterORM).where(SemanticChapterORM.media_id == media_id)
            )
            rows: list[SemanticChapterORM] = []
            for idx, ch in enumerate(chapters):
                emb = embeddings[idx] if embeddings is not None else None
                rows.append(
                    SemanticChapterORM(
                        media_id=media_id,
                        start_ms=ch.start_ms,
                        end_ms=ch.end_ms,
                        title=ch.title,
                        summary=ch.summary,
                        keywords=list(ch.keywords),
                        embedding=emb,
                    )
                )
            session.add_all(rows)
            await session.flush()

            dialect_name = session.bind.dialect.name if session.bind else ""
            if dialect_name == "postgresql" and rows:
                await session.execute(
                    update(SemanticChapterORM)
                    .where(SemanticChapterORM.media_id == media_id)
                    .values(
                        search_tsv=func.to_tsvector(
                            "simple",
                            SemanticChapterORM.title + " " + SemanticChapterORM.summary,
                        )
                    )
                )
            await session.commit()
            return len(rows)

    async def search(self, query: RetrievalQuery) -> list[RetrievalHit]:
        query_vec: list[float] | None = None
        if self._model_provider is not None and query.query.strip():
            vecs = await self._model_provider.embed_texts([query.query])
            if vecs:
                query_vec = vecs[0]

        async with self._session_factory() as session:
            dialect_name = session.bind.dialect.name if session.bind else ""

            base_filters = [MediaAssetORM.workspace_id == query.workspace_id]
            if query.media_ids:
                base_filters.append(SemanticChapterORM.media_id.in_(query.media_ids))
            if query.start_ms is not None:
                base_filters.append(SemanticChapterORM.end_ms >= query.start_ms)
            if query.end_ms is not None:
                base_filters.append(SemanticChapterORM.start_ms <= query.end_ms)

            if dialect_name == "postgresql":
                return await self._search_postgres(session, query, query_vec, base_filters)
            return await self._search_sqlite(session, query, query_vec, base_filters)

    async def _search_postgres(
        self,
        session: AsyncSession,
        query: RetrievalQuery,
        query_vec: list[float] | None,
        base_filters: list[object],
    ) -> list[RetrievalHit]:
        candidate_k = max(20, query.top_k * 4)
        ranked_lists: list[list[tuple[int, float]]] = []
        row_map: dict[int, tuple[SemanticChapterORM, str]] = {}

        if query_vec is not None:
            dist_expr = SemanticChapterORM.embedding.cosine_distance(query_vec)
            vec_stmt = (
                select(SemanticChapterORM, MediaAssetORM.title, dist_expr.label("dist"))
                .join(MediaAssetORM, SemanticChapterORM.media_id == MediaAssetORM.id)
                .where(*base_filters, SemanticChapterORM.embedding.is_not(None))
                .order_by(dist_expr.asc())
                .limit(candidate_k)
            )
            vec_rows = (await session.execute(vec_stmt)).all()
            vec_ranked: list[tuple[int, float]] = []
            for ch_row, media_title, dist in vec_rows:
                row_map[ch_row.id] = (ch_row, media_title)
                vec_ranked.append((ch_row.id, 1.0 - float(dist or 0.0)))
            if vec_ranked:
                ranked_lists.append(vec_ranked)

        if query.query.strip():
            ts_q = func.plainto_tsquery("simple", query.query)
            rank_expr = func.ts_rank_cd(SemanticChapterORM.search_tsv, ts_q)
            lex_stmt = (
                select(SemanticChapterORM, MediaAssetORM.title, rank_expr.label("rank"))
                .join(MediaAssetORM, SemanticChapterORM.media_id == MediaAssetORM.id)
                .where(*base_filters, SemanticChapterORM.search_tsv.op("@@")(ts_q))
                .order_by(rank_expr.desc())
                .limit(candidate_k)
            )
            lex_rows = (await session.execute(lex_stmt)).all()
            lex_ranked: list[tuple[int, float]] = []
            for ch_row, media_title, rank in lex_rows:
                row_map[ch_row.id] = (ch_row, media_title)
                lex_ranked.append((ch_row.id, float(rank or 0.0)))
            if lex_ranked:
                ranked_lists.append(lex_ranked)

        if not ranked_lists:
            return []

        fused = rrf_fuse(ranked_lists)[: query.top_k]
        hits: list[RetrievalHit] = []
        for ch_id, score in fused:
            ch_row, media_title = row_map[ch_id]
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

    async def _search_sqlite(
        self,
        session: AsyncSession,
        query: RetrievalQuery,
        query_vec: list[float] | None,
        base_filters: list[object],
    ) -> list[RetrievalHit]:
        stmt = (
            select(SemanticChapterORM, MediaAssetORM.title)
            .join(MediaAssetORM, SemanticChapterORM.media_id == MediaAssetORM.id)
            .where(*base_filters)
            .order_by(SemanticChapterORM.start_ms.asc())
        )
        rows = (await session.execute(stmt)).all()
        if not rows:
            return []

        row_map: dict[int, tuple[SemanticChapterORM, str]] = {}
        vec_ranked: list[tuple[int, float]] = []
        lex_ranked: list[tuple[int, float]] = []

        for ch_row, media_title in rows:
            row_map[ch_row.id] = (ch_row, media_title)
            if query_vec is not None and ch_row.embedding is not None:
                sim = cosine_similarity(query_vec, ch_row.embedding)
                vec_ranked.append((ch_row.id, sim))
            doc_text = f"{ch_row.title} {ch_row.summary} {' '.join(ch_row.keywords or [])}"
            lex_score = lexical_bm25_score(query.query, doc_text)
            if lex_score > 0.0:
                lex_ranked.append((ch_row.id, lex_score))

        ranked_lists: list[list[tuple[int, float]]] = []
        if vec_ranked:
            ranked_lists.append(vec_ranked)
        if lex_ranked:
            ranked_lists.append(lex_ranked)

        # Fallback if query had no lexical overlap and no embeddings
        if not ranked_lists:
            ranked_lists.append([(ch_row.id, 0.0) for ch_row, _ in rows])

        fused = rrf_fuse(ranked_lists)[: query.top_k]
        hits: list[RetrievalHit] = []
        for ch_id, score in fused:
            ch_row, media_title = row_map[ch_id]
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
