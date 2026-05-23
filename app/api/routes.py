"""FastAPI routes for the Secure RAG Gateway.

Authentication note: the original endpoints stay backward compatible.
`/query`, `/ingest` and `/documents` work both for legacy unauthenticated
callers (the old `role` flow, scoped to the `Public` namespace) and for
authenticated callers presenting a Bearer JWT — in which case the user's
live clearance and department drive folder-level RBAC.
"""
from __future__ import annotations

import logging
import os
from typing import Optional

from fastapi import (APIRouter, Depends, File, Form, HTTPException, Request,
                     UploadFile)

from app import config
from app.models.schemas import (FolderCreate, LoginRequest, QueryRequest,
                                RegisterRequest)
from app.retrieval.vector_store import get_vector_store
from app.security import auth
from app.security.rbac import (ROLE_NAMES, can_access_folder, can_reveal,
                               is_valid_role, policy_table)
from app.services import llm_client
from app.services.ingestion_service import ingest_document
from app.services.query_service import answer_query
from app.storage.database import get_db

logger = logging.getLogger(__name__)
router = APIRouter()

_SUPPORTED_EXT = (".txt", ".pdf", ".docx", ".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tiff")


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
        "folders": stats["folders"],
        "users": stats["users"],
        "faiss_vectors": get_vector_store().size,
    }


@router.get("/stats")
def stats() -> dict:
    db = get_db()
    return {**db.stats(),
            "faiss_vectors": get_vector_store().size,
            "llm_available": llm_client.is_available(),
            "llm_provider": llm_client.active_provider()}


# --- authentication -------------------------------------------------------
@router.post("/auth/login")
def login(req: LoginRequest) -> dict:
    user = auth.authenticate(req.username, req.password)
    if not user:
        raise HTTPException(status_code=401,
                            detail="Invalid username or password.")
    token = auth.create_access_token(user["id"], user["username"])
    return {"access_token": token, "token_type": "bearer",
            "user": auth.public_user(user)}


@router.get("/auth/me")
def auth_me(user: dict = Depends(auth.require_current_user)) -> dict:
    return auth.public_user(user)


@router.post("/auth/register")
def register(req: RegisterRequest,
             admin: dict = Depends(auth.require_current_user)) -> dict:
    """Create a new user account. Restricted to L3 (Super Admin)."""
    if admin["clearance_level"] != "L3":
        raise HTTPException(status_code=403,
                            detail="Only an L3 Super Admin may create users.")
    if not is_valid_role(req.clearance_level):
        raise HTTPException(status_code=400,
                            detail="clearance_level must be L0/L1/L2/L3.")
    if get_db().get_user_by_username(req.username.strip()):
        raise HTTPException(status_code=409, detail="Username already exists.")
    user = get_db().create_user(
        username=req.username.strip(),
        password_hash=auth.hash_password(req.password),
        department=req.department.strip(),
        clearance_level=req.clearance_level,
    )
    return auth.public_user(user)


# --- folders --------------------------------------------------------------
def _folder_view(folder: dict, user: Optional[dict]) -> dict:
    """A folder dict annotated with whether the current user may access it."""
    if user:
        accessible = can_access_folder(
            user["clearance_level"], user.get("department"),
            folder["minimum_clearance"], folder["allowed_departments"])
    else:
        # Legacy / anonymous callers only ever see the Public namespace.
        accessible = not folder["allowed_departments"] and \
            folder["minimum_clearance"] == "L0"
    return {**folder, "accessible": accessible}


@router.get("/folders")
def list_folders(request: Request) -> dict:
    """The full folder tree, each node flagged accessible for the caller."""
    user = auth.get_current_user_optional(request)
    db = get_db()
    folders = [_folder_view(f, user) for f in db.get_folders()]
    for f in folders:
        f["document_count"] = db.count_documents_in_folder(f["id"])
    return {"folders": folders}


@router.post("/folders")
def create_folder(req: FolderCreate,
                   user: dict = Depends(auth.require_current_user)) -> dict:
    db = get_db()
    if req.parent_id is not None:
        parent = db.get_folder(req.parent_id)
        if not parent:
            raise HTTPException(status_code=404, detail="Parent folder not found.")
        if not can_access_folder(user["clearance_level"],
                                 user.get("department"),
                                 parent["minimum_clearance"],
                                 parent["allowed_departments"]):
            raise HTTPException(status_code=403,
                                detail="You cannot create folders here.")
    elif user["clearance_level"] not in ("L2", "L3"):
        raise HTTPException(status_code=403,
                            detail="Only L2+ users may create top-level folders.")
    try:
        folder = db.create_folder(
            name=req.name, parent_id=req.parent_id,
            minimum_clearance=req.minimum_clearance,
            allowed_departments=req.allowed_departments)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return folder


@router.delete("/folders/{folder_id}")
def delete_folder(folder_id: int,
                  user: dict = Depends(auth.require_current_user)) -> dict:
    if user["clearance_level"] != "L3":
        raise HTTPException(status_code=403,
                            detail="Only an L3 Super Admin may delete folders.")
    try:
        get_db().delete_folder(folder_id)
    except ValueError as exc:
        # Refuses when the folder still has subfolders or documents.
        raise HTTPException(status_code=409, detail=str(exc))
    return {"status": "deleted", "folder_id": folder_id}


@router.get("/folders/{folder_id}/documents")
def folder_documents(folder_id: int, request: Request) -> dict:
    db = get_db()
    folder = db.get_folder(folder_id)
    if not folder:
        raise HTTPException(status_code=404, detail="Folder not found.")
    user = auth.get_current_user_optional(request)
    view = _folder_view(folder, user)
    if not view["accessible"]:
        raise HTTPException(
            status_code=403,
            detail=f"Access denied to namespace '{folder['path']}'.")
    return {"folder": folder,
            "documents": db.get_documents(folder_ids=[folder_id])}


# --- ingestion ------------------------------------------------------------
@router.post("/ingest")
async def ingest(request: Request,
                 file: UploadFile = File(...),
                 folder_id: Optional[int] = Form(None),
                 department: Optional[str] = Form(None),
                 security_level: Optional[str] = Form(None),
                 tags: Optional[str] = Form(None)) -> dict:
    """
    Ingest a document (TXT, PDF, DOCX) or image (JPG, PNG, etc.).
    
    For images: First upload may take longer (OCR model initialization).
    Subsequent uploads are faster.
    """
    filename = file.filename or "upload.txt"
    if not filename.lower().endswith(_SUPPORTED_EXT):
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type. Supported: {_SUPPORTED_EXT}",
        )
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Empty file.")

    user = auth.get_current_user_optional(request)
    db = get_db()

    # If a target folder is named, an authenticated caller must be allowed in.
    if folder_id is not None and user is not None:
        folder = db.get_folder(folder_id)
        if not folder:
            raise HTTPException(status_code=404, detail="Folder not found.")
        if not can_access_folder(user["clearance_level"],
                                 user.get("department"),
                                 folder["minimum_clearance"],
                                 folder["allowed_departments"]):
            raise HTTPException(
                status_code=403,
                detail=f"You cannot ingest into '{folder['path']}'.")

    tag_list = [t.strip() for t in (tags or "").split(",") if t.strip()]
    level = security_level if is_valid_role(security_level or "") else None
    try:
        return ingest_document(
            filename, content,
            folder_id=folder_id,
            department=department,
            security_level=level,
            tags=tag_list,
            owner_user_id=user["id"] if user else None,
            skip_analysis=bool(level),  # Skip analysis if level is explicit
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:  # surfaced to the UI
        logger.exception("Ingestion failed")
        raise HTTPException(status_code=500, detail=f"Ingestion failed: {exc}")


@router.post("/ingest-samples")
def ingest_samples() -> dict:
    """Load every bundled sample document into the Public folder (demo setup)."""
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
def query(req: QueryRequest, request: Request) -> dict:
    """Run the secure query pipeline.

    If a Bearer token is present the authenticated user's live clearance and
    department drive folder RBAC; otherwise the legacy `role` field is used
    and the request is scoped to the Public namespace.
    """
    user = auth.get_current_user_optional(request)
    if user is None and not is_valid_role(req.role):
        raise HTTPException(status_code=400,
                            detail="role must be one of L0, L1, L2, L3.")
    return answer_query(req.query.strip(), role=req.role,
                        folder_id=req.folder_id, user=user)


# --- documents ------------------------------------------------------------
@router.get("/documents")
def documents(request: Request) -> dict:
    """List ingested documents.

    Authenticated callers only see documents in folders they may access;
    anonymous callers retain the original (unfiltered) behaviour.
    """
    db = get_db()
    user = auth.get_current_user_optional(request)
    if user is None:
        return {"documents": db.get_documents()}
    accessible = [
        f["id"] for f in db.get_folders()
        if can_access_folder(user["clearance_level"], user.get("department"),
                             f["minimum_clearance"], f["allowed_departments"])
    ]
    return {"documents": db.get_documents(folder_ids=accessible)}


@router.get("/documents/{document_id}")
def document(document_id: str, request: Request) -> dict:
    db = get_db()
    doc = db.get_document(document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    user = auth.get_current_user_optional(request)
    if user is not None and doc.get("folder_id") is not None:
        folder = db.get_folder(doc["folder_id"])
        if folder and not can_access_folder(
                user["clearance_level"], user.get("department"),
                folder["minimum_clearance"], folder["allowed_departments"]):
            raise HTTPException(status_code=403,
                                detail="Access denied to this document.")
    return doc


@router.delete("/documents/{document_id}")
def delete_document(document_id: str, user: dict = Depends(auth.require_current_user)) -> dict:
    """Delete a document (L3 only). Removes document, chunks, and audit trails."""
    # Only L3 users can delete documents
    if user["clearance_level"] != "L3":
        raise HTTPException(status_code=403,
                            detail="Only L3 users can delete documents.")
    
    db = get_db()
    vector_store = get_vector_store()
    
    # Get document
    doc = db.get_document(document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    
    # Check folder access if document has folder
    if doc.get("folder_id") is not None:
        folder = db.get_folder(doc["folder_id"])
        if folder and not can_access_folder(
                user["clearance_level"], user.get("department"),
                folder["minimum_clearance"], folder["allowed_departments"]):
            raise HTTPException(status_code=403,
                                detail="Access denied to this document.")
    
    # Delete document and associated data
    filename = doc.get("filename", document_id)
    db.delete_document(document_id)
    vector_store.remove_by_document(document_id)
    
    logger.info(f"User {user['username']} (L3) deleted document {document_id} ({filename})")
    
    return {
        "status": "deleted",
        "message": f"Document '{filename}' and all associated chunks removed.",
        "document_id": document_id
    }


@router.patch("/documents/{document_id}")
def update_document(document_id: str, 
                    department: Optional[str] = None,
                    tags: Optional[list[str]] = None,
                    security_level: Optional[str] = None,
                    user: dict = Depends(auth.require_current_user)) -> dict:
    """Update document metadata (L3 only)."""
    # Only L3 users can update documents
    if user["clearance_level"] != "L3":
        raise HTTPException(status_code=403,
                            detail="Only L3 users can update documents.")
    
    db = get_db()
    
    # Get document
    doc = db.get_document(document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    
    # Check folder access if document has folder
    if doc.get("folder_id") is not None:
        folder = db.get_folder(doc["folder_id"])
        if folder and not can_access_folder(
                user["clearance_level"], user.get("department"),
                folder["minimum_clearance"], folder["allowed_departments"]):
            raise HTTPException(status_code=403,
                                detail="Access denied to this document.")
    
    # Update fields
    update_data = {}
    if department is not None:
        update_data["department"] = department.strip()
    if security_level is not None and security_level in LEVEL_RANK:
        update_data["security_level"] = security_level
    if tags is not None:
        update_data["tags"] = [t.strip() for t in tags if t.strip()]
    
    db.update_document(document_id, **update_data)
    
    logger.info(f"User {user['username']} (L3) updated document {document_id}: {update_data}")
    
    return {
        "status": "updated",
        "message": "Document metadata updated.",
        "document_id": document_id,
        "updated_fields": update_data,
        "document": db.get_document(document_id)
    }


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
            "audit entries and cached answers cleared. Folders and user "
            "accounts are preserved."}
