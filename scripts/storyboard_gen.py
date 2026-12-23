"""Writes the episode, using only the drawings that exist in assets/."""
import glob
import os

from config import ASSETS_DIR, CHANNEL_THEME, EPISODE_TOPIC
from gemini import ask_json

SCENES = 10


def library() -> dict:
    def files(kind):
        return sorted(p for p in glob.glob(os.path.join(ASSETS_DIR, kind, "*"))
                      if p.lower().endswith((".png", ".jpg", ".jpeg", ".webp")))

    def stem(p):
        return os.path.splitext(os.path.basename(p))[0].lower()

    chars: dict = {}
    for p in files("characters"):
        name, _, pose = stem(p).partition("_")
        chars.setdefault(name, {})[pose or "idle"] = p
    lib = {"characters": chars,
           "backgrounds": {stem(p): p for p in files("backgrounds")},
           "props": {stem(p): p for p in files("props") + files("animals")}}  # animals stand on the ground
    if not lib["characters"] or not lib["backgrounds"]:
        raise RuntimeError("Add at least 1 character and 1 background to assets/ (see assets/README.md)")
    return lib


def make_outline(history: list) -> dict:
    topic = EPISODE_TOPIC or f"موضوع جديد مشوق عن {CHANNEL_THEME}"

    def check(d):
        assert_keys = (d["title_ar"], d["description_ar"], d["topic"])
        if len(d["scenes"]) < 8 or not all(assert_keys):
            raise ValueError("outline too short")
        d["scenes"] = [str(s) for s in d["scenes"][:SCENES]]
        return d

    return ask_json(f"""اعمل خطة حلقة يوتيوب كرتون مدتها 13 دقيقة عن: {topic}.
ممنوع تكرار المواضيع دي: {history[-30:]}
ارجع JSON: {{"topic": str, "title_ar": str, "description_ar": str, "tags": [str],
"scenes": [{SCENES} ملخصات قصيرة للمشاهد بالترتيب، الأول تشويق والأخير خاتمة]}}""", check)


def write_scene(outline: dict, summary: str, lib: dict) -> list:
    chars = {n: sorted(p) for n, p in lib["characters"].items()}

    def check(d):
        shots = []
        for s in d["shots"]:
            text = str(s["text"]).strip()
            if not text:
                continue
            bg = s.get("bg") if s.get("bg") in lib["backgrounds"] else next(iter(lib["backgrounds"]))
            cast = [[c["name"], c.get("pose", "idle")] for c in s.get("chars") or []
                    if c.get("name") in chars][:2]
            prop = s.get("prop") if s.get("prop") in lib["props"] else None
            shots.append({"text": text, "bg": bg, "chars": cast, "prop": prop})
        if not shots:
            raise ValueError("empty scene")
        return {"shots": shots}

    prompt = f"""اكتب مشهد من حلقة "{outline['title_ar']}" بالعامية المصرية على لسان راوي.
المشهد: {summary}
المطلوب من 170 لـ 190 كلمة، مقسمة لقطات، كل لقطة جملة من 10 لـ 18 كلمة، من غير إيموجي أو إرشادات إخراج.
استخدم الأسماء دي بالظبط:
backgrounds={list(lib['backgrounds'])}
characters(name: poses)={chars}
props={list(lib['props'])}
ارجع JSON: {{"shots":[{{"text": str, "bg": str, "chars": [{{"name": str, "pose": str}}], "prop": str|null}}]}}
حد أقصى شخصيتين في اللقطة، والأولى هي اللي بتتحرك شفايفها."""

    def words(items):
        return sum(len(s["text"].split()) for s in items)

    # a short answer is kept and extended, not thrown away
    shots = ask_json(prompt, check)["shots"]
    for _ in range(3):
        if words(shots) >= 150:
            break
        written = " ".join(s["text"] for s in shots)
        shots += ask_json(f"""{prompt}

الجزء ده اتكتب خلاص: {written}
اكتب تكملة المشهد بس (حوالي {max(60, 180 - words(shots))} كلمة) من غير تكرار.""", check)["shots"]
    return shots
