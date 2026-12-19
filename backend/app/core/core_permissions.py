"""Permissions owned by the core framework itself."""
from app.core.permissions import declare
from app.core.principal import Role

declare("core.audit.read", {Role.owner})
declare("core.outbox.manage", {Role.owner})
declare("core.users.manage", {Role.owner, Role.office})
