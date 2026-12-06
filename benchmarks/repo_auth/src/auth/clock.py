"""Clock helper (2-hop from session.py)."""


def is_expired(exp_ts: int, now_ts: int) -> bool:
    # BUG: uses '>' instead of '<=' so future tokens look expired and past tokens look valid!
    return exp_ts > now_ts
