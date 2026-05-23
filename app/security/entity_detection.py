"""Hybrid sensitive-entity detection.

Three complementary techniques:
  1. regex        — structured PII (email, phone, salary, API key, account
                    number, employee ID, password, project name)
  2. spaCy NER    — free-text entities (PERSON, ORGANIZATION)
  3. fuzzy match  — links a freshly detected name to an already-known
                    entity so aliases stay consistent across documents

Output: a list of non-overlapping spans, each:
    {"text", "type", "start", "end", "source"}
"""
from __future__ import annotations

import logging
import re

logger = logging.getLogger(__name__)

# Detection priority — when two spans overlap, the higher-priority type wins.
# PROJECT_NAME sits above PERSON so "Project Nimbus" wins over a stray
# spaCy "Nimbus" PERSON detection.
_PRIORITY = {
    "PASSWORD": 100, "API_KEY": 95, "ACCOUNT_NUMBER": 90, "CREDIT_CARD": 89,
    "SALARY": 85, "SSN": 84, "EMAIL": 80, "PHONE": 75, "EMPLOYEE_ID": 70,
    "MEDICAL_RECORD": 65, "ADDRESS": 60, "PROJECT_NAME": 55, 
    "PERSON": 50, "ORGANIZATION": 40, "DATABASE_CRED": 88,
}

# --- Regex patterns -------------------------------------------------------
# Each entry: (entity_type, compiled_pattern, capture_group)
# capture_group 0 => whole match; otherwise the value is in that group.
_REGEX_PATTERNS: list[tuple[str, re.Pattern, int]] = [
    ("EMAIL",
     re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"), 0),

    # API keys: common provider prefixes + a labelled fallback
    ("API_KEY", re.compile(r"\b(?:sk|pk|rk)-[A-Za-z0-9]{14,}\b"), 0),
    ("API_KEY", re.compile(r"\bAKIA[0-9A-Z]{16}\b"), 0),
    ("API_KEY", re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"), 0),
    ("API_KEY",
     re.compile(r"(?i)\bapi[_\- ]?key\s*[:=]\s*([A-Za-z0-9_\-]{10,})"), 1),

    ("PASSWORD",
     re.compile(r"(?i)\b(?:password|passwd|pwd|secret|credential)\s*[:=]\s*(\S+)"), 1),

    ("EMPLOYEE_ID", re.compile(r"\b(?:EMP|EID)[\-_]?\d{3,6}\b"), 0),
    ("EMPLOYEE_ID",
     re.compile(r"(?i)\bemployee\s*id\s*[:=#]?\s*([A-Z]{0,3}[\-_]?\d{3,6})"), 1),

    # Database credentials (username:password, connection strings)
    ("DATABASE_CRED",
     re.compile(r"(?i)(?:mysql|postgres|mongodb|db):\/\/([A-Za-z0-9\-_]+):(\S+)@"), 0),
    ("DATABASE_CRED",
     re.compile(r"(?i)\b(?:db_user|db_password|database)\s*[:=]\s*(\S+)"), 1),

    # Account numbers — context-anchored to avoid catching phone numbers
    ("ACCOUNT_NUMBER",
     re.compile(r"(?i)\b(?:a/c|acct|account)(?:\s*(?:no\.?|number|#))?\s*"
                r"[:#\-]?\s*(\d{8,18})\b"), 1),
    ("ACCOUNT_NUMBER", re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{11,28}\b"), 0),  # IBAN

    # Credit card numbers (16 digits, with optional separators)
    ("CREDIT_CARD",
     re.compile(r"\b(?:\d{4}[\-\s]?){3}\d{4}\b"), 0),  # XXXX-XXXX-XXXX-XXXX
    ("CREDIT_CARD",
     re.compile(r"\b\d{13,19}\b(?=.*(?:visa|mastercard|amex|discover|credit))"), 0),

    # Social Security Number (SSN) - US format
    ("SSN", re.compile(r"\b\d{3}[\-\s]?\d{2}[\-\s]?\d{4}\b"), 0),
    
    # Aadhar number (Indian - 12 digits)
    ("SSN", re.compile(r"\b\d{4}[\-\s]\d{4}[\-\s]\d{4}\b"), 0),

    # Salary — currency-prefixed amounts and "<n> LPA / lakh / crore"
    ("SALARY",
     re.compile(r"(?i)(?:₹|rs\.?|inr|\$|usd|gbp|eur)\s?[\d,]+(?:\.\d+)?\s?"
                r"(?:lpa|lacs?|lakhs?|l|k|cr|crores?)?"
                r"(?:\s?(?:per\s+annum|p\.?a\.?|/\s?year|/\s?yr))?"), 0),
    ("SALARY",
     re.compile(r"(?i)\b[\d,]+(?:\.\d+)?\s?(?:lpa|lakhs?\s*per\s*annum|"
                r"crores?\s*per\s*annum)\b"), 0),

    # Phone — Indian mobile + generic separated formats.
    # Leading (?<!\d) keeps an optional "+" while not matching mid-number.
    ("PHONE", re.compile(r"(?<!\d)(?:\+?91[\-\s]?)?[6-9]\d{9}\b"), 0),
    ("PHONE",
     re.compile(r"(?<!\d)(?:\+?\d{1,3}[\-\s]?)?\(?\d{3}\)?[\-.\s]\d{3}[\-.\s]\d{4}\b"), 0),

    # Project names — "Project Phoenix", "Project Falcon-2"
    ("PROJECT_NAME", re.compile(r"\bProject\s+[A-Z][A-Za-z0-9\-]+\b"), 0),

    # Medical/Health records - medical ID, insurance, etc
    ("MEDICAL_RECORD",
     re.compile(r"(?i)\b(?:medical\s*id|patient\s*id|insurance\s*id)\s*[:=]?\s*([A-Z0-9\-]{6,20})\b"), 1),
    ("MEDICAL_RECORD",
     re.compile(r"(?i)\b(?:diagnosis|procedure|medication|dosage|icd|ndc)[:=\s]+([A-Z0-9\-]{3,15})\b"), 1),

    # Addresses - postal codes, zip codes with context
    ("ADDRESS",
     re.compile(r"(?i)(?:^|[\n])\s*(?:address|apt|suite|street|road|lane|avenue|boulevard|drive|court)\s*[:=]?\s*(.+?)(?:[\n]|$)"), 1),
    ("ADDRESS",
     re.compile(r"\b(?:\d+\s+[A-Z][a-z]+\s+(?:Street|St|Road|Rd|Avenue|Ave|Boulevard|Blvd|Lane|Ln|Drive|Dr|Court|Ct|Way))\b"), 0),
]

# --- spaCy ----------------------------------------------------------------
_NLP = "uninitialized"  # sentinel; becomes a pipeline or None


def get_nlp():
    """Lazily load the spaCy model; tolerate its absence gracefully."""
    global _NLP
    if _NLP == "uninitialized":
        try:
            import spacy
            _NLP = spacy.load("en_core_web_sm")
            logger.info("spaCy model 'en_core_web_sm' loaded.")
        except Exception as exc:  # model missing / spaCy not installed
            logger.warning(
                "spaCy unavailable (%s) — PERSON/ORG detection falls back "
                "to a regex heuristic. Run: python -m spacy download "
                "en_core_web_sm", exc,
            )
            _NLP = None
    return _NLP


# Fallback person heuristic, used ONLY when spaCy is unavailable.
# Line-bounded ([ \t], never \n) so it cannot merge two lines into a "name".
_FALLBACK_PERSON_RE = re.compile(
    r"\b([A-Z][a-z]+(?:[ \t]+[A-Z][a-z]+){1,2})\b"
)
# Capitalized words that are document structure / labels, never a person.
_FALLBACK_STOPWORDS = {
    "the", "this", "that", "and", "for", "with", "from", "into",
    "project", "department", "engineering", "platform", "analytics",
    "finance", "human", "resources", "information", "security", "systems",
    "system", "senior", "junior", "lead", "manager", "engineer", "scientist",
    "developer", "name", "designation", "employee", "email", "phone",
    "annual", "salary", "bank", "account", "number", "fiscal", "year",
    "production", "service", "owner", "gateway", "payments", "settlement",
    "reminder", "note", "internal", "program", "brief", "core", "team",
    "vendor", "coordination", "data", "record", "records", "confidential",
    "restricted", "register", "credential", "credentials", "next",
    "generation", "secure", "reach", "contact", "overall", "company",
}


# Structural / form-label words. If an NER span contains one of these it is
# a bad merge of a real name with a document label — drop it. (spaCy NER is
# unreliable on ALL-CAPS, label:value enterprise documents.)
_NER_REJECT_WORDS = {
    "designation", "department", "email", "phone", "salary", "account",
    "number", "employee", "id", "section", "register", "confidential",
    "systems", "record", "records", "production", "key", "password",
    "name", "service", "owner", "restricted", "fiscal", "annual", "human",
    "resources", "information", "personnel", "api", "credential",
}


def _clean_ner_span(text: str, start: int, end: int):
    """Trim a spaCy NER span to a single line and reject obvious junk.

    Returns (clean_text, start, end), or None if the span should be dropped.
    Defends against spaCy mis-detections on structured / ALL-CAPS documents:
      * spans that run across a newline are trimmed to the first line
      * ALL-CAPS spans (headers / labels) are dropped
      * spans containing a form-label word (a bad name+label merge) are dropped
    """
    nl = text.find("\n")
    if nl != -1:
        text = text[:nl]
    lead = len(text) - len(text.lstrip())
    stripped = text.strip()
    if not stripped:
        return None
    start += lead
    end = start + len(stripped)

    if sum(c.isalpha() for c in stripped) < 2:
        return None
    if stripped == stripped.upper():            # ALL-CAPS header / label
        return None
    words = {w.strip(":.,()&-").lower() for w in stripped.split()}
    if words & _NER_REJECT_WORDS:               # name merged with a label
        return None
    return stripped, start, end


def _spacy_spans(text: str) -> list[dict]:
    nlp = get_nlp()
    spans: list[dict] = []
    if nlp is not None:
        for ent in nlp(text).ents:
            if ent.label_ == "PERSON":
                etype = "PERSON"
            elif ent.label_ == "ORG":
                etype = "ORGANIZATION"
            else:
                continue
            cleaned = _clean_ner_span(ent.text, ent.start_char, ent.end_char)
            if cleaned is None:
                continue
            ctext, cstart, cend = cleaned
            spans.append({
                "text": ctext, "type": etype,
                "start": cstart, "end": cend, "source": "spacy",
            })
        return spans

    # --- regex fallback for PERSON when spaCy is missing ------------------
    for m in _FALLBACK_PERSON_RE.finditer(text):
        words = [w.lower() for w in m.group(1).split()]
        if any(w in _FALLBACK_STOPWORDS for w in words):
            continue
        spans.append({
            "text": m.group(1), "type": "PERSON",
            "start": m.start(1), "end": m.end(1), "source": "regex-fallback",
        })
    return spans


def _regex_spans(text: str) -> list[dict]:
    spans: list[dict] = []
    for etype, pattern, group in _REGEX_PATTERNS:
        for m in pattern.finditer(text):
            if group and m.group(group) is None:
                continue
            start = m.start(group) if group else m.start()
            end = m.end(group) if group else m.end()
            value = m.group(group) if group else m.group(0)
            value = value.strip()
            if not value:
                continue
            spans.append({
                "text": value, "type": etype,
                "start": start, "end": end, "source": "regex",
            })
    return spans


def _resolve_overlaps(spans: list[dict]) -> list[dict]:
    """Greedily keep the highest-priority, then longest, non-overlapping spans."""
    spans = sorted(
        spans,
        key=lambda s: (-_PRIORITY.get(s["type"], 0),
                       -(s["end"] - s["start"]), s["start"]),
    )
    kept: list[dict] = []
    for s in spans:
        if any(not (s["end"] <= k["start"] or s["start"] >= k["end"])
               for k in kept):
            continue
        kept.append(s)
    return sorted(kept, key=lambda s: s["start"])


def detect_entities(text: str) -> list[dict]:
    """Run the full hybrid detector over a block of text."""
    spans = _regex_spans(text) + _spacy_spans(text)
    return _resolve_overlaps(spans)


def detect_entities_fast(text: str) -> list[dict]:
    """Fast entity detection using ONLY regex patterns (no spaCy NLP).
    
    Used when security_level is explicitly provided for faster ingestion.
    Trades recall for speed — still catches critical PII via regex.
    """
    spans = _regex_spans(text)  # Only regex, skip spaCy
    return _resolve_overlaps(spans)
