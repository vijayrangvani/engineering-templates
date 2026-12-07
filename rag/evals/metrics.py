"""Retrieval metrics. Each takes the ranked ids you retrieved and the set of ids that are actually relevant.

recall@k : did the right chunks make it into the top k?        (missed context -> wrong answer)
hit@k    : was at least ONE right chunk in the top k?
MRR      : 1 / rank of the first right chunk, averaged.        (rank 1 -> 1.0, rank 4 -> 0.25)
Measure retrieval separately from the answer: if recall is low, no prompt will fix the answer.
"""


def recall_at_k(retrieved: list[str], relevant: set[str], k: int) -> float:
    return len(set(retrieved[:k]) & relevant) / len(relevant) if relevant else 0.0


def hit_at_k(retrieved: list[str], relevant: set[str], k: int) -> float:
    return 1.0 if set(retrieved[:k]) & relevant else 0.0


def reciprocal_rank(retrieved: list[str], relevant: set[str]) -> float:
    for rank, doc_id in enumerate(retrieved, start=1):
        if doc_id in relevant:
            return 1 / rank
    return 0.0


def summarise(rows: list[tuple[list[str], set[str]]], k: int) -> dict[str, float]:
    n = len(rows)
    return {
        f"recall@{k}": sum(recall_at_k(r, rel, k) for r, rel in rows) / n,
        f"hit@{k}": sum(hit_at_k(r, rel, k) for r, rel in rows) / n,
        "mrr": sum(reciprocal_rank(r, rel) for r, rel in rows) / n,
    }
