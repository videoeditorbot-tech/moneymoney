import argparse
import os

from cards import card, thumbnail
from config import CHANNEL_NAME, PUBLISH_HOUR, TG_ASSETS_CHAT_ID, TG_BACKUP_CHAT_ID, today_cairo_str
from gemini import QuotaExhausted, speak
from guard import chapters, check_video, notify, preflight
from looks import look
from renderer import Studio, volume
from storyboard_gen import RULES, library, make_outline, write_scene
from tg_vault import download_file_by_id, load_state, save_state, send_document, send_video
from yt_upload import set_thumbnail, upload_scheduled_video

MIN_SEC, MAX_SEC, MAX_SCENES = 11 * 60, 15 * 60, 14
OUT = "/tmp/episode.mp4"
THUMB = "/tmp/thumbnail.jpg"


def extras(state, lib):
    """Ending and thumbnail, using the people and things of this episode."""
    o = state["outline"]
    shots = [s for scene in state["scenes"] for s in scene.get("shots", [])]
    cast = list(dict.fromkeys(name for s in shots for name, _ in s["chars"])) or list(lib["characters"])
    prop = next((s["prop"] for s in shots if s.get("prop")), None)
    title = o.get("thumb_ar") or o["title_ar"]
    label = o.get("format", "")
    thumbnail(lib, title, label, shots[0]["bg"], cast, prop, THUMB)
    outro = card(lib, shots[-1]["bg"], "outro", "اشترك في القناة", CHANNEL_NAME or "وفعّل الجرس علشان يوصلك الجديد",
                 cast, 3, [(0.1, "whoosh"), (0.8, "ding")])
    return None, outro  # no title card: the story starts in the first second


def make_scene(state, i, lib):
    """Script + voice for one scene, saved at once so a later run can resume."""
    scene = state["scenes"][i]
    if "shots" not in scene:
        scene["shots"] = write_scene(state["outline"], scene["summary"], lib,
                                     [s["text"] for done in state["scenes"][:i] for s in done.get("shots", [])],
                                     "first" if i == 0 else "last" if i == len(state["scenes"]) - 1 else "")
        save_state(state)
    path = f"/tmp/scene_{scene['id']}.wav"
    if "audio" not in scene:
        speak(" ".join(s["text"] for s in scene["shots"]), path, look(state["outline"].get("format"))["voice"])
        with open(path, "rb") as f:
            scene["audio"] = send_document(TG_ASSETS_CHAT_ID, os.path.basename(path), f.read())
        scene["seconds"] = volume(path)[1]
        save_state(state)
    else:
        download_file_by_id(scene["audio"], path)
    # a drawing may have been renamed since the script was written
    for shot in scene["shots"]:
        if shot["bg"] not in lib["backgrounds"]:
            shot["bg"] = next(iter(lib["backgrounds"]))
        shot["chars"] = [c for c in shot["chars"] if c[0] in lib["characters"]]
        if shot.get("prop") not in lib["props"]:
            shot["prop"] = None
    return path


def run(mode: str):
    lib = library()
    state = load_state()
    if state["step"] == "UPLOADING" and mode != "preview":
        # the last run stopped during the upload: uploading again could publish it twice
        notify("⚠️ الرفع اللي فات ماتأكدش. افتح YouTube Studio: لو الحلقة موجودة سيبها، "
               "ولو مش موجودة فك تثبيت رسالة state في جروب الحالة.")
        return
    if state["step"] in ("NEW", "DONE") or state.get("rules") != RULES:
        if state.get("published_on") == today_cairo_str() and mode != "preview":
            print("Today's episode is already uploaded.")
            return
        outline = make_outline(state["history"])
        state = {"step": "MAKING", "rules": RULES, "history": state["history"], "outline": outline,
                 "scenes": [{"id": i, "summary": s} for i, s in enumerate(outline["scenes"])]}
        save_state(state)

    if mode == "preview":  # first scene only, sent to the backup chat
        studio = Studio(lib, state["outline"].get("format", ""), len(state["scenes"]))
        audio = make_scene(state, 0, lib)
        studio.add(state["scenes"][0]["shots"], audio)
        studio.join(OUT, *extras(state, lib))
        with open(THUMB, "rb") as f:
            send_document(TG_BACKUP_CHAT_ID, "thumbnail.jpg", f.read(), "الصورة المصغرة")
        send_video(OUT, "تجربة: أول مشهد")
        return

    i, studio = 0, Studio(lib, state["outline"].get("format", ""), len(state["scenes"]))
    while i < len(state["scenes"]):
        # if the episode is running short, add a new twist BEFORE the ending, never after it
        spoken = sum(s.get("seconds", 0) for s in state["scenes"][:i])
        if i == len(state["scenes"]) - 1 and spoken + 40 < MIN_SEC and len(state["scenes"]) < MAX_SCENES:
            state["scenes"].insert(i, {"id": len(state["scenes"]),
                                       "summary": "تطور جديد ومفاجئ في القصة، بمكان وموقف ما ظهروش قبل كده"})
        audio = make_scene(state, i, lib)
        studio.add(state["scenes"][i]["shots"], audio)  # renders while we continue
        i += 1
    while sum(s["seconds"] for s in state["scenes"]) > MAX_SEC:
        studio.drop(-2)  # keep the ending
        del state["scenes"][-2]

    seconds = studio.join(OUT, *extras(state, lib))
    print(f"Video length: {seconds / 60:.1f} minutes")
    if seconds < MIN_SEC:
        raise RuntimeError("Video is shorter than 11 minutes, not uploading")
    o = state["outline"]
    check_video(OUT, MIN_SEC)
    send_video(OUT, o["title_ar"])  # before YouTube, so you get it even if the upload fails
    description = f"{o['description_ar']}\n\n{chapters(state['scenes'], 0)}"
    state["step"] = "UPLOADING"
    save_state(state)
    state["video_id"] = upload_scheduled_video(OUT, o["title_ar"], description,
                                               o.get("tags", []), PUBLISH_HOUR)
    state = {"step": "DONE", "history": state["history"] + [o["topic"]],
             "published_on": today_cairo_str(), "video_id": state["video_id"]}
    save_state(state)  # saved first, so a thumbnail problem can't cause a second upload
    try:
        set_thumbnail(state["video_id"], THUMB)
    except Exception as exc:
        print(f"Thumbnail not set (the channel may need phone verification): {exc}")
    notify(f"✅ الحلقة اترفعت: https://youtu.be/{state['video_id']}")
    print(f"Uploaded: https://youtu.be/{state['video_id']}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["preview", "full"], default="preview")
    try:
        preflight()
        run(parser.parse_args().mode)
    except QuotaExhausted as exc:
        notify("⏳ حصة Gemini المجانية خلصت. الشغل اتحفظ وهيكمل في التشغيلة الجاية.")
        print(f"Free quota used up. Progress is saved; the next run continues.\n{exc}")

    except Exception as exc:
        notify(f"❌ الحلقة الطويلة وقفت: {type(exc).__name__}: {str(exc)[:600]}")
        raise


if __name__ == "__main__":
    main()
