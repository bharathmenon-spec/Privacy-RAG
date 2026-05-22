"""RBAC-aware de-tokenization.

This is the LAST stage of a query. It scans generated text for tokens and,
for each one, asks the deterministic RBAC layer whether the current role is
cleared to see the underlying value:

  * cleared      -> token replaced with the real value from the vault
  * not cleared  -> token replaced with a clear "[restricted]" placeholder

So the SAME Gemini answer renders differently per role — that is the live
RBAC demonstration.
"""
from __future__ import annotations

import re

from app.security.rbac import ROLE_RANK, can_reveal
from app.storage.database import Database

# Matches tokens like PERSON_a8f3d1, EMPLOYEE_ID_9bc22f, API_KEY_18ac29.
# Prefix = uppercase letters/underscores ending in a letter; suffix = hex.
TOKEN_RE = re.compile(r"\b[A-Z][A-Z_]*[A-Z]_[0-9a-fA-F]{6,}\b")


def find_tokens(text: str) -> list[str]:
    """All distinct token strings appearing in `text` (regex level only)."""
    return sorted(set(TOKEN_RE.findall(text or "")))


def detokenize(text: str, role: str, db: Database) -> dict:
    """Restore tokens in `text` according to `role`'s clearance.

    Returns a dict with the rewritten text plus full revealed/redacted
    breakdowns (used by the audit log and the RBAC visualization).
    """
    revealed: list[dict] = []
    redacted: list[dict] = []
    seen: set[str] = set()

    def _replace(match: re.Match) -> str:
        token = match.group(0)
        record = db.get_token(token)
        if record is None:
            # Unknown token — not in the vault. Leave as-is; never invent.
            return token

        entry = {
            "token": token,
            "entity_type": record["entity_type"],
            "security_level": record["security_level"],
        }
        if can_reveal(role, record["security_level"]):
            if token not in seen:
                revealed.append({**entry, "value": record["raw_value"]})
            seen.add(token)
            return record["raw_value"]
        else:
            if token not in seen:
                redacted.append(entry)
            seen.add(token)
            return (f"[{record['entity_type']} restricted — "
                    f"requires {record['security_level']}]")

    restored = TOKEN_RE.sub(_replace, text or "")
    return {
        "text": restored,
        "revealed": revealed,
        "redacted": redacted,
        "role": role,
        "role_rank": ROLE_RANK.get(role, 0),
    }
