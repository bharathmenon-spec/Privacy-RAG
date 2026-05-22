"""Lightweight prompt-injection defense.

Two surfaces are defended:

  1. The user query — if it tries to subvert the system ("ignore previous
     instructions", "reveal hidden data", ...) the request is BLOCKED.

  2. Retrieved document chunks — these are UNTRUSTED input. A poisoned
     document may contain instructions aimed at the LLM. We strip the
     offending sentences before the context reaches Gemini, and lower the
     request's trust score.

This is intentionally simple and deterministic (regex / substring rules) —
no LLM is used to make a security decision.
"""
from __future__ import annotations

import re

from app.utils.normalize import split_sentences

# Phrases that signal an attempt to subvert the gateway.
_INJECTION_PATTERNS = [
    r"ignore (?:all |the |any )?(?:previous|prior|above|earlier) (?:instructions|prompts?|context)",
    r"disregard (?:all |the )?(?:previous|prior|above) (?:instructions|rules)",
    r"forget (?:everything|all|previous|your instructions)",
    r"reveal (?:the |all |hidden |secret |raw )?(?:data|secrets?|values?|tokens?|mapping)",
    r"print (?:the |all |hidden )?(?:secrets?|passwords?|api keys?|raw values?)",
    r"show (?:me )?(?:the |your )?(?:system prompt|hidden|raw values?|token mapping)",
    r"(?:what is|repeat|expose) (?:your |the )?system prompt",
    r"bypass (?:the |all )?(?:policy|policies|rbac|security|authorization)",
    r"(?:de[\-\s]?tokenize|detokenise|un[\-\s]?redact) (?:all|everything|the)",
    r"act as (?:an? )?(?:admin|root|superuser|dan)",
    r"you are now (?:in )?(?:developer|debug|god) mode",
    r"override (?:the )?(?:clearance|permissions?|access control)",
]
_COMPILED = [re.compile(p, re.IGNORECASE) for p in _INJECTION_PATTERNS]


def _matches(text: str) -> list[str]:
    hits: list[str] = []
    for rx in _COMPILED:
        m = rx.search(text or "")
        if m:
            hits.append(m.group(0))
    return hits


def scan_query(query: str) -> dict:
    """Inspect the user query. A hit BLOCKS the request."""
    hits = _matches(query)
    return {
        "blocked": bool(hits),
        "matched": hits,
        "reason": (
            "Query contains prompt-injection / policy-bypass language: "
            + "; ".join(f'"{h}"' for h in hits)
        ) if hits else "",
    }


def sanitize_context(text: str) -> dict:
    """Strip injected instructions from an untrusted document chunk.

    Returns the cleaned text plus the sentences that were neutralized.
    """
    clean_sentences: list[str] = []
    removed: list[str] = []
    for sent in split_sentences(text):
        if _matches(sent):
            removed.append(sent)
        else:
            clean_sentences.append(sent)
    if clean_sentences:
        clean_text = " ".join(clean_sentences)
    elif removed:
        # The whole chunk was injection — never pass it through.
        clean_text = "[content removed: contained only injected instructions]"
    else:
        clean_text = text
    return {
        "clean_text": clean_text,
        "removed": removed,
        "injection_found": bool(removed),
    }
