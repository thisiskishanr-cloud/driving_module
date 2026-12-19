"""Permission registry. Modules declare permissions and which roles hold them; services
call ctx.require("<perm>"). Checking an undeclared permission is a programming error
and raises immediately, so typos cannot silently deny (or grant) access."""
from __future__ import annotations

from collections.abc import Iterable

from app.core.principal import Role

_GRANTS: dict[str, frozenset[Role]] = {}


def declare(permission: str, roles: Iterable[Role]) -> None:
    roles = frozenset(roles)
    existing = _GRANTS.get(permission)
    if existing is not None and existing != roles:
        raise RuntimeError(f"Permission {permission!r} declared twice with different roles")
    _GRANTS[permission] = roles


def is_allowed(role: Role, permission: str) -> bool:
    if permission not in _GRANTS:
        raise RuntimeError(f"Undeclared permission {permission!r}")
    return role == Role.system or role in _GRANTS[permission]


def matrix() -> dict[str, list[str]]:
    return {p: sorted(r.value for r in roles) for p, roles in sorted(_GRANTS.items())}
