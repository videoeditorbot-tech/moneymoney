import os
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

CAIRO = ZoneInfo("Africa/Cairo")


def _env(*names: str) -> str:
    for name in names:
        val = os.environ.get(name, "").strip()
        if val:
            return val
    raise RuntimeError(f"Missing environment variable: {' or '.join(names)}")


def _require_int_env(name: str) -> int:
    val = _env(name)
    try:
        num = int(val)
    except ValueError as exc:
        raise RuntimeError(f"{name} must be an integer") from exc
    if num == 0:
        raise RuntimeError(f"{name} is 0: add the secret in GitHub settings")
    return num


TG_BOT_TOKEN = _env("TG_BOT_TOKEN", "VAULT_BOT_TOKEN", "TELEGRAM_BOT_TOKEN")
GEMINI_API_KEY = _env("GEMINI_API_KEY", "GOOGLE_API_KEY")
TG_STATE_CHAT_ID = _require_int_env("TG_STATE_CHAT_ID")
TG_ASSETS_CHAT_ID = _require_int_env("TG_ASSETS_CHAT_ID")
TG_BACKUP_CHAT_ID = _require_int_env("TG_BACKUP_CHAT_ID")

IMAGE_MODEL = os.environ.get("GEMINI_IMAGE_MODEL", "").strip() or "gemini-3.1-flash-image"
EPISODE_TOPIC = os.environ.get("EPISODE_TOPIC", "").strip() or "Daily money habits for students"
STYLE_ANCHOR = ("Flat 2D cartoon, bold clean outlines, warm bright colors, "
                "consistent character design, no text in the image")


def today_cairo_str() -> str:
    return datetime.now(CAIRO).strftime("%Y-%m-%d")


def target_publish_iso_cairo(hour: int, minute: int) -> str:
    """Next hour:minute in Cairo as a UTC timestamp (tomorrow if already passed)."""
    now = datetime.now(CAIRO)
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= now + timedelta(minutes=15):
        target += timedelta(days=1)
    return target.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
