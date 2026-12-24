"""How each episode style looks and sounds.

tint: (dark color, light color, strength) over the background only, so characters stay vivid.
badge: corner label; "{n}" counts the middle scenes.
"""
PLAIN = {"tint": None, "zoom": 0.03, "dim": 0.0, "badge": None, "voice": None, "split": False}

LOOKS = {
    "ماذا لو": {"badge": "ماذا لو...؟", "zoom": 0.05, "color": 1.3, "voice": "excited and curious storyteller"},
    "حكاية بدرس": {"badge": "حكاية", "tint": ("#4a2510", "#fff0cc", 0.25), "zoom": 0.02, "voice": "warm bedtime storyteller"},
    "رحلة في التاريخ": {"badge": "زمان", "tint": ("#2b1b0e", "#f3e0b5", 0.85), "zoom": 0.03, "voice": "calm documentary narrator"},
    "صاحبين وطريقتين": {"badge": "مين الصح؟", "split": True, "voice": "playful and friendly"},
    "إزاي بيشتغل": {"badge": "خطوة {n}", "color": 1.1, "zoom": 0.02, "voice": "clear and friendly teacher"},
    "تحدي": {"badge": "اليوم {n}", "color": 1.25, "zoom": 0.04, "voice": "energetic and enthusiastic"},
    "أغلاط مشهورة": {"badge": "غلطة {n}", "tint": ("#3a0d0d", "#ffe3d0", 0.2), "voice": "humorous and lively"},
    "لغز وتشويق": {"badge": "لغز", "tint": ("#0a1030", "#aebcf0", 0.6), "dim": 0.45, "zoom": 0.04, "voice": "mysterious, suspenseful"},
}


def look(name) -> dict:
    return {**PLAIN, **LOOKS.get(name, {})}
