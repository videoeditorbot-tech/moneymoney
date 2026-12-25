"""Safety net: check before spending quota, check before uploading, and report problems."""
import glob
import os
import re
import shutil
import subprocess

import requests
from PIL import Image, features

from config import ASSETS_DIR, TG_BACKUP_CHAT_ID, TG_BOT_TOKEN


def notify(text: str) -> None:
    try:
        requests.post(f"https://api.telegram.org/bot{TG_BOT_TOKEN}/sendMessage",
                      data={"chat_id": TG_BACKUP_CHAT_ID, "text": text[:3500]}, timeout=30)
    except Exception as exc:
        print(f"Could not notify: {type(exc).__name__}")


def good_image(path: str) -> bool:
    try:
        with Image.open(path) as im:
            im.load()
        return True
    except Exception:
        print(f"WARNING: broken drawing skipped: {os.path.basename(path)}")
        return False


def preflight() -> None:
    """Fail in seconds, not after the voice quota has been used."""
    problems = [f"{tool} is missing" for tool in ("ffmpeg", "ffprobe") if not shutil.which(tool)]
    if not features.check("raqm") or not glob.glob("/usr/share/fonts/**/Noto*Arabic*Bold*.ttf", recursive=True):
        problems.append("Arabic font or text shaping is missing")
    if not glob.glob(os.path.join(ASSETS_DIR, "backgrounds", "*.*")):
        problems.append("no backgrounds")
    if problems:
        raise RuntimeError("Preflight failed: " + ", ".join(problems))


def check_video(path: str, min_seconds: float) -> None:
    """Never upload a video that is too short or silent."""
    info = subprocess.run(["ffmpeg", "-hide_banner", "-i", path, "-vn", "-af", "volumedetect", "-f", "null", "-"],
                          capture_output=True, text=True).stderr
    length = re.search(r"Duration: (\d+):(\d+):([\d.]+)", info)
    loud = re.search(r"mean_volume: (-?[\d.]+) dB", info)
    seconds = int(length[1]) * 3600 + int(length[2]) * 60 + float(length[3]) if length else 0
    if seconds < min_seconds:
        raise RuntimeError(f"Video is too short ({seconds:.0f}s), not uploading")
    if not loud or float(loud[1]) < -45:
        raise RuntimeError("Video is silent, not uploading")


def chapters(scenes: list, intro: float) -> str:
    """YouTube chapters from the real length of each scene."""
    lines, at = [], 0.0
    for i, scene in enumerate(scenes):
        title = " ".join(scene["summary"].split()[:6])
        lines.append(f"{int(at // 60)}:{int(at % 60):02d} {title}")
        at += scene["seconds"] + (intro if i == 0 else 0)
    return "\n".join(lines)
