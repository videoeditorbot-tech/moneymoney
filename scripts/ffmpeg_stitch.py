import os
import subprocess
from tg_vault import download_file_by_id

def stitch_episode(storyboard: dict, state: dict, out_path: str = "/tmp/final_episode.mp4") -> str:
    list_file = "/tmp/concat_list.txt"
    downloaded = []
    with open(list_file, "w", encoding="utf-8") as lf:
        for shot in storyboard["shots"]:
            sid = shot["shot_id"]
            clip_id = state["shot_clips"][str(sid)]
            local_clip = f"/tmp/in_shot_{sid}.mp4"
            download_file_by_id(clip_id, local_clip)
            downloaded.append(local_clip)
            lf.write(f"file '{local_clip}'\n")

    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", list_file, "-c", "copy", out_path],
        check=True,
    )
    for p in downloaded:
        if os.path.exists(p):
            os.remove(p)
    return out_path
