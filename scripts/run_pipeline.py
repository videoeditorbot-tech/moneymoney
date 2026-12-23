import argparse
import json
import os
from config import today_cairo_str, EPISODE_TOPIC
from tg_vault import load_latest_state, save_state, backup_final_video
from storyboard_gen import generate_storyboard
from media_gen import generate_shot_clip
from ffmpeg_stitch import stitch_episode
from yt_upload import upload_scheduled_video

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["auto", "full", "generate", "stitch_upload"], default="auto")
    parser.add_argument("--batch-size", type=int, default=6)
    args = parser.parse_args()

    ep_date = today_cairo_str()
    state = load_latest_state(ep_date)

    # The storyboard lives in the state, because /tmp is wiped between runs
    if not state.get("storyboard"):
        state["storyboard"] = generate_storyboard(EPISODE_TOPIC, target_shots=18)
        save_state(state)
    storyboard = state["storyboard"]

    if args.mode != "stitch_upload":
        limit = args.batch_size if args.mode == "generate" else len(storyboard["shots"])
        state["step"] = "GENERATING"
        processed = 0
        for shot in storyboard["shots"]:
            if processed >= limit:
                break
            sid = shot["shot_id"]
            if sid in state["completed_shots"]:
                continue
            clip_id, tail_id = generate_shot_clip(shot, state)
            state["shot_clips"][str(sid)] = clip_id
            state["shot_tail_frames"][str(sid)] = tail_id
            state["completed_shots"].append(sid)
            save_state(state)
            processed += 1

    if args.mode != "generate":
        total = len(storyboard["shots"])
        if len(state["completed_shots"]) < total:
            raise RuntimeError(f"Incomplete shots: {len(state['completed_shots'])}/{total}")

        if state.get("youtube_video_id"):
            print(f"Already uploaded: {state['youtube_video_id']}")
            return

        state["step"] = "STITCHING"
        out_video = stitch_episode(storyboard, state)
        try:
            state["final_video_file_id"] = backup_final_video(out_video, f"Backup {ep_date} - {storyboard['title_ar']}")
            save_state(state)
        except Exception as exc:  # Telegram bots cannot send files over 50 MB
            print(f"Backup skipped: {type(exc).__name__}")

        if not state.get("youtube_video_id"):
            state["step"] = "UPLOADING"
            vid = upload_scheduled_video(
                out_video,
                storyboard["title_ar"],
                storyboard["description_ar"],
                storyboard.get("tags", []),
            )
            state["youtube_video_id"] = vid
            state["step"] = "DONE"
            save_state(state)
            if os.path.exists(out_video):
                os.remove(out_video)

if __name__ == "__main__":
    main()
