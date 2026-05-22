"""Retrieval-layer tests — chunking, decomposition, canonicalization.

Run from the project root:  pytest -q
"""
from app.retrieval.canonicalization import canonicalize_query
from app.retrieval.chunking import chunk_text
from app.retrieval.decomposition import decompose_query
from app.security.tokenization import get_or_create_token
from app.storage.database import Database
from app.utils.normalize import generate_aliases, normalize_value


# --- normalization --------------------------------------------------------
def test_normalize_value_collapses_and_lowercases():
    assert normalize_value("  Priya   SHARMA ") == "priya sharma"


def test_alias_generation_for_person():
    aliases = generate_aliases("Priya Sharma", "PERSON")
    for expected in ("priya", "priya sharma", "p sharma"):
        assert expected in aliases


# --- chunking -------------------------------------------------------------
def test_chunking_produces_overlapping_chunks():
    text = ". ".join(f"this is sentence number {i}" for i in range(40)) + "."
    chunks = chunk_text(text, chunk_size=20, overlap=6)
    assert len(chunks) >= 2
    assert all(chunks)


# --- decomposition --------------------------------------------------------
def test_decomposition_splits_multi_attribute_query():
    res = decompose_query(
        "What is PERSON_a1b2c3's salary and email?",
        [{"token": "PERSON_a1b2c3", "raw_value": "Priya"}],
    )
    assert res["decomposed"]
    assert len(res["subqueries"]) == 2


def test_decomposition_passthrough_for_simple_query():
    res = decompose_query(
        "What is PERSON_a1b2c3's salary?",
        [{"token": "PERSON_a1b2c3", "raw_value": "Priya"}],
    )
    assert not res["decomposed"]
    assert res["subqueries"] == ["What is PERSON_a1b2c3's salary?"]


def test_decomposition_role_expands_to_designation_and_department():
    res = decompose_query(
        "Explain PERSON_a1b2c3's role and project responsibilities",
        [{"token": "PERSON_a1b2c3", "raw_value": "Priya"}],
    )
    assert res["decomposed"]
    assert "designation" in res["attributes"]
    assert "department" in res["attributes"]
    assert "project" in res["attributes"]


# --- query-time canonicalization -----------------------------------------
def test_canonicalization_resolves_partial_name():
    db = Database(":memory:")
    rec = get_or_create_token(db, "PERSON", "Priya Sharma")
    out = canonicalize_query("what is priya salary", db)
    assert out["resolved"]
    assert out["resolved"][0]["token"] == rec["token"]
    assert rec["token"] in out["rewritten_query"]


def test_canonicalization_flags_unknown_entity():
    db = Database(":memory:")
    get_or_create_token(db, "PERSON", "Priya Sharma")
    out = canonicalize_query("What is Rahul salary", db)
    assert "Rahul" in out["unknown"]
    assert not out["resolved"]
