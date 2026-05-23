"""FAISS vector store.

A single `IndexIDMap2` wrapping an `IndexFlatIP` (inner product). Because
embeddings are L2-normalized, inner product == cosine similarity.

The integer IDs stored in FAISS are the SQLite `chunk_id`s, so a search
result maps straight back to a chunk row.

Privacy invariant: every vector here was produced from TOKENIZED text.
The index never contains a raw sensitive value.
"""
from __future__ import annotations

import logging
import os
import threading

import faiss
import numpy as np

from app import config

logger = logging.getLogger(__name__)


class VectorStore:
    def __init__(self, dim: int = config.EMBEDDING_DIM,
                 path: str = config.FAISS_INDEX_PATH):
        self.dim = dim
        self.path = path
        self._lock = threading.Lock()
        self.index = self._load_or_create()

    def _load_or_create(self) -> faiss.Index:
        if os.path.exists(self.path):
            try:
                logger.info("Loading FAISS index from %s", self.path)
                return faiss.read_index(self.path)
            except Exception as exc:
                logger.warning("Could not read FAISS index (%s); rebuilding.", exc)
        return faiss.IndexIDMap2(faiss.IndexFlatIP(self.dim))

    @property
    def size(self) -> int:
        return int(self.index.ntotal)

    def add(self, vectors: np.ndarray, ids: list[int]) -> None:
        """Add chunk vectors keyed by their SQLite chunk_id."""
        if len(ids) == 0:
            return
        with self._lock:
            self.index.add_with_ids(
                np.ascontiguousarray(vectors, dtype="float32"),
                np.asarray(ids, dtype="int64"),
            )
            self._persist()

    def search(self, vector: np.ndarray, k: int) -> list[tuple[int, float]]:
        """Return up to k (chunk_id, cosine_score) pairs, best first."""
        if self.size == 0:
            return []
        k = min(k, self.size)
        scores, ids = self.index.search(
            np.ascontiguousarray(vector, dtype="float32"), k
        )
        results: list[tuple[int, float]] = []
        for cid, score in zip(ids[0], scores[0]):
            if cid != -1:
                results.append((int(cid), float(score)))
        return results

    def remove_ids(self, ids: list[int]) -> int:
        """Remove vectors by their chunk_id. Returns the count removed.

        `IndexIDMap2` supports `remove_ids` via an `IDSelectorBatch`, which
        is what we use here so a document delete can scrub FAISS in place.
        """
        if not ids:
            return 0
        with self._lock:
            selector = faiss.IDSelectorBatch(
                np.asarray(ids, dtype="int64")
            )
            removed = int(self.index.remove_ids(selector))
            self._persist()
        return removed
    
    def reset(self) -> None:
        with self._lock:
            self.index = faiss.IndexIDMap2(faiss.IndexFlatIP(self.dim))
            self._persist()

    def _persist(self) -> None:
        faiss.write_index(self.index, self.path)


# --- module-level singleton ----------------------------------------------
_store: VectorStore | None = None


def get_vector_store() -> VectorStore:
    global _store
    if _store is None:
        _store = VectorStore()
    return _store
