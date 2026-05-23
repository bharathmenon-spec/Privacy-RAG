"""Sentence-transformer embeddings (all-MiniLM-L6-v2).

The model is loaded lazily and cached as a process-wide singleton so the
heavy import/download happens once. Vectors are L2-normalized so a FAISS
inner-product index behaves as cosine similarity.
"""
from __future__ import annotations

import logging

import numpy as np

from app import config

logger = logging.getLogger(__name__)

_model = None


def get_model():
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        logger.info("Loading embedding model '%s' ...", config.EMBEDDING_MODEL)
        _model = SentenceTransformer(config.EMBEDDING_MODEL)
    return _model


def embed(texts: list[str]) -> np.ndarray:
    """Embed a batch of texts -> float32 array of normalized vectors.
    
    Uses optimized batch processing with larger batch sizes for faster throughput.
    For very small texts, uses batch_size of 1 to reduce latency overhead.
    """
    if not texts:
        return np.zeros((0, config.EMBEDDING_DIM), dtype="float32")
    
    model = get_model()
    
    # Adaptive batch size: smaller batches for fewer texts to reduce latency
    if len(texts) <= 5:
        batch_size = 1
    elif len(texts) <= 16:
        batch_size = 4
    else:
        batch_size = 32
    
    vectors = model.encode(
        texts,
        batch_size=batch_size,
        normalize_embeddings=True,   # => inner product == cosine similarity
        convert_to_numpy=True,
        show_progress_bar=False,
    )
    return np.asarray(vectors, dtype="float32")


def embed_one(text: str) -> np.ndarray:
    """Embed a single string -> shape (1, dim) float32 array."""
    return embed([text])
