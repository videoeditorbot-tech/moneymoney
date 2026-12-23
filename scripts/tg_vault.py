import io
import json
import requests
from tenacity import retry, stop_after_attempt, wait_exponential
from config import TG_BOT_TOKEN, TG_STATE_CHAT_ID, TG_ASSETS_CHAT_ID, TG_BACKUP_CHAT_ID

BASE_URL = f"https://api.telegram.org/bot{TG_BOT_TOKEN}"

@retry(stop=stop_after_attempt(4), wait=wait_exponential(multiplier=1, min=2, max=15))
def send_document(chat_id: int, filename: str, content: bytes, caption: str = "", pin: bool = False) -> str:
    files = {"document": (filename, io.BytesIO(content))}
    data = {"chat_id": chat_id, "caption": caption[:1000], "disable_content_type_detection": True}
    r = requests.post(f"{BASE_URL}/sendDocument", data=data, files=files, timeout=120)
    r.raise_for_status()
    msg = r.json()["result"]
    if pin:
        requests.post(
            f"{BASE_URL}/pinChatMessage",
            data={"chat_id": chat_id, "message_id": msg["message_id"], "disable_notification": True},
            timeout=30,
        ).raise_for_status()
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
        pin=True,
    )

def load_latest_state(episode_date: str) -> dict:
    # يقرأ آخر حالة من الرسالة المثبتة في جروب الحالة
    r = requests.get(f"{BASE_URL}/getChat", params={"chat_id": TG_STATE_CHAT_ID}, timeout=30)
    r.raise_for_status()
    doc = r.json()["result"].get("pinned_message", {}).get("document", {})
    if doc.get("file_name", "").startswith(f"state_{episode_date}"):
        tmp = "/tmp/latest_state.json"
        download_file_by_id(doc["file_id"], tmp)
        with open(tmp, "r", encoding="utf-8") as f:
            return json.load(f)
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
