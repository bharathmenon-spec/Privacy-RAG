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
      -> store metadata in SQLite       (incl. folder / department / tags)

Hard invariant: a raw sensitive value is written to exactly ONE place —
the `tokens` vault. FAISS and the `chunks` table only see tokens.

Hierarchical knowledge base (added): every document belongs to a folder.
Documents inherit their folder's department by default and, when no folder
is given, land in `Public` so the original pipeline keeps working.

Intelligent analysis (NEW): automatically detects document type, sensitive
data categories, and suggests appropriate security levels for any document.
"""
from __future__ import annotations

from typing import Optional

from app.retrieval.chunking import chunk_text
from app.retrieval.embeddings import embed
from app.retrieval.vector_store import get_vector_store
from app.security.detokenization import find_tokens
from app.security.entity_detection import detect_entities, detect_entities_fast
from app.security.rbac import LEVEL_RANK
from app.security.tokenization import get_or_create_token
from app.storage.database import get_db
from app.utils.ids import new_document_id
from app.utils.normalize import normalize_document_text
from app.utils.text_extract import extract_text
from app.utils.document_analysis import generate_document_metadata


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


def _resolve_folder(db, folder_id: Optional[int]) -> dict:
    """Resolve the target folder, defaulting to `Public` (Feature 12)."""
    if folder_id is not None:
        folder = db.get_folder(folder_id)
        if folder is None:
            raise ValueError(f"Folder id {folder_id} does not exist.")
        return folder
    folder = db.get_folder_by_path("/Public")
    if folder is None:
        raise ValueError("Default 'Public' folder is missing.")
    return folder


def _resolve_department(explicit: Optional[str], folder: dict) -> str:
    """Department for the document: explicit value, else inherited from folder."""
    if explicit:
        return explicit.strip()
    depts = folder.get("allowed_departments") or []
    return depts[0] if depts else ""


def ingest_document(filename: str, content: bytes,
                    folder_id: Optional[int] = None,
                    department: Optional[str] = None,
                    security_level: Optional[str] = None,
                    tags: Optional[list[str]] = None,
                    owner_user_id: Optional[int] = None,
                    skip_analysis: bool = False) -> dict:
    """Ingest one uploaded document and return a full ingestion report.

    All metadata arguments are optional — calling `ingest_document(filename,
    content)` behaves exactly as before, placing the document in `Public`.
    
    Parameters:
    - skip_analysis: If True, skips intelligent document analysis for faster ingestion.
      Set to True when security_level is explicitly provided.
    """
    db = get_db()
    vector_store = get_vector_store()

    # 0. resolve the destination folder + inherited metadata -----------------
    folder = _resolve_folder(db, folder_id)
    folder_id = folder["id"]
    department = _resolve_department(department, folder)
    tags = [t.strip() for t in (tags or []) if t and t.strip()]

    # 1-2. extract + normalize ------------------------------------------------
    raw_text = extract_text(filename, content)
    text = normalize_document_text(raw_text)
    if not text.strip():
        raise ValueError("No extractable text found in the document.")

    # INTELLIGENT ANALYSIS: Auto-detect document type and sensitivity -------
    # Skip analysis if security_level is explicit or skip_analysis=True
    if not security_level and not skip_analysis:
        doc_metadata = generate_document_metadata(text, filename)
        security_level = doc_metadata["suggested_security_level"]
        tags = tags or []
        tags.append(f"Type:{doc_metadata['document_type']}")
        tags.extend([f"Contains:{cat}" for cat in doc_metadata["data_categories"][:3]])
        tags = list(set(tags))  # deduplicate
    else:
        # Use minimal metadata when analysis is skipped
        doc_metadata = {
            "document_type": "Unknown",
            "type_confidence": 0.0,
            "data_categories": [],
            "suggested_security_level": security_level or "L1",
            "sensitive_entities": {},
        }

    # 3. detect sensitive entities -------------------------------------------
    # Use fast regex-only detection when security level is explicit
    if skip_analysis:
        spans = detect_entities_fast(text)
    else:
        spans = detect_entities(text)

    # 4-5. tokenize + record mapping -----------------------------------------
    document_id = new_document_id()
    by_token: dict[str, dict] = {}
    replacements: list[tuple[int, int, str]] = []

    for span in spans:
        record = get_or_create_token(
            db, span["type"], span["text"],
            context_meta={"first_seen_in": filename,
                          "folder": folder["path"],
                          "department": department,
                          "document_type": doc_metadata["document_type"]},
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

    # Document level = max of (token sensitivity, intelligent analysis, explicit level, folder min).
    candidate_levels = [e["security_level"] for e in by_token.values()]
    candidate_levels.append(security_level)  # from intelligent analysis
    if folder["minimum_clearance"] in LEVEL_RANK:
        candidate_levels.append(folder["minimum_clearance"])
    document_level = _max_level(candidate_levels)

    # 7. chunk the sanitized text - use normal chunking for all documents ----
    chunk_texts = chunk_text(sanitized)

    # 8. persist chunks + embed + index --------------------------------------
    chunk_records: list[dict] = []
    chunk_ids: list[int] = []
    for ctext in chunk_texts:
        level = _chunk_level(ctext, db)
        token_count = len(ctext.split())
        chunk_id = db.insert_chunk(document_id, filename, ctext, level,
                                   token_count, folder_id=folder_id,
                                   department=department)
        chunk_ids.append(chunk_id)
        chunk_records.append({
            "chunk_id": chunk_id, "security_level": level,
            "token_count": token_count, "text": ctext,
        })

    if chunk_ids:
        vectors = embed([c["text"] for c in chunk_records])
        vector_store.add(vectors, chunk_ids)

    # 9. persist document ----------------------------------------------------
    db.insert_document(document_id, filename, document_level, text, sanitized,
                       folder_id=folder_id, department=department,
                       owner_user_id=owner_user_id, tags=tags)

    return {
        "document_id": document_id,
        "filename": filename,
        "security_level": document_level,
        "folder_id": folder_id,
        "folder_path": folder["path"],
        "department": department,
        "tags": tags,
        "original_text": text,
        "sanitized_text": sanitized,
        "entity_count": len(spans),
        "unique_entities": len(by_token),
        "chunk_count": len(chunk_records),
        "document_type": doc_metadata["document_type"],
        "document_type_confidence": doc_metadata["type_confidence"],
        "sensitive_entities": doc_metadata["sensitive_entities"],
        "data_categories": doc_metadata["data_categories"],
        "entities": sorted(by_token.values(),
                           key=lambda e: (e["entity_type"], e["raw_value"])),
        "chunks": chunk_records,
        "faiss_vectors_total": vector_store.size,
    }
