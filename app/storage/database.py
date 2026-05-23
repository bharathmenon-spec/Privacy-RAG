"""SQLite persistence layer.

Holds six tables:
  * documents   — original + sanitized text of every ingested file
  * tokens      — the secure token vault (token <-> raw value mapping)
  * chunks      — sanitized, retrievable text chunks + metadata
  * audit_log   — one row per query, for explainability / compliance
  * folders     — hierarchical knowledge-base organization (NEW)
  * users       — authentication accounts (NEW)

The raw sensitive values live ONLY in the `tokens` table (the vault).
FAISS and the `chunks` table only ever see tokenized text.

Backward compatibility: this module migrates older database files in place.
New columns are added with `ALTER TABLE` and legacy documents/chunks are
re-homed into the `Public` folder so the original pipeline keeps working.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from typing import Any, Optional

from app import config

# --- SQL schema -----------------------------------------------------------
# Fresh installs get the full schema here; existing databases are upgraded
# by `_migrate()` below (CREATE IF NOT EXISTS + ALTER TABLE ADD COLUMN).
_SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    document_id     TEXT PRIMARY KEY,
    filename        TEXT NOT NULL,
    security_level  TEXT NOT NULL,
    original_text   TEXT NOT NULL,
    sanitized_text  TEXT NOT NULL,
    uploaded_at     TEXT NOT NULL,
    folder_id       INTEGER,
    department      TEXT,
    owner_user_id   INTEGER,
    tags            TEXT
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
    created_at      TEXT NOT NULL,
    folder_id       INTEGER,
    department      TEXT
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
    timestamp           TEXT NOT NULL,
    user_id                   INTEGER,
    folder_scope              TEXT,
    department_scope          TEXT,
    clearance_level           TEXT,
    retrieval_filters_applied TEXT             -- JSON dict
);

CREATE TABLE IF NOT EXISTS folders (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    name                TEXT NOT NULL,
    parent_id           INTEGER,
    path                TEXT NOT NULL UNIQUE,
    minimum_clearance   TEXT NOT NULL DEFAULT 'L0',
    allowed_departments TEXT NOT NULL DEFAULT '[]',  -- JSON list; [] = all
    created_at          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    username        TEXT NOT NULL UNIQUE,
    password_hash   TEXT NOT NULL,
    department      TEXT NOT NULL,
    clearance_level TEXT NOT NULL,
    created_at      TEXT NOT NULL
);
"""

# Columns added to pre-existing tables. (table -> [(column, definition), ...])
# Applied only when missing, so old database files upgrade cleanly.
_MIGRATIONS: dict[str, list[tuple[str, str]]] = {
    "documents": [
        ("folder_id", "INTEGER"),
        ("department", "TEXT"),
        ("owner_user_id", "INTEGER"),
        ("tags", "TEXT"),
    ],
    "chunks": [
        ("folder_id", "INTEGER"),
        ("department", "TEXT"),
    ],
    "audit_log": [
        ("user_id", "INTEGER"),
        ("folder_scope", "TEXT"),
        ("department_scope", "TEXT"),
        ("clearance_level", "TEXT"),
        ("retrieval_filters_applied", "TEXT"),
    ],
}

# The default folder hierarchy seeded on first run.
# (name, parent_path_or_None, minimum_clearance, allowed_departments)
_DEFAULT_FOLDERS: list[tuple[str, Optional[str], str, list[str]]] = [
    ("Public",      None,            "L0", []),
    ("Engineering", None,            "L1", ["Engineering"]),
    ("Backend",     "/Engineering",  "L1", ["Engineering"]),
    ("AI",          "/Engineering",  "L1", ["Engineering"]),
    ("APIs",        "/Engineering",  "L1", ["Engineering"]),
    ("HR",          None,            "L2", ["HR"]),
    ("Recruitment", "/HR",           "L2", ["HR"]),
    ("Salaries",    "/HR",           "L3", ["HR"]),
    ("Finance",     None,            "L2", ["Finance"]),
    ("Security",    None,            "L3", ["Security"]),
]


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
        self._migrate()
        self._seed_folders()

    # -- migration ---------------------------------------------------------
    def _columns(self, table: str) -> set[str]:
        rows = self._conn.execute(f"PRAGMA table_info({table})").fetchall()
        return {r["name"] for r in rows}

    def _migrate(self) -> None:
        """Add new columns to pre-existing tables (idempotent)."""
        with self._lock:
            for table, columns in _MIGRATIONS.items():
                existing = self._columns(table)
                for name, definition in columns:
                    if name not in existing:
                        self._conn.execute(
                            f"ALTER TABLE {table} ADD COLUMN {name} {definition}"
                        )
            self._conn.commit()

    def _seed_folders(self) -> None:
        """Create the default knowledge-base hierarchy on first run."""
        count = self._conn.execute(
            "SELECT COUNT(*) n FROM folders"
        ).fetchone()["n"]
        if count:
            self._relocate_legacy_rows()
            return
        path_to_id: dict[str, int] = {}
        with self._lock:
            for name, parent_path, clearance, depts in _DEFAULT_FOLDERS:
                parent_id = path_to_id.get(parent_path) if parent_path else None
                path = (parent_path or "") + "/" + name
                cur = self._conn.execute(
                    "INSERT INTO folders (name, parent_id, path, "
                    "minimum_clearance, allowed_departments, created_at) "
                    "VALUES (?,?,?,?,?,?)",
                    (name, parent_id, path, clearance,
                     json.dumps(depts), _now()),
                )
                path_to_id[path] = int(cur.lastrowid)
            self._conn.commit()
        self._relocate_legacy_rows()

    def _relocate_legacy_rows(self) -> None:
        """Re-home documents/chunks ingested before folders existed.

        Legacy rows have a NULL folder_id; they are placed in `Public` so the
        original retrieval pipeline keeps returning them for every role.
        """
        public = self._conn.execute(
            "SELECT id FROM folders WHERE path='/Public'"
        ).fetchone()
        if not public:
            return
        public_id = int(public["id"])
        with self._lock:
            self._conn.execute(
                "UPDATE documents SET folder_id=?, department='' "
                "WHERE folder_id IS NULL",
                (public_id,),
            )
            self._conn.execute(
                "UPDATE chunks SET folder_id=?, department='' "
                "WHERE folder_id IS NULL",
                (public_id,),
            )
            self._conn.commit()

    # -- documents ---------------------------------------------------------
    def insert_document(self, document_id, filename, security_level,
                        original_text, sanitized_text, folder_id=None,
                        department="", owner_user_id=None, tags=None) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO documents (document_id, filename, security_level, "
                "original_text, sanitized_text, uploaded_at, folder_id, "
                "department, owner_user_id, tags) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (document_id, filename, security_level,
                 original_text, sanitized_text, _now(), folder_id,
                 department or "", owner_user_id, json.dumps(tags or [])),
            )
            self._conn.commit()

    def get_documents(self, folder_ids: Optional[list[int]] = None) -> list[dict]:
        if folder_ids is None:
            rows = self._conn.execute(
                "SELECT * FROM documents ORDER BY uploaded_at DESC"
            ).fetchall()
        elif not folder_ids:
            return []
        else:
            placeholders = ",".join("?" * len(folder_ids))
            rows = self._conn.execute(
                f"SELECT * FROM documents WHERE folder_id IN ({placeholders}) "
                f"ORDER BY uploaded_at DESC",
                folder_ids,
            ).fetchall()
        return [self._document_row(r) for r in rows]

    def get_document(self, document_id: str) -> Optional[dict]:
        row = self._conn.execute(
            "SELECT * FROM documents WHERE document_id=?", (document_id,)
        ).fetchone()
        return self._document_row(row) if row else None

    @staticmethod
    def _document_row(row) -> dict:
        d = dict(row)
        d["tags"] = json.loads(d.get("tags") or "[]")
        return d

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
    def insert_chunk(self, document_id, filename, text, security_level,
                     token_count, folder_id=None, department="") -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO chunks (document_id, filename, text, "
                "security_level, token_count, created_at, folder_id, "
                "department) VALUES (?,?,?,?,?,?,?,?)",
                (document_id, filename, text, security_level,
                 token_count, _now(), folder_id, department or ""),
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

    # -- folders -----------------------------------------------------------
    def get_folders(self) -> list[dict]:
        rows = self._conn.execute(
            "SELECT * FROM folders ORDER BY path"
        ).fetchall()
        return [self._folder_row(r) for r in rows]

    def get_folder(self, folder_id: int) -> Optional[dict]:
        row = self._conn.execute(
            "SELECT * FROM folders WHERE id=?", (folder_id,)
        ).fetchone()
        return self._folder_row(row) if row else None

    def get_folder_by_path(self, path: str) -> Optional[dict]:
        row = self._conn.execute(
            "SELECT * FROM folders WHERE path=?", (path,)
        ).fetchone()
        return self._folder_row(row) if row else None

    def create_folder(self, name: str, parent_id: Optional[int],
                      minimum_clearance: str = "L0",
                      allowed_departments: Optional[list[str]] = None) -> dict:
        """Create a folder under `parent_id` (None => a top-level folder).

        Permissions default to the parent folder's when not given, so a new
        subfolder inherits its parent's clearance/department restrictions.
        """
        name = name.strip().strip("/")
        if not name:
            raise ValueError("Folder name cannot be empty.")
        parent_path = ""
        if parent_id is not None:
            parent = self.get_folder(parent_id)
            if not parent:
                raise ValueError(f"Parent folder {parent_id} does not exist.")
            parent_path = parent["path"]
            if allowed_departments is None:
                allowed_departments = parent["allowed_departments"]
            if minimum_clearance == "L0":
                minimum_clearance = parent["minimum_clearance"]
        path = parent_path + "/" + name
        if self.get_folder_by_path(path):
            raise ValueError(f"A folder already exists at {path}.")
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO folders (name, parent_id, path, "
                "minimum_clearance, allowed_departments, created_at) "
                "VALUES (?,?,?,?,?,?)",
                (name, parent_id, path, minimum_clearance,
                 json.dumps(allowed_departments or []), _now()),
            )
            self._conn.commit()
            folder_id = int(cur.lastrowid)
        return self.get_folder(folder_id)

    def folder_subtree_ids(self, folder_id: int) -> list[int]:
        """All folder ids in the subtree rooted at `folder_id` (inclusive)."""
        children: dict[Optional[int], list[int]] = {}
        for f in self.get_folders():
            children.setdefault(f["parent_id"], []).append(f["id"])
        out: list[int] = []
        stack = [folder_id]
        while stack:
            current = stack.pop()
            out.append(current)
            stack.extend(children.get(current, []))
        return out

    def count_subfolders(self, folder_id: int) -> int:
        return self._conn.execute(
            "SELECT COUNT(*) n FROM folders WHERE parent_id=?", (folder_id,)
        ).fetchone()["n"]

    def count_documents_in_folder(self, folder_id: int) -> int:
        return self._conn.execute(
            "SELECT COUNT(*) n FROM documents WHERE folder_id=?", (folder_id,)
        ).fetchone()["n"]

    def delete_folder(self, folder_id: int) -> None:
        """Delete a folder. Refuses if it still has subfolders or documents."""
        folder = self.get_folder(folder_id)
        if not folder:
            raise ValueError("Folder not found.")
        if self.count_subfolders(folder_id):
            raise ValueError("Folder has subfolders — delete those first.")
        if self.count_documents_in_folder(folder_id):
            raise ValueError("Folder still contains documents — "
                             "move or delete them first.")
        with self._lock:
            self._conn.execute("DELETE FROM folders WHERE id=?", (folder_id,))
            self._conn.commit()

    @staticmethod
    def _folder_row(row) -> Optional[dict]:
        if row is None:
            return None
        d = dict(row)
        d["allowed_departments"] = json.loads(d["allowed_departments"] or "[]")
        return d

    # -- users -------------------------------------------------------------
    def create_user(self, username: str, password_hash: str,
                     department: str, clearance_level: str) -> dict:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO users (username, password_hash, department, "
                "clearance_level, created_at) VALUES (?,?,?,?,?)",
                (username, password_hash, department, clearance_level, _now()),
            )
            self._conn.commit()
            user_id = int(cur.lastrowid)
        return self.get_user_by_id(user_id)

    def get_user_by_username(self, username: str) -> Optional[dict]:
        row = self._conn.execute(
            "SELECT * FROM users WHERE username=?", (username,)
        ).fetchone()
        return dict(row) if row else None

    def get_user_by_id(self, user_id: int) -> Optional[dict]:
        row = self._conn.execute(
            "SELECT * FROM users WHERE id=?", (user_id,)
        ).fetchone()
        return dict(row) if row else None

    def get_users(self) -> list[dict]:
        rows = self._conn.execute(
            "SELECT id, username, department, clearance_level, created_at "
            "FROM users ORDER BY id"
        ).fetchall()
        return [dict(r) for r in rows]

    def count_users(self) -> int:
        return self._conn.execute(
            "SELECT COUNT(*) n FROM users"
        ).fetchone()["n"]

    def update_user_clearance(self, user_id: int, clearance_level: str) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE users SET clearance_level=? WHERE id=?",
                (clearance_level, user_id),
            )
            self._conn.commit()

    # -- audit -------------------------------------------------------------
    def insert_audit(self, request_id, user_role, query, rewritten_query,
                     subqueries, retrieved_chunks, detokenized_fields,
                     injection_blocked, trust_score, user_id=None,
                     folder_scope=None, department_scope=None,
                     clearance_level=None,
                     retrieval_filters_applied=None) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO audit_log (request_id, user_role, "
                "query, rewritten_query, subqueries, retrieved_chunks, "
                "detokenized_fields, injection_blocked, trust_score, "
                "timestamp, user_id, folder_scope, department_scope, "
                "clearance_level, retrieval_filters_applied) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (request_id, user_role, query, rewritten_query,
                 json.dumps(subqueries), json.dumps(retrieved_chunks),
                 json.dumps(detokenized_fields),
                 1 if injection_blocked else 0, trust_score, _now(),
                 user_id, folder_scope, department_scope, clearance_level,
                 json.dumps(retrieval_filters_applied or {})),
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
            d["retrieval_filters_applied"] = json.loads(
                d.get("retrieval_filters_applied") or "{}")
            d["injection_blocked"] = bool(d["injection_blocked"])
            out.append(d)
        return out

    # -- maintenance -------------------------------------------------------
    def reset(self) -> None:
        """Wipe document data — used by the /reset demo endpoint.

        Folders and users are infrastructure and are intentionally kept.
        """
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
            "folders": c.execute("SELECT COUNT(*) n FROM folders").fetchone()["n"],
            "users": c.execute("SELECT COUNT(*) n FROM users").fetchone()["n"],
        }


# --- module-level singleton ----------------------------------------------
_db: Optional[Database] = None


def get_db() -> Database:
    global _db
    if _db is None:
        _db = Database()
    return _db
