"""Cut-out animation: still drawings become moving shots. One ffmpeg encode."""
import array
import glob
import math
import os
import re
import subprocess
import wave
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps, features

import sfx
from looks import PLAIN, look

W, H, FPS = 1280, 720, 12
LANCZOS = Image.Resampling.LANCZOS
# on-screen height of each animal in pixels (others get 260)
ANIMAL_HEIGHT = {"camel": 430, "horse": 390, "cow": 340, "donkey": 330, "goat": 260,
                 "sheep": 250, "duck": 180, "chicken": 180, "cat": 170, "rabbit": 160}


# people are drawn relative to an adult, so children look like children
CHARACTER_SCALE = {"yassin": 0.74, "salma": 0.72, "teta": 0.92, "mona": 0.95}


def person_height(name: str, adult: int) -> int:
    return round(adult * CHARACTER_SCALE.get(name, 1))


@lru_cache(maxsize=80)
def cutout(path: str, height: int) -> Image.Image:
    """Load a drawing and remove its green screen (transparent PNGs are kept)."""
    im = Image.open(path).convert("RGBA")
    if im.getchannel("A").getextrema()[0] > 250:
        r, g, b, _ = im.split()
        excess = ImageChops.subtract(g, ImageChops.lighter(r, b))
        alpha = excess.point(lambda v: 0 if v > 45 else 255).filter(ImageFilter.MinFilter(3))
        # hide a generator watermark in the bottom-right corner
        ImageDraw.Draw(alpha).rectangle([im.width * 0.91, im.height * 0.91, im.width, im.height], fill=0)
        im.putalpha(alpha)
    im = im.crop(im.getchannel("A").getbbox())
    width = max(1, round(im.width * height / im.height))
    return im.resize((width, height), LANCZOS)


@lru_cache(maxsize=30)
def background(path: str) -> Image.Image:
    im = Image.open(path).convert("RGB")
    scale = max(W * 1.12 / im.width, H * 1.12 / im.height)
    return im.resize((math.ceil(im.width * scale), math.ceil(im.height * scale)), LANCZOS)


@lru_cache(maxsize=30)
def graded(path: str, style: str) -> Image.Image:
    """Background with the color mood of the episode style."""
    im, mood = background(path), look(style)
    if mood.get("color"):
        im = ImageEnhance.Color(im).enhance(mood["color"])
    if mood["tint"]:
        dark, light, strength = mood["tint"]
        im = Image.blend(im, ImageOps.colorize(ImageOps.grayscale(im), dark, light), strength)
    if mood["dim"]:  # dark edges, like a spotlight
        edges = Image.radial_gradient("L").resize(im.size).point(lambda v: int(min(255, v * 1.4) * mood["dim"] * 1.6))
        im = Image.composite(Image.new("RGB", im.size, "black"), im, edges)
    return im


def font(size: int):
    fonts = glob.glob("/usr/share/fonts/**/Noto*Arabic*Bold*.ttf", recursive=True)
    if not fonts or not features.check("raqm"):
        return None
    return ImageFont.truetype(sorted(fonts)[0], size)


# what to write instead when the Arabic font has no drawing for a character
FALLBACK = str.maketrans("0123456789?,;%", "٠١٢٣٤٥٦٧٨٩؟،؛٪")


@lru_cache(maxsize=2000)
def has_glyph(face, char: str) -> bool:
    """A missing character is drawn as the same box as an impossible one."""
    def shape(c):
        mask = face.getmask(c)
        return mask.size, bytes(mask)
    return char.isspace() or shape(char) != shape("\U0010FFFD")


def printable(face, text: str) -> str:
    """Keep only what the font can really draw, so no empty boxes appear."""
    out = []
    for char in text:
        if not has_glyph(face, char):
            char = char.translate(FALLBACK)
            if not has_glyph(face, char):
                continue
        out.append(char)
    return "".join(out).strip()


def badge(text: str) -> Image.Image | None:
    fonts = glob.glob("/usr/share/fonts/**/Noto*Arabic*Bold*.ttf", recursive=True)
    if not text or not fonts or not features.check("raqm"):
        return None
    font = ImageFont.truetype(sorted(fonts)[0], 34)
    text = printable(font, text)
    width = int(font.getlength(text, direction="rtl")) + 48
    layer = Image.new("RGBA", (width, 66))
    draw = ImageDraw.Draw(layer)
    draw.rounded_rectangle([0, 0, width - 1, 65], 22, fill=(214, 60, 40, 235), outline="white", width=3)
    draw.text((width / 2, 33), text, font=font, anchor="mm", direction="rtl", fill="white")
    return layer


def clean(text: str) -> str:
    """Emojis have no glyph in the Arabic font and show as empty boxes."""
    return re.sub(r"[\U00002190-\U00002BFF\U0000FE0F\U0001F000-\U0001FAFF]", "", text).strip()


def lip_sync(poses: dict, pose: str, talking: bool) -> str:
    """The talk drawing only matches idle. Swapping it with any other pose makes the body jump."""
    path = poses.get(pose) or poses.get("idle") or poses.get("happy") or next(iter(poses.values()))
    if talking and path == poses.get("idle"):
        return poses.get("talk", path)
    return path


def caption(text: str) -> Image.Image | None:
    fonts = glob.glob("/usr/share/fonts/**/Noto*Arabic*Bold*.ttf", recursive=True)
    if not fonts or not features.check("raqm"):
        print("WARNING: Arabic captions disabled (font or raqm missing)")
        return None
    font = ImageFont.truetype(sorted(fonts)[0], 40)
    text = printable(font, text)
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if font.getlength(trial, direction="rtl") > W - 160 and line:
            lines.append(line)
            line = word
        else:
            line = trial
    lines.append(line)
    layer = Image.new("RGBA", (W, 62 * len(lines) + 16), (0, 0, 0, 150))
    draw = ImageDraw.Draw(layer)
    for i, ln in enumerate(lines):
        draw.text((W / 2, 8 + 62 * i + 31), ln, font=font, anchor="mm", direction="rtl",
                  fill="#ffd93b", stroke_width=3, stroke_fill="#40200a")
    return layer


def volume(path: str):
    """Loudness per video frame, and the audio length in seconds."""
    with wave.open(path) as w:
        rate, ch, n = w.getframerate(), w.getnchannels(), w.getnframes()
        pcm = array.array("h", w.readframes(n))
    step = rate * ch // FPS
    levels = [sum(map(abs, pcm[i:i + step])) / max(1, len(pcm[i:i + step])) for i in range(0, len(pcm), step)]
    return levels, n / rate


def shot_frames(shots: list, levels: list, total: int) -> list:
    """Split the scene by text length, then snap each cut to the nearest pause."""
    chars = sum(len(s["text"]) for s in shots)
    cuts, done = [0], 0
    for s in shots[:-1]:
        done += len(s["text"])
        guess = round(total * done / chars)
        window = range(max(cuts[-1] + 1, guess - FPS), min(total - 1, guess + FPS))
        cuts.append(min(window, key=lambda i: levels[min(i, len(levels) - 1)], default=guess))
    cuts.append(total)
    return [b - a for a, b in zip(cuts, cuts[1:])]


def focus_point(shot: dict, lib: dict) -> tuple:
    """Where the camera looks: the object if there is one, otherwise the speaker's face."""
    two = len(shot["chars"]) == 2
    if shot.get("prop"):
        animal = "animals" in lib["props"][shot["prop"]].replace("\\", "/").split("/")
        return W * (0.5 if two else 0.18), H - 200 if animal else 190, 1.45
    name = shot["chars"][0][0]
    return W * (0.72 if two else 0.5), H - 80 - person_height(name, 500) * 0.72, 1.3


def closer(frame: Image.Image, x: float, y: float, zoom: float) -> Image.Image:
    cw, ch = W / zoom, H / zoom
    left = min(max(0, x - cw / 2), W - cw)
    top = min(max(0, y - ch / 2), H - ch)
    return frame.resize((W, H), Image.Resampling.BICUBIC, box=(left, top, left + cw, top + ch))


def draw_shot(shot, lib, levels, start, count, index, style="", label=None, before=(), after=()):
    """before/after: who is on screen in the neighbouring shots, so people only enter and leave once."""
    mood = look(style) if style else PLAIN
    bg = graded(lib["backgrounds"][shot["bg"]], style or "")
    tag = badge(label)
    text = caption(clean(shot["text"]))
    loud = sorted(levels)[len(levels) * 3 // 4] * 0.45 if levels else 0
    for f in range(count):
        t, sec = f / max(1, count - 1), f / FPS
        zoom = 1 + mood["zoom"] * (t if index % 2 == 0 else 1 - t)  # alternate zoom in / out
        cw, ch = W * 1.12 / zoom, H * 1.12 / zoom
        x = (bg.width - cw) * (0.5 + 0.3 * (t - 0.5) * (1 if index % 3 else -1))
        y = (bg.height - ch) / 2
        frame = bg.resize((W, H), Image.Resampling.BILINEAR, box=(x, y, x + cw, y + ch))
        if mood["split"] and len(shot["chars"]) == 2:  # two ways, side by side
            ImageDraw.Draw(frame).line([(W / 2, 0), (W / 2, H)], fill=(255, 217, 59), width=10)
        talking = levels[min(start + f, len(levels) - 1)] > loud and (f // 2) % 2 == 0
        for i, (name, pose) in enumerate(shot["chars"]):
            poses = lib["characters"][name]
            im = cutout(lip_sync(poses, pose, i == 0 and talking), person_height(name, 500))
            spot = 0.5 if len(shot["chars"]) == 1 else (0.72, 0.28)[i]
            # people stand still; a newcomer just slides a few steps into place
            enter = 0 if name in before else (1 - min(1.0, sec / 0.35)) ** 2 * 60 * (1 if spot >= 0.5 else -1)
            frame.paste(im, (round(W * spot - im.width / 2 + enter), H - im.height - 80), im)
        if shot.get("prop"):
            pop = min(1.0, max(0.0, (sec - 0.8) / 0.35))
            if pop:
                animal = "animals" in lib["props"][shot["prop"]].replace("\\", "/").split("/")
                height = ANIMAL_HEIGHT.get(shot["prop"], 260) if animal else 230
                if animal and len(shot["chars"]) == 2:
                    height = min(height, 280)  # fits between the two characters
                base = cutout(lib["props"][shot["prop"]], height)
                k = 0.7 + 0.3 * pop
                im = base.resize((max(1, round(base.width * k)), max(1, round(base.height * k))))
                cx = W * (0.5 if len(shot["chars"]) == 2 else 0.18)
                top = H - 80 - im.height if animal else 170 - im.height / 2
                frame.paste(im, (round(cx - im.width / 2), round(top)), im)
        # half way through, cut closer to what is being talked about (a cut, not a moving camera)
        if count >= FPS * 4 and f >= count * 0.55 and (shot.get("prop") or (shot["chars"] and index % 2)):
            frame = closer(frame, *focus_point(shot, lib))
        if tag:
            frame.paste(tag, (W - tag.width - 24, 24), tag)
        if text:
            frame.paste(text, (0, H - text.height), text)
        if index and start + f < FPS // 2:  # scenes fade in, but the video opens at once
            frame = ImageEnhance.Brightness(frame).enhance((start + f + 1) / (FPS // 2 + 1))
        yield frame.tobytes()


def render_scene(shots: list, audio: str, lib: dict, out_path: str, index: int,
                 style: str = "", label: str | None = None) -> float:
    """Render one scene as a silent clip. Runs in its own process."""
    levels, seconds = volume(audio)
    proc = subprocess.Popen([
        "ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
        "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "superfast", "-crf", "23",
        "-pix_fmt", "yuv420p", "-r", "24", out_path], stdin=subprocess.PIPE)
    start, events = 0, [(0.05, "whoosh")]
    counts = shot_frames(shots, levels, round(seconds * FPS))
    casts = [[name for name, _ in shot["chars"]] for shot in shots]
    for n, (shot, count) in enumerate(zip(shots, counts)):
        before = casts[n - 1] if n else []
        after = casts[n + 1] if n + 1 < len(shots) else casts[n]
        for frame in draw_shot(shot, lib, levels, start, count, index, style, label, before, after):
            proc.stdin.write(frame)
        if n and set(casts[n]) - set(before):
            events.append((start / FPS, "whoosh"))
        if shot.get("prop"):
            events.append((start / FPS + 0.8, "pop"))
        start += count
        index += 1
    proc.stdin.close()
    if proc.wait():
        raise RuntimeError("ffmpeg failed")
    sfx.mix(events, out_path + ".wav", audio)
    return seconds


class Studio:
    """Renders scenes in the background while the next voice is being generated."""

    def __init__(self, lib: dict, style: str = "", scenes: int = 10):
        self.style, self.scenes = style, scenes
        self.lib, self.pool, self.jobs = lib, ProcessPoolExecutor(os.cpu_count()), []

    def add(self, shots: list, audio: str) -> None:
        clip = f"/tmp/clip_{len(self.jobs):02d}.mp4"
        index = len(self.jobs) * 3  # varies the camera move between scenes
        n, label = len(self.jobs), look(self.style)["badge"]
        if label and "{n}" in label:  # intro and ending are not counted
            label = label.format(n=n) if 0 < n < self.scenes - 1 else self.style
        job = self.pool.submit(render_scene, shots, audio, self.lib, clip, index, self.style, label)
        self.jobs.append((job, clip, clip + ".wav"))

    def drop(self, i: int) -> None:
        del self.jobs[i]

    def join(self, out_path: str, intro: tuple | None = None, outro: tuple | None = None) -> float:
        """Stitch the clips without re-encoding the video."""
        seconds = sum(job.result() for job, _, _ in self.jobs)
        parts = [(None, *intro)] if intro else []
        parts += self.jobs
        if outro:
            parts.append((None, *outro))
        seconds += sum(volume(p[1])[1] for p in (intro, outro) if p)
        for name, column in (("/tmp/video.txt", 1), ("/tmp/audio.txt", 2)):
            with open(name, "w") as f:
                f.writelines(f"file '{j[column]}'\n" for j in parts)
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", "/tmp/video.txt",
            "-f", "concat", "-safe", "0", "-i", "/tmp/audio.txt", "-c:v", "copy",
            "-af", "loudnorm=I=-16:TP=-1.5", "-ar", "48000", "-c:a", "aac", "-b:a", "128k",
            "-movflags", "+faststart", out_path], check=True)
        return seconds
