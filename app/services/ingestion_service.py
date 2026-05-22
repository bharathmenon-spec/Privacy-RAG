"""Secure document ingestion pipeline.

End-to-end flow (Feature 1):

    extract text
      -> normalize
      -> detect sensitive entities      (regex + spaCy + fuzzy)
      -> tokenize entities              (deterministic HMAC)
      -> store token mapping            (SQLite vault)
      -> build sanitized text           (raw values replaced by tokens)
      -> chunk sanitized text           (sentence-aware + overlap)
      -> embed chunks                   (all-MiniLM-L6-v2)
      -> store vectors in FAISS         (TOKENIZED text only)
      -> store metadata in SQLite

Hard invariant: a raw sensitive value is written to exactly ONE place —
the `tokens` vault. FAISS and the `chunks` table only see tokens.
"""
from __future__ import annotations

from app.retrieval.chunking import chunk_text
from app.retrieval.embeddings import embed
from app.retrieval.vector_store import get_vector_store
from app.security.detokenization import find_tokens
from app.security.entity_detection import detect_entities
from app.security.rbac import LEVEL_RANK
from app.security.tokenization import get_or_create_token
from app.storage.database import get_db
from app.utils.ids import new_document_id
from app.utils.normalize import normalize_document_text
from app.utils.text_extract import extract_text


def _max_level(levels: list[str]) -> str:
    """Highest sensitivity level in a list (L1 < L2 < L3)."""
    if not levels:
        return "L1"
    return max(levels, key=lambda lvl: LEVEL_RANK.get(lvl, 0))


def _chunk_level(text: str, db) -> str:
    """Sensitivity of a chunk = max level of the tokens it contains."""
    levels = []
    for tok in find_tokens(text):
        rec = db.get_token(tok)
        if rec:
            levels.append(rec["security_level"])
    return _max_level(levels)


def ingest_document(filename: str, content: bytes) -> dict:
    """Ingest one uploaded document and return a full ingestion report."""
    db = get_db()
    vector_store = get_vector_store()

    # 1-2. extract + normalize ------------------------------------------------
    raw_text = extract_text(filename, content)
    text = normalize_document_text(raw_text)
    if not text.strip():
        raise ValueError("No extractable text found in the document.")

    # 3. detect sensitive entities -------------------------------------------
    spans = detect_entities(text)

    # 4-5. tokenize + record mapping -----------------------------------------
    document_id = new_document_id()
    by_token: dict[str, dict] = {}
    replacements: list[tuple[int, int, str]] = []

    for span in spans:
        record = get_or_create_token(
            db, span["type"], span["text"],
            context_meta={"first_seen_in": filename},
        )
        replacements.append((span["start"], span["end"], record["token"]))
        agg = by_token.setdefault(record["token"], {
            "token": record["token"],
            "raw_value": record["raw_value"],
            "normalized_value": record["normalized_value"],
            "entity_type": record["entity_type"],
            "security_level": record["security_level"],
            "aliases": record["aliases"],
            "occurrences": 0,
            "detection_source": span["source"],
        })
        agg["occurrences"] += 1

    # 6. build sanitized text (replace right-to-left to keep offsets) --------
    sanitized = text
    for start, end, token in sorted(replacements, key=lambda r: -r[0]):
        sanitized = sanitized[:start] + token + sanitized[end:]

    document_level = _max_level([e["security_level"] for e in by_token.values()])

    # 7. chunk the sanitized text --------------------------------------------
    chunk_texts = chunk_text(sanitized)

    # 8. persist chunks + embed + index --------------------------------------
    chunk_records: list[dict] = []
    chunk_ids: list[int] = []
    for ctext in chunk_texts:
        level = _chunk_level(ctext, db)
        token_count = len(ctext.split())
        chunk_id = db.insert_chunk(document_id, filename, ctext,
                                   level, token_count)
        chunk_ids.append(chunk_id)
        chunk_records.append({
            "chunk_id": chunk_id, "security_level": level,
            "token_count": token_count, "text": ctext,
        })

    if chunk_ids:
        vectors = embed([c["text"] for c in chunk_records])
        vector_store.add(vectors, chunk_ids)

    # 9. persist document ----------------------------------------------------
    db.insert_document(document_id, filename, document_level, text, sanitized)

    return {
        "document_id": document_id,
        "filename": filename,
        "security_level": document_level,
        "original_text": text,
        "sanitized_text": sanitized,
        "entity_count": len(spans),
        "unique_entities": len(by_token),
        "chunk_count": len(chunk_records),
        "entities": sorted(by_token.values(),
                           key=lambda e: (e["entity_type"], e["raw_value"])),
        "chunks": chunk_records,
        "faiss_vectors_total": vector_store.size,
    }
