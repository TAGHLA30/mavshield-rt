"""Builds the Blender part of the video (parts 1-5, 80 s) and renders out/intro.mp4.

  0:00-0:08  title
  0:08-0:25  problem (animation, lower-third "Illustration, not a recording")
  0:25-0:55  how it works (animation, with lower-third)
  0:55-1:10  card: why it matters
  1:10-1:20  card: why QNX

Run:  blender -b --python build_scene.py                     (builds scene.blend + renders)
      blender -b --python build_scene.py -- --no-render      (only scene.blend)
      blender -b --python build_scene.py -- --still 700      (one PNG to out/still_0700.png)
The next parts (your clips, the closing card, the voice) are added by assemble.py.
"""
import math
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
os.makedirs(OUT, exist_ok=True)
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
FPS = 24
SAMPLES = 8        # Eevee samples: the shapes are flat, 8 is enough and renders fast

# start of each part, seconds
T_PROB, T_HOW, T_WHY, T_QNX, T_END = 8.0, 25.0, 55.0, 70.0, 80.0

bpy.ops.wm.read_factory_settings(use_empty=True)
scn = bpy.context.scene
scn.render.fps = FPS
scn.render.resolution_x, scn.render.resolution_y = 1280, 720
scn.render.resolution_percentage = 100
for engine in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):   # the name differs by version
    try:
        scn.render.engine = engine
        break
    except TypeError:
        pass
try:
    scn.eevee.taa_render_samples = SAMPLES
except AttributeError:
    pass
bpy.context.preferences.edit.keyframe_new_interpolation_type = 'LINEAR'
scn.view_settings.view_transform = 'Standard'     # keeps the colours as set

world = bpy.data.worlds.new("w")
scn.world = world
world.use_nodes = True
bg = world.node_tree.nodes["Background"]
bg.inputs[0].default_value = (0.012, 0.015, 0.03, 1)
bg.inputs[1].default_value = 1.0

GREEN = (0.1, 0.9, 0.35, 1)
RED = (1.0, 0.08, 0.08, 1)
BLUE = (0.2, 0.5, 1.0, 1)
WHITE = (0.95, 0.95, 0.95, 1)
GREY = (0.35, 0.38, 0.45, 1)
AMBER = (1.0, 0.7, 0.1, 1)
DIM = (0.12, 0.2, 0.16, 1)


def f(t):
    """seconds -> frame number"""
    return int(round(t * FPS)) + 1


def material(name, color, emit=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = color
    p.inputs["Roughness"].default_value = 0.45
    p.inputs["Emission Color"].default_value = color
    p.inputs["Emission Strength"].default_value = emit
    return m


def emissive(name, color, strength=2.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs["Color"].default_value = color
    e.inputs["Strength"].default_value = strength
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(e.outputs[0], o.inputs[0])
    return m


def text(body, pos, size, color=WHITE, align='CENTER'):
    c = bpy.data.curves.new("t", 'FONT')
    c.body = body
    c.size = size
    c.align_x = align
    c.align_y = 'CENTER'
    o = bpy.data.objects.new("txt", c)
    scn.collection.objects.link(o)
    o.rotation_euler = (math.radians(90), 0, 0)   # faces the camera (looks along +y)
    o.location = pos
    o.data.materials.append(emissive("tm", color, 2.5))
    return o


def box(name, pos, size, color, emit=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=pos)
    o = bpy.context.object
    o.name = name
    o.scale = size
    o.data.materials.append(material(name, color, emit))
    return o


def key_scale(o, frame, s):
    o.scale = s
    o.keyframe_insert("scale", frame=frame)


def show(o, f_in, f_out=None):
    """pop in at f_in (and out at f_out); invisible (scale 0) otherwise"""
    full = tuple(o.scale)
    zero = (0.0, 0.0, 0.0)
    key_scale(o, 1, zero)
    if f_in > 6:
        key_scale(o, f_in - 1, zero)
    key_scale(o, f_in + 4, full)
    if f_out:
        key_scale(o, f_out, full)
        key_scale(o, f_out + 4, zero)


def scale_seq(parts, seq):
    """parts = [(object, offset)]; seq = [(frame, 0 or 1)]: invisible or full size"""
    for o, _ in parts:
        full = tuple(o.scale)
        key_scale(o, 1, (0.0, 0.0, 0.0))
        for frame, k in seq:
            key_scale(o, frame, tuple(k * v for v in full))


def move(parts, f1, p1, f2, p2):
    for o, off in parts:
        o.location = tuple(a + b for a, b in zip(p1, off))
        o.keyframe_insert("location", frame=f1)
        o.location = tuple(a + b for a, b in zip(p2, off))
        o.keyframe_insert("location", frame=f2)


def lit(o, frame, color, strength=3.0, dim=DIM, dim_strength=0.1, hold=10):
    """light a Principled material up for a moment"""
    p = o.data.materials[0].node_tree.nodes["Principled BSDF"]
    for fr, c, s in ((frame - 1, dim, dim_strength), (frame, color, strength),
                     (frame + hold, color, strength), (frame + hold + 4, dim, dim_strength)):
        for name, value in (("Emission Strength", s), ("Emission Color", c), ("Base Color", c)):
            p.inputs[name].default_value = value
            p.inputs[name].keyframe_insert("default_value", frame=fr)


def camera(name, pos, lower_third=False):
    cam = bpy.data.cameras.new(name)
    cam.lens = 35
    o = bpy.data.objects.new(name, cam)
    scn.collection.objects.link(o)
    o.location = pos
    o.rotation_euler = (math.radians(90), 0, 0)
    if lower_third:
        strip = bpy.data.objects.new("strip", bpy.data.meshes.new("strip"))
        strip.data.from_pydata([(-12, -0.5, 0), (12, -0.5, 0), (12, 0.5, 0), (-12, 0.5, 0)],
                               [], [(0, 1, 2, 3)])
        strip.data.materials.append(emissive("strip", (0.0, 0.0, 0.0, 1), 0.0))
        scn.collection.objects.link(strip)
        strip.parent = o
        strip.location = (0, -6.4, -23.95)
        t = bpy.data.curves.new("lt", 'FONT')
        t.body = "Illustration, not a recording"
        t.size = 0.55
        t.align_x = 'LEFT'
        t.align_y = 'CENTER'
        lt = bpy.data.objects.new("lowerthird", t)
        scn.collection.objects.link(lt)
        lt.data.materials.append(emissive("ltm", AMBER, 2.5))
        lt.parent = o
        lt.location = (-11.6, -6.4, -23.9)
    return o


# ------------------------------------------------------------------ cameras, light
D = 24.0
Z_TITLE, Z_PROB, Z_HOW, Z_CARD = 40.0, 80.0, 0.0, 120.0     # each part lives at its own height
cams = [(1, camera("cam_title", (0, -D, Z_TITLE))),
        (f(T_PROB), camera("cam_problem", (0, -D, Z_PROB), True)),
        (f(T_HOW), camera("cam_how", (0, -D, Z_HOW), True)),
        (f(T_WHY), camera("cam_cards", (0, -D, Z_CARD)))]
for frame, cam in cams:
    scn.timeline_markers.new(cam.name, frame=frame).camera = cam
scn.camera = cams[0][1]

sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", 'SUN'))
sun.data.energy = 3.0
sun.data.use_shadow = False
sun.rotation_euler = (math.radians(55), math.radians(10), math.radians(-20))
scn.collection.objects.link(sun)

YP = -1.7   # packets travel in front of the boxes


def make_packet(name, label, color, pos):
    cube = box(name, pos, (0.8, 0.8, 0.8), color, 3.0)
    cube.data.materials.clear()
    cube.data.materials.append(emissive(name, color, 4.0))
    lab = text(label, (pos[0], pos[1], pos[2] + 0.95), 0.5, color)
    return [(cube, (0, 0, 0)), (lab, (0, 0, 0.95))]


def flash_at(pos, frame):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=1.0, location=pos)
    o = bpy.context.object
    o.name = "flash"
    o.data.materials.append(emissive("flash", (1.0, 0.5, 0.4, 1), 8.0))
    for fr, s in ((1, 0), (frame, 0), (frame + 3, 2.0), (frame + 10, 0.0)):
        key_scale(o, fr, (s, s, s))


# ------------------------------------------------------------------ 1) title, 0-8 s
for o in (text("MAVShield-RT", (0, 0, Z_TITLE + 1.7), 2.8, WHITE),
          text("A real-time security gateway for drones.", (0, 0, Z_TITLE - 1.2), 1.0, GREEN)):
    show(o, f(0.3), f(T_PROB))

# ------------------------------------------------------------------ 2) problem, 8-25 s
Z = Z_PROB


def tp(s):
    return f(T_PROB + s)


gcs = box("p_gcs", (-6, 0, Z), (3.0, 2.0, 2.4), GREY, 0.05)
dr = box("p_drone", (6, 0, Z), (3.0, 2.0, 2.4), GREY, 0.05)
bar = box("p_link", (0, 0, Z), (9.0, 0.3, 0.2), GREY, 0.05)
att = box("p_att", (0, 0, Z + 4.0), (2.8, 1.6, 1.6), RED, 0.25)
for o in (gcs, dr, bar):
    show(o, tp(0.0))
for o in (text("Ground station\n(simulated)", (-6, -1.3, Z + 2.3), 0.62),
          text("Simulated\ndrone", (6, -1.3, Z + 2.3), 0.62),
          text("plain MAVLink: no check", (0, -1.3, Z + 0.9), 0.55, AMBER)):
    show(o, tp(0.0))
show(att, tp(6.0))
show(text("Attacker", (0, -1.1, Z + 5.5), 0.62, RED), tp(6.0))
show(text("Anyone who can send a message\nis treated like the operator.", (0, -1.8, Z - 4.4), 0.8, AMBER),
     tp(3.0), tp(9.0))

hb = make_packet("p_hb", "HEARTBEAT", GREEN, (-6, YP, Z))
scale_seq(hb, [(tp(1.0), 0), (tp(1.2), 1), (tp(4.0), 1), (tp(4.2), 0)])
move(hb, tp(1.0), (-6, YP, Z), tp(4.0), (6, YP, Z))

dis = make_packet("p_disarm", "DISARM (fake)", RED, (0, YP, Z + 4.0))
scale_seq(dis, [(tp(6.0), 0), (tp(6.2), 1), (tp(9.0), 1), (tp(9.2), 0)])
move(dis, tp(6.0), (0, YP, Z + 4.0), tp(9.0), (4.2, YP, Z + 0.6))
flash_at((6, -1.4, Z + 0.6), tp(9.0))
lit(dr, tp(9.0), RED, 2.0, dim=GREY, dim_strength=0.05, hold=300)
# the drone falls
dr.location = (6, 0, Z)
dr.keyframe_insert("location", frame=tp(9.4))
dr.rotation_euler = (0, 0, 0)
dr.keyframe_insert("rotation_euler", frame=tp(9.4))
dr.location = (6, 0, Z - 3.2)
dr.keyframe_insert("location", frame=tp(11.6))
dr.rotation_euler = (0, math.radians(35), 0)
dr.keyframe_insert("rotation_euler", frame=tp(11.6))
show(text("DISARM accepted.\nThe drone falls.", (6.4, -1.8, Z + 4.4), 0.95, RED), tp(9.6))

# ------------------------------------------------------------------ 3) how it works, 25-55 s
Z = Z_HOW


def th(s):
    return f(T_HOW + s)


gcs = box("gcs", (-8, 0, Z), (3.0, 2.0, 2.4), GREY, 0.05)
gw = box("gateway", (0, 0, Z), (4.6, 2.0, 3.9), (0.06, 0.32, 0.17, 1), 0.1)
dr = box("drone", (8, 0, Z), (3.0, 2.0, 2.4), GREY, 0.05)
quar = box("quarantine", (0, -0.5, Z - 4.9), (3.8, 2.0, 1.4), (0.5, 0.2, 0.2, 1), 0.1)
att = box("attacker", (-5.0, 0, Z + 4.4), (2.8, 1.6, 1.6), RED, 0.25)
body = [gcs, gw, dr, quar,
        text("Ground station\n(simulated)", (-8, -1.3, Z + 2.3), 0.62),
        text("MAVShield-RT on QNX 8.0", (0, -1.3, Z + 2.8), 0.7, GREEN),
        text("Simulated\ndrone", (8, -1.3, Z + 2.3), 0.62),
        text("Quarantine", (0, -1.6, Z - 4.9), 0.6)]
checks = {}
for i, name in enumerate(("Rate", "Flight state", "Replay", "Signature", "Source")):
    zc = Z + 1.4 - 0.7 * i
    c = box("check_" + name, (0, -1.06, zc), (3.3, 0.12, 0.5), DIM, 0.1)
    checks[name] = c
    body += [c, text(name, (0, -1.2, zc), 0.34)]
for o in body:
    show(o, th(0.0))
show(att, th(11.0), th(22.5))
show(text("Attacker", (-5.0, -1.1, Z + 5.8), 0.62, RED), th(11.0), th(22.5))


def passing(name, label, color, s0):
    """a packet goes in at the left of the gateway, the five checks light up, it comes out
    at the right and arrives at the drone"""
    parts = make_packet(name, label, color, (-8, YP, Z))
    scale_seq(parts, [(th(s0), 0), (th(s0 + 0.2), 1), (th(s0 + 1.2), 1), (th(s0 + 1.35), 0),
                      (th(s0 + 2.85), 0), (th(s0 + 3.0), 1), (th(s0 + 4.0), 1), (th(s0 + 4.2), 0)])
    move(parts, th(s0), (-8, YP, Z), th(s0 + 1.2), (-3.0, YP, Z))
    move(parts, th(s0 + 1.35), (-3.0, YP, Z), th(s0 + 2.85), (3.0, YP, Z))
    move(parts, th(s0 + 3.0), (3.0, YP, Z), th(s0 + 4.0), (6.0, YP, Z))
    for i, c in enumerate(checks.values()):
        lit(c, th(s0 + 1.45 + 0.25 * i), GREEN)


passing("hb", "HEARTBEAT", GREEN, 1.0)
passing("takeoff", "TAKEOFF", GREEN, 5.8)

# the attack: blocked, falls out of the bottom of the gateway into the quarantine box
parts = make_packet("disarm", "DISARM (fake)", RED, (-5.0, YP, Z + 4.4))
scale_seq(parts, [(th(11.5), 0), (th(11.7), 1), (th(13.1), 1), (th(13.25), 0),
                  (th(14.4), 0), (th(14.6), 1), (th(22.5), 1), (th(22.7), 0)])
move(parts, th(11.5), (-5.0, YP, Z + 4.4), th(13.1), (-3.0, YP, Z + 0.7))
move(parts, th(13.25), (-3.0, YP, Z + 0.7), th(14.4), (0, YP, Z - 2.3))
move(parts, th(14.6), (0, YP, Z - 2.3), th(15.8), (0, YP, Z - 3.7))
lit(checks["Rate"], th(13.3), GREEN, hold=6)
lit(checks["Flight state"], th(13.6), RED, hold=24)
flash_at((0, -1.4, Z + 0.7), th(13.6))
show(text("BLOCKED:\nDISARM in flight", (4.6, -1.8, Z + 4.6), 0.85, RED), th(13.8), th(22.5))
show(text("The drone keeps flying", (8, -1.3, Z - 2.2), 0.6, GREEN), th(14.5), th(22.5))

passing("land", "LAND (operator)", BLUE, 17.0)

show(text("Unsafe command: quarantine.\nThe pilot's own LAND and RTL pass.", (0, -1.8, Z + 4.6), 0.85, AMBER),
     th(23.5))

# ------------------------------------------------------------------ 4) why it matters, 55-70 s
Z = Z_CARD
show(text("Why it matters", (0, 0, Z + 4.2), 1.9, GREEN), f(T_WHY + 0.3), f(T_QNX))
for i, line in enumerate(("Unsafe commands stopped before the autopilot",
                          "Every block is logged",
                          "Emergency commands kept")):
    show(text(line, (0, 0, Z + 1.6 - 2.1 * i), 0.8, WHITE), f(T_WHY + 1.0 + 1.5 * i), f(T_QNX))

# ------------------------------------------------------------------ 5) why QNX, 70-80 s
show(text("Why QNX", (0, 0, Z + 4.2), 1.9, GREEN), f(T_QNX + 0.3), f(T_END))
for i, line in enumerate(("Real-time priorities (safety thread: 20)",
                          "Isolated processes",
                          "slog2 system logger",
                          "Resource manager")):
    show(text(line, (0, 0, Z + 2.0 - 1.6 * i), 0.8, WHITE), f(T_QNX + 0.8 + 1.0 * i), f(T_END))

scn.frame_start = 1
scn.frame_end = f(T_END) - 1


# ------------------------------------------------------------------ output
def set_video(on):
    im = scn.render.image_settings
    if hasattr(im, "media_type"):          # Blender 5.x: choose the media type first
        im.media_type = 'VIDEO' if on else 'IMAGE'
    im.file_format = 'FFMPEG' if on else 'PNG'


set_video(True)
scn.render.ffmpeg.format = 'MPEG4'
scn.render.ffmpeg.codec = 'H264'
scn.render.ffmpeg.constant_rate_factor = 'MEDIUM'
scn.render.ffmpeg.audio_codec = 'NONE'
scn.render.filepath = os.path.join(OUT, "intro.mp4")

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "scene.blend"))
print("saved scene.blend")

if "--still" in ARGS:
    frame = int(ARGS[ARGS.index("--still") + 1])
    scn.frame_set(frame)
    set_video(False)
    scn.render.filepath = os.path.join(OUT, f"still_{frame:04d}.png")
    bpy.ops.render.render(write_still=True)
elif "--no-render" not in ARGS:
    bpy.ops.render.render(animation=True)
    print("rendered", scn.render.filepath)
