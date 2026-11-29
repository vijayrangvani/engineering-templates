"""TEMPLATE: grounded answer with citations, plus a cheap faithfulness check.

Shape:
  retrieve top-k -> number the sources -> prompt "answer ONLY from sources, cite [n]" -> call LLM
  -> check every [n] cited exists -> refuse if nothing relevant was retrieved

The LLM client is injected (same pattern as llm-testing/): tests use a fake, prod uses OpenAI().
"""
import re

from app.search import HybridIndex

SYSTEM = (
    "Answer ONLY from the numbered sources. Cite every claim like [1]. "
    "If the sources don't contain the answer, reply exactly: I don't know."
)


def build_prompt(question: str, sources: list) -> str:
    blocks = [f"[{i}] ({c.metadata.get('source', '?')}) {c.text}" for i, c in enumerate(sources, start=1)]
    return "Sources:\n" + "\n\n".join(blocks) + f"\n\nQuestion: {question}"


def cited_numbers(text: str) -> set[int]:
    return {int(n) for n in re.findall(r"\[(\d+)\]", text)}


def answer(question: str, index: HybridIndex, llm, model: str = "gpt-4o-mini", k: int = 4, where: dict | None = None) -> dict:
    sources = index.search(question, k=k, where=where)
    if not sources:                                    # nothing to ground on: don't let the model guess
        return {"answer": "I don't know.", "sources": [], "faithful": True}
    resp = llm.chat.completions.create(
        model=model,
        temperature=0,                                 # repeatable answers make evals meaningful
        messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": build_prompt(question, sources)}],
    )
    text = resp.choices[0].message.content
    cites = cited_numbers(text)
    # cheap guard, not a full judge: an answer that cites nothing, or cites a source that doesn't exist, is suspect
    faithful = text.strip() == "I don't know." or (bool(cites) and cites <= set(range(1, len(sources) + 1)))
    return {"answer": text, "sources": [c.id for c in sources], "faithful": faithful}
