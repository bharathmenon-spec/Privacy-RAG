"""Tests for the hierarchical knowledge base, folder RBAC and authentication.

Run from the project root:  pytest -q
These tests are deterministic and need no model downloads or network.
"""
from app.security.auth import (create_access_token, decode_token,
                                hash_password, verify_password)
from app.security.rbac import (can_access_folder, department_allowed,
                                is_super_admin)
from app.storage.database import Database


# --- folder hierarchy seeding --------------------------------------------
def test_default_hierarchy_is_seeded():
    db = Database(":memory:")
    paths = {f["path"] for f in db.get_folders()}
    for expected in ("/Public", "/Engineering", "/Engineering/Backend",
                     "/HR", "/HR/Salaries", "/Finance", "/Security"):
        assert expected in paths


def test_public_folder_is_open_to_all():
    db = Database(":memory:")
    public = db.get_folder_by_path("/Public")
    assert public["minimum_clearance"] == "L0"
    assert public["allowed_departments"] == []        # empty => all depts


def test_folder_subtree_traversal():
    db = Database(":memory:")
    eng = db.get_folder_by_path("/Engineering")
    subtree = set(db.folder_subtree_ids(eng["id"]))
    expected = {db.get_folder_by_path(p)["id"] for p in
                ("/Engineering", "/Engineering/Backend",
                 "/Engineering/AI", "/Engineering/APIs")}
    assert subtree == expected


def test_create_folder_inherits_parent_permissions():
    db = Database(":memory:")
    hr = db.get_folder_by_path("/HR")
    child = db.create_folder("Benefits", parent_id=hr["id"])
    assert child["path"] == "/HR/Benefits"
    assert child["minimum_clearance"] == hr["minimum_clearance"]
    assert child["allowed_departments"] == hr["allowed_departments"]


def test_delete_folder_refuses_when_it_has_subfolders():
    db = Database(":memory:")
    eng = db.get_folder_by_path("/Engineering")
    try:
        db.delete_folder(eng["id"])
        assert False, "expected deletion to be refused"
    except ValueError:
        pass


# --- folder RBAC ----------------------------------------------------------
def test_department_allowed_empty_means_all():
    assert department_allowed("AnyDept", [])          # public
    assert department_allowed("HR", ["HR", "Finance"])
    assert not department_allowed("Engineering", ["HR"])


def test_can_access_folder_dual_layer():
    # HR/Salaries: minimum L3, department HR.
    assert not can_access_folder("L2", "HR", "L3", ["HR"])       # clearance low
    # An L1 Engineer can reach an Engineering folder.
    assert can_access_folder("L1", "Engineering", "L1", ["Engineering"])
    # Wrong department is blocked even with enough clearance.
    assert not can_access_folder("L2", "Engineering", "L1", ["HR"])


def test_l3_super_admin_bypasses_everything():
    assert is_super_admin("L3")
    assert can_access_folder("L3", "Engineering", "L3", ["HR"])  # bypass dept
    assert can_access_folder("L3", None, "L3", ["Security"])     # bypass all


def test_public_folder_reachable_by_l0_guest():
    assert can_access_folder("L0", "General", "L0", [])


# --- authentication -------------------------------------------------------
def test_password_hash_roundtrip():
    h = hash_password("s3cret-pw")
    assert h != "s3cret-pw"
    assert verify_password("s3cret-pw", h)
    assert not verify_password("wrong-pw", h)


def test_jwt_token_roundtrip():
    token = create_access_token(user_id=42, username="priya")
    payload = decode_token(token)
    assert payload["sub"] == "42"
    assert payload["username"] == "priya"


def test_invalid_jwt_is_rejected():
    try:
        decode_token("not-a-real-token")
        assert False, "expected decode to fail"
    except Exception:
        pass
