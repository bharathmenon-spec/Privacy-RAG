"""Query decomposition.

A compound question retrieves poorly because one embedding has to satisfy
several information needs at once. We split it into focused sub-queries
*before* retrieval, run each, then merge the results.

  "What is Priya's salary and email?"
      -> "What is PERSON_x's salary?"
      -> "What is PERSON_x's email?"

  "Explain Priya's role and project responsibilities"
      -> "What is PERSON_x's designation?"   (role expands ...)
      -> "What is PERSON_x's department?"    (... to designation+department)
      -> "What is PERSON_x's project?"

  "Compare Priya and Amit salaries"   (both resolved)
      -> "What is PERSON_x's salary?"
      -> "What is PERSON_y's salary?"

Strategy: a deterministic rule-based decomposer runs FIRST. An optional
Gemini-assisted fallback is used only when the rules find nothing useful in
an obviously compound query. No agentic frameworks.
"""
from __future__ import annotations

import re

# attribute -> trigger keywords
_ATTR_KEYWORDS = {
    "salary": ["salary", "salaries", "pay", "compensation", "ctc", "income"],
    "email": ["email", "emails", "e-mail", "mail id", "mail"],
    "phone": ["phone", "mobile", "contact number", "phone number", "cell"],
    "designation": ["designation", "title", "job title", "position"],
    "department": ["department", "dept", "division"],
    "project": ["project", "projects", "assignment", "assignments",
                "responsibilities", "responsibility"],
    "employee_id": ["employee id", "emp id", "staff id", "employee number"],
    "account_number": ["account number", "bank account", "account details",
                        "account"],
}

# "role" is a compound concept -> expand into two atomic attributes.
_ROLE_KEYWORDS = ["role", "roles"]
_ROLE_EXPANSION = ["designation", "department"]

# Human-readable phrasing for each atomic attribute.
_ATTR_PHRASING = {
    "salary": "salary", "email": "email address", "phone": "phone number",
    "designation": "designation / job title", "department": "department",
    "project": "project assignment and responsibilities",
    "employee_id": "employee ID", "account_number": "bank account number",
}


def _detected_attributes(query: str) -> list[str]:
    """Ordered list of attributes mentioned in the query (first-seen order)."""
    low = query.lower()
    found: dict[str, int] = {}

    for attr, keywords in _ATTR_KEYWORDS.items():
        for kw in keywords:
            m = re.search(rf"\b{re.escape(kw)}\b", low)
            if m:
                found[attr] = min(found.get(attr, 10**9), m.start())
                break

    for kw in _ROLE_KEYWORDS:
        m = re.search(rf"\b{kw}\b", low)
        if m:
            for attr in _ROLE_EXPANSION:
                found[attr] = min(found.get(attr, 10**9), m.start())

    return [a for a, _ in sorted(found.items(), key=lambda kv: kv[1])]


def _subquery(entity_token: str | None, attr: str) -> str:
    phrasing = _ATTR_PHRASING.get(attr, attr.replace("_", " "))
    if entity_token:
        return f"What is {entity_token}'s {phrasing}?"
    return f"What is the {phrasing}?"


def decompose_query(rewritten_query: str, resolved_entities: list[dict],
                    gemini_fn=None) -> dict:
    """Decompose a (already canonicalized) query into focused sub-queries."""
    attributes = _detected_attributes(rewritten_query)
    entity_tokens = [e["token"] for e in resolved_entities]

    # Decomposition only helps when there is more than one information need.
    multi = len(attributes) > 1 or len(entity_tokens) > 1
    if not attributes or not multi:
        return {
            "decomposed": False,
            "strategy": "passthrough",
            "intent": "single-fact" if attributes else "general",
            "attributes": attributes,
            "entities": [{"token": e["token"], "raw_value": e["raw_value"]}
                         for e in resolved_entities],
            "subqueries": [rewritten_query],
        }

    subqueries: list[str] = []
    targets = entity_tokens or [None]
    for token in targets:
        for attr in attributes:
            sq = _subquery(token, attr)
            if sq not in subqueries:
                subqueries.append(sq)

    if len(entity_tokens) > 1 and len(attributes) == 1:
        intent = "multi-entity comparison"
    elif len(entity_tokens) > 1:
        intent = "multi-entity multi-attribute"
    else:
        intent = "multi-attribute"

    return {
        "decomposed": True,
        "strategy": "rule-based",
        "intent": intent,
        "attributes": attributes,
        "entities": [{"token": e["token"], "raw_value": e["raw_value"]}
                     for e in resolved_entities],
        "subqueries": subqueries,
    }


def maybe_gemini_fallback(rewritten_query: str, rule_result: dict,
                          gemini_fn) -> dict:
    """Use Gemini to decompose ONLY when rules failed on a compound query.

    `gemini_fn(query) -> list[str]` is supplied by the caller. Any failure
    silently falls back to the rule-based result — Gemini is never trusted
    to be available or correct.
    """
    if rule_result["decomposed"] or gemini_fn is None:
        return rule_result
    if " and " not in f" {rewritten_query.lower()} ":
        return rule_result
    try:
        subs = gemini_fn(rewritten_query)
    except Exception:
        return rule_result
    subs = [s.strip() for s in (subs or []) if s and s.strip()]
    if len(subs) < 2:
        return rule_result
    return {**rule_result,
            "decomposed": True,
            "strategy": "gemini-assisted",
            "subqueries": subs}
