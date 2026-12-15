"""Puts the final video together in the Blender Video Sequencer and renders out/final.mp4.

  blender -b --python assemble.py

Timeline (seconds), 2:58 in total:
   0-80    out/intro.mp4 (title, problem, how it works, why it matters, why QNX)
  80-95    clips/01_*.mp4   (trimmed to the slot if longer, keeps the start)
  95-140   clips/02_*.mp4
 140-160   clips/03_*.mp4
 160-178   closing card (made here)
The voice audio/sceneNN.wav starts at the beginning of its part (voice only, no music).
The sound of the clips is not used. captions.txt (optional): one line per clip.
"""
import glob
import os
import subprocess

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
FPS = 24
W, H = 1280, 720
TOTAL = 178.0

# (start, end) of the three clip slots, in seconds
CLIP_SLOTS = [(80.0, 95.0), (95.0, 140.0), (140.0, 160.0)]
CARD = (160.0, 178.0)
# audio/sceneNN.wav -> start of its part, and the length of that part
VOICE = {2: (8.0, 25.0), 3: (25.0, 55.0), 4: (55.0, 70.0), 5: (70.0, 80.0),
         6: CLIP_SLOTS[0], 7: CLIP_SLOTS[1], 8: CLIP_SLOTS[2], 9: CARD}

GREEN = (0.2, 1.0, 0.45, 1)
WHITE = (1, 1, 1, 1)
AMBER = (1.0, 0.75, 0.2, 1)


def fr(t):
    return int(round(t * FPS)) + 1


def warn(msg):
    print(f"WARNING: {msg}")


bpy.ops.wm.read_factory_settings(use_empty=True)
scn = bpy.context.scene
scn.render.resolution_x, scn.render.resolution_y = W, H
scn.render.resolution_percentage = 100
scn.render.fps = FPS
scn.view_settings.view_transform = "Standard"     # text colours as set
se = scn.sequence_editor_create()
strips = se.strips if hasattr(se, "strips") else se.sequences      # the name differs by version
black = strips.new_effect("black", 'COLOR', 1, 1, length=fr(TOTAL) - 1)
black.color = (0.01, 0.012, 0.025)


def add_movie(path, name, channel, start_s):
    s = strips.new_movie(name, path, channel, fr(start_s), fit_method='FIT')   # scaled to 1280x720
    for other in list(strips):          # a movie can bring its own sound strip: not used
        if other.type == 'SOUND' and other.name.startswith(name):
            strips.remove(other)
    return s


def add_text(body, y, size, color, start_s, end_s, channel, box=False):
    t = strips.new_effect("text", 'TEXT', channel, fr(start_s), length=fr(end_s) - fr(start_s))
    t.text = body
    t.font_size = size
    t.color = color
    t.location = (0.5, y)
    t.anchor_x, t.anchor_y, t.alignment_x = 'CENTER', 'CENTER', 'CENTER'
    t.use_shadow = True
    if box:
        t.use_box = True
        t.box_color = (0, 0, 0, 0.6)
    return t


# ------------------------------------------------------------------ 1) intro from Blender
intro = os.path.join(HERE, "out", "intro.mp4")
if not os.path.exists(intro):
    raise SystemExit("out/intro.mp4 is missing: run  blender -b --python build_scene.py")
add_movie(intro, "intro", 2, 0.0)

# ------------------------------------------------------------------ 2) your clips
clips = sorted(glob.glob(os.path.join(HERE, "clips", "[0-9][0-9]_*.mp4")))
if len(clips) < len(CLIP_SLOTS):
    warn(f"{len(clips)} clip(s) found in clips/, {len(CLIP_SLOTS)} expected "
         "(01_no_protection.mp4, 02_qnx_blocked.mp4, 03_watchdog.mp4); a missing slot stays black")
if len(clips) > len(CLIP_SLOTS):
    warn(f"only the first {len(CLIP_SLOTS)} clips are used, ignored: "
         + ", ".join(os.path.basename(c) for c in clips[len(CLIP_SLOTS):]))
captions = []
cap_file = os.path.join(HERE, "captions.txt")
if os.path.exists(cap_file):
    with open(cap_file, encoding="utf-8") as fh:
        captions = [line.strip() for line in fh if line.strip()]

def conform(path):
    """Blender plays a movie frame by frame at the project rate, so a 30 or 60 fps screen
    recording would run in slow motion. ffmpeg first makes it 24 fps, 1280x720 (black bars
    if the shape differs) and drops the sound."""
    out = os.path.join(HERE, "out", "norm", os.path.basename(path))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", path, "-an", "-vf",
                    f"fps={FPS},scale={W}:{H}:force_original_aspect_ratio=decrease,"
                    f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:black,setsar=1",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", out], check=True)
    return out


clip_len = {}
for i, ((start, end), path) in enumerate(zip(CLIP_SLOTS, clips)):
    s = add_movie(conform(path), f"clip{i + 1}", 3, start)
    slot = fr(end) - fr(start)
    own = s.frame_final_duration
    clip_len[i + 6] = own / FPS
    if own > slot:
        s.frame_final_duration = slot          # keeps the start, cuts the end
        print(f"{os.path.basename(path)}: {own / FPS:.1f} s, trimmed to the slot of {slot / FPS:.0f} s")
    elif own < slot:
        warn(f"{os.path.basename(path)} is {own / FPS:.1f} s, the slot is {slot / FPS:.0f} s: "
             f"black for the last {(slot - own) / FPS:.1f} s")
    if i < len(captions):
        add_text(captions[i], 0.08, 34, WHITE, start, end, 6, box=True)

# ------------------------------------------------------------------ 3) closing card
a, b = CARD
add_text("75 of 75 attacks detected", 0.84, 66, GREEN, a, b, 4)
add_text("0 false alarms in 5 clean flights", 0.70, 54, WHITE, a, b, 5)
add_text("QNX 8.0 in a QEMU/KVM VM. Our simulator. Not real hardware.", 0.55, 34, AMBER, a, b, 6)
add_text("Tested only on a simulator.", 0.40, 34, WHITE, a, b, 7)
add_text("Use MAVLink 2 signing (-k) on shared networks.", 0.31, 34, WHITE, a, b, 8)
add_text("github.com/TAGHLA30/mavshield-rt", 0.14, 44, GREEN, a, b, 9)

# ------------------------------------------------------------------ 4) voice
for n, (start, end) in sorted(VOICE.items()):
    path = os.path.join(HERE, "audio", f"scene{n:02d}.wav")
    if not os.path.exists(path):
        warn(f"audio/scene{n:02d}.wav is missing (run make_audio.sh)")
        continue
    snd = strips.new_sound(f"voice{n:02d}", path, 10 + n, fr(start))
    dur = snd.frame_final_duration / FPS
    if dur > end - start:
        warn(f"voice of part {n} is {dur:.1f} s but its part is {end - start:.0f} s: it runs over")
    if n in clip_len and clip_len[n] < dur:
        warn(f"clip of part {n} is {clip_len[n]:.1f} s, shorter than its voice ({dur:.1f} s)")

# ------------------------------------------------------------------ render
scn.render.fps = FPS
scn.frame_start = 1
scn.frame_end = fr(TOTAL) - 1
im = scn.render.image_settings
if hasattr(im, "media_type"):
    im.media_type = 'VIDEO'
im.file_format = 'FFMPEG'
ff = scn.render.ffmpeg
ff.format = 'MPEG4'
ff.codec = 'H264'
ff.constant_rate_factor = 'MEDIUM'
ff.audio_codec = 'AAC'
ff.audio_bitrate = 192
ff.audio_mixrate = 48000
ff.audio_channels = 'STEREO'
os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
scn.render.filepath = os.path.join(HERE, "out", "final.mp4")
if "--save" in os.sys.argv:
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "out", "assemble.blend"))
bpy.ops.render.render(animation=True)
print("rendered", scn.render.filepath)
