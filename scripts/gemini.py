"""Gemini is used for text and voice only, never for images."""
import io
import json
import re
import time
import wave

from google import genai

from config import GEMINI_API_KEY, TEXT_MODELS, TTS_MODELS, TTS_VOICE


class QuotaExhausted(RuntimeError):
    pass


def _client():
    return genai.Client(api_key=GEMINI_API_KEY)


def _run(models, call):
    """Try each model; a per-minute limit gets one wait, then the next model."""
    errors, quota = [], False
    for model in models:
        for attempt in range(2):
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
                    break
                if any(code in msg for code in ("404", "500", "502", "503", "504")):
                    break
                if isinstance(exc, (ValueError, KeyError, TypeError, AttributeError)):
                    continue  # bad output: try again
                raise
    kind = QuotaExhausted if quota else RuntimeError
    raise kind("\n".join(errors))


def ask_json(prompt: str, check=lambda d: d) -> dict:
    def call(client, model):
        res = client.models.generate_content(
            model=model, contents=prompt, config={"response_mime_type": "application/json"}
        )
        return check(json.loads(re.search(r"\{[\s\S]*\}", res.text or "").group(0)))
    return _run(TEXT_MODELS, call)


def speak(text: str, out_path: str) -> None:
    def call(client, model):
        try:
            voice = {"voice_config": {"voice": TTS_VOICE}}
            res = client.models.generate_content(
                model=model, contents=text,
                config={"response_modalities": ["AUDIO"], "speech_config": voice},
            )
        except ValueError:  # older google-genai field names
            voice = {"voice_config": {"prebuilt_voice_config": {"voice_name": TTS_VOICE}}}
            res = client.models.generate_content(
                model=model, contents=text,
                config={"response_modalities": ["AUDIO"], "speech_config": voice},
            )
        data = res.candidates[0].content.parts[0].inline_data.data
        if data[:4] == b"RIFF":
            with wave.open(io.BytesIO(data)) as w:
                params, frames = w.getparams(), w.readframes(w.getnframes())
            rate, ch = params.framerate, params.nchannels
        else:  # raw PCM
            frames, rate, ch = data, 24000, 1
        with wave.open(out_path, "wb") as w:
            w.setnchannels(ch)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(frames)
    _run(TTS_MODELS, call)
