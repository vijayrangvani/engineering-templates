"""Embedders with one shape: list[str] -> list[vector]. Swap them without touching search code.

hash_embed: free, offline, deterministic. Only matches shared WORDS (no meaning), so it's for
tests and wiring checks, never for judging retrieval quality.
"""
import hashlib

from app.search import tokenize


def hash_embed(texts: list[str], dim: int = 256) -> list[list[float]]:
    out = []
    for text in texts:
        v = [0.0] * dim
        for tok in tokenize(text):
            v[int(hashlib.md5(tok.encode(), usedforsecurity=False).hexdigest(), 16) % dim] += 1.0   # "hashing trick" bag of words
        out.append(v)
    return out


def openai_embedder(model: str = "text-embedding-3-small"):
    # imported lazily: tests never need the package configured
    from openai import OpenAI

    client = OpenAI()

    def embed(texts: list[str]) -> list[list[float]]:
        resp = client.embeddings.create(model=model, input=texts)   # one batched request
        return [d.embedding for d in resp.data]

    return embed
