"""FastAPI routes for the Secure RAG Gateway."""
from __future__ import annotations

import logging
import os

from fastapi import APIRouter, File, HTTPException, UploadFile

from app import config
from app.models.schemas import QueryRequest
from app.retrieval.vector_store import get_vector_store
from app.security.rbac import ROLE_NAMES, can_reveal, is_valid_role, policy_table
from app.services import llm_client
from app.services.ingestion_service import ingest_document
from app.services.query_service import answer_query
from app.storage.database import get_db

logger = logging.getLogger(__name__)
router = APIRouter()

_SUPPORTED_EXT = (".txt", ".pdf", ".docx",
                  ".png", ".jpg", ".jpeg", ".tiff", ".tif", ".bmp", ".webp")


# --- health / stats -------------------------------------------------------
@router.get("/health")
def health() -> dict:
    db = get_db()
    stats = db.stats()
    return {
        "status": "ok",
        "llm_available": llm_client.is_available(),
        "llm_provider": llm_client.active_provider(),
        "llm_model": llm_client.active_model(),
        "documents": stats["documents"],
        "tokens": stats["tokens"],
        "chunks": stats["chunks"],
        "faiss_vectors": get_vector_store().size,
    }


@router.get("/stats")
def stats() -> dict:
    db = get_db()
    return {**db.stats(),
            "faiss_vectors": get_vector_store().size,
            "llm_available": llm_client.is_available(),
            "llm_provider": llm_client.active_provider()}


# --- ingestion ------------------------------------------------------------
@router.post("/ingest")
async def ingest(file: UploadFile = File(...)) -> dict:
    filename = file.filename or "upload.txt"
    if not filename.lower().endswith(_SUPPORTED_EXT):
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type. Supported: {_SUPPORTED_EXT}",
        )
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Empty file.")
    try:
        return ingest_document(filename, content)
    except Exception as exc:  # surfaced to the UI
        logger.exception("Ingestion failed")
        raise HTTPException(status_code=500, detail=f"Ingestion failed: {exc}")


@router.post("/ingest-samples")
def ingest_samples() -> dict:
    """Load every bundled sample document (one-click demo setup)."""
    sample_dir = config.SAMPLE_DOCS_DIR
    if not sample_dir.exists():
        raise HTTPException(status_code=404, detail="Sample folder missing.")
    reports = []
    for name in sorted(os.listdir(sample_dir)):
        if not name.lower().endswith(_SUPPORTED_EXT):
            continue
        with open(sample_dir / name, "rb") as fh:
            content = fh.read()
        try:
            r = ingest_document(name, content)
            reports.append({"filename": name, "ok": True,
                            "document_id": r["document_id"],
                            "entities": r["unique_entities"],
                            "chunks": r["chunk_count"]})
        except Exception as exc:
            reports.append({"filename": name, "ok": False, "error": str(exc)})
    return {"ingested": reports}


# --- query ----------------------------------------------------------------
@router.post("/query")
def query(req: QueryRequest) -> dict:
    if not is_valid_role(req.role):
        raise HTTPException(status_code=400,
                            detail="role must be one of L0, L1, L2, L3.")
    return answer_query(req.query.strip(), req.role)


# --- documents ------------------------------------------------------------
@router.get("/documents")
def documents() -> dict:
    return {"documents": get_db().get_documents()}


@router.get("/documents/{document_id}")
def document(document_id: str) -> dict:
    doc = get_db().get_document(document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    return doc


@router.delete("/documents/{document_id}")
def delete_document(document_id: str,
                    user: dict = Depends(auth.require_current_user)) -> dict:
    """Delete a document and cascade through chunks, FAISS vectors and any
    tokens that are no longer referenced anywhere. **L3 Super Admin only.**
    """
    if user["clearance_level"] != "L3":
        raise HTTPException(
            status_code=403,
            detail="Only an L3 Super Admin may delete documents.")
    db = get_db()
    try:
        report = db.delete_document(document_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    vectors_removed = get_vector_store().remove_ids(report["chunk_ids"])
    llm_client.clear_cache()  # cached answers may reference the deleted doc
    return {"status": "deleted",
            "document_id": document_id,
            "chunks_deleted": report["chunks_deleted"],
            "tokens_deleted": report["tokens_deleted"],
            "faiss_vectors_removed": vectors_removed}


# --- token vault ----------------------------------------------------------
@router.get("/tokens")
def tokens(role: str = "L3") -> dict:
    """Token vault, with values masked according to the requested role.

    This proves RBAC even on the raw vault view: a low-clearance role sees
    the token + type but not the underlying sensitive value.
    """
    if not is_valid_role(role):
        role = "L0"
    out = []
    for t in get_db().all_tokens():
        visible = can_reveal(role, t["security_level"])
        out.append({
            "token": t["token"],
            "entity_type": t["entity_type"],
            "normalized_value": t["normalized_value"],
            "security_level": t["security_level"],
            "aliases": t["aliases"],
            "visible": visible,
            "raw_value": t["raw_value"] if visible
            else f"[hidden — requires {t['security_level']}]",
        })
    return {"role": role, "role_name": ROLE_NAMES.get(role, role),
            "count": len(out), "tokens": out}


# --- audit ----------------------------------------------------------------
@router.get("/audit")
def audit(limit: int = 100) -> dict:
    return {"audit_log": get_db().get_audit(limit=limit)}


# --- RBAC policy ----------------------------------------------------------
@router.get("/rbac/policy")
def rbac_policy() -> dict:
    return {"roles": ROLE_NAMES, "policy": policy_table()}


# --- reset (demo convenience) --------------------------------------------
@router.post("/reset")
def reset() -> dict:
    get_db().reset()
    get_vector_store().reset()
    llm_client.clear_cache()
    return {"status": "reset", "message": "All documents, tokens, chunks, "
            "audit entries and cached answers cleared."}
