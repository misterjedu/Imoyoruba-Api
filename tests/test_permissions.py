import uuid

import pytest
from fastapi import HTTPException

from app.security.permissions import (
    ADMIN,
    CONTRIBUTOR,
    ENTRIES_APPROVE,
    ENTRIES_DELETE_ANY,
    MODERATOR,
    SUPER_ADMIN,
    USERS_ASSIGN_ROLE,
    can_delete_entry,
    normalize_role,
    role_has_capability,
    validate_api_assignable_role,
)


def test_normalize_role_unknown_becomes_contributor():
    assert normalize_role(None) == CONTRIBUTOR
    assert normalize_role("") == CONTRIBUTOR
    assert normalize_role("  ") == CONTRIBUTOR
    assert normalize_role("not_a_role") == CONTRIBUTOR


def test_normalize_role_case_insensitive():
    assert normalize_role("Moderator") == MODERATOR
    assert normalize_role("SUPER_ADMIN") == SUPER_ADMIN


@pytest.mark.parametrize(
    ("role", "cap", "expected"),
    [
        (CONTRIBUTOR, ENTRIES_DELETE_ANY, False),
        (MODERATOR, ENTRIES_DELETE_ANY, True),
        (ADMIN, ENTRIES_DELETE_ANY, True),
        (SUPER_ADMIN, ENTRIES_DELETE_ANY, True),
        (CONTRIBUTOR, USERS_ASSIGN_ROLE, False),
        (MODERATOR, USERS_ASSIGN_ROLE, False),
        (ADMIN, USERS_ASSIGN_ROLE, True),
        (SUPER_ADMIN, USERS_ASSIGN_ROLE, True),
        (MODERATOR, ENTRIES_APPROVE, True),
        (CONTRIBUTOR, ENTRIES_APPROVE, False),
    ],
)
def test_role_has_capability(role: str, cap: str, expected: bool):
    assert role_has_capability(role, cap) is expected


def test_can_delete_entry_creator_always():
    uid = uuid.uuid4()
    other = uuid.uuid4()
    assert can_delete_entry(uid, CONTRIBUTOR, uid) is True
    assert can_delete_entry(uid, CONTRIBUTOR, other) is False


def test_can_delete_entry_moderator_any():
    mod = uuid.uuid4()
    creator = uuid.uuid4()
    assert can_delete_entry(mod, MODERATOR, creator) is True


def test_validate_api_assignable_role_accepts_assignable():
    assert validate_api_assignable_role("moderator") == MODERATOR
    assert validate_api_assignable_role("Admin") == ADMIN


def test_validate_api_assignable_role_rejects_super_admin():
    with pytest.raises(HTTPException) as exc_info:
        validate_api_assignable_role("super_admin")
    assert exc_info.value.status_code == 400
