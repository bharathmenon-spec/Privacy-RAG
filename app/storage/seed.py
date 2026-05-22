"""First-run seeding of example user accounts.

The folder hierarchy is seeded inside `Database` itself (no password hashing
needed there). User seeding lives here because it depends on the auth layer
(`bcrypt`), and keeping it separate avoids an import cycle.

`seed_users()` is idempotent — it does nothing once any user exists.
"""
from __future__ import annotations

import logging

from app.security.auth import hash_password
from app.storage.database import get_db

logger = logging.getLogger(__name__)

# Example accounts — username, password, department, clearance level.
# Passwords are deliberately simple for the demo; change them in production.
EXAMPLE_USERS: list[dict] = [
    {"username": "guest", "password": "guest123",
     "department": "General",     "clearance": "L0"},
    {"username": "shreshth", "password": "eng123",
     "department": "Engineering", "clearance": "L1"},
    {"username": "priya", "password": "mgr123",
     "department": "Engineering", "clearance": "L2"},
    {"username": "neha", "password": "hr123",
     "department": "HR",          "clearance": "L2"},
    {"username": "ravi", "password": "fin123",
     "department": "Finance",     "clearance": "L2"},
    {"username": "admin", "password": "admin123",
     "department": "Security",    "clearance": "L3"},
]


def seed_users() -> None:
    """Create the example accounts on first run (idempotent)."""
    db = get_db()
    if db.count_users() > 0:
        return
    for u in EXAMPLE_USERS:
        db.create_user(
            username=u["username"],
            password_hash=hash_password(u["password"]),
            department=u["department"],
            clearance_level=u["clearance"],
        )
    logger.info("Seeded %d example user accounts.", len(EXAMPLE_USERS))
