"""Thumbnail, intro and ending, drawn from the same library."""
import math
import subprocess

from PIL import Image, ImageDraw

import sfx
from renderer import FPS, H, W, badge, cutout, font, graded, person_height

VIVID = "ماذا لو"  # the brightest look


def title_layer(text: str, size: int, width: int, fill: str = "#ffc928") -> Image.Image:
    face = font(size)
    layer = Image.new("RGBA", (width, H))
    if not face:
        return layer.crop((0, 0, width, 1))
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if face.getlength(trial, direction="rtl") > width - 40 and line:
            lines.append(line)
            line = word
        else:
            line = trial
    lines.append(line)
    draw, step = ImageDraw.Draw(layer), int(size * 1.45)
    for i, ln in enumerate(lines[:3]):
        draw.text((width / 2, step * i + step / 2), ln, font=face, anchor="mm", direction="rtl",
                  fill=fill, stroke_width=max(4, size // 11), stroke_fill="#40200a")
    return layer.crop((0, 0, width, step * len(lines[:3])))


def place(frame, image, x, y):
    frame.paste(image, (round(x), round(y)), image)


def pick(lib: dict, name: str, *poses) -> str:
    drawings = lib["characters"][name]
    return next((drawings[p] for p in poses if p in drawings), next(iter(drawings.values())))


def thumbnail(lib: dict, title: str, label: str, bg: str, cast: list, prop: str | None, out_path: str) -> None:
    frame = graded(lib["backgrounds"][bg], VIVID).resize((W, H)).convert("RGB")
    for i, name in enumerate(cast[:2]):
        im = cutout(pick(lib, name, ("surprised", "confused")[i], "happy", "idle"), person_height(name, 560))
        place(frame, im, (W * (0.78, 0.2)[i]) - im.width / 2, H - im.height + 20)
    if prop:
        im = cutout(lib["props"][prop], 270)
        place(frame, im, W / 2 - im.width / 2, H - im.height - 40)
    text = title_layer(title, 100, W - 80)
    place(frame, text, 40, 20)
    tag = badge(label)
    if tag:
        place(frame, tag, W / 2 - tag.width / 2, text.height + 30)
    frame.save(out_path, quality=90)


def card(lib: dict, bg_name: str, name: str, title: str, subtitle: str, cast: list, seconds: int, sounds: list) -> tuple:
    """A short animated clip with its sound: used for the intro and the ending."""
    clip = f"/tmp/{name}.mp4"
    bg = graded(lib["backgrounds"][bg_name], VIVID)
    big, small = title_layer(title, 88, W - 120), title_layer(subtitle, 48, W - 200, "#ffffff")
    proc = subprocess.Popen([
        "ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
        "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "superfast", "-crf", "23",
        "-pix_fmt", "yuv420p", "-r", "24", clip], stdin=subprocess.PIPE)
    for f in range(seconds * FPS):
        sec = f / FPS
        frame = bg.resize((W, H), Image.Resampling.BILINEAR)
        rise = (1 - min(1.0, sec / 0.6)) ** 3
        for i, who in enumerate(cast[:2]):
            im = cutout(pick(lib, who, "happy", "idle"), person_height(who, 440))
            place(frame, im, W * (0.82, 0.18)[i] - im.width / 2,
                  H - im.height + 10 + rise * 400 - abs(math.sin(sec * 4 + i)) * 18)
        place(frame, big, 60, 40 - rise * 300)
        if sec > 0.8:
            place(frame, small, 100, 60 + big.height)
        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    if proc.wait():
        raise RuntimeError("ffmpeg failed")
    sfx.mix(sounds, clip + ".wav", seconds=seconds)
    return clip, clip + ".wav"
