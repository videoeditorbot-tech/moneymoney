"""Gemini is used for text and voice only, never for images."""
import array
import base64
import io
import json
import time
import wave

import requests
from google import genai

from config import GEMINI_API_KEY, TEXT_MODELS, TTS_MODELS, TTS_VOICE


class QuotaExhausted(RuntimeError):
    pass


def _client():
    return genai.Client(api_key=GEMINI_API_KEY)


DOWN = set()  # overloaded or out of quota: skipped for the rest of this run


def _run(models, call):
    """Try each model; a per-minute limit gets one wait, then the next model."""
    errors, quota = [], False
    for model in [m for m in models if m not in DOWN] or models:
        for attempt in range(3):
            try:
                return call(_client(), model)
            except Exception as exc:
                msg = str(exc)
                errors.append(f"{model}: {msg[:250]}")
                if "429" in msg:
                    quota = True
                    if attempt == 0:
                        time.sleep(65)
                        continue
                    DOWN.add(model)
                    break
                if "404" in msg:
                    break
                if any(code in msg for code in ("500", "502", "503", "504")):
                    if attempt == 0:  # one quick retry, then use the next model
                        time.sleep(5)
                        continue
                    DOWN.add(model)
                    break
                if isinstance(exc, (ValueError, KeyError, TypeError, AttributeError)):
                    continue  # bad output: try again
                raise
    kind = QuotaExhausted if quota else RuntimeError
    raise kind("\n".join(errors))


def parse_json(text: str) -> dict:
    """Accept what small models really send: several objects, a bare list, extra text."""
    decoder, values, i = json.JSONDecoder(), [], 0
    while i < len(text):
        if text[i] in "{[":
            try:
                value, i = decoder.raw_decode(text, i)
                values.append(value)
                continue
            except ValueError:
                pass
        i += 1
    shots = []

    def collect(v):
        if isinstance(v, list):
            for item in v:
                collect(item)
        elif isinstance(v, dict):
            if "text" in v:
                shots.append(v)
            else:
                collect(v.get("shots", []))

    collect(values)
    if shots:
        first = values[0] if isinstance(values[0], dict) else {}
        return {**first, "shots": shots}
    for value in values:
        if isinstance(value, dict):
            return value
    raise ValueError("no JSON in the model reply")


def ask_json(prompt: str, check=lambda d: d) -> dict:
    def call(client, model):
        res = client.models.generate_content(
            model=model, contents=prompt, config={"response_mime_type": "application/json"}
        )
        return check(parse_json(res.text or ""))
    return _run(TEXT_MODELS, call)


def _tts_request(model: str, text: str, style: str | None) -> bytes:
    """Call the REST API directly, in the documented shape (the SDK request was rejected)."""
    voices = [
        {"voiceConfig": {"voice": TTS_VOICE}},
        {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": TTS_VOICE}}},
        None,  # last resort: the model's default voice
    ]
    attempts = [(v, None) for v in voices]
    if style:  # try the acting direction first; plain requests stay as the fallback
        attempts.insert(0, (voices[0], style))
    error = ""
    for speech, acting in attempts:
        part = {"text": text, **({"speech_metadata": {"style": acting}} if acting else {})}
        config = {"responseModalities": ["AUDIO"]}
        if speech:
            config["speechConfig"] = speech
        try:
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"x-goog-api-key": GEMINI_API_KEY},
                json={"contents": [{"role": "user", "parts": [part]}], "generationConfig": config},
                timeout=600,
            )
        except requests.RequestException as exc:
            raise RuntimeError(f"503 network problem: {type(exc).__name__}") from exc
        if r.ok:
            if not speech:
                print("WARNING: voice setting rejected, used the default voice")
            part = r.json()["candidates"][0]["content"]["parts"][0]
            return base64.b64decode(part["inlineData"]["data"])
        error = f"{r.status_code} {r.text[:600]}"
        print(f"TTS request refused ({model}): {error}")
        if r.status_code != 400:
            break
    raise RuntimeError(error)


def speak(text: str, out_path: str, style: str | None = None) -> None:
    def call(client, model):
        data = _tts_request(model, text, style)
        if data[:4] == b"RIFF":
            with wave.open(io.BytesIO(data)) as w:
                params, frames = w.getparams(), w.readframes(w.getnframes())
            rate, ch = params.framerate, params.nchannels
        else:  # raw PCM
            frames, rate, ch = data, 24000, 1
        seconds = len(frames) / (2 * rate * ch)
        samples = array.array("h", frames[:len(frames) // 2 * 2])
        if seconds < len(text.split()) / 6 or max(map(abs, samples), default=0) < 500:
            raise ValueError(f"voice is cut off or silent ({seconds:.1f}s)")
        with wave.open(out_path, "wb") as w:
            w.setnchannels(ch)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(frames)
    _run(TTS_MODELS, call)
