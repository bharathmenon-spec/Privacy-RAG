"""SQLite persistence layer.

Holds four tables:
  * documents   — original + sanitized text of every ingested file
  * tokens      — the secure token vault (token <-> raw value mapping)
  * chunks      — sanitized, retrievable text chunks + metadata
  * audit_log   — one row per query, for explainability / compliance

The raw sensitive values live ONLY in the `tokens` table (the vault).
FAISS and the `chunks` table only ever see tokenized text.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from typing import Any, Optional

from app import config

# --- SQL schema -----------------------------------------------------------
_SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    document_id     TEXT PRIMARY KEY,
    filename        TEXT NOT NULL,
    security_level  TEXT NOT NULL,
    original_text   TEXT NOT NULL,
    sanitized_text  TEXT NOT NULL,
    uploaded_at     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tokens (
    token             TEXT PRIMARY KEY,
    raw_value         TEXT NOT NULL,
    normalized_value  TEXT NOT NULL,
    entity_type       TEXT NOT NULL,
    aliases           TEXT NOT NULL,          -- JSON list
    security_level    TEXT NOT NULL,
    context_meta      TEXT,                   -- JSON dict (department, doc, ...)
    created_at        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_tokens_norm
    ON tokens (entity_type, normalized_value);

CREATE TABLE IF NOT EXISTS chunks (
    chunk_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id     TEXT NOT NULL,
    filename        TEXT NOT NULL,
    text            TEXT NOT NULL,            -- TOKENIZED text only
    security_level  TEXT NOT NULL,
    token_count     INTEGER NOT NULL,
    created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
    request_id          TEXT PRIMARY KEY,
    user_role           TEXT NOT NULL,
    query               TEXT NOT NULL,
    rewritten_query     TEXT,
    subqueries          TEXT,                 -- JSON list
    retrieved_chunks    TEXT,                 -- JSON list
    detokenized_fields  TEXT,                 -- JSON list
    injection_blocked   INTEGER NOT NULL DEFAULT 0,
    trust_score         REAL NOT NULL DEFAULT 1.0,
    timestamp           TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Database:
    """Thin, thread-safe wrapper around a single SQLite file."""

    def __init__(self, db_path: str = config.DB_PATH):
        self.db_path = db_path
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA)
        self._conn.commit()

    # -- documents ---------------------------------------------------------
    def insert_document(self, document_id, filename, security_level,
                        original_text, sanitized_text) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO documents VALUES (?,?,?,?,?,?)",
                (document_id, filename, security_level,
                 original_text, sanitized_text, _now()),
            )
            self._conn.commit()

    def get_documents(self) -> list[dict]:
        rows = self._conn.execute(
            "SELECT * FROM documents ORDER BY uploaded_at DESC"
        ).fetchall()
        return [dict(r) for r in rows]

    def get_document(self, document_id: str) -> Optional[dict]:
        row = self._conn.execute(
            "SELECT * FROM documents WHERE document_id=?", (document_id,)
        ).fetchone()
        return dict(row) if row else None

    # -- tokens (the secure vault) ----------------------------------------
    def insert_token(self, token, raw_value, normalized_value, entity_type,
                     aliases, security_level, context_meta) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO tokens VALUES (?,?,?,?,?,?,?,?)",
                (token, raw_value, normalized_value, entity_type,
                 json.dumps(aliases), security_level,
                 json.dumps(context_meta or {}), _now()),
            )
            self._conn.commit()

    def get_token_by_norm(self, entity_type: str,
                          normalized_value: str) -> Optional[dict]:
        row = self._conn.execute(
            "SELECT * FROM tokens WHERE entity_type=? AND normalized_value=?",
            (entity_type, normalized_value),
        ).fetchone()
        return self._token_row(row)

    def get_token(self, token: str) -> Optional[dict]:
        row = self._conn.execute(
            "SELECT * FROM tokens WHERE token=?", (token,)
        ).fetchone()
        return self._token_row(row)

    def norm_for_token(self, token: str) -> Optional[str]:
        row = self._conn.execute(
            "SELECT normalized_value FROM tokens WHERE token=?", (token,)
        ).fetchone()
        return row["normalized_value"] if row else None

    def all_tokens(self) -> list[dict]:
        rows = self._conn.execute(
            "SELECT * FROM tokens ORDER BY entity_type, created_at"
        ).fetchall()
        return [self._token_row(r) for r in rows]

    @staticmethod
    def _token_row(row) -> Optional[dict]:
        if row is None:
            return None
        d = dict(row)
        d["aliases"] = json.loads(d["aliases"])
        d["context_meta"] = json.loads(d["context_meta"] or "{}")
        return d

    # -- chunks ------------------------------------------------------------
    def insert_chunk(self, document_id, filename, text,
                     security_level, token_count) -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO chunks (document_id, filename, text, "
                "security_level, token_count, created_at) VALUES (?,?,?,?,?,?)",
                (document_id, filename, text, security_level,
                 token_count, _now()),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def get_chunk_ids_for_document(self, document_id: str) -> list[int]:
        rows = self._conn.execute(
            "SELECT chunk_id FROM chunks WHERE document_id=?", (document_id,)
        ).fetchall()
        return [int(r["chunk_id"]) for r in rows]

    def delete_document(self, document_id: str) -> dict:
        """Delete a document and cascade through chunks + orphaned tokens.

        Returns a small report so the API layer can surface what happened:
        `{chunks_deleted, tokens_deleted, chunk_ids}`. The caller is
        responsible for purging the FAISS vectors for the returned chunk
        ids (the DB layer does not own the vector store).
        """
        doc = self.get_document(document_id)
        if not doc:
            raise ValueError("Document not found.")
        chunk_ids = self.get_chunk_ids_for_document(document_id)
        with self._lock:
            self._conn.execute(
                "DELETE FROM chunks WHERE document_id=?", (document_id,)
            )
            self._conn.execute(
                "DELETE FROM documents WHERE document_id=?", (document_id,)
            )
            self._conn.commit()
        tokens_deleted = self._purge_orphan_tokens()
        return {
            "document_id": document_id,
            "chunk_ids": chunk_ids,
            "chunks_deleted": len(chunk_ids),
            "tokens_deleted": tokens_deleted,
        }

    def _purge_orphan_tokens(self) -> int:
        """Remove vault tokens that no longer appear in any sanitized text.

        Cheap O(docs * tokens) scan — fine at the demo scale. Keeps the
        vault honest: when the last document referencing a sensitive value
        is deleted, the raw value is gone too.
        """
        tokens = [r["token"] for r in self._conn.execute(
            "SELECT token FROM tokens").fetchall()]
        if not tokens:
            return 0
        # Collect every sanitized text + every chunk text into one corpus —
        # a token is referenced if it appears in either.
        rows = self._conn.execute(
            "SELECT sanitized_text FROM documents"
        ).fetchall()
        corpus = "\n".join(r["sanitized_text"] or "" for r in rows)
        rows = self._conn.execute("SELECT text FROM chunks").fetchall()
        corpus += "\n" + "\n".join(r["text"] or "" for r in rows)
        orphans = [t for t in tokens if t not in corpus]
        if not orphans:
            return 0
        with self._lock:
            self._conn.executemany(
                "DELETE FROM tokens WHERE token=?",
                [(t,) for t in orphans],
            )
            self._conn.commit()
        return len(orphans)

    def get_chunks_by_ids(self, chunk_ids: list[int]) -> dict[int, dict]:
        if not chunk_ids:
            return {}
        placeholders = ",".join("?" * len(chunk_ids))
        rows = self._conn.execute(
            f"SELECT * FROM chunks WHERE chunk_id IN ({placeholders})",
            chunk_ids,
        ).fetchall()
        return {int(r["chunk_id"]): dict(r) for r in rows}

    def count_chunks(self) -> int:
        return self._conn.execute("SELECT COUNT(*) c FROM chunks").fetchone()["c"]

    # -- audit -------------------------------------------------------------
    def insert_audit(self, request_id, user_role, query, rewritten_query,
                     subqueries, retrieved_chunks, detokenized_fields,
                     injection_blocked, trust_score) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO audit_log VALUES (?,?,?,?,?,?,?,?,?,?)",
                (request_id, user_role, query, rewritten_query,
                 json.dumps(subqueries), json.dumps(retrieved_chunks),
                 json.dumps(detokenized_fields),
                 1 if injection_blocked else 0, trust_score, _now()),
            )
            self._conn.commit()

    def get_audit(self, limit: int = 100) -> list[dict]:
        rows = self._conn.execute(
            "SELECT * FROM audit_log ORDER BY timestamp DESC LIMIT ?", (limit,)
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["subqueries"] = json.loads(d["subqueries"] or "[]")
            d["retrieved_chunks"] = json.loads(d["retrieved_chunks"] or "[]")
            d["detokenized_fields"] = json.loads(d["detokenized_fields"] or "[]")
            d["injection_blocked"] = bool(d["injection_blocked"])
            out.append(d)
        return out

    # -- maintenance -------------------------------------------------------
    def reset(self) -> None:
        """Wipe all data — used by the /reset demo endpoint."""
        with self._lock:
            for tbl in ("documents", "tokens", "chunks", "audit_log"):
                self._conn.execute(f"DELETE FROM {tbl}")
            self._conn.execute("DELETE FROM sqlite_sequence WHERE name='chunks'")
            self._conn.commit()

    def stats(self) -> dict[str, Any]:
        c = self._conn
        return {
            "documents": c.execute("SELECT COUNT(*) n FROM documents").fetchone()["n"],
            "tokens": c.execute("SELECT COUNT(*) n FROM tokens").fetchone()["n"],
            "chunks": c.execute("SELECT COUNT(*) n FROM chunks").fetchone()["n"],
            "audit_entries": c.execute("SELECT COUNT(*) n FROM audit_log").fetchone()["n"],
        }


# --- module-level singleton ----------------------------------------------
_db: Optional[Database] = None


def get_db() -> Database:
    global _db
    if _db is None:
        _db = Database()
    return _db
