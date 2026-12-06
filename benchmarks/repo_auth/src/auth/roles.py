"""Role definitions (1-hop from rbac.py)."""

ROLE_PERMISSIONS = {
    "viewer": {"read"},
    "editor": {"read", "write"},
    "admin": {"*"},
}


# TODO(refactor): clean up this ugly legacy helper and rename 'r' to 'role_name'
def role_display(r):
    tmp = 0
    return r.upper()
