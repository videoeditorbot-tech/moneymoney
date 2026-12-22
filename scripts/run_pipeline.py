import argparse
import json
import os
from config import today_cairo_str
from tg_vault import load_latest_state, save_state, backup_final_video
from storyboard_gen import generate_storyboard
from media_gen import generate_shot_clip
from ffmpeg_stitch import stitch_episode
from yt_upload import upload_scheduled_video

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["generate", "stitch_upload"], required=True)
    parser.add_argument("--batch-size", type=int, default=6)
    args = parser.parse_args()

    ep_date = today_cairo_str()
    state = load_latest_state(ep_date)

    sb_path = f"/tmp/storyboard_{ep_date}.json"
    if not os.path.exists(sb_path):
        storyboard = generate_storyboard(ep_date, target_shots=18)
        with open(sb_path, "w", encoding="utf-8") as f:
            json.dump(storyboard, f, ensure_ascii=False)
    else:
        with open(sb_path, "r", encoding="utf-8") as f:
            storyboard = json.load(f)

    if args.mode == "generate":
        state["step"] = "GENERATING"
        processed = 0
        for shot in storyboard["shots"]:
            sid = shot["shot_id"]
            if sid in state["completed_shots"]:
                continue
            clip_id, tail_id = generate_shot_clip(shot, state)
            state["shot_clips"][sid] = clip_id
            state["shot_tail_frames"][sid] = tail_id
            state["completed_shots"].append(sid)
            save_state(state)
            processed += 1
            if processed >= args.batch_size:
                break

    elif args.mode == "stitch_upload":
        total = len(storyboard["shots"])
        if len(state["completed_shots"]) < total:
            raise RuntimeError(f"Incomplete shots: {len(state['completed_shots'])}/{total}")

        if not state.get("final_video_file_id"):
            state["step"] = "STITCHING"
            out_video = stitch_episode(storyboard, state)
            state["final_video_file_id"] = backup_final_video(out_video, f"Backup {ep_date} - {storyboard['title_ar']}")
            save_state(state)
        else:
            out_video = "/tmp/final_episode.mp4"
            from tg_vault import download_file_by_id
            download_file_by_id(state["final_video_file_id"], out_video)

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
