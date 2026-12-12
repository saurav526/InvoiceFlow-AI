"""Deterministic 384-dim text embeddings for pgvector vendor/invoice indexing."""

import hashlib
import math


def compute_text_embedding(text: str, dim: int = 384) -> list[float]:
    """Compute a normalized 384-dimensional feature-hashed embedding for vendor/invoice text.

    Uses signed n-gram hashing so it runs locally with zero external model downloads
    while preserving cosine similarity in pgvector for vendor/invoice matching.
    """
    vec = [0.0] * dim
    cleaned = " ".join(text.lower().strip().split())
    if not cleaned:
        return vec

    tokens = cleaned.split()
    ngrams = list(tokens)
    for token in tokens:
        for i in range(max(1, len(token) - 2)):
            ngrams.append(token[i : i + 3])

    for gram in ngrams:
        digest = hashlib.blake2b(gram.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "little") % dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign

    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [round(v / norm, 6) for v in vec]
    return vec
