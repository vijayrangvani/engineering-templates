"""TEMPLATE: hybrid search = keyword (BM25) + vector, merged with Reciprocal Rank Fusion, with metadata filters.

Shape:
  index: chunks -> BM25 stats + vectors
  search(query, k, where): filter -> bm25 ranking + vector ranking -> RRF merge -> top-k

Why hybrid? Vectors find paraphrases ("refund" ~ "money back"); BM25 finds exact tokens vectors
miss (error codes, product IDs, names). RRF merges RANKS, so the two score scales never need matching.

In-memory and dependency-free so it runs in tests. In production the same ideas map to your
vector DB: Qdrant/pgvector filters = `where`, Qdrant sparse+dense query with fusion = `hybrid`.
"""
import math
import re
from collections import Counter
from collections.abc import Callable

from app.chunking import Chunk

Embedder = Callable[[list[str]], list[list[float]]]   # inject: real model in prod, fake in tests


def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def rrf(rankings: list[list[str]], k: int = 60) -> list[str]:
    """score(doc) = Σ 1 / (k + rank). k=60 is the usual default: dampens the gap between rank 1 and 2."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, doc_id in enumerate(ranking, start=1):
            scores[doc_id] = scores.get(doc_id, 0.0) + 1 / (k + rank)
    return sorted(scores, key=lambda d: scores[d], reverse=True)


class HybridIndex:
    def __init__(self, chunks: list[Chunk], embed: Embedder, k1: float = 1.5, b: float = 0.75):
        self.chunks = {c.id: c for c in chunks}
        self.embed = embed
        self.k1, self.b = k1, b                                  # BM25 knobs: term saturation, length normalisation
        self.tokens = {c.id: tokenize(c.text) for c in chunks}
        self.avg_len = sum(map(len, self.tokens.values())) / max(len(chunks), 1)
        df = Counter(t for toks in self.tokens.values() for t in set(toks))
        n = len(chunks)
        self.idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}   # rare words weigh more
        self.vectors = dict(zip(self.chunks, embed([c.text for c in chunks]), strict=True)) if chunks else {}

    def _allowed(self, where: dict | None) -> list[str]:
        """Metadata filter BEFORE ranking: a filtered-out chunk can never sneak into the answer."""
        if not where:
            return list(self.chunks)
        return [cid for cid, c in self.chunks.items() if all(c.metadata.get(k) == v for k, v in where.items())]

    def bm25(self, query: str, ids: list[str]) -> list[str]:
        q = tokenize(query)
        def score(cid: str) -> float:
            toks = self.tokens[cid]
            tf = Counter(toks)
            norm = self.k1 * (1 - self.b + self.b * len(toks) / self.avg_len)
            return sum(self.idf.get(t, 0) * tf[t] * (self.k1 + 1) / (tf[t] + norm) for t in q if t in tf)
        scored = [(score(cid), cid) for cid in ids]
        return [cid for s, cid in sorted(scored, reverse=True) if s > 0]   # no shared word -> not a keyword hit

    def vector(self, query: str, ids: list[str]) -> list[str]:
        qv = self.embed([query])[0]
        return sorted(ids, key=lambda cid: cosine(qv, self.vectors[cid]), reverse=True)

    def search(self, query: str, k: int = 5, where: dict | None = None, mode: str = "hybrid") -> list[Chunk]:
        ids = self._allowed(where)
        if mode == "bm25":
            ranked = self.bm25(query, ids)
        elif mode == "vector":
            ranked = self.vector(query, ids)
        else:
            ranked = rrf([self.bm25(query, ids), self.vector(query, ids)])
        return [self.chunks[cid] for cid in ranked[:k]]
