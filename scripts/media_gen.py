import io
import os
import subprocess
from PIL import Image
from google import genai
from config import GEMINI_API_KEY, TG_ASSETS_CHAT_ID, STYLE_ANCHOR, IMAGE_MODEL
from tg_vault import send_document, download_file_by_id

client = genai.Client(api_key=GEMINI_API_KEY)

def generate_image(prompt: str, out_path: str, refs: tuple = ()) -> None:
    images = [Image.open(r) for r in refs if r]
    res = client.models.generate_content(
        model=IMAGE_MODEL,
        contents=[prompt, *images],
        config={"response_modalities": ["IMAGE"], "image_config": {"aspect_ratio": "16:9"}},
    )
    for part in res.parts or []:
        if part.inline_data:
            Image.open(io.BytesIO(part.inline_data.data)).convert("RGB").save(out_path)
            return
    raise RuntimeError(f"{IMAGE_MODEL} returned no image for: {prompt[:100]}")

def ensure_background(bg_id: str, bg_prompt: str, state: dict) -> str:
    if bg_id in state["backgrounds"]:
        return state["backgrounds"][bg_id]
    out_path = f"/tmp/{bg_id}.png"
    generate_image(f"{STYLE_ANCHOR}. Background only, no characters: {bg_prompt}", out_path)
    with open(out_path, "rb") as f:
        file_id = send_document(TG_ASSETS_CHAT_ID, f"{bg_id}.png", f.read(), f"BG {bg_id}")
    os.remove(out_path)
    state["backgrounds"][bg_id] = file_id
    return file_id

def generate_shot_clip(shot: dict, state: dict) -> tuple[str, str]:
    shot_id = shot["shot_id"]
    duration = shot["duration_sec"]
    bg_file_id = ensure_background(shot["location_id"], shot["background_prompt"], state)
    bg_path = f"/tmp/bg_{shot_id}.png"
    download_file_by_id(bg_file_id, bg_path)

    prev_tail_path = None
    if shot_id > 1 and str(shot_id - 1) in state["shot_tail_frames"]:
        prev_tail_path = f"/tmp/prev_{shot_id}.png"
        download_file_by_id(state["shot_tail_frames"][str(shot_id - 1)], prev_tail_path)

    # توليد 4 فريمات متتابعة توحي بالحركة مع الحفاظ على الربط
    frame_paths = []
    for idx, f_prompt in enumerate(shot["motion_frames_prompts"][:4]):
        fp = f"/tmp/shot_{shot_id}_f{idx}.png"
        ref_note = "Continue directly from previous shot ending." if prev_tail_path else "Opening shot."
        generate_image(
            f"{STYLE_ANCHOR}. Use the first image as the background. {ref_note} "
            f"Scene: {shot['continuity_from_prev']}. Frame {idx+1}: {f_prompt}",
            fp,
            refs=(bg_path, prev_tail_path),
        )
        frame_paths.append(fp)

    # دمج الفريمات الأربعة بحركة Ken Burns خفيفة لتكوين لقطة 5-9 ثوانٍ
    per_frame = duration / len(frame_paths)
    clip_path = f"/tmp/shot_{shot_id}.mp4"
    inputs = []
    filters = []
    for i, fp in enumerate(frame_paths):
        inputs.extend(["-i", fp])
        zoom = "min(zoom+0.0015,1.12)" if i % 2 == 0 else "if(eq(on,0),1.12,max(zoom-0.0015,1.0))"
        filters.append(f"[{i}:v]scale=1280:720,zoompan=z='{zoom}':d={int(per_frame*24)}:s=1280x720:fps=24,setsar=1[v{i}]")

    concat_in = "".join(f"[v{i}]" for i in range(len(frame_paths)))
    cmd = [
        "ffmpeg", "-y", *inputs,
        "-filter_complex", f"{';'.join(filters)};{concat_in}concat=n={len(frame_paths)}:v=1:a=0[outv]",
        "-map", "[outv]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
        clip_path,
    ]
    subprocess.run(cmd, check=True)

    # حفظ آخر فريم كمرجع للقطة التالية
    tail_path = f"/tmp/tail_{shot_id}.png"
    subprocess.run(["ffmpeg", "-y", "-sseof", "-0.1", "-i", clip_path, "-update", "1", "-q:v", "2", tail_path], check=True)

    with open(clip_path, "rb") as f:
        clip_id = send_document(TG_ASSETS_CHAT_ID, f"shot_{shot_id}.mp4", f.read(), f"SHOT {shot_id}")
    with open(tail_path, "rb") as f:
        tail_id = send_document(TG_ASSETS_CHAT_ID, f"tail_{shot_id}.png", f.read(), f"TAIL {shot_id}")

    for p in [bg_path, prev_tail_path, clip_path, tail_path, *frame_paths]:
        if p and os.path.exists(p):
            os.remove(p)

    return clip_id, tail_id
