"""Identifier helpers.

NOTE: these IDs are for *documents and requests* only — they are random
on purpose. Sensitive-entity *tokens* are NEVER random; they are the
deterministic HMAC tokens produced in `app/security/tokenization.py`.
"""
import uuid


def new_request_id() -> str:
    return "req_" + uuid.uuid4().hex[:12]


def new_document_id() -> str:
    return "doc_" + uuid.uuid4().hex[:12]
