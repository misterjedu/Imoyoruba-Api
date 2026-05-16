"""Named roles and moderation capabilities (source of truth: profiles.role)."""

from __future__ import annotations

import uuid
from typing import Final

from fastapi import HTTPException, status

# Canonical role strings stored in profiles.role
CONTRIBUTOR: Final = "contributor"
MODERATOR: Final = "moderator"
ADMIN: Final = "admin"
SUPER_ADMIN: Final = "super_admin"

CANONICAL_ROLES: Final[frozenset[str]] = frozenset(
    {CONTRIBUTOR, MODERATOR, ADMIN, SUPER_ADMIN}
)

# Roles that may be set via PATCH /admin/users/{id}/role (never super_admin via API)
API_ASSIGNABLE_ROLES: Final[frozenset[str]] = frozenset({CONTRIBUTOR, MODERATOR, ADMIN})

ENTRIES_DELETE_ANY: Final = "entries.delete_any"
ENTRIES_APPROVE: Final = "entries.approve"
USERS_SUSPEND: Final = "users.suspend"
USERS_ASSIGN_ROLE: Final = "users.assign_role"

ROLE_CAPABILITIES: Final[dict[str, frozenset[str]]] = {
    CONTRIBUTOR: frozenset(),
    MODERATOR: frozenset({ENTRIES_DELETE_ANY, ENTRIES_APPROVE}),
    ADMIN: frozenset(
        {ENTRIES_DELETE_ANY, ENTRIES_APPROVE, USERS_SUSPEND, USERS_ASSIGN_ROLE}
    ),
    SUPER_ADMIN: frozenset(
        {ENTRIES_DELETE_ANY, ENTRIES_APPROVE, USERS_SUSPEND, USERS_ASSIGN_ROLE}
    ),
}


def normalize_role(role: str | None) -> str:
    """Map unknown or empty roles to contributor for capability checks."""
    if not role:
        return CONTRIBUTOR
    r = role.strip().lower()
    return r if r in CANONICAL_ROLES else CONTRIBUTOR


def role_has_capability(role: str, capability: str) -> bool:
    return capability in ROLE_CAPABILITIES.get(normalize_role(role), frozenset())


def can_delete_entry(
    actor_id: uuid.UUID,
    actor_role: str,
    created_by: uuid.UUID | None,
) -> bool:
    if created_by is not None and created_by == actor_id:
        return True
    return role_has_capability(actor_role, ENTRIES_DELETE_ANY)


def validate_api_assignable_role(role: str) -> str:
    """Return normalized role or raise 400 if not assignable via admin API."""
    r = normalize_role(role)
    if r == SUPER_ADMIN:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail="super_admin cannot be assigned via the API; use database bootstrap",
        )
    if r not in API_ASSIGNABLE_ROLES:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid role: {role!r}. Allowed: {', '.join(sorted(API_ASSIGNABLE_ROLES))}",
        )
    return r
