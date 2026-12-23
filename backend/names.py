"""Shared display-name policy for ordinary play and reviewed imports."""


def player_name(username: str) -> str:
    alias = " ".join(username.split())
    key = alias.lower()
    normalized = key.replace("_", "").replace("-", "").replace(" ", "")
    if (
        len(alias) < 2
        or not normalized
        or normalized.startswith(("guest", "admin", "evaluator"))
        or "alphawolf" in normalized
        or normalized in {"computer", "god", "anonymous", "system"}
    ):
        raise ValueError("Reserved system alias")
    return alias
