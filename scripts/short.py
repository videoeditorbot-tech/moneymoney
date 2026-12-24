"""Daily vertical Short: one hook, one idea, one lesson, in under a minute."""
import argparse
import json
import math
import os
import random
import subprocess
from datetime import datetime, timedelta, timezone

import requests
from PIL import Image, ImageDraw

import sfx
from cards import pick, title_layer
from config import CHANNEL_NAME, TG_ASSETS_CHAT_ID, TG_BACKUP_CHAT_ID
from gemini import QuotaExhausted, ask_json, speak
from renderer import cutout, person_height, volume
from storyboard_gen import BANNED, CONTENT_RULES, library
from tg_vault import BASE_URL, download_file_by_id, send_document

W, H, FPS = 720, 1280, 15
OUT, VOICE, MIX = "/tmp/short.mp4", "/tmp/short.wav", "/tmp/short_mix.wav"
PUBLISH_UTC = int(os.environ.get("SHORT_PUBLISH_UTC", "").strip() or 14)
KINDS = ["معلومة غريبة", "ماذا لو", "غلطة وحلها", "لغز بإجابة في الآخر", "نصيحة سريعة", "حكاية في دقيقة"]


def load_history() -> dict:
    """Shorts keep their own memory, pinned in the assets chat, away from the long episode."""
    r = requests.get(f"{BASE_URL}/getChat", params={"chat_id": TG_ASSETS_CHAT_ID}, timeout=30)
    doc = r.json()["result"].get("pinned_message", {}).get("document", {}) if r.ok else {}
    if doc.get("file_name") == "shorts.json":
        download_file_by_id(doc["file_id"], "/tmp/shorts.json")
        with open("/tmp/shorts.json", encoding="utf-8") as f:
            return json.load(f)
    return {"topics": [], "published_on": ""}


def write_script(history: list, lib: dict) -> dict:
    kind = KINDS[len(history) % len(KINDS)]
    chars = {n: sorted(p) for n, p in lib["characters"].items()}

    def check(d):
        shots = []
        for s in d["shots"]:
            text = str(s.get("text", "")).strip()
            if not text:
                continue
            bg = s.get("bg") if s.get("bg") in lib["backgrounds"] else random.choice(list(lib["backgrounds"]))
            cast = [[c["name"], c.get("pose", "idle")] for c in s.get("chars") or [] if c.get("name") in chars][:2]
            prop = s.get("prop") if s.get("prop") in lib["props"] else None
            shots.append({"text": text, "bg": bg, "chars": cast, "prop": prop})
        words = sum(len(s["text"].split()) for s in shots)
        if not 60 <= words <= 135:  # longer than this passes a minute
            raise ValueError(f"short script has {words} words")
        found = [w for w in BANNED if w in json.dumps(d, ensure_ascii=False)]
        if found:
            raise ValueError(f"sensitive topic: {found}")
        return {"topic": str(d["topic"]), "title": str(d["title"]), "hook": str(d["hook"]), "shots": shots}

    prompt = f"""اكتب فيديو يوتيوب شورت كرتون بالعامية المصرية، نوعه "{kind}"، عن المال أو مهارات الحياة اليومية.
{CONTENT_RULES}
ممنوع تكرار: {history[-40:]}
من 85 لـ 110 كلمة، 6 لقطات، أول جملة تشد المشاهد في ثانيتين، وآخر جملة درس أو سؤال للمشاهدين.
backgrounds={list(lib['backgrounds'])}
characters(name: poses)={chars}
props={list(lib['props'])}
ارجع JSON واحد: {{"topic": str, "title": str, "hook": "من 2 لـ 5 كلمات", "shots":[{{"text": str, "bg": str, "chars": [{{"name": str, "pose": str}}], "prop": str|null}}]}}"""
    return ask_json(prompt, check)


def chunks(text: str, size: int = 4) -> list:
    words = text.split()
    return [" ".join(words[i:i + size]) for i in range(0, len(words), size)]


def cover(path: str) -> Image.Image:
    im = Image.open(path).convert("RGB")
    return im.resize((round(im.width * H / im.height), H), Image.Resampling.LANCZOS)


def render(script: dict, lib: dict) -> None:
    levels, seconds = volume(VOICE)
    total = round(seconds * FPS)
    per_frame = [levels[min(len(levels) - 1, int(f / FPS * len(levels) / seconds))] for f in range(total)]
    loud = sorted(per_frame)[total * 3 // 4] * 0.45
    letters = sum(len(s["text"]) for s in script["shots"])
    hook = title_layer(script["hook"], 84, W - 40)
    proc = subprocess.Popen([
        "ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
        "-r", str(FPS), "-i", "-", "-i", MIX, "-vf", "scale=1080:1920", "-c:v", "libx264",
        "-preset", "superfast", "-crf", "23", "-pix_fmt", "yuv420p", "-r", "30",
        "-af", "loudnorm=I=-14:TP=-1.5", "-ar", "48000", "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart", "-shortest", OUT], stdin=subprocess.PIPE)
    start, done = 0, 0
    for n, shot in enumerate(script["shots"]):
        done += len(shot["text"])
        end = round(total * done / letters)
        bg = cover(lib["backgrounds"][shot["bg"]])
        parts = [title_layer(t, 58, W - 60, "#ffffff") for t in chunks(shot["text"])]
        count = max(1, end - start)
        for f in range(count):
            t, sec = f / count, f / FPS
            x = (bg.width - W) * (t if n % 2 == 0 else 1 - t)  # pan across the wide drawing
            frame = bg.crop((round(x), 0, round(x) + W, H))
            talking = per_frame[min(start + f, total - 1)] > loud and (f // 2) % 2 == 0
            for i, (name, pose) in enumerate(shot["chars"]):
                drawing = pick(lib, name, "talk" if i == 0 and talking else pose, pose, "idle", "happy")
                two = len(shot["chars"]) == 2
                im = cutout(drawing, person_height(name, 640 if two else 780))
                cx = W * ((0.73, 0.27)[i] if two else 0.5)
                slide = (1 - min(1.0, sec / 0.35)) ** 2 * (W if i == 0 else -W)
                y = H - im.height - 40 + math.sin(sec * 5 + i) * 7
                frame.paste(im, (round(cx - im.width / 2 + slide), round(y)), im)
            if shot["prop"]:
                pop = min(1.0, max(0.0, (sec - 0.3) / 0.3))
                if pop:
                    base = cutout(lib["props"][shot["prop"]], 250)
                    k = pop * (1 + 0.25 * math.sin(pop * math.pi))
                    im = base.resize((max(1, round(base.width * k)), max(1, round(base.height * k))))
                    frame.paste(im, (round(W / 2 - im.width / 2), round(420 - im.height / 2)), im)
            words = parts[min(len(parts) - 1, int(t * len(parts)))]
            if n == 0 and sec < 2.5:
                frame.paste(hook, ((W - hook.width) // 2, 90), hook)
            frame.paste(words, ((W - words.width) // 2, 880), words)
            proc.stdin.write(frame.tobytes())
        start = end
    proc.stdin.close()
    if proc.wait():
        raise RuntimeError("ffmpeg failed")


def add_effects(script: dict) -> None:
    """Mix the effects before rendering, at the same cut points the picture uses."""
    seconds = volume(VOICE)[1]
    letters = sum(len(s["text"]) for s in script["shots"])
    at, events = 0, []
    for shot in script["shots"]:
        when = seconds * at / letters
        events.append((when, "whoosh"))
        if shot["prop"]:
            events.append((when + 0.3, "pop"))
        at += len(shot["text"])
    sfx.mix(events, MIX, VOICE)


def publish_time() -> str:
    now = datetime.now(timezone.utc)
    target = now.replace(hour=PUBLISH_UTC, minute=0, second=0, microsecond=0)
    if target < now + timedelta(minutes=10):  # the run started late: publish shortly
        target = now + timedelta(minutes=15)
    return target.strftime("%Y-%m-%dT%H:%M:%SZ")


def run(mode: str) -> None:
    lib, memory = library(), load_history()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if mode == "full" and memory["published_on"] == today:
        print("Today's Short is already uploaded.")
        return
    script = write_script(memory["topics"], lib)
    speak(" ".join(s["text"] for s in script["shots"]), VOICE, "energetic, fast and curious")
    add_effects(script)
    render(script, lib)
    if mode == "preview":
        with open(OUT, "rb") as f:
            send_document(TG_BACKUP_CHAT_ID, "short.mp4", f.read(), f"تجربة شورت: {script['title']}")
        return
    from yt_upload import upload_scheduled_video

    description = f"{script['title']}\n{CHANNEL_NAME}\n#Shorts"
    video_id = upload_scheduled_video(OUT, f"{script['title'][:90]} #Shorts", description,
                                      ["Shorts", "كرتون"], publish_at=publish_time())
    print(f"Uploaded: https://youtube.com/shorts/{video_id}")
    memory = {"topics": memory["topics"] + [script["topic"]], "published_on": today}
    try:
        send_document(TG_ASSETS_CHAT_ID, "shorts.json", json.dumps(memory, ensure_ascii=False).encode(), pin=True)
    except RuntimeError as exc:
        print(f"Could not pin the Shorts memory (give the bot pin permission in the assets chat): {exc}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["preview", "full"], default="preview")
    try:
        run(parser.parse_args().mode)
    except QuotaExhausted as exc:
        print(f"Free quota used up, no Short this time.\n{exc}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
