"""Semantic-friendly chunking.

Chunks are built from whole sentences (never split mid-sentence) and
consecutive chunks overlap by a configurable number of words so context
that straddles a boundary is not lost.

Each chunk carries metadata: document_id, security_level, token_count.
The text being chunked here is ALREADY tokenized — no raw secrets enter
a chunk, and therefore none enter FAISS.
"""
from __future__ import annotations

from app import config
from app.utils.normalize import split_sentences


def chunk_text(text: str,
               chunk_size: int = config.CHUNK_SIZE_WORDS,
               overlap: int = config.CHUNK_OVERLAP_WORDS) -> list[str]:
    """Split sanitized text into overlapping, sentence-aligned chunks."""
    sentences = split_sentences(text)
    if not sentences:
        return []

    chunks: list[str] = []
    current: list[str] = []
    current_words = 0

    for sentence in sentences:
        words = len(sentence.split())

        if current and current_words + words > chunk_size:
            chunks.append(" ".join(current))
            # Build the overlap window from trailing sentences.
            window: list[str] = []
            window_words = 0
            for prev in reversed(current):
                if window_words >= overlap:
                    break
                window.insert(0, prev)
                window_words += len(prev.split())
            current = window
            current_words = window_words

        current.append(sentence)
        current_words += words

    if current:
        chunks.append(" ".join(current))

    # De-duplicate while preserving order (overlap can repeat short chunks).
    seen: set[str] = set()
    unique: list[str] = []
    for c in chunks:
        if c not in seen:
            seen.add(c)
            unique.append(c)
    return unique
