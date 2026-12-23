"""Cut-out animation: still drawings become moving shots. One ffmpeg encode."""
import array
import glob
import math
import subprocess
import wave
from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, features

W, H, FPS = 1280, 720, 12
LANCZOS = Image.Resampling.LANCZOS
# on-screen height of each animal in pixels (others get 260)
ANIMAL_HEIGHT = {"camel": 430, "horse": 390, "cow": 340, "donkey": 330, "goat": 260,
                 "sheep": 250, "duck": 180, "chicken": 180, "cat": 170, "rabbit": 160}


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


def caption(text: str) -> Image.Image | None:
    fonts = glob.glob("/usr/share/fonts/**/Noto*Arabic*Bold*.ttf", recursive=True)
    if not fonts or not features.check("raqm"):
        print("WARNING: Arabic captions disabled (font or raqm missing)")
        return None
    font = ImageFont.truetype(sorted(fonts)[0], 40)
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


def draw_shot(shot, lib, levels, start, count, index):
    bg = background(lib["backgrounds"][shot["bg"]])
    text = caption(shot["text"])
    loud = sorted(levels)[len(levels) * 3 // 4] * 0.45 if levels else 0
    for f in range(count):
        t, sec = f / max(1, count - 1), f / FPS
        zoom = 1 + 0.09 * (t if index % 2 == 0 else 1 - t)  # alternate zoom in / out
        cw, ch = W * 1.12 / zoom, H * 1.12 / zoom
        x = (bg.width - cw) * (0.5 + 0.3 * (t - 0.5) * (1 if index % 3 else -1))
        y = (bg.height - ch) / 2
        frame = bg.resize((W, H), Image.Resampling.BILINEAR, box=(x, y, x + cw, y + ch)).convert("RGBA")
        talking = levels[min(start + f, len(levels) - 1)] > loud and (f // 2) % 2 == 0
        for i, (name, pose) in enumerate(shot["chars"]):
            poses = lib["characters"][name]
            path = poses.get(pose) or poses.get("idle") or poses.get("happy") or next(iter(poses.values()))
            if i == 0 and talking:
                path = poses.get("talk", path)
            im = cutout(path, 500)
            home = W * (0.5 if len(shot["chars"]) == 1 else (0.72, 0.28)[i]) - im.width / 2
            slide = (1 - min(1, sec / 0.6)) ** 3 * (W * 0.6 if i == 0 else -W * 0.6)
            bob = math.sin(sec * 5 + i * 2) * 5 + (-6 if i == 0 and talking else 0)
            frame.paste(im, (round(home + slide), round(H - im.height - 80 + bob)), im)
        if shot.get("prop"):
            pop = min(1.0, max(0.0, (sec - 0.8) / 0.35))
            if pop:
                animal = "animals" in lib["props"][shot["prop"]].replace("\\", "/").split("/")
                height = ANIMAL_HEIGHT.get(shot["prop"], 260) if animal else 230
                if animal and len(shot["chars"]) == 2:
                    height = min(height, 280)  # fits between the two characters
                base = cutout(lib["props"][shot["prop"]], height)
                k = pop * (1 + 0.25 * math.sin(pop * math.pi))  # bounce
                im = base.resize((max(1, round(base.width * k)), max(1, round(base.height * k))))
                cx = W * (0.5 if len(shot["chars"]) == 2 else 0.18)
                top = H - 80 - im.height if animal else 170 - im.height / 2 + math.sin(sec * 3) * 8
                frame.paste(im, (round(cx - im.width / 2), round(top)), im)
        if text:
            frame.paste(text, (0, H - text.height), text)
        yield frame.convert("RGB").tobytes()


def render(scenes: list, audio: list, lib: dict, out_path: str) -> float:
    with open("/tmp/audio.txt", "w") as f:
        f.writelines(f"file '{p}'\n" for p in audio)
    proc = subprocess.Popen([
        "ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
        "-r", str(FPS), "-i", "-", "-f", "concat", "-safe", "0", "-i", "/tmp/audio.txt",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", "-r", "24",
        "-af", "loudnorm=I=-16:TP=-1.5", "-ar", "48000", "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart", out_path], stdin=subprocess.PIPE)
    index, elapsed, written = 0, 0.0, 0
    for shots, path in zip(scenes, audio):
        levels, seconds = volume(path)
        elapsed += seconds
        total = round(elapsed * FPS) - written  # no drift between scenes
        start = 0
        for shot, count in zip(shots, shot_frames(shots, levels, total)):
            for frame in draw_shot(shot, lib, levels, start, count, index):
                proc.stdin.write(frame)
            start += count
            index += 1
        written += total
    proc.stdin.close()
    if proc.wait():
        raise RuntimeError("ffmpeg failed")
    return elapsed
