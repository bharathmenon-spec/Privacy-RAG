"""Deterministic Role-Based Access Control.

Authorization here is a pure, static lookup table. There is NO LLM in this
path — authorization decisions must be 100% deterministic and auditable.

Clearance levels
----------------
  L0  Guest    — sees nothing sensitive (mostly redacted)
  L1  Employee — names, designations, organizations, project names
  L2  Manager  — everything in L1 + emails, phones, employee IDs
  L3  Admin/HR — everything in L2 + salaries, account numbers, API keys,
                 passwords

Each sensitive entity is stamped with the *minimum* clearance required to
reveal it. A role may reveal an entity iff role_rank >= required_rank.
"""
from __future__ import annotations

# Ordered role ranks
ROLE_RANK = {"L0": 0, "L1": 1, "L2": 2, "L3": 3}

ROLE_NAMES = {
    "L0": "L0 · Guest",
    "L1": "L1 · Employee",
    "L2": "L2 · Manager",
    "L3": "L3 · Admin / HR",
}

# Minimum clearance required to reveal each entity type.
ENTITY_SECURITY_LEVEL = {
    "PERSON": "L1",
    "ORGANIZATION": "L1",
    "PROJECT_NAME": "L1",
    "EMAIL": "L2",
    "PHONE": "L2",
    "EMPLOYEE_ID": "L2",
    "SALARY": "L3",
    "ACCOUNT_NUMBER": "L3",
    "API_KEY": "L3",
    "PASSWORD": "L3",
}

# Rank of each *clearance level* (note: there is no "L0" entity — nothing
# is visible to a guest, so the lowest entity level is L1).
LEVEL_RANK = {"L1": 1, "L2": 2, "L3": 3}


def security_level_for(entity_type: str) -> str:
    """Minimum clearance required to see a given entity type."""
    return ENTITY_SECURITY_LEVEL.get(entity_type, "L3")


def can_reveal(role: str, security_level: str) -> bool:
    """Return True iff `role` is cleared to see data at `security_level`."""
    return ROLE_RANK.get(role, 0) >= LEVEL_RANK.get(security_level, 99)


def is_valid_role(role: str) -> bool:
    return role in ROLE_RANK


def visible_entity_types(role: str) -> list[str]:
    """Entity types this role is allowed to see (for the RBAC visualization)."""
    return sorted(
        et for et, lvl in ENTITY_SECURITY_LEVEL.items()
        if can_reveal(role, lvl)
    )


def policy_table() -> list[dict]:
    """Full static policy, rendered in the UI's RBAC panel."""
    rows = []
    for et in sorted(ENTITY_SECURITY_LEVEL):
        lvl = ENTITY_SECURITY_LEVEL[et]
        rows.append({
            "entity_type": et,
            "required_level": lvl,
            "L0": can_reveal("L0", lvl),
            "L1": can_reveal("L1", lvl),
            "L2": can_reveal("L2", lvl),
            "L3": can_reveal("L3", lvl),
        })
    return rows


# =========================================================================
# Folder-level RBAC  (the second authorization layer, added on top of the
# per-token clearance model above — the original model is UNCHANGED).
#
# A clearance level IS a role string (L0-L3); the two words are synonyms.
# Folder access is a dual-layer check:
#
#     ALLOW IF  clearance_rank >= folder.minimum_clearance_rank
#         AND   user.department in folder.allowed_departments
#     EXCEPT    L3 (Super Admin) bypasses every restriction.
#
# An EMPTY allowed_departments list means "every department" — this is how
# the `Public` folder stays reachable by all users (including L0 guests).
# =========================================================================

# Clearance ranks are the same ordered scale as role ranks.
CLEARANCE_RANK = ROLE_RANK
SUPER_ADMIN = "L3"


def clearance_rank(clearance: str) -> int:
    """Numeric rank of a clearance level (unknown => 0)."""
    return ROLE_RANK.get(clearance, 0)


def is_super_admin(clearance: str) -> bool:
    """L3 is a global superuser that bypasses every restriction."""
    return clearance == SUPER_ADMIN


def department_allowed(department: str | None,
                       allowed_departments: list[str]) -> bool:
    """True if `department` may access a resource scoped to those departments.

    An empty `allowed_departments` list is treated as "all departments"
    (used by the Public namespace).
    """
    if not allowed_departments:          # empty list => public / all depts
        return True
    return department in allowed_departments


def can_access_folder(clearance: str, department: str | None,
                      minimum_clearance: str,
                      allowed_departments: list[str]) -> bool:
    """Dual-layer folder authorization decision.

    L3 bypasses everything; otherwise BOTH the clearance check AND the
    department check must pass.
    """
    if is_super_admin(clearance):
        return True
    if clearance_rank(clearance) < clearance_rank(minimum_clearance):
        return False
    return department_allowed(department, allowed_departments)
