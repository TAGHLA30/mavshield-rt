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
bpy.context.preferences.edit.keyframe_new_interpolation_type = 'BEZIER'   # smooth easing
scn.view_settings.view_transform = 'Standard'     # keeps the colours as set

# background: dark blue at the top to black at the bottom (screen-space gradient)
world = bpy.data.worlds.new("w")
scn.world = world
world.use_nodes = True
nt = world.node_tree
nt.nodes.clear()
tc = nt.nodes.new("ShaderNodeTexCoord")
sep = nt.nodes.new("ShaderNodeSeparateXYZ")
ramp = nt.nodes.new("ShaderNodeValToRGB")
ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1)
ramp.color_ramp.elements[1].color = (0.01, 0.04, 0.2, 1)
bgn = nt.nodes.new("ShaderNodeBackground")
out = nt.nodes.new("ShaderNodeOutputWorld")
nt.links.new(tc.outputs["Window"], sep.inputs[0])
nt.links.new(sep.outputs["Y"], ramp.inputs[0])
nt.links.new(ramp.outputs[0], bgn.inputs[0])
nt.links.new(bgn.outputs[0], out.inputs[0])

BOLD = bpy.data.fonts.load("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf")

GREEN = (0.1, 0.9, 0.35, 1)
RED = (1.0, 0.1, 0.1, 1)
BLUE = (0.2, 0.5, 1.0, 1)
YELLOW = (1.0, 0.8, 0.05, 1)
WHITE = (1.0, 1.0, 1.0, 1)
GREY = (0.35, 0.4, 0.5, 1)
AMBER = (1.0, 0.75, 0.15, 1)
DIM = (0.1, 0.2, 0.15, 1)
LIT_GREEN = (0.05, 0.6, 0.2, 1)
LIT_RED = (0.8, 0.05, 0.05, 1)
DARK = (0.08, 0.05, 0.0, 1)


def f(t):
    """seconds -> frame number"""
    return int(round(t * FPS)) + 1


def material(name, color, emit=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = color
    p.inputs["Roughness"].default_value = 0.35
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
    c.font = c.font_bold = c.font_italic = c.font_bold_italic = BOLD
    c.align_x = align
    c.align_y = 'CENTER'
    o = bpy.data.objects.new("txt", c)
    scn.collection.objects.link(o)
    o.rotation_euler = (math.radians(90), 0, 0)   # faces the camera (looks along +y)
    o.location = pos
    o.data.materials.append(emissive("tm", color, 3.0))
    return o


def box(name, pos, size, color, emit=0.0):
    """beveled box with a soft glow (emission)"""
    bpy.ops.mesh.primitive_cube_add(size=1, location=pos)
    o = bpy.context.object
    o.name = name
    o.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)   # real size, scale 1
    bev = o.modifiers.new("bevel", 'BEVEL')
    bev.width = min(0.12, min(size) * 0.3)
    bev.segments = 3
    bpy.ops.object.shade_smooth()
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
    key_scale(o, f_in + 6, full)
    if f_out:
        key_scale(o, f_out, full)
        key_scale(o, f_out + 6, zero)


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


def lit(o, frame, color, strength=1.2, dim=DIM, dim_strength=0.1, hold=10):
    """light a Principled material up for a moment"""
    p = o.data.materials[0].node_tree.nodes["Principled BSDF"]
    for fr, c, s in ((frame - 1, dim, dim_strength), (frame + 3, color, strength),
                     (frame + hold, color, strength), (frame + hold + 6, dim, dim_strength)):
        for name, value in (("Emission Strength", s), ("Emission Color", c), ("Base Color", c)):
            p.inputs[name].default_value = value
            p.inputs[name].keyframe_insert("default_value", frame=fr)


D = 19.0                      # camera distance: close, so the text reads on a phone
HALF_H = D * 0.289            # half the picture height at the plane of the boxes


def camera(name, pos, lower_third=False):
    cam = bpy.data.cameras.new(name)
    cam.lens = 35
    o = bpy.data.objects.new(name, cam)
    scn.collection.objects.link(o)
    o.location = pos
    o.rotation_euler = (math.radians(90), 0, 0)
    if lower_third:
        w = D * 0.514
        yy = HALF_H - 0.5
        strip = bpy.data.objects.new("strip", bpy.data.meshes.new("strip"))
        strip.data.from_pydata([(-w, -0.5, 0), (w, -0.5, 0), (w, 0.5, 0), (-w, 0.5, 0)],
                               [], [(0, 1, 2, 3)])
        strip.data.materials.append(emissive("strip", (0.0, 0.0, 0.0, 1), 0.0))
        scn.collection.objects.link(strip)
        strip.parent = o
        strip.location = (0, -yy, -(D - 0.05))
        t = bpy.data.curves.new("lt", 'FONT')
        t.body = "Illustration, not a recording"
        t.size = 0.5
        t.font = BOLD
        t.align_x = 'LEFT'
        t.align_y = 'CENTER'
        lt = bpy.data.objects.new("lowerthird", t)
        scn.collection.objects.link(lt)
        lt.data.materials.append(emissive("ltm", AMBER, 3.0))
        lt.parent = o
        lt.location = (-w + 0.3, -yy, -(D - 0.1))
    return o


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

YP = -1.7        # packets travel in front of the boxes
XL, XR = -7.0, 7.0   # ground station and drone


def heading(text_, z, f_in, f_out):
    """big title in the top-left corner of a scene"""
    o = text(text_, (-8.7, -1.0, z + 4.5), 0.95, WHITE, align='LEFT')
    show(o, f_in, f_out)


def make_packet(name, label, color, pos):
    cube = box(name, pos, (0.9, 0.9, 0.9), color, 4.0)
    cube.data.materials.clear()
    cube.data.materials.append(emissive(name, color, 5.0))
    lab = text(label, (pos[0], pos[1], pos[2] + 1.0), 0.6, color)
    return [(cube, (0, 0, 0)), (lab, (0, 0, 1.0))]


def flash_at(pos, frame, radius=2.6):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=1.0, location=pos)
    o = bpy.context.object
    o.name = "flash"
    o.data.materials.append(emissive("flash", (1.0, 0.45, 0.35, 1), 9.0))
    for fr, s in ((1, 0), (frame, 0), (frame + 4, radius), (frame + 14, 0.0)):
        key_scale(o, fr, (s, s, s))


# ------------------------------------------------------------------ 1) title, 0-8 s
show(text("MAVShield-RT", (0, 0, Z_TITLE + 1.6), 3.4, WHITE), f(0.3), f(T_PROB))
show(text("A real-time security gateway\nfor drones", (0, 0, Z_TITLE - 1.6), 1.45, GREEN),
     f(1.0), f(T_PROB))

# ------------------------------------------------------------------ 2) problem, 8-25 s
Z = Z_PROB


def tp(s):
    return f(T_PROB + s)


heading("1. The problem", Z, tp(0.2), f(T_WHY))
gcs = box("p_gcs", (XL, 0, Z - 0.3), (3.0, 2.0, 2.4), GREY, 0.1)
dr = box("p_drone", (XR, 0, Z - 0.3), (3.0, 2.0, 2.4), GREY, 0.1)
bar = box("p_link", (0, 0, Z - 0.3), (8.0, 0.3, 0.25), GREY, 0.1)
att = box("p_att", (-1.0, 0, Z + 3.0), (2.6, 1.4, 1.4), RED, 0.8)
for o in (gcs, dr, bar):
    show(o, tp(0.0))
for o in (text("Ground station\n(simulated)", (XL, -1.3, Z + 1.9), 0.62),
          text("Simulated\ndrone", (XR, -1.3, Z + 1.9), 0.62),
          text("plain MAVLink: no check", (0, -1.3, Z + 0.7), 0.6, AMBER)):
    show(o, tp(0.0))
show(att, tp(6.0))
show(text("Attacker", (1.3, -1.1, Z + 3.0), 0.7, RED, align='LEFT'), tp(6.0))
show(text("Anyone who can send a message\nis treated like the operator.", (0, -1.8, Z - 3.4), 0.85, AMBER),
     tp(3.0), tp(9.0))

hb = make_packet("p_hb", "HEARTBEAT", GREEN, (XL, YP, Z - 0.3))
scale_seq(hb, [(tp(1.0), 0), (tp(1.3), 1), (tp(4.5), 1), (tp(4.8), 0)])
move(hb, tp(1.0), (XL, YP, Z - 0.3), tp(4.5), (XR, YP, Z - 0.3))

dis = make_packet("p_disarm", "DISARM (fake)", RED, (-1.0, YP, Z + 3.0))
scale_seq(dis, [(tp(6.0), 0), (tp(6.3), 1), (tp(9.5), 1), (tp(9.7), 0)])
move(dis, tp(6.0), (-1.0, YP, Z + 3.0), tp(9.5), (4.6, YP, Z + 0.3))
flash_at((XR, -1.4, Z + 0.3), tp(9.5))
lit(dr, tp(9.5), RED, 3.0, dim=GREY, dim_strength=0.1, hold=300)
dr.location = (XR, 0, Z - 0.3)
dr.keyframe_insert("location", frame=tp(9.9))
dr.rotation_euler = (0, 0, 0)
dr.keyframe_insert("rotation_euler", frame=tp(9.9))
dr.location = (XR, 0, Z - 3.4)
dr.keyframe_insert("location", frame=tp(12.4))
dr.rotation_euler = (0, math.radians(35), 0)
dr.keyframe_insert("rotation_euler", frame=tp(12.4))
show(text("DISARM accepted.\nThe drone falls.", (5.2, -1.8, Z + 3.9), 0.95, RED), tp(10.0))

# ------------------------------------------------------------------ 3) how it works, 25-55 s
Z = Z_HOW


def th(s):
    return f(T_HOW + s)


heading("2. How it works", Z, th(0.2), f(T_WHY))
ZC = -0.3        # centre height of the three boxes
gcs = box("gcs", (XL, 0, Z + ZC), (3.0, 2.0, 2.4), GREY, 0.1)
gw = box("gateway", (0, 0, Z + ZC), (4.6, 2.0, 3.5), (0.05, 0.4, 0.18, 1), 0.5)
dr = box("drone", (XR, 0, Z + ZC), (3.0, 2.0, 2.4), GREY, 0.1)
quar = box("quarantine", (0, -0.5, Z - 3.7), (3.8, 2.0, 1.2), (0.55, 0.42, 0.02, 1), 0.7)
att = box("attacker", (-4.2, 0, Z + 3.3), (2.6, 1.4, 1.4), RED, 0.8)
group = bpy.data.objects.new("gateway_group", None)       # the gateway parts shake together
scn.collection.objects.link(group)
gw_parts = [gw, text("MAVShield-RT on QNX 8.0", (0, -1.3, Z + 2.1), 0.75, GREEN)]
others = [gcs, dr, quar,
          text("Ground station\n(simulated)", (XL, -1.3, Z + 1.9), 0.62),
          text("Simulated\ndrone", (XR, -1.3, Z + 1.9), 0.62),
          text("Quarantine", (0, -1.6, Z - 3.7), 0.7, DARK)]
checks = {}
for i, name in enumerate(("Rate", "Flight state", "Replay", "Signature", "Source")):
    zc = Z + ZC + 1.2 - 0.6 * i
    c = box("check_" + name, (0, -1.06, zc), (3.5, 0.12, 0.48), DIM, 0.1)
    checks[name] = c
    gw_parts += [c, text(name, (0, -1.2, zc), 0.36)]
for o in gw_parts:
    o.parent = group
for o in gw_parts + others:
    show(o, th(0.0))
show(att, th(9.5), th(23.0))
show(text("Attacker", (-2.7, -1.1, Z + 3.3), 0.7, RED, align='LEFT'), th(9.5), th(23.0))


def passing(name, label, color, s0):
    """a packet goes in at the left of the gateway, the five checks light up one by one,
    it comes out at the right and arrives at the drone (slow, so one can follow)"""
    parts = make_packet(name, label, color, (XL, YP, Z + ZC))
    scale_seq(parts, [(th(s0), 0), (th(s0 + 0.3), 1), (th(s0 + 1.8), 1), (th(s0 + 1.95), 0),
                      (th(s0 + 4.3), 0), (th(s0 + 4.45), 1), (th(s0 + 5.6), 1), (th(s0 + 5.9), 0)])
    move(parts, th(s0), (XL, YP, Z + ZC), th(s0 + 1.8), (-3.0, YP, Z + ZC))
    move(parts, th(s0 + 1.95), (-3.0, YP, Z + ZC), th(s0 + 4.3), (3.0, YP, Z + ZC))
    move(parts, th(s0 + 4.45), (3.0, YP, Z + ZC), th(s0 + 5.6), (5.6, YP, Z + ZC))
    for i, c in enumerate(checks.values()):
        lit(c, th(s0 + 2.0 + 0.4 * i), LIT_GREEN, hold=9)


passing("hb", "HEARTBEAT", GREEN, 0.8)
passing("takeoff", "TAKEOFF", GREEN, 4.6)

# the attack: blocked, falls out of the bottom of the gateway into the quarantine box
parts = make_packet("disarm", "DISARM (fake)", RED, (-4.2, YP, Z + 3.3))
scale_seq(parts, [(th(10.0), 0), (th(10.3), 1), (th(12.4), 1), (th(12.55), 0),
                  (th(13.9), 0), (th(14.0), 1), (th(23.0), 1), (th(23.3), 0)])
move(parts, th(10.0), (-4.2, YP, Z + 3.3), th(12.4), (-3.0, YP, Z + 0.9))
move(parts, th(12.55), (-3.0, YP, Z + 0.9), th(13.9), (0, YP, Z - 2.5))
move(parts, th(14.0), (0, YP, Z - 2.5), th(15.5), (0, YP, Z - 3.1))
lit(checks["Rate"], th(12.6), LIT_GREEN, hold=6)
lit(checks["Flight state"], th(13.0), LIT_RED, hold=40)
flash_at((0, -1.5, Z + ZC + 0.6), th(13.0), radius=3.0)
# the gateway shakes when the DISARM arrives
for k, dx in enumerate((0, 0.3, -0.3, 0.25, -0.2, 0.12, -0.06, 0)):
    group.location = (dx, 0, 0)
    group.keyframe_insert("location", frame=th(13.0) + 2 * k)
big = text("BLOCKED", (0, -3.2, Z + 0.4), 2.2, RED)
show(big, th(13.0), th(14.3))
show(text("BLOCKED:\nDISARM in flight", (5.2, -1.8, Z + 3.6), 0.95, RED), th(14.4), th(23.0))
show(text("The drone keeps flying", (5.8, -1.3, Z - 2.4), 0.62, GREEN), th(15.0), th(23.0))

passing("land", "LAND (operator)", BLUE, 16.0)

show(text("Unsafe command: quarantine.\nThe pilot's own LAND and RTL pass.", (0, -1.8, Z + 3.4), 0.95, AMBER),
     th(23.5))

# ------------------------------------------------------------------ 4) why it matters, 55-70 s
Z = Z_CARD
heading("3. Why it matters", Z, f(T_WHY + 0.2), f(T_QNX))
for i, (line, zz) in enumerate((("Unsafe commands stopped\nbefore the autopilot", 1.9),
                                ("Every block is logged", -0.6),
                                ("Emergency commands kept", -2.4))):
    show(text(line, (0, 0, Z + zz), 1.15, WHITE), f(T_WHY + 1.5 + 3.0 * i), f(T_QNX))

# ------------------------------------------------------------------ 5) why QNX, 70-80 s
heading("4. Why QNX", Z, f(T_QNX + 0.2), f(T_END))
for i, (line, zz) in enumerate((("Real-time priorities\n(safety thread: priority 20)", 2.2),
                                ("Isolated processes", 0.0),
                                ("slog2 system logger", -1.7),
                                ("Resource manager", -3.4))):
    show(text(line, (0, 0, Z + zz), 1.05, WHITE), f(T_QNX + 0.8 + 1.2 * i), f(T_END))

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

if "--previews" in ARGS:
    set_video(False)
    for n, frame in enumerate((96, 450, 690, 925, 1033, 1489, 1777), 1):   # one per scene (+ extras)
        scn.frame_set(frame)
        scn.render.filepath = os.path.join(OUT, f"preview_{n:02d}.png")
        bpy.ops.render.render(write_still=True)
elif "--still" in ARGS:
    frame = int(ARGS[ARGS.index("--still") + 1])
    scn.frame_set(frame)
    set_video(False)
    scn.render.filepath = os.path.join(OUT, f"still_{frame:04d}.png")
    bpy.ops.render.render(write_still=True)
elif "--no-render" not in ARGS:
    bpy.ops.render.render(animation=True)
    print("rendered", scn.render.filepath)
