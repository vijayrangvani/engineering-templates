"""Runs offline: hash embedder + fake LLM, no API key, no server."""
from types import SimpleNamespace

import pymupdf
import pytest

from app.answer import answer
from app.chunking import Chunk, recursive_split, split_markdown
from app.embedders import hash_embed
from app.pdf_ingest import ingest_pdf
from app.search import HybridIndex, rrf
from evals.metrics import hit_at_k, recall_at_k, reciprocal_rank
from evals.run_eval import HERE, evaluate


class FakeLLM:
    def __init__(self, reply: str):
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))
        self.reply = reply

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self.reply))])


def test_recursive_split_respects_size_and_keeps_all_words():
    text = "\n\n".join(f"Paragraph {i}. " + "word " * 40 for i in range(5))
    pieces = recursive_split(text, size=120)
    assert all(len(p) <= 120 for p in pieces)
    assert sum(p.count("word") for p in pieces) == 200          # nothing dropped


def test_markdown_chunks_carry_section():
    chunks = split_markdown("# Refunds\nWithin 30 days.\n# Shipping\nNext day.", source="faq.md")
    assert [(c.id, c.metadata["section"]) for c in chunks] == [("faq.md#Refunds#0", "Refunds"), ("faq.md#Shipping#0", "Shipping")]


def test_rrf_rewards_agreement():
    # "b" is 2nd in both lists, "a" is 1st in one and missing from the other -> b wins
    assert rrf([["a", "b"], ["c", "b"]])[0] == "b"


def test_bm25_finds_exact_code_and_filter_excludes():
    chunks = [Chunk("1", "Error E1042 payment timeout", {"lang": "en"}), Chunk("2", "Shipping takes three days", {"lang": "en"}),
              Chunk("3", "Error E1042 Zahlung", {"lang": "de"})]
    index = HybridIndex(chunks, hash_embed)
    assert index.search("E1042", k=1, mode="bm25")[0].id in {"1", "3"}
    assert [c.id for c in index.search("E1042", k=5, where={"lang": "de"})] == ["3"]


def test_metrics():
    assert recall_at_k(["a", "x", "b"], {"a", "b"}, k=2) == 0.5
    assert hit_at_k(["x", "a"], {"a"}, k=1) == 0.0
    assert reciprocal_rank(["x", "y", "a"], {"a"}) == pytest.approx(1 / 3)


def test_eval_runs_and_hybrid_is_not_worse_than_vector():
    chunks = split_markdown((HERE / "corpus.md").read_text(), source="corpus.md")
    import json
    data = [json.loads(line) for line in (HERE / "dataset.jsonl").read_text().splitlines() if line.strip()]
    report = evaluate(HybridIndex(chunks, hash_embed), data, k=3)
    assert report["hybrid"]["recall@3"] >= report["vector"]["recall@3"]


def test_pdf_text_and_table_get_page_numbers(tmp_path):
    path = tmp_path / "doc.pdf"
    with pymupdf.open() as doc:
        doc.new_page().insert_text((72, 72), "Page one text about refunds.")
        doc.new_page().insert_text((72, 72), "Page two text about shipping.")
        doc.save(path)
    chunks = ingest_pdf(str(path))
    assert [(c.metadata["page"], "refunds" in c.text) for c in chunks] == [(1, True), (2, False)]


def test_pdf_table_becomes_one_markdown_chunk(tmp_path):
    path = tmp_path / "table.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page()
        for r, row in enumerate([["Plan", "Price"], ["Basic", "10"], ["Pro", "25"]]):
            for c, value in enumerate(row):
                cell = pymupdf.Rect(72 + c * 120, 100 + r * 24, 192 + c * 120, 124 + r * 24)
                page.draw_rect(cell, width=1)                       # ruled cells -> detectable table
                page.insert_text((cell.x0 + 4, cell.y0 + 16), value)
        doc.save(path)
    chunks = ingest_pdf(str(path))
    assert [c.metadata["kind"] for c in chunks] == ["table"]       # not duplicated as plain text
    assert chunks[0].text.splitlines()[0] == "| Plan | Price |"


def test_answer_grounded_and_faithfulness_flag():
    index = HybridIndex(split_markdown((HERE / "corpus.md").read_text(), "corpus.md"), hash_embed)
    good = answer("What does E1042 mean?", index, FakeLLM("The gateway timed out [1]."))
    assert good["faithful"] and good["sources"]
    bad = answer("What does E1042 mean?", index, FakeLLM("It means timeout."))   # no citation
    assert not bad["faithful"]
