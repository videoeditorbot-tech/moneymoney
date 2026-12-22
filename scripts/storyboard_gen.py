import json
import os
import re
import time
from typing import Any

from google import genai
from google.genai import errors

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
if not GEMINI_API_KEY:
    raise ValueError("Missing GEMINI_API_KEY environment variable.")

# قائمة النماذج بالترتيب (من الأقوى للأضعف) - قابلة للتخصيص عبر GEMINI_MODEL_CHAIN
DEFAULT_MODEL_CHAIN = [
    "gemini-3.5-flash-lite",
    "gemini-2.5-pro",
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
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


def _extract_json_array(text: str) -> list[dict[str, Any]]:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)

    try:
        data = json.loads(cleaned)
        if isinstance(data, list):
            return data
        if isinstance(data, dict) and isinstance(data.get("shots"), list):
            return data["shots"]
    except json.JSONDecodeError:
        pass

    match = re.search(r"\[[\s\S]*\]", cleaned)
    if match:
        data = json.loads(match.group(0))
        if isinstance(data, list):
            return data

    raise ValueError("Model output is not valid JSON storyboard array.")


def generate_storyboard(
    topic: str,
    num_shots: int = 6,
    duration_range: str = "5-9s",
) -> tuple[list[dict[str, Any]], str]:
    """
    يولّد سيناريو لقطات كرتونية (JSON) مع تجربة النماذج بالترتيب.
    يرجع: (shots_list, model_used)
    """
    client = genai.Client(api_key=GEMINI_API_KEY)
    model_chain = _get_model_chain()

    prompt = f"""
Create a cartoon YouTube episode storyboard about: "{topic}".
Number of shots: {num_shots}.
Each shot duration: {duration_range}.
Return ONLY a valid JSON array of objects with keys:
- "shot": integer (1..{num_shots})
- "duration_sec": integer (between 5 and 9)
- "visual_prompt": concise English 2D cartoon visual prompt maintaining character consistency
- "narration_ar": short Egyptian Arabic narration line
""".strip()

    errors_log: list[str] = []

    for model_name in model_chain:
        for attempt in range(2):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                )
                raw_text = (response.text or "").strip()
                shots = _extract_json_array(raw_text)
                return shots, model_name
            except Exception as exc:
                err_msg = f"{model_name} (attempt {attempt + 1}): {exc}"
                errors_log.append(err_msg)
                if _should_fallback(exc):
                    if attempt == 0 and "429" in str(exc):
                        time.sleep(2)
                        continue
                    break
                raise

    raise RuntimeError("All Gemini models in fallback chain failed:\n" + "\n".join(errors_log))


if __name__ == "__main__":
    sample_topic = os.environ.get("EPISODE_TOPIC", "Daily money habit for students")
    batch_size = int(os.environ.get("BATCH_SIZE", "6"))
    shots, used_model = generate_storyboard(topic=sample_topic, num_shots=batch_size)
    print(f"USED_MODEL={used_model}")
    print(json.dumps(shots, ensure_ascii=False, indent=2))
