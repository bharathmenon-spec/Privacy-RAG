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
