import json
from google import genai
from config import GEMINI_API_KEY, STYLE_ANCHOR

client = genai.Client(api_key=GEMINI_API_KEY)

def generate_storyboard(episode_date: str, target_shots: int = 18) -> dict:
    prompt = f"""
    Create a cohesive Arabic YouTube episode storyboard about a world without money (barter economy),
    inspired by {STYLE_ANCHOR}.
    Return strictly valid JSON with keys:
    - title_ar: string
    - description_ar: string
    - tags: list of strings
    - shots: list of {target_shots} items.
    Each shot MUST have:
    - shot_id: int (1..{target_shots})
    - duration_sec: int (between 5 and 9)
    - location_id: string (e.g. "market_square", "fish_stall", "bakery_street", "home_courtyard")
    - background_prompt: string (changes when location changes)
    - continuity_from_prev: string (explicitly links to previous shot's action/end state)
    - motion_frames_prompts: list of 4 short sequential frame prompts implying smooth movement
    - end_state: string
    - narration_ar: string (concise voiceover fitting duration_sec)
    Date: {episode_date}
    """
    resp = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config={"response_mime_type": "application/json"},
    )
    data = json.loads(resp.text)
    for s in data["shots"]:
        s["duration_sec"] = max(5, min(9, int(s.get("duration_sec", 7))))
    return data
