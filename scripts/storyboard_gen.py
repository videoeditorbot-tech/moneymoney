import json
import os
import re
import time
from typing import Any

from google import genai
from google.genai import errors

from config import GEMINI_API_KEY


# قائمة النماذج بالترتيب (من الأقوى للأضعف) - قابلة للتخصيص عبر GEMINI_MODEL_CHAIN
DEFAULT_MODEL_CHAIN = [
    "gemini-3.8-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
]


def _get_model_chain() -> list[str]:
    env_chain = os.environ.get("GEMINI_MODEL_CHAIN", "").strip()
    if env_chain:
        models = [m.strip() for m in env_chain.split(",") if m.strip()]
        if models:
            return models

    single_model = os.environ.get("GEMINI_MODEL", "").strip()
    if single_model:
        ordered = [single_model] + [m for m in DEFAULT_MODEL_CHAIN if m != single_model]
        return ordered

    return DEFAULT_MODEL_CHAIN


def _should_fallback(exc: Exception) -> bool:
    if isinstance(exc, errors.APIError):
        code = getattr(exc, "code", None)
        msg = str(exc).upper()
        if code in (404, 429, 500, 502, 503, 504):
            return True
        if any(k in msg for k in ("NOT_FOUND", "RESOURCE_EXHAUSTED", "QUOTA", "UNAVAILABLE", "NO LONGER AVAILABLE")):
            return True
    msg = str(exc).upper()
    return any(k in msg for k in ("404", "NOT_FOUND", "429", "RESOURCE_EXHAUSTED", "UNAVAILABLE"))


def _parse_storyboard(text: str, target_shots: int) -> dict[str, Any]:
    match = re.search(r"\{[\s\S]*\}", text)
    if not match:
        raise ValueError("Model output has no JSON object.")
    data = json.loads(match.group(0))
    shots = data.get("shots")
    if not isinstance(shots, list) or not shots:
        raise ValueError("Storyboard has no shots.")
    data["shots"] = shots[:target_shots]
    for i, shot in enumerate(data["shots"], 1):
        shot["shot_id"] = i
        shot["duration_sec"] = min(9, max(5, int(shot["duration_sec"])))
        for key in ("location_id", "background_prompt", "continuity_from_prev"):
            shot[key] = str(shot[key])
        shot["location_id"] = re.sub(r"\W+", "_", shot["location_id"])
        if not shot.get("motion_frames_prompts"):
            raise ValueError(f"Shot {i} has no motion frames.")
    data["title_ar"] = str(data["title_ar"])
    data["description_ar"] = str(data["description_ar"])
    data.setdefault("tags", [])
    return data


def generate_storyboard(topic: str, target_shots: int = 18) -> dict[str, Any]:
    client = genai.Client(api_key=GEMINI_API_KEY)
    prompt = f"""
Create a cartoon YouTube episode storyboard about: "{topic}".
Return ONLY a JSON object with keys:
- "title_ar", "description_ar": Egyptian Arabic strings
- "tags": list of strings
- "shots": list of exactly {target_shots} objects, each with:
  - "duration_sec": integer 5 to 9
  - "location_id": short English id, reused when the place repeats
  - "background_prompt": English description of the place
  - "continuity_from_prev": English scene description, describing the characters fully every time
  - "motion_frames_prompts": list of 4 English frame descriptions
  - "narration_ar": short Egyptian Arabic line
""".strip()

    errors_log: list[str] = []
    for model_name in _get_model_chain():
        for attempt in range(2):
            try:
                response = client.models.generate_content(model=model_name, contents=prompt)
                return _parse_storyboard(response.text or "", target_shots)
            except Exception as exc:
                errors_log.append(f"{model_name} (attempt {attempt + 1}): {exc}")
                if isinstance(exc, (ValueError, KeyError, TypeError)):
                    continue  # bad output: retry, then next model
                if _should_fallback(exc):
                    if attempt == 0 and "429" in str(exc):
                        time.sleep(30)
                        continue
                    break
                raise

    raise RuntimeError("All Gemini models failed:\n" + "\n".join(errors_log))
