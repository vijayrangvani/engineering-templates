"""TEMPLATE: chunking that respects structure, with metadata on every chunk.

Shape:
  split by headings (keep the section title) -> recursive split each section to size -> Chunk(id, text, metadata)

Why not fixed-size only (llm/rag_qdrant.py)? Fixed windows cut sentences and tables in half.
Recursive splitting tries the biggest natural break first (paragraph -> line -> sentence -> word)
and only falls back to a smaller one when a piece is still too long.
"""
import re
from dataclasses import dataclass, field

SEPARATORS = ["\n\n", "\n", ". ", " "]          # biggest natural break first


@dataclass
class Chunk:
    id: str                                      # stable id: evals and citations point at it
    text: str
    metadata: dict = field(default_factory=dict)  # source, page, section… used for filters + citations


def recursive_split(text: str, size: int = 500, overlap: int = 50, seps: list[str] = SEPARATORS) -> list[str]:
    """Split on the largest separator that works; recurse into pieces that are still > size."""
    text = text.strip()
    if len(text) <= size:
        return [text] if text else []
    sep = next((s for s in seps if s in text), None)
    if sep is None:                              # no natural break left: hard cut with overlap
        step = size - overlap
        return [text[i : i + size] for i in range(0, len(text) - overlap, step)]
    pieces, current = [], ""
    for part in text.split(sep):
        candidate = f"{current}{sep}{part}" if current else part
        if len(candidate) <= size:
            current = candidate                  # keep packing small parts together
            continue
        if current:
            pieces.append(current)
        # a single part bigger than size: split it with the NEXT (smaller) separators
        current = part if len(part) <= size else ""
        if len(part) > size:
            pieces.extend(recursive_split(part, size, overlap, seps[seps.index(sep) + 1 :] or [" "]))
    if current:
        pieces.append(current)
    return [p.strip() for p in pieces if p.strip()]


def split_markdown(doc: str, source: str, size: int = 500) -> list[Chunk]:
    """Structure-aware: each chunk remembers its section heading (great for citations + filters)."""
    chunks: list[Chunk] = []
    # re.split with a capture group keeps the headings: ["intro", "# A", "body A", "## B", "body B"]
    parts = re.split(r"^(#{1,6} .+)$", doc, flags=re.MULTILINE)
    section = "intro"
    for part in parts:
        if re.match(r"^#{1,6} ", part):
            section = part.lstrip("#").strip()
            continue
        for i, piece in enumerate(recursive_split(part, size)):
            chunks.append(Chunk(f"{source}#{section}#{i}", piece, {"source": source, "section": section}))
    return chunks
