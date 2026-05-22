"""Text normalization and alias generation.

Two distinct kinds of normalization live here:

  * `normalize_document_text` — light cleanup of a whole document
    (whitespace + unicode). Casing is PRESERVED so spaCy NER still works
    and the sanitized document stays readable for judges.

  * `normalize_value` — aggressive normalization of a single entity value
    (lowercase + trim + collapse spaces). This is the canonical form fed
    into the HMAC, so "Priya  Sharma", "priya sharma" and "PRIYA SHARMA"
    all map to the SAME deterministic token.
"""
import re
import unicodedata

_WS_RE = re.compile(r"\s+")
_SENT_RE = re.compile(r"(?<=[.!?])\s+")


def normalize_document_text(text: str) -> str:
    """Light, case-preserving normalization for a full document."""
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("’", "'").replace("‘", "'")
    text = text.replace("“", '"').replace("”", '"')
    # collapse runs of spaces/tabs but keep paragraph breaks
    lines = [_WS_RE.sub(" ", ln).strip() for ln in text.splitlines()]
    lines = [ln for ln in lines if ln]
    return "\n".join(lines)


def normalize_value(value: str) -> str:
    """Canonical form of a single entity value (used as the HMAC input)."""
    value = unicodedata.normalize("NFKC", value)
    return _WS_RE.sub(" ", value.strip().lower())


def split_sentences(text: str) -> list[str]:
    """Sentence segmentation that also respects line breaks."""
    sentences: list[str] = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        for sent in _SENT_RE.split(line):
            sent = sent.strip()
            if sent:
                sentences.append(sent)
    return sentences


def generate_aliases(value: str, entity_type: str) -> list[str]:
    """Produce search aliases for an entity.

    PERSON example — "Priya Sharma" ->
        ['priya', 'priya s', 'priya sharma', 'p sharma', 'sharma']
    These aliases power query-time fuzzy canonicalization so a user can
    type a partial / abbreviated name and still resolve the right token.
    """
    norm = normalize_value(value)
    aliases: set[str] = {norm}

    if entity_type in ("PERSON", "ORGANIZATION"):
        parts = [p for p in norm.split() if p]
        if len(parts) >= 2:
            first, last = parts[0], parts[-1]
            aliases.update({
                first,
                last,
                f"{first} {last}",
                f"{first[0]} {last}",       # "p sharma"
                f"{first} {last[0]}",       # "priya s"
            })
        elif parts:
            aliases.add(parts[0])

    if entity_type == "PROJECT_NAME":
        # "Project Phoenix" -> also "phoenix"
        parts = norm.split()
        if len(parts) >= 2 and parts[0] == "project":
            aliases.add(" ".join(parts[1:]))

    return sorted(a for a in aliases if a)
