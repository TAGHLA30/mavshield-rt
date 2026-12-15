"""Puts the final video together in the Blender Video Sequencer and renders out/final.mp4.

  blender -b --python assemble.py

Timeline (seconds), 2:58 (178 s):
   0-80    out/intro.mp4 (title, problem, how it works, why it matters, why QNX)
  80-107   clips/01_* (.mp4 .webm .mkv)    107-134  clips/02_*    134-160  clips/03_*
           a clip longer than its slot is sped up just enough to fit (caption says how much)
 160-178   closing card (made here)
Voice audio/sceneNN.wav (NN = 1..9) starts with its scene. A block longer than its slot is
sped up at most 1.15x (never cut); if it is still too long, a WARNING names the block.
The sound of the clips is not used. captions.txt (optional): one more line per clip.
"""
import glob
import os
import subprocess

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
FPS = 24
W, H = 1280, 720
TOTAL = 178.0

CLIPS_DIR = os.environ.get("CLIPS_DIR", os.path.join(HERE, "clips"))   # for tests
FINAL = os.environ.get("FINAL_OUT", os.path.join(HERE, "out", "final.mp4"))
CARD_LEN = 18.0
N_CLIPS = 3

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
clips = sorted(p for ext in ("mp4", "webm", "mkv")
               for p in glob.glob(os.path.join(CLIPS_DIR, f"[0-9][0-9]_*.{ext}")))
clips.sort(key=os.path.basename)
if len(clips) < N_CLIPS:
    warn(f"{len(clips)} clip(s) found in clips/, {N_CLIPS} expected "
         "(01_*, 02_*, 03_* with .mp4, .webm or .mkv)")
if len(clips) > N_CLIPS:
    warn(f"only the first {N_CLIPS} clips are used, ignored: "
         + ", ".join(os.path.basename(c) for c in clips[N_CLIPS:]))
clips = clips[:N_CLIPS]


def duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", path], capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


captions = []
cap_file = os.path.join(HERE, "captions.txt")
if os.path.exists(cap_file):
    with open(cap_file, encoding="utf-8") as fh:
        captions = [line.strip() for line in fh if line.strip()]

def conform(path, speed):
    """Blender plays a movie frame by frame at the project rate, so a 30 or 60 fps screen
    recording would run in slow motion. ffmpeg first speeds it up (all clips by the same
    factor), makes it 24 fps, 1280x720 (black bars if the shape differs) and drops the sound."""
    out = os.path.join(HERE, "out", "norm", os.path.splitext(os.path.basename(path))[0] + ".mp4")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", path, "-an", "-vf",
                    f"setpts=PTS/{speed:.6f},fps={FPS},"
                    f"scale={W}:{H}:force_original_aspect_ratio=decrease,"
                    f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:black,setsar=1",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", out], check=True)
    return out


intro_len = duration(intro)
raw = [duration(c) for c in clips]
SLOTS = [27.0, 27.0, 26.0]       # seconds for clip 01, 02, 03 (intro 80 + 80 + card 18 = 178)
MAX_VOICE_SPEED = 1.15           # a voice block longer than its slot is sped up at most this much

VOICE = {1: (0.0, 8.0), 2: (8.0, 25.0), 3: (25.0, 55.0), 4: (55.0, 70.0), 5: (70.0, intro_len)}
clip_len = {}
t = intro_len
for i, path in enumerate(clips):
    start, slot = t, SLOTS[i]
    speed = max(1.0, raw[i] / slot)          # each clip is sped up only as much as its slot needs
    print(f"{os.path.basename(path)}: {raw[i]:.1f} s, slot {slot:.0f} s -> speed x{speed:.2f}")
    s = add_movie(conform(path, speed), f"clip{i + 1}", 3, start)
    own = s.frame_final_duration / FPS
    if own > slot:
        s.frame_final_duration = fr(start + slot) - fr(start)
        own = slot
    clip_len[i + 6] = own
    end = start + slot
    VOICE[i + 6] = (start, end)               # the voice starts with its clip
    if speed > 1.01:
        add_text(f"Recorded live. Sped up {speed:.1f}x", 0.05, 26, WHITE, start, end, 7, box=True)
    if i < len(captions):
        add_text(captions[i], 0.12, 30, WHITE, start, end, 6, box=True)
    t = end
CARD = (t, t + CARD_LEN)
VOICE[9] = CARD
TOTAL = CARD[1]
print(f"total video length: {TOTAL:.1f} s ({int(TOTAL // 60)}:{TOTAL % 60:04.1f})")
black.frame_final_duration = fr(TOTAL) - 1

# ------------------------------------------------------------------ 3) closing card
a, b = CARD
add_text("75 of 75 attacks detected", 0.84, 66, GREEN, a, b, 4)
add_text("0 false alarms in 5 clean flights", 0.70, 54, WHITE, a, b, 5)
add_text("QNX 8.0 in a QEMU/KVM VM. Our simulator. Not real hardware.", 0.55, 34, AMBER, a, b, 6)
add_text("Tested only on a simulator.", 0.40, 34, WHITE, a, b, 7)
add_text("Use MAVLink 2 signing (-k) on shared networks.", 0.31, 34, WHITE, a, b, 8)
add_text("github.com/TAGHLA30/mavshield-rt", 0.14, 44, GREEN, a, b, 9)

# ------------------------------------------------------------------ 4) voice
def wav_len(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                          path], capture_output=True, text=True).stdout.strip()
    return float(out)


coverage = {}
for n, (start, end) in sorted(VOICE.items()):
    path = os.path.join(HERE, "audio", f"scene{n:02d}.wav")
    if not os.path.exists(path):
        warn(f"audio/scene{n:02d}.wav is missing (run make_audio.sh)")
        continue
    dur, slot = wav_len(path), end - start
    if dur > slot:                      # a little faster, never cut
        k = min(MAX_VOICE_SPEED, dur / slot)
        fast = os.path.join(HERE, "out", "voice_fit", f"scene{n:02d}.wav")
        os.makedirs(os.path.dirname(fast), exist_ok=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", path, "-af", f"atempo={k:.4f}", fast], check=True)
        path, dur = fast, dur / k
        print(f"voice block {n:02d}: sped up x{k:.2f}")
        if dur > slot:
            warn(f"voice block {n:02d} (scene{n:02d}.wav) is still {dur:.1f} s, its slot is {slot:.0f} s: it runs over")
    coverage[n] = 100 * dur / slot
    strips.new_sound(f"voice{n:02d}", path, 10 + n, fr(start))
    if n in clip_len and clip_len[n] < dur:
        warn(f"clip of part {n} is {clip_len[n]:.1f} s, shorter than its voice ({dur:.1f} s)")
print("speech coverage per section (%):", {k: round(v) for k, v in coverage.items()})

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
scn.render.filepath = FINAL
if "--save" in os.sys.argv:
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "out", "assemble.blend"))
bpy.ops.render.render(animation=True)
print("rendered", scn.render.filepath)
