"""Deterministic HMAC-based tokenization — the heart of the privacy layer.

A token is computed as:

    digest = HMAC-SHA256(secret_key, "<ENTITY_TYPE>:<normalized_value>")
    token  = "<ENTITY_TYPE>_" + digest[:6]      e.g.  PERSON_a8f3d1

Properties this guarantees:
  * Deterministic  — the same entity always yields the same token, in any
    document, in any run, on any machine sharing the secret. This is what
    preserves *referential consistency* across the corpus.
  * Irreversible   — without the secret you cannot derive the raw value
    from the token (HMAC is a keyed one-way function).
  * Typed          — the entity-type prefix keeps tokens human-readable and
    lets the RBAC layer reason about them.
  * NOT sequential, NOT random — no counters, no UUIDs.

Collisions: 6 hex chars = 24 bits. On the (astronomically unlikely) event
that two *different* entities map to the same short token, we transparently
lengthen the digest slice for the newcomer until it is unique.
"""
from __future__ import annotations

import hashlib
import hmac

from app import config
from app.security.rbac import security_level_for
from app.storage.database import Database
from app.utils.normalize import generate_aliases, normalize_value

# Hex slice lengths tried in order when resolving a collision.
_HEX_LENGTHS = (config.TOKEN_HEX_LENGTH, 8, 10, 12, 16, 24, 64)


def _hmac_digest(entity_type: str, normalized_value: str) -> str:
    msg = f"{entity_type}:{normalized_value}".encode("utf-8")
    return hmac.new(
        config.HMAC_SECRET_KEY.encode("utf-8"), msg, hashlib.sha256
    ).hexdigest()


def compute_token(entity_type: str, normalized_value: str,
                  hex_length: int = config.TOKEN_HEX_LENGTH) -> str:
    """Pure function: entity -> token (no DB, fully deterministic)."""
    digest = _hmac_digest(entity_type, normalized_value)
    return f"{entity_type}_{digest[:hex_length]}"


def get_or_create_token(db: Database, entity_type: str, raw_value: str,
                        context_meta: dict | None = None) -> dict:
    """Return the vault record for an entity, creating it if new.

    Idempotent: ingesting the same entity twice reuses the same token row.
    """
    normalized = normalize_value(raw_value)

    existing = db.get_token_by_norm(entity_type, normalized)
    if existing:
        return existing

    # Resolve a unique token, lengthening the digest slice on collision.
    digest = _hmac_digest(entity_type, normalized)
    token = f"{entity_type}_{digest[:_HEX_LENGTHS[0]]}"
    for length in _HEX_LENGTHS:
        candidate = f"{entity_type}_{digest[:length]}"
        clash = db.norm_for_token(candidate)
        if clash is None or clash == normalized:
            token = candidate
            break

    record = {
        "token": token,
        "raw_value": raw_value.strip(),
        "normalized_value": normalized,
        "entity_type": entity_type,
        "aliases": generate_aliases(raw_value, entity_type),
        "security_level": security_level_for(entity_type),
        "context_meta": context_meta or {},
    }
    db.insert_token(
        record["token"], record["raw_value"], record["normalized_value"],
        record["entity_type"], record["aliases"],
        record["security_level"], record["context_meta"],
    )
    return record
