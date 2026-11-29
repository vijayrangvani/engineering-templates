"""Same checks as rag/tests for search. Uses a tiny word-count embedder, no API key."""
from app.chunking import Chunk
from app.search import HybridIndex, cosine, rrf, tokenize


def embed(texts):
    vocab = ["error", "e1042", "payment", "shipping", "days", "refund"]
    return [[tokenize(t).count(w) for w in vocab] for t in texts]


CHUNKS = [
    Chunk("1", "Error E1042 payment timeout", {"lang": "en"}),
    Chunk("2", "Shipping takes three days", {"lang": "en"}),
    Chunk("3", "Error E1042 Zahlung", {"lang": "de"}),
]


def test_tokenize_and_cosine():
    assert tokenize("Error E1042!") == ["error", "e1042"]
    assert cosine([1, 0], [1, 0]) == 1.0 and cosine([0, 0], [1, 0]) == 0.0


def test_rrf_rewards_agreement():
    assert rrf([["a", "b"], ["c", "b"]])[0] == "b"


def test_bm25_exact_match_and_no_zero_scores():
    hits = HybridIndex(CHUNKS, embed).search("shipping", k=5, mode="bm25")
    assert [c.id for c in hits] == ["2"]


def test_filter_applies_before_ranking():
    hits = HybridIndex(CHUNKS, embed).search("E1042", k=5, where={"lang": "de"})
    assert [c.id for c in hits] == ["3"]
