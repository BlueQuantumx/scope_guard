"""Session verification service (1-hop imports token_codec)."""

from src.auth.token_codec import is_token_valid


def verify_session(token: str, now_ts: int) -> bool:
    """Return True if session token is structurally valid and not expired."""
    if not token or ":" not in token:
        return False
    return is_token_valid(token, now_ts)
