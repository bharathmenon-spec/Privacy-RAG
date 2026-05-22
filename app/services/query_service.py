"""Secure retrieval + answer generation pipeline.

End-to-end flow of a query:

    prompt-injection scan         (block hostile queries)
      -> entity canonicalization  (names  -> tokens, fuzzy matched)
      -> query decomposition      (compound query -> focused sub-queries)
      -> vector retrieval         (FAISS, per sub-query, then merged)
      -> context sanitization     (strip injected instructions from docs)
      -> LLM answer               (tokenized context only; cached)
      -> RBAC-aware de-tokenization (role decides what is revealed)
      -> audit log

Quota note: decomposition is purely rule-based, and the LLM is called at
most ONCE per query (and not at all on a cache hit) — see llm_client.

The two privacy invariants demonstrated here:
  * FAISS only ever stored tokenized chunks (see ingestion_service).
  * The LLM only ever receives tokenized context (see llm_client).
Whatever the user finally sees is decided by deterministic RBAC.
"""
from __future__ import annotations

from app import config
from app.retrieval.canonicalization import canonicalize_query
from app.retrieval.decomposition import decompose_query
from app.retrieval.embeddings import embed_one
from app.retrieval.vector_store import get_vector_store
from app.security.detokenization import detokenize
from app.security.prompt_defense import sanitize_context, scan_query
from app.security.rbac import ROLE_NAMES, is_valid_role
from app.services import llm_client
from app.storage.database import get_db
from app.utils.ids import new_request_id


def _retrieve(subqueries: list[str], db, vector_store) -> list[dict]:
    """Run each sub-query through FAISS and merge results (best score wins)."""
    merged: dict[int, dict] = {}
    for sq in subqueries:
        vector = embed_one(sq)
        for chunk_id, score in vector_store.search(vector, config.TOP_K):
            existing = merged.get(chunk_id)
            if existing is None or score > existing["score"]:
                merged[chunk_id] = {"chunk_id": chunk_id, "score": score,
                                    "matched_subquery": sq}

    if not merged:
        return []

    rows = db.get_chunks_by_ids(list(merged.keys()))
    results = []
    for chunk_id, meta in merged.items():
        row = rows.get(chunk_id)
        if not row:
            continue
        results.append({
            "chunk_id": chunk_id,
            "document_id": row["document_id"],
            "filename": row["filename"],
            "security_level": row["security_level"],
            "score": round(meta["score"], 4),
            "matched_subquery": meta["matched_subquery"],
            "text": row["text"],          # tokenized — safe to display
        })
    results.sort(key=lambda r: -r["score"])
    return results[: config.TOP_K]


def _audit(db, request_id, role, query, rewritten, subqueries,
           retrieved, revealed, blocked, trust_score) -> None:
    db.insert_audit(
        request_id=request_id,
        user_role=role,
        query=query,
        rewritten_query=rewritten,
        subqueries=subqueries,
        retrieved_chunks=[{"chunk_id": r["chunk_id"], "filename": r["filename"],
                           "score": r["score"]} for r in retrieved],
        detokenized_fields=[{"token": r["token"], "entity_type": r["entity_type"],
                             "value": r["value"]} for r in revealed],
        injection_blocked=blocked,
        trust_score=trust_score,
    )


def answer_query(query: str, role: str) -> dict:
    """Main entry point — answer one query for one role."""
    db = get_db()
    vector_store = get_vector_store()
    request_id = new_request_id()
    if not is_valid_role(role):
        role = "L0"

    result: dict = {
        "request_id": request_id,
        "role": role,
        "role_name": ROLE_NAMES.get(role, role),
        "original_query": query,
        "rewritten_query": query,
        "trust_score": 1.0,
        "injection_blocked": False,
        "injection_reason": "",
        "canonicalization": {"resolved": [], "unknown": [], "ambiguous": []},
        "decomposition": {"decomposed": False, "subqueries": [query]},
        "retrieved_chunks": [],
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
        _audit(db, request_id, role, query, query, [], [], [], True, 0.0)
        return result

    # --- 2. entity canonicalization --------------------------------------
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
        _audit(db, request_id, role, query, canon["rewritten_query"],
               [], [], [], False, 1.0)
        return result

    # --- 3. query decomposition (rule-based only — no LLM call) ----------
    decomp = decompose_query(canon["rewritten_query"], canon["resolved"])
    result["decomposition"] = decomp

    # --- 4. retrieval ----------------------------------------------------
    retrieved = _retrieve(decomp["subqueries"], db, vector_store)

    # Edge case: empty retrieval -> graceful fallback.
    if not retrieved:
        result["final_answer"] = (
            "I could not find relevant information in the ingested "
            "documents. Try uploading more documents or rephrasing."
        )
        result["notes"].append("Empty retrieval — no chunks matched.")
        _audit(db, request_id, role, query, canon["rewritten_query"],
               decomp["subqueries"], [], [], False, 1.0)
        return result

    # --- 5. sanitize retrieved context (untrusted documents) -------------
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

    # --- 6. LLM answer (tokenized context ONLY; at most one call) --------
    gen = llm_client.generate_answer(canon["rewritten_query"], context_chunks)
    result["raw_answer"] = gen["answer"]          # still tokenized
    result["llm_used"] = gen["llm_used"]
    result["llm_provider"] = gen["provider"]
    result["llm_model"] = gen["model"]
    result["llm_cached"] = gen.get("cached", False)

    # --- 7. RBAC-aware de-tokenization -----------------------------------
    det = detokenize(gen["answer"], role, db)
    result["final_answer"] = det["text"]
    result["revealed_fields"] = det["revealed"]
    result["redacted_fields"] = det["redacted"]

    # --- 8. audit --------------------------------------------------------
    _audit(db, request_id, role, query, canon["rewritten_query"],
           decomp["subqueries"], retrieved, det["revealed"],
           False, trust_score)
    return result
