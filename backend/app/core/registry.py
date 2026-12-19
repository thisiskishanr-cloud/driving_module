"""Module registry. A module is a folder under app/modules/ containing `module.py` that
exposes `module = Module(...)`. Discovery is by folder: adding a module requires zero
changes in core. The registry validates dependencies, orders modules topologically and
wires their permissions, event handlers, constraint->error mappings, routers and migrations.
"""
from __future__ import annotations

import importlib
import pkgutil
from dataclasses import dataclass, field
from pathlib import Path

from fastapi import APIRouter

from app.core import errors, events, permissions
from app.core.principal import Role


@dataclass(frozen=True)
class ConstraintMessage:
    code: str
    message: str
    status_code: int = 409


@dataclass
class Module:
    name: str
    label: str
    depends_on: tuple[str, ...] = ()
    router: APIRouter | None = None
    permissions: dict[str, frozenset[Role] | set[Role]] = field(default_factory=dict)
    handlers: list[events.EventHandler] = field(default_factory=list)
    constraint_errors: dict[str, ConstraintMessage] = field(default_factory=dict)
    path: Path | None = None  # filled in by discovery

    @property
    def migrations_path(self) -> Path | None:
        p = self.path / "migrations" if self.path else None
        return p if p and p.is_dir() else None


_MODULES: dict[str, Module] = {}
_LOADED = False


def _discover() -> list[Module]:
    import app.modules as pkg
    found = []
    for info in sorted(pkgutil.iter_modules(pkg.__path__), key=lambda i: i.name):
        if not info.ispkg:
            continue
        mod = importlib.import_module(f"app.modules.{info.name}.module")
        spec: Module = getattr(mod, "module", None)
        if not isinstance(spec, Module):
            raise RuntimeError(f"app/modules/{info.name}/module.py must define `module = Module(...)`")
        if spec.name != info.name:
            raise RuntimeError(f"Module folder {info.name!r} declares name {spec.name!r}; they must match")
        spec.path = Path(mod.__file__).parent
        found.append(spec)
    return found


def _toposort(mods: list[Module]) -> list[Module]:
    by_name = {m.name: m for m in mods}
    for m in mods:
        for dep in m.depends_on:
            if dep not in by_name:
                raise RuntimeError(f"Module {m.name!r} depends on missing module {dep!r}")
    ordered: list[Module] = []
    state: dict[str, int] = {}

    def visit(m: Module, chain: tuple[str, ...]):
        if state.get(m.name) == 2:
            return
        if state.get(m.name) == 1:
            raise RuntimeError(f"Module dependency cycle: {' -> '.join(chain + (m.name,))}")
        state[m.name] = 1
        for dep in m.depends_on:
            visit(by_name[dep], chain + (m.name,))
        state[m.name] = 2
        ordered.append(m)

    for m in mods:
        visit(m, ())
    return ordered


def load_modules() -> list[Module]:
    """Idempotent: discover, validate and wire all modules once per process."""
    global _LOADED
    if _LOADED:
        return list(_MODULES.values())
    import app.core.audit  # noqa: F401  (registers ORM audit hooks)
    from app.core import core_permissions  # noqa: F401
    for m in _toposort(_discover()):
        for perm, roles in m.permissions.items():
            if not perm.startswith(f"{m.name}."):
                raise RuntimeError(f"Module {m.name!r} may only declare '{m.name}.*' permissions, got {perm!r}")
            permissions.declare(perm, roles)
        for h in m.handlers:
            events.subscribe(h)
        for cname, msg in m.constraint_errors.items():
            errors.register_constraint(cname, msg.code, msg.message, msg.status_code)
        _MODULES[m.name] = m
    _LOADED = True
    return list(_MODULES.values())


def modules() -> list[Module]:
    return load_modules()
