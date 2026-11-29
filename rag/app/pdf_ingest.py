"""TEMPLATE: PDF -> page text + tables, each tagged with its page number.

Shape:
  open -> for each page: text (minus table areas) + tables as markdown -> Chunk(metadata: source, page, kind)

Tables become markdown so the LLM can read rows and columns; flattening them into plain text
mixes up cells. Scanned PDFs have no text layer: page.get_text() returns "" -> you need OCR.
"""
import pymupdf  # PyMuPDF (import name used to be `fitz`)

from app.chunking import Chunk, recursive_split


def table_to_markdown(rows: list[list]) -> str:
    rows = [[("" if c is None else str(c)).replace("\n", " ").strip() for c in r] for r in rows]
    keep = [i for i in range(len(rows[0])) if any(r[i] for r in rows)]   # drop empty columns (border artefacts)
    rows = [[r[i] for i in keep] for r in rows]
    header, *body = rows
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(r) + " |" for r in body]
    return "\n".join(lines)


def ingest_pdf(path: str, size: int = 500) -> list[Chunk]:
    chunks: list[Chunk] = []
    source = path.rsplit("/", 1)[-1]
    with pymupdf.open(path) as doc:
        for page_no, page in enumerate(doc, start=1):   # humans count pages from 1: cite that
            tables = page.find_tables().tables
            for t_i, table in enumerate(tables):
                md = table_to_markdown(table.extract())
                # a table is ONE chunk: splitting it separates rows from their header
                chunks.append(Chunk(f"{source}#p{page_no}#t{t_i}", md, {"source": source, "page": page_no, "kind": "table"}))
            # text OUTSIDE the tables only: otherwise every table is indexed twice (once flattened)
            boxes = [pymupdf.Rect(t.bbox) for t in tables]
            blocks = page.get_text("blocks")             # (x0, y0, x1, y1, text, block_no, type)
            text = "\n".join(b[4] for b in blocks if not any(pymupdf.Rect(b[:4]).intersects(r) for r in boxes))
            if not text.strip():
                continue                                 # likely a scanned page -> OCR needed
            for i, piece in enumerate(recursive_split(text, size)):
                chunks.append(Chunk(f"{source}#p{page_no}#{i}", piece, {"source": source, "page": page_no, "kind": "text"}))
    return chunks
