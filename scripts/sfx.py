 """Sound effects only (no music), synthesized in code."""
import array
import math
import random
import wave
from functools import lru_cache


@lru_cache(maxsize=12)
def effect(kind: str, rate: int) -> tuple:
    rnd, out, phase, low = random.Random(7), [], 0.0, 0.0
    length = {"pop": 0.12, "whoosh": 0.45, "ding": 0.7}[kind]
    for i in range(int(length * rate)):
        t = i / rate
        x = t / length
        if kind == "pop":  # quick rising bubble
            phase += 2 * math.pi * (350 + 900 * x) / rate
            v = math.sin(phase) * (1 - x) ** 2
        elif kind == "whoosh":  # filtered noise that swells and fades
            low += (rnd.uniform(-1, 1) - low) * (0.02 + 0.25 * math.sin(math.pi * x))
            v = low * math.sin(math.pi * x) * 1.6
        else:  # small bell
            v = (math.sin(2 * math.pi * 1320 * t) + 0.5 * math.sin(2 * math.pi * 1980 * t)) / 1.5 * math.exp(-6 * t)
        out.append(int(max(-1, min(1, v)) * 6000))
    return tuple(out)


def mix(events: list, out_path: str, voice_path: str | None = None, seconds: float = 0) -> None:
    """Write the voice (or silence) with effects added. events = [(second, kind)]."""
    rate, pcm = 24000, array.array("h", [0]) * int(24000 * seconds)
    if voice_path:
        with wave.open(voice_path) as w:
            rate, ch = w.getframerate(), w.getnchannels()
            pcm = array.array("h", w.readframes(w.getnframes()))[::ch]
    for when, kind in events:
        start = int(when * rate)
        for i, v in enumerate(effect(kind, rate)):
            if start + i >= len(pcm):
                break
            pcm[start + i] = max(-32768, min(32767, pcm[start + i] + v))
    with wave.open(out_path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm.tobytes())
