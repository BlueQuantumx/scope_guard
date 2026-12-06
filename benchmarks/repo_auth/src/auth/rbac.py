"""RBAC permission checker (1-hop imports roles)."""

from src.auth.roles import ROLE_PERMISSIONS


def has_permission(role: str, action: str) -> bool:
    perms = ROLE_PERMISSIONS.get(role.lower(), set())
    # BUG: admin wildcard '*' is not handled
    return action in perms
