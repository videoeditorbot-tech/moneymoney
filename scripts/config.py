import os
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

CAIRO = ZoneInfo("Africa/Cairo")


def _env(name: str, default: str | None = None) -> str:
    val = os.environ.get(name, "").strip() or default
    if not val:
        raise RuntimeError(f"Missing environment variable: {name}")
    return val


TG_BOT_TOKEN = _env("TG_BOT_TOKEN")
GEMINI_API_KEY = _env("GEMINI_API_KEY")
TG_STATE_CHAT_ID = int(_env("TG_STATE_CHAT_ID"))
TG_ASSETS_CHAT_ID = int(_env("TG_ASSETS_CHAT_ID"))
TG_BACKUP_CHAT_ID = int(_env("TG_BACKUP_CHAT_ID"))

EPISODE_TOPIC = os.environ.get("EPISODE_TOPIC", "").strip()
CHANNEL_THEME = _env("CHANNEL_THEME", "المال والاقتصاد بشكل مبسط وممتع")
PUBLISH_HOUR = int(_env("PUBLISH_HOUR", "12"))
CHANNEL_NAME = os.environ.get("CHANNEL_NAME", "").strip()
TTS_VOICE = _env("TTS_VOICE", "Charon")
TEXT_MODELS = ["gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
TTS_MODELS = ["gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"]
ASSETS_DIR = os.path.join(os.path.dirname(__file__), "..", "assets")


def today_cairo_str() -> str:
    return datetime.now(CAIRO).strftime("%Y-%m-%d")


def target_publish_iso_cairo(hour: int, minute: int = 0) -> str:
    now = datetime.now(CAIRO)
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= now + timedelta(minutes=30):
        target += timedelta(days=1)
    return target.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
