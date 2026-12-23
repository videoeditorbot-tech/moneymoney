import io
import json

import requests
from tenacity import retry, stop_after_attempt, wait_exponential

from config import TG_BOT_TOKEN, TG_STATE_CHAT_ID

BASE_URL = f"https://api.telegram.org/bot{TG_BOT_TOKEN}"
RETRY = retry(stop=stop_after_attempt(4), wait=wait_exponential(min=2, max=30), reraise=True)


def _check(r):
    if not r.ok:  # never put the URL (it holds the token) in the error
        raise RuntimeError(f"Telegram error {r.status_code}: {r.text[:200]}")
    return r


@RETRY
def send_document(chat_id: int, filename: str, content: bytes, caption: str = "", pin: bool = False) -> str:
    r = _check(requests.post(
        f"{BASE_URL}/sendDocument",
        data={"chat_id": chat_id, "caption": caption[:1000], "disable_content_type_detection": True},
        files={"document": (filename, io.BytesIO(content))},
        timeout=300,
    ))
    msg = r.json()["result"]
    if pin:
        _check(requests.post(
            f"{BASE_URL}/pinChatMessage",
            data={"chat_id": chat_id, "message_id": msg["message_id"], "disable_notification": True},
            timeout=30,
        ))
    return msg["document"]["file_id"]


@RETRY
def download_file_by_id(file_id: str, dest_path: str) -> None:
    r = _check(requests.get(f"{BASE_URL}/getFile", params={"file_id": file_id}, timeout=30))
    path = r.json()["result"]["file_path"]
    dl = _check(requests.get(f"https://api.telegram.org/file/bot{TG_BOT_TOKEN}/{path}", timeout=300))
    with open(dest_path, "wb") as f:
        f.write(dl.content)


def save_state(state: dict) -> None:
    raw = json.dumps(state, ensure_ascii=False).encode("utf-8")
    send_document(TG_STATE_CHAT_ID, "state.json", raw, caption=f"STEP={state['step']}", pin=True)


@RETRY
def load_state() -> dict:
    r = _check(requests.get(f"{BASE_URL}/getChat", params={"chat_id": TG_STATE_CHAT_ID}, timeout=30))
    doc = r.json()["result"].get("pinned_message", {}).get("document", {})
    if doc.get("file_name") == "state.json":
        download_file_by_id(doc["file_id"], "/tmp/state.json")
        with open("/tmp/state.json", encoding="utf-8") as f:
            return json.load(f)
    return {"step": "NEW", "history": []}
