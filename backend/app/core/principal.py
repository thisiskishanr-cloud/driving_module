"""Who is acting: roles and the Principal value object."""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from enum import StrEnum


class Role(StrEnum):
    owner = "owner"
    office = "office"
    instructor = "instructor"
    learner = "learner"
    parent = "parent"
    system = "system"  # seeders, event handlers, worker. Never issued in a JWT.


STAFF = frozenset({Role.owner, Role.office})
ALL_HUMAN_ROLES = frozenset({Role.owner, Role.office, Role.instructor, Role.learner, Role.parent})


@dataclass(frozen=True)
class Principal:
    user_id: uuid.UUID | None
    role: Role
    branch_id: uuid.UUID | None
    email: str = ""
    full_name: str = ""

    @property
    def is_system(self) -> bool:
        return self.role == Role.system

    @property
    def sees_all_branches(self) -> bool:
        # Owners run the whole school; everyone else is confined to their branch.
        # A system principal is unscoped unless it was created for a specific branch.
        if self.role == Role.owner:
            return True
        return self.role == Role.system and self.branch_id is None

    @classmethod
    def system(cls, branch_id: uuid.UUID | None = None) -> Principal:
        return cls(user_id=None, role=Role.system, branch_id=branch_id, email="system", full_name="System")
