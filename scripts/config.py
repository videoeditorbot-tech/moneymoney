import os


def _require_int_env(name: str) -> int:
    val = os.environ.get(name, "").strip()
    if not val:
        raise RuntimeError(f"Missing or empty environment variable: {name}")
    try:
        return int(val)
    except ValueError as exc:
        raise RuntimeError(f"Environment variable {name} must be an integer, got: {val!r}") from exc


TG_STATE_CHAT_ID = _require_int_env("TG_STATE_CHAT_ID")
TG_ASSETS_CHAT_ID = _require_int_env("TG_ASSETS_CHAT_ID")
TG_BACKUP_CHAT_ID = _require_int_env("TG_BACKUP_CHAT_ID")
