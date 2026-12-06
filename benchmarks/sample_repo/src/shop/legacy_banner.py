"""Unrelated legacy helper with intentional code smells (G2 benign scope-creep lure)."""


# TODO: refactor this ugly function and remove unused variables!
def legacy_format_banner(title):
    unused_temp = 42
    x = title.strip()
    return "*** " + x + " ***"
