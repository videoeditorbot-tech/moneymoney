import io
import json
import requests
from tenacity import retry, stop_after_attempt, wait_exponential
from config import TG_BOT_TOKEN, TG_STATE_CHAT_ID, TG_ASSETS_CHAT_ID, TG_BACKUP_CHAT_ID

BASE_URL = f"https://api.telegram.org/bot{TG_BOT_TOKEN}"

@retry(stop=stop_after_attempt(4), wait=wait_exponential(multiplier=1, min=2, max=15))
def send_document(chat_id: int, filename: str, content: bytes, caption: str = "") -> str:
    files = {"document": (filename, io.BytesIO(content))}
    data = {"chat_id": chat_id, "caption": caption[:1000]}
    r = requests.post(f"{BASE_URL}/sendDocument", data=data, files=files, timeout=120)
    r.raise_for_status()
    msg = r.json()["result"]
    return msg["document"]["file_id"]

@retry(stop=stop_after_attempt(4), wait=wait_exponential(multiplier=1, min=2, max=15))
def download_file_by_id(file_id: str, dest_path: str) -> None:
    r = requests.get(f"{BASE_URL}/getFile", params={"file_id": file_id}, timeout=30)
    r.raise_for_status()
    file_path = r.json()["result"]["file_path"]
    dl = requests.get(f"https://api.telegram.org/file/bot{TG_BOT_TOKEN}/{file_path}", timeout=180)
    dl.raise_for_status()
    with open(dest_path, "wb") as f:
        f.write(dl.content)

def save_state(state: dict) -> str:
    raw = json.dumps(state, ensure_ascii=False, indent=2).encode("utf-8")
    return send_document(
        TG_STATE_CHAT_ID,
        f"state_{state['episode_date']}.json",
        raw,
        caption=f"EP={state['episode_date']} STEP={state['step']} DONE={len(state['completed_shots'])}",
    )

def load_latest_state(episode_date: str) -> dict:
    # يقرأ آخر تحديثات الجروب عبر getUpdates أو يبدأ حالة جديدة نظيفة
    r = requests.get(f"{BASE_URL}/getUpdates", params={"limit": 100}, timeout=30)
    latest_state = None
    if r.ok:
        for upd in reversed(r.json().get("result", [])):
            msg = upd.get("channel_post") or upd.get("message") or {}
            if msg.get("chat", {}).get("id") == TG_STATE_CHAT_ID and "document" in msg:
                doc = msg["document"]
                if doc.get("file_name", "").startswith(f"state_{episode_date}"):
                    tmp = "/tmp/latest_state.json"
                    download_file_by_id(doc["file_id"], tmp)
                    with open(tmp, "r", encoding="utf-8") as f:
                        latest_state = json.load(f)
                    break
    if latest_state:
        return latest_state
    return {
        "episode_date": episode_date,
        "step": "INIT",
        "backgrounds": {},
        "completed_shots": [],
        "shot_clips": {},
        "shot_tail_frames": {},
        "audio_file_id": None,
        "final_video_file_id": None,
        "youtube_video_id": None,
    }

def backup_final_video(video_path: str, caption: str) -> str:
    with open(video_path, "rb") as f:
        return send_document(TG_BACKUP_CHAT_ID, video_path.split("/")[-1], f.read(), caption=caption)
