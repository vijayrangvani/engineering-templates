"""TEMPLATE: retrieval eval: compare bm25 vs vector vs hybrid on a labelled question set.

Run from rag/:
  uv run python -m evals.run_eval                      # offline hash embedder (wiring check only)
  OPENAI_API_KEY=... uv run python -m evals.run_eval --embedder openai --min-recall 0.8

Grow dataset.jsonl from real user questions; label which chunk ids answer each one.
--min-recall makes it a gate: exit code 1 fails CI when a chunking/embedding change hurts retrieval.
"""
import argparse
import json
from pathlib import Path

from app.chunking import split_markdown
from app.embedders import hash_embed, openai_embedder
from app.search import HybridIndex
from evals.metrics import summarise

HERE = Path(__file__).parent


def evaluate(index: HybridIndex, dataset: list[dict], k: int) -> dict[str, dict[str, float]]:
    report = {}
    for mode in ("bm25", "vector", "hybrid"):
        rows = [([c.id for c in index.search(d["question"], k=k, mode=mode)], set(d["relevant"])) for d in dataset]
        report[mode] = summarise(rows, k)
    return report


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--embedder", choices=["hash", "openai"], default="hash")
    p.add_argument("-k", type=int, default=3)
    p.add_argument("--min-recall", type=float, default=0.0, help="fail if hybrid recall@k is below this")
    args = p.parse_args()

    chunks = split_markdown((HERE / "corpus.md").read_text(), source="corpus.md")
    embed = hash_embed if args.embedder == "hash" else openai_embedder()
    index = HybridIndex(chunks, embed)
    dataset = [json.loads(line) for line in (HERE / "dataset.jsonl").read_text().splitlines() if line.strip()]

    report = evaluate(index, dataset, args.k)
    for mode, scores in report.items():
        print(f"{mode:7} " + "  ".join(f"{name}={value:.2f}" for name, value in scores.items()))
    recall = report["hybrid"][f"recall@{args.k}"]
    return 0 if recall >= args.min_recall else 1


if __name__ == "__main__":
    raise SystemExit(main())
