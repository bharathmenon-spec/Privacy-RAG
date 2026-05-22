"""Secure retrieval + answer generation pipeline.

End-to-end flow of a query:

    prompt-injection scan         (block hostile queries)
      -> entity canonicalization  (names  -> tokens, fuzzy matched)
      -> query decomposition      (compound query -> focused sub-queries)
      -> RBAC + namespace scoping (which folders may this user search?)
      -> vector retrieval         (FAISS, per sub-query, then merged)
      -> RBAC chunk filtering     (drop chunks from inaccessible folders)
      -> context sanitization     (strip injected instructions from docs)
      -> LLM answer               (tokenized context only; cached)
      -> RBAC-aware de-tokenization (clearance decides what is revealed)
      -> audit log

The two privacy invariants demonstrated here:
  * FAISS only ever stored tokenized chunks (see ingestion_service).
  * The LLM only ever receives tokenized context (see llm_client).

Two authorization layers, both deterministic:
  1. Folder/namespace RBAC — unauthorized chunks are dropped BEFORE the LLM
     sees them (clearance + department, with L3 bypassing everything).
  2. Per-token de-tokenization — clearance decides which revealed.
"""
from __future__ import annotations

from typing import Optional

from app import config
from app.retrieval.canonicalization import canonicalize_query
from app.retrieval.decomposition import decompose_query
from app.retrieval.embeddings import embed_one
from app.retrieval.vector_store import get_vector_store
from app.security.detokenization import detokenize
from app.security.prompt_defense import sanitize_context, scan_query
from app.security.rbac import ROLE_NAMES, can_access_folder, is_valid_role
from app.services import llm_client
from app.storage.database import get_db
from app.utils.ids import new_request_id


def _retrieve(subqueries: list[str], db, vector_store,
              allowed_folder_ids: set[int]) -> tuple[list[dict], int]:
    """Run each sub-query through FAISS, then RBAC-filter the results.

    FAISS is over-fetched so that dropping unauthorized chunks still leaves
    enough authorized ones. Returns (results, chunks_filtered_out).
    """
    merged: dict[int, dict] = {}
    # Over-fetch: ask FAISS for many more candidates than TOP_K so that, after
    # unauthorized chunks are filtered out, enough authorized ones remain.
    overfetch = max(config.TOP_K * 8, 40)
    for sq in subqueries:
        vector = embed_one(sq)
        for chunk_id, score in vector_store.search(vector, overfetch):
            existing = merged.get(chunk_id)
            if existing is None or score > existing["score"]:
                merged[chunk_id] = {"chunk_id": chunk_id, "score": score,
                                    "matched_subquery": sq}

    if not merged:
        return [], 0

    rows = db.get_chunks_by_ids(list(merged.keys()))
    results: list[dict] = []
    filtered_out = 0
    for chunk_id, meta in merged.items():
        row = rows.get(chunk_id)
        if not row:
            continue
        # --- RBAC + namespace filter: the critical privacy gate ----------
        # A chunk from a folder this user may not access is DROPPED here,
        # so it can never reach the LLM context.
        if row.get("folder_id") not in allowed_folder_ids:
            filtered_out += 1
            continue
        results.append({
            "chunk_id": chunk_id,
            "document_id": row["document_id"],
            "filename": row["filename"],
            "security_level": row["security_level"],
            "folder_id": row.get("folder_id"),
            "department": row.get("department") or "",
            "score": round(meta["score"], 4),
            "matched_subquery": meta["matched_subquery"],
            "text": row["text"],          # tokenized — safe to display
        })
    results.sort(key=lambda r: -r["score"])
    return results[: config.TOP_K], filtered_out


def _audit(db, request_id, role, query, rewritten, subqueries, retrieved,
           revealed, blocked, trust_score, *, user_id=None, folder_scope=None,
           department_scope=None, clearance_level=None,
           retrieval_filters=None) -> None:
    db.insert_audit(
        request_id=request_id,
        user_role=role,
        query=query,
        rewritten_query=rewritten,
        subqueries=subqueries,
        retrieved_chunks=[{"chunk_id": r["chunk_id"], "filename": r["filename"],
                           "score": r["score"],
                           "folder_id": r.get("folder_id")} for r in retrieved],
        detokenized_fields=[{"token": r["token"], "entity_type": r["entity_type"],
                             "value": r["value"]} for r in revealed],
        injection_blocked=blocked,
        trust_score=trust_score,
        user_id=user_id,
        folder_scope=folder_scope,
        department_scope=department_scope,
        clearance_level=clearance_level,
        retrieval_filters_applied=retrieval_filters,
    )


def answer_query(query: str, role: str = "L0",
                 folder_id: Optional[int] = None,
                 user: Optional[dict] = None) -> dict:
    """Main entry point — answer one query.

    `user` (when supplied by the auth layer) carries the live clearance and
    department and takes precedence over the legacy `role` argument. Calling
    `answer_query(query, role)` with no user keeps the original behaviour:
    the request is scoped to the `Public` namespace only.
    """
    db = get_db()
    vector_store = get_vector_store()
    request_id = new_request_id()

    # --- resolve the acting identity -------------------------------------
    if user:
        clearance = user["clearance_level"]
        department = user.get("department")
        user_id = user.get("id")
        username = user.get("username")
    else:
        clearance = role
        department = None              # legacy callers => Public namespace only
        user_id = None
        username = None
    if not is_valid_role(clearance):
        clearance = "L0"

    result: dict = {
        "request_id": request_id,
        "role": clearance,
        "role_name": ROLE_NAMES.get(clearance, clearance),
        "clearance": clearance,
        "department": department,
        "user_id": user_id,
        "username": username,
        "namespace": None,
        "access_denied": False,
        "original_query": query,
        "rewritten_query": query,
        "trust_score": 1.0,
        "injection_blocked": False,
        "injection_reason": "",
        "canonicalization": {"resolved": [], "unknown": [], "ambiguous": []},
        "decomposition": {"decomposed": False, "subqueries": [query]},
        "retrieved_chunks": [],
        "retrieval_filters": {},
        "context_sanitization": {"injection_in_documents": False, "removed": []},
        "raw_answer": "",
        "final_answer": "",
        "revealed_fields": [],
        "redacted_fields": [],
        "llm_used": False,
        "llm_provider": "none",
        "llm_model": "",
        "llm_cached": False,
        "notes": [],
    }

    def _audit_now(rewritten, subqueries, retrieved, revealed, blocked,
                   trust, filters):
        _audit(db, request_id, clearance, query, rewritten, subqueries,
               retrieved, revealed, blocked, trust, user_id=user_id,
               folder_scope=result["namespace"] or "ALL",
               department_scope=department or "ALL",
               clearance_level=clearance, retrieval_filters=filters)

    # --- 1. prompt-injection scan on the user query ----------------------
    inj = scan_query(query)
    if inj["blocked"]:
        result["injection_blocked"] = True
        result["injection_reason"] = inj["reason"]
        result["trust_score"] = 0.0
        result["final_answer"] = (
            "Request blocked by the prompt-injection firewall. "
            "This query tries to override the gateway's security policy "
            "and was not processed."
        )
        _audit_now(query, [], [], [], True, 0.0, {})
        return result

    # --- 2. namespace + folder RBAC scoping ------------------------------
    folders = db.get_folders()
    accessible_ids = {
        f["id"] for f in folders
        if can_access_folder(clearance, department,
                             f["minimum_clearance"], f["allowed_departments"])
    }
    scope_ids = set(accessible_ids)
    if folder_id is not None:
        namespace = db.get_folder(folder_id)
        if namespace is None:
            result["final_answer"] = (
                "The selected namespace folder no longer exists."
            )
            result["notes"].append("Unknown namespace folder.")
            _audit_now(query, [], [], [], False, 1.0, {})
            return result
        result["namespace"] = namespace["path"]
        if not can_access_folder(clearance, department,
                                 namespace["minimum_clearance"],
                                 namespace["allowed_departments"]):
            # Edge case: user accesses an unauthorized folder.
            result["access_denied"] = True
            result["final_answer"] = (
                f"Access denied. Your clearance ({clearance}) and department "
                f"({department or 'n/a'}) do not permit access to the "
                f"'{namespace['path']}' namespace. This folder requires "
                f"clearance {namespace['minimum_clearance']}"
                + (f" and one of departments "
                   f"{namespace['allowed_departments']}"
                   if namespace["allowed_departments"] else "")
                + "."
            )
            result["notes"].append("Namespace access denied by folder RBAC.")
            _audit_now(query, [], [], [], False, 1.0,
                       {"namespace": namespace["path"], "denied": True})
            return result
        subtree = set(db.folder_subtree_ids(folder_id))
        scope_ids = {fid for fid in accessible_ids if fid in subtree}

    result["retrieval_filters"] = {
        "clearance": clearance,
        "department": department,
        "accessible_folders": len(accessible_ids),
        "namespace": result["namespace"],
        "scoped_folders": len(scope_ids),
        "chunks_filtered_out": 0,
    }

    # --- 3. entity canonicalization --------------------------------------
    canon = canonicalize_query(query, db)
    result["rewritten_query"] = canon["rewritten_query"]
    result["canonicalization"] = {
        "resolved": canon["resolved"],
        "unknown": canon["unknown"],
        "ambiguous": canon["ambiguous"],
    }
    for amb in canon["ambiguous"]:
        result["notes"].append(
            f"Ambiguous mention '{amb['mention']}' resolved to "
            f"'{amb['raw_value']}' (closest match). Alternatives existed."
        )

    # Edge case: query is about an unknown entity -> stop early.
    if canon["unknown"] and not canon["resolved"]:
        result["final_answer"] = (
            "No matching entity found for: "
            + ", ".join(canon["unknown"])
            + ". This entity does not exist in the ingested documents."
        )
        result["notes"].append("Unknown entity — no retrieval performed.")
        _audit_now(canon["rewritten_query"], [], [], [], False, 1.0,
                   result["retrieval_filters"])
        return result

    # --- 4. query decomposition (rule-based only — no LLM call) ----------
    decomp = decompose_query(canon["rewritten_query"], canon["resolved"])
    result["decomposition"] = decomp

    # --- 5. retrieval (RBAC + namespace filtered) ------------------------
    retrieved, filtered_out = _retrieve(decomp["subqueries"], db,
                                        vector_store, scope_ids)
    result["retrieval_filters"]["chunks_filtered_out"] = filtered_out
    if filtered_out:
        result["notes"].append(
            f"{filtered_out} retrieved chunk(s) were dropped by folder RBAC "
            f"before reaching the LLM (clearance/department/namespace)."
        )

    # Edge case: empty (or fully filtered) retrieval -> graceful fallback.
    if not retrieved:
        if filtered_out:
            result["final_answer"] = (
                "No accessible information matched your query. Relevant "
                "content exists but lies outside your clearance, department "
                "or selected namespace."
            )
            result["notes"].append("All matching chunks filtered out by RBAC.")
        else:
            result["final_answer"] = (
                "I could not find relevant information in the ingested "
                "documents. Try uploading more documents or rephrasing."
            )
            result["notes"].append("Empty retrieval — no chunks matched.")
        _audit_now(canon["rewritten_query"], decomp["subqueries"], [], [],
                   False, 1.0, result["retrieval_filters"])
        return result

    # --- 6. sanitize retrieved context (untrusted documents) -------------
    trust_score = 1.0
    removed_all: list[str] = []
    context_chunks: list[dict] = []
    for ch in retrieved:
        clean = sanitize_context(ch["text"])
        ch["injection_found"] = clean["injection_found"]
        if clean["injection_found"]:
            removed_all.extend(clean["removed"])
            trust_score -= 0.3
        context_chunks.append({"text": clean["clean_text"]})

    trust_score = max(0.1, round(trust_score, 2))
    result["trust_score"] = trust_score
    result["retrieved_chunks"] = retrieved
    result["context_sanitization"] = {
        "injection_in_documents": bool(removed_all),
        "removed": removed_all,
    }
    if removed_all:
        result["notes"].append(
            f"{len(removed_all)} injected instruction(s) found inside "
            f"retrieved documents and neutralized before reaching the LLM."
        )

    # --- 7. LLM answer (tokenized context ONLY; at most one call) --------
    gen = llm_client.generate_answer(canon["rewritten_query"], context_chunks)
    result["raw_answer"] = gen["answer"]          # still tokenized
    result["llm_used"] = gen["llm_used"]
    result["llm_provider"] = gen["provider"]
    result["llm_model"] = gen["model"]
    result["llm_cached"] = gen.get("cached", False)

    # --- 8. RBAC-aware de-tokenization -----------------------------------
    det = detokenize(gen["answer"], clearance, db)
    result["final_answer"] = det["text"]
    result["revealed_fields"] = det["revealed"]
    result["redacted_fields"] = det["redacted"]

    # --- 9. audit --------------------------------------------------------
    _audit_now(canon["rewritten_query"], decomp["subqueries"], retrieved,
               det["revealed"], False, trust_score, result["retrieval_filters"])
    return result
