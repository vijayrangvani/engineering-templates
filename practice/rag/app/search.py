"""PRACTICE: hybrid search. Write it from the shape, then run: uv run pytest -q
Reference: rag/app/search.py (don't look until the tests pass).

Shape:
  tokenize(text) -> lowercase alphanumeric words
  cosine(a, b)   -> dot / (|a| * |b|), 0.0 if either is zero
  rrf(rankings, k=60) -> ids sorted by Σ 1 / (k + rank), rank starts at 1
  HybridIndex(chunks, embed):
      __init__ : store chunks by id, tokens per chunk, avg length, idf per term, vectors
      _allowed(where)  : ids whose metadata matches EVERY key in where (all ids if where is empty)
      bm25(query, ids) : BM25 ranking, drop chunks with score 0
      vector(query, ids): ids sorted by cosine to the query vector
      search(query, k=5, where=None, mode="hybrid") -> list[Chunk]   modes: bm25 | vector | hybrid
"""
from app.chunking import Chunk  # noqa: F401  (you'll need it)


def tokenize(text: str) -> list[str]:
    raise NotImplementedError  # TODO


def cosine(a: list[float], b: list[float]) -> float:
    raise NotImplementedError  # TODO


def rrf(rankings: list[list[str]], k: int = 60) -> list[str]:
    raise NotImplementedError  # TODO


class HybridIndex:
    def __init__(self, chunks, embed, k1: float = 1.5, b: float = 0.75):
        raise NotImplementedError  # TODO

    def search(self, query: str, k: int = 5, where: dict | None = None, mode: str = "hybrid"):
        raise NotImplementedError  # TODO
