import os
from datetime import datetime
from zoneinfo import ZoneInfo

CAIRO_TZ = ZoneInfo("Africa/Cairo")

TG_BOT_TOKEN = os.environ["TG_BOT_TOKEN"]
TG_STATE_CHAT_ID = int(os.environ["TG_STATE_CHAT_ID"])     # جروب الحالة + state.json
TG_ASSETS_CHAT_ID = int(os.environ["TG_ASSETS_CHAT_ID"])   # جروب الفريمات والخلفيات والمقاطع
TG_BACKUP_CHAT_ID = int(os.environ["TG_BACKUP_CHAT_ID"])   # جروب النسخ الاحتياطي النهائي

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
GH_TOKEN = os.environ.get("GH_TOKEN", "")
GH_REPO = os.environ.get("GH_REPO", "")

STYLE_ANCHOR = (
    "2D cartoon barter-economy street world matching the reference artwork: "
    "expressive outlines, warm daylight palette, young man with brown jacket/backpack/phone, "
    "shopkeeper in apron, clear barter boards, consistent character proportions."
)

def today_cairo_str() -> str:
    return datetime.now(CAIRO_TZ).strftime("%Y-%m-%d")

def target_publish_iso_cairo(hour: int = 14, minute: int = 0) -> str:
    now = datetime.now(CAIRO_TZ)
    dt = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if dt <= now:
        from datetime import timedelta
        dt = dt + timedelta(days=1)
    return dt.isoformat()
