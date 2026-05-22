"""Query-time entity canonicalization.

When a user asks  "What is Priya's salary?"  the literal name "Priya" does
not appear in the vector store — the store only holds tokens. This module
bridges that gap:

  1. extract candidate entity mentions from the query
  2. fuzzy-match them (rapidfuzz) against the aliases in the token vault
  3. rewrite the query, swapping resolved names for their tokens
        "What is Priya's salary?"  ->  "What is PERSON_a8f3d1's salary?"

The rewritten query is what actually drives retrieval, so a fuzzy / partial
/ differently-cased name still lands on the right chunks.

Edge cases handled here:
  * partial names / abbreviations / casing  -> fuzzy alias matching
  * unknown entity ("Rahul" not in vault)   -> reported as `unknown`
  * ambiguous match (two equally-good hits) -> reported as `ambiguous`
  * confidence threshold                    -> weak matches are rejected
"""
from __future__ import annotations

import re

from rapidfuzz import fuzz

from app import config
from app.utils.normalize import normalize_value

# Entity types that behave like "names" a user might mention.
_NAME_TYPES = ("PERSON", "ORGANIZATION", "PROJECT_NAME")

_WORD_RE = re.compile(r"[A-Za-z][A-Za-z'’.\-]*")

# Words that are never an entity name (question words, attributes, ...).
_COMMON_WORDS = {
    "what", "who", "whose", "where", "when", "why", "how", "is", "are", "was",
    "the", "a", "an", "of", "for", "and", "or", "to", "in", "on", "with",
    "please", "tell", "me", "show", "give", "explain", "compare", "list",
    "find", "about", "does", "do", "did", "can", "could", "would", "should",
    "i", "you", "we", "they", "it", "this", "that", "these", "those", "their",
    "his", "her", "my", "our", "get", "there", "here", "much", "many",
    "which", "not", "all", "any", "between", "details", "detail", "value",
    # attribute words — owned by the decomposer, never a name
    "salary", "salaries", "pay", "compensation", "ctc", "income", "email",
    "emails", "mail", "phone", "mobile", "contact", "number", "role", "roles",
    "designation", "title", "position", "department", "departments", "dept",
    "team", "project", "projects", "responsibilities", "responsibility",
    "assignment", "assignments", "employee", "id", "account", "accounts",
    "bank", "password", "passwords", "api", "key", "keys", "information",
    "info", "data", "record", "records", "works", "work", "working",
}

_POSSESSIVE_SUFFIXES = ("'s", "’s")


def _strip_possessive(word: str) -> str:
    low = word.lower()
    for suf in _POSSESSIVE_SUFFIXES:
        if low.endswith(suf):
            return word[: -len(suf)]
    return word


def _extract_candidates(query: str) -> list[dict]:
    """Build 1-, 2- and 3-word candidate spans with char offsets."""
    words = [(m.group(0), m.start(), m.end())
             for m in _WORD_RE.finditer(query)]
    cleaned = [(_strip_possessive(t), s, e, t) for t, s, e in words]

    candidates: list[dict] = []
    n = len(cleaned)
    for i in range(n):
        for size in (3, 2, 1):
            if i + size > n:
                continue
            group = cleaned[i:i + size]
            # A name candidate is a run of words that are ALL non-common.
            # This stops attribute words ("salary", "email") from being
            # absorbed into an entity span.
            if any(normalize_value(g[0]) in _COMMON_WORDS for g in group):
                continue
            phrase = " ".join(g[0] for g in group)
            candidates.append({
                "phrase": phrase,
                "norm": normalize_value(phrase),
                "start": group[0][1],
                "end": group[-1][2],
                "size": size,
                "capitalized": all(g[3][:1].isupper() for g in group),
            })
    return candidates


def _best_matches(cand_norm: str, vault: list[dict]) -> list[tuple[int, float]]:
    """Score a candidate against every vault entity; ranked best-first."""
    best: dict[int, float] = {}
    for idx, rec in enumerate(vault):
        for alias in rec["aliases"]:
            score = fuzz.WRatio(cand_norm, alias)
            if score > best.get(idx, 0.0):
                best[idx] = score
    return sorted(best.items(), key=lambda kv: -kv[1])


def canonicalize_query(query: str, db) -> dict:
    """Resolve entity mentions in `query` to tokens and rewrite the query."""
    vault = [t for t in db.all_tokens() if t["entity_type"] in _NAME_TYPES]
    candidates = _extract_candidates(query)

    resolved: list[dict] = []
    unknown: list[str] = []
    claimed: list[tuple[int, int]] = []   # char spans already resolved

    def _overlaps(s: int, e: int) -> bool:
        return any(not (e <= cs or s >= ce) for cs, ce in claimed)

    # Resolve longest / highest-confidence candidates first.
    ranked = sorted(candidates, key=lambda c: (-c["size"], c["start"]))
    for cand in ranked:
        if _overlaps(cand["start"], cand["end"]):
            continue
        if not vault:
            continue
        matches = _best_matches(cand["norm"], vault)
        if not matches:
            continue

        top_idx, top_score = matches[0]
        if top_score < config.FUZZY_THRESHOLD:
            continue

        rec = vault[top_idx]
        ambiguous = (
            len(matches) > 1
            and matches[1][1] >= config.FUZZY_THRESHOLD
            and (top_score - matches[1][1]) <= config.FUZZY_AMBIGUOUS_MARGIN
        )
        alternatives = [
            {"token": vault[i]["token"],
             "raw_value": vault[i]["raw_value"], "score": round(s, 1)}
            for i, s in matches[1:3]
            if s >= config.FUZZY_THRESHOLD
        ]
        resolved.append({
            "mention": query[cand["start"]:cand["end"]],
            "token": rec["token"],
            "entity_type": rec["entity_type"],
            "raw_value": rec["raw_value"],
            "score": round(top_score, 1),
            "matched_alias": rec["normalized_value"],
            "span": (cand["start"], cand["end"]),
            "ambiguous": ambiguous,
            "alternatives": alternatives if ambiguous else [],
        })
        claimed.append((cand["start"], cand["end"]))

    # Anything that looks like a name but did not resolve -> unknown.
    unknown_spans: list[tuple[int, int]] = []
    for cand in ranked:
        s, e = cand["start"], cand["end"]
        if _overlaps(s, e):
            continue
        if any(not (e <= us or s >= ue) for us, ue in unknown_spans):
            continue
        if cand["capitalized"] and cand["size"] <= 2:
            unknown.append(query[s:e])
            unknown_spans.append((s, e))

    # Rewrite the query right-to-left so earlier offsets stay valid.
    rewritten = query
    for r in sorted(resolved, key=lambda x: -x["span"][0]):
        s, e = r["span"]
        rewritten = rewritten[:s] + r["token"] + rewritten[e:]

    return {
        "original_query": query,
        "rewritten_query": rewritten,
        "resolved": resolved,
        "unknown": unknown,
        "ambiguous": [r for r in resolved if r["ambiguous"]],
    }
