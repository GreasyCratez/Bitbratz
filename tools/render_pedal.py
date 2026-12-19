"""Optional art bake: blender -b -P tools/render_pedal.py [-- --draft] [-- --desk] [-- --parts] [-- --dry]
(Blender 5.x), after python tools/face_paint.py and python tools/desk_wood.py.

The normal MPC build uses this script's checked-in results in tools/chassis/ and never needs Blender:
  pedal.png       the plate, 1280 x 628 RGBA: the pedal on a transparent film with its own shadow (the default run)
  anchors.json    where every live part sits on the screen (the default run)
  desk.png        --desk: the butcher-block desk alone under the same lights, the background of every page
  deck_knob.png, deck_fs.png, deck_fs_down.png, parts.json
                  --parts: the pedal's knob and footswitch alone, for the control deck
All geometry, materials and lighting are original. Positions are in inches (face_geom.py). Same route as Prismz /
Junkz 0.2.0 (handbook pedal-3d-process.md, desk-and-margins.md). --dry prints where the box lands and renders nothing.
"""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import face_geom as G  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
DRAFT = "--draft" in ARGS
DESK = "--desk" in ARGS
PARTS = "--parts" in ARGS
DRY = "--dry" in ARGS
CPU = "--cpu" in ARGS          # render on the processor (when the graphics card is busy)
OUT = TOOLS / "chassis"
SW, SH = 1280, 628


def arg(name, default):
    return float(next((a.split("=")[1] for a in ARGS if a.startswith("--%s=" % name)), default))


TILT = math.radians(arg("tilt", 14.0))
DIST = arg("dist", 27.8)
LENS = arg("lens", 70.0)
SHX = arg("shx", 0.0028)
CAMX = arg("camx", 3.75)
SHY = arg("shy", 0.0)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = 24 if DRAFT else int(arg("samples", 220))
scene.cycles.use_denoising = True
prefs = bpy.context.preferences.addons["cycles"].preferences
for backend in (() if CPU else ("OPTIX", "CUDA", "HIP", "METAL")):
    try:
        prefs.compute_device_type = backend
        prefs.refresh_devices()
        if any(dev.type == backend for dev in prefs.devices):
            for dev in prefs.devices:
                dev.use = dev.type == backend
            scene.cycles.device = "GPU"
            break
    except (TypeError, RuntimeError):
        continue
scene.render.resolution_x, scene.render.resolution_y = SW, SH
scene.render.resolution_percentage = 100
scene.render.film_transparent = not DESK
if not (DESK or PARTS):          # the pedal stands in the left of the frame: render that part only (the rest is clear)
    scene.render.use_border, scene.render.use_crop_to_border = True, False
    scene.render.border_min_x, scene.render.border_max_x = 0.0, 0.54
scene.render.image_settings.color_mode = "RGB" if DESK else "RGBA"
scene.world = bpy.data.worlds.new("Soft studio")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.42, 0.42, 0.44, 1)
scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.35
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"


def srgb(c):
    return tuple(((v / 255.0) / 12.92) if v / 255.0 <= 0.04045 else (((v / 255.0) + 0.055) / 1.055) ** 2.4 for v in c)


def material(name, color, metal=0.0, rough=0.4, coat=0.0, spec=0.5):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*color, 1)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    p.inputs["Specular IOR Level"].default_value = spec
    if coat:
        p.inputs["Coat Weight"].default_value = coat
        p.inputs["Coat Roughness"].default_value = 0.06
    return m


chrome = material("Chrome", (0.86, 0.85, 0.83), 1.0, 0.10)
nickel = material("Satin nickel", (0.62, 0.61, 0.59), 1.0, 0.30)
satin = material("Satin button", (0.78, 0.77, 0.74), 1.0, 0.30)
knobblack = material("Black knob", (0.006, 0.006, 0.008), 0.0, 0.24, 0.45)
rubber = material("Black plastic", (0.010, 0.010, 0.012), 0.0, 0.5)
hole = material("Lamp hole", (0.003, 0.003, 0.004), 0.0, 0.25, 0.3)


def node(nt, kind, **kw):
    n = nt.nodes.new(kind)
    for k, v in kw.items():
        setattr(n, k, v)
    return n


def image(nt, path, data=False):
    t = node(nt, "ShaderNodeTexImage")
    t.image = bpy.data.images.load(str(path))
    if data:
        t.image.colorspace_settings.name = "Non-Color"
    t.extension = "EXTEND"
    t.interpolation = "Cubic"
    return t


# ---- the gloss black box: the painted face on the top (where the normal points up), plain black on the walls ----
WALL = srgb((10, 11, 16))
paint_mat = material("Gloss black enamel", WALL, 0.0, 0.24, 0.30, 0.28)
nt = paint_mat.node_tree
bsdf = nt.nodes["Principled BSDF"]
if not (PARTS or DESK):
    tc = node(nt, "ShaderNodeTexCoord")
    mp = node(nt, "ShaderNodeMapping")
    mp.inputs["Location"].default_value = (0.5, 0.5, 0)
    mp.inputs["Scale"].default_value = (1.0 / G.PED_W, 1.0 / G.PED_L, 1)
    tex = image(nt, OUT / "face.png")
    geo = node(nt, "ShaderNodeNewGeometry")
    sep = node(nt, "ShaderNodeSeparateXYZ")
    top = node(nt, "ShaderNodeMapRange")
    top.inputs["From Min"].default_value = 0.55
    top.inputs["From Max"].default_value = 0.90
    mixc = node(nt, "ShaderNodeMix", data_type="RGBA")
    mixc.inputs["A"].default_value = (*WALL, 1)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
    nt.links.new(geo.outputs["Normal"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], top.inputs["Value"])
    nt.links.new(top.outputs["Result"], mixc.inputs["Factor"])
    nt.links.new(tex.outputs["Color"], mixc.inputs["B"])
    nt.links.new(mixc.outputs["Result"], bsdf.inputs["Base Color"])
    # a breath of the print's own colour as light, so white ink stays white on the black gloss
    nt.links.new(mixc.outputs["Result"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 0.16


def spun_material():
    """The brushed aluminium top: the measured bow-tie of streaks as colour, the lathe's grooves as relief."""
    m = material("Spun aluminium", (0.5, 0.5, 0.5), 0.55, 0.34)
    nt = m.node_tree
    p = nt.nodes["Principled BSDF"]
    tc = node(nt, "ShaderNodeTexCoord")
    mp = node(nt, "ShaderNodeMapping")
    mp.inputs["Location"].default_value = (0.5, 0.5, 0)
    mp.inputs["Scale"].default_value = (0.5, 0.5, 1)              # the cap mesh is made with radius 1, then scaled
    col = image(nt, OUT / "cap.png")
    hgt = image(nt, OUT / "cap_height.png", data=True)
    bump = node(nt, "ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.35
    bump.inputs["Distance"].default_value = 0.006
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], col.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], hgt.inputs["Vector"])
    nt.links.new(col.outputs["Color"], p.inputs["Base Color"])
    nt.links.new(hgt.outputs["Color"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], p.inputs["Normal"])
    nt.links.new(col.outputs["Color"], p.inputs["Emission Color"])
    p.inputs["Emission Strength"].default_value = 0.42
    return m


spun = None if DESK else spun_material()


def finish(obj, name, mat, bevel=0.0, segments=4):
    obj.name = name
    obj.data.materials.append(mat)
    if bevel:
        mod = obj.modifiers.new("Rolled edge", "BEVEL")
        mod.width = bevel
        mod.segments = segments
        mod.limit_method = "ANGLE"
        mod.angle_limit = math.radians(40)
        normal = obj.modifiers.new("Machined normals", "WEIGHTED_NORMAL")
        normal.keep_sharp = True
    return obj


def box(name, loc, dims, mat, bevel=0.035, segments=4):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.dimensions = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(o, name, mat, bevel, segments)


def cyl(name, loc, r, h, mat, rot=(0, 0, 0), bevel=0.012, n=96):
    bpy.ops.mesh.primitive_cylinder_add(vertices=n, radius=r, depth=h, location=loc, rotation=rot)
    o = bpy.context.object
    for f in o.data.polygons:
        f.use_smooth = len(f.vertices) == 4
    return finish(o, name, mat, bevel)


def lathe(name, loc, profile, mat, seg=180, knurl=0, depth=0.0, smooth=True):
    """A turned part from rings (z, r, knurl weight), closed with a point on the axis at the top."""
    bm = bmesh.new()
    loops = []
    for z, r, kw in profile:
        loop = []
        for i in range(seg):
            a = i * math.tau / seg
            rr = r * (1.0 - (depth * kw * (0.5 - 0.5 * math.cos(knurl * a)) if knurl else 0.0))
            loop.append(bm.verts.new((rr * math.cos(a), rr * math.sin(a), z)))
        loops.append(loop)
    for la, lb in zip(loops, loops[1:]):
        for i in range(seg):
            j = (i + 1) % seg
            bm.faces.new((la[i], la[j], lb[j], lb[i]))
    top = bm.verts.new((0, 0, profile[-1][0]))
    for i in range(seg):
        bm.faces.new((loops[-1][i], loops[-1][(i + 1) % seg], top))
    bm.faces.new(list(reversed(loops[0])))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for f in me.polygons:
        f.use_smooth = smooth
    me.set_sharp_from_angle(angle=math.radians(38))
    o = bpy.data.objects.new(name, me)
    o.location = loc
    scene.collection.objects.link(o)
    me.materials.append(mat)
    return o


def knob(name, x, y, z0, R, Rc, h):
    """A black knurled knob with a thin flared skirt and a spun-aluminium top set in it. Returns the top's z."""
    ks = h / G.KNOB_H
    lathe(name + " body", (x, y, z0), [(0.0, R * 1.0, 0), (0.035 * ks, R * 1.0, 0), (0.05 * ks, R * 0.965, 0.6),
                                        (0.07 * ks, R * 0.955, 1.0), (h - 0.07 * ks, R * 0.935, 1.0),
                                        (h - 0.035 * ks, R * 0.93, 0.0), (h - 0.008 * ks, R * 0.915, 0.0),
                                        (h, Rc * 1.025, 0.0), (h - 0.006 * ks, Rc * 1.0, 0.0)],
          knobblack, seg=384, knurl=72, depth=0.022)
    # the spun top: a flat cone, very slightly domed, made at radius 1 and scaled so the print maps by object x, y
    ztop = h + 0.012 * ks
    cap = lathe(name + " cap", (x, y, z0), [(h - 0.02 * ks, 1.0, 0), (h + 0.002 * ks, 1.0, 0), (h + 0.008 * ks, 0.965, 0),
                                            (ztop, 0.45, 0), (ztop, 0.08, 0)], spun, seg=180)
    cap.scale = (Rc, Rc, 1.0)
    return z0 + ztop


def footswitch(name, x, y, z0, press=0.0):
    """Washer, chamfered hex nut, round collar with a rolled lip, satin button."""
    Rn, Rc, Rb = G.FOOT_R * G.UNIT, G.COLLAR_R * G.UNIT, G.BUTTON_R * G.UNIT
    cyl(name + " washer", (x, y, z0 + 0.012), Rn * 0.93, 0.024, nickel, bevel=0.005)
    o = cyl(name + " nut", (x, y, z0 + 0.075), Rn, 0.11, chrome, bevel=0.028, n=6)
    o.rotation_euler = (0, 0, math.radians(21))
    lathe(name + " collar", (x, y, z0 + 0.12), [(0.0, Rc, 0), (0.085, Rc, 0), (0.115, Rc * 0.965, 0), (0.125, Rc * 0.89, 0),
                                                 (0.112, Rc * 0.82, 0), (0.06, Rb * 1.07, 0)], chrome, seg=128)
    z = z0 + 0.19 - press
    lathe(name + " button", (x, y, z), [(0.0, Rb, 0), (0.095, Rb, 0), (0.122, Rb * 0.94, 0), (0.137, Rb * 0.70, 0),
                                        (0.146, Rb * 0.35, 0)], satin, seg=128)
    return z + 0.146


def area(name, loc, power, color, size, height, aim=(0, 0, 1.0)):
    bpy.ops.object.light_add(type="AREA", location=loc)
    ob = bpy.context.object
    ob.name = name
    ob.rotation_euler = (Vector(aim) - ob.location).to_track_quat("-Z", "Y").to_euler()
    ob.data.energy = power
    ob.data.color = color
    ob.data.shape = "RECTANGLE"
    ob.data.size = size
    ob.data.size_y = height


area("Key softbox", (-7.5, 4.0, 12), 1500, (1.0, 0.97, 0.92), 9, 7)
area("Front fill", (1.5, -11, 7.0), 420, (1.0, 0.98, 0.95), 10, 3)
area("Right edge", (9, 1, 5.5), 420, (0.86, 0.92, 1.0), 4, 6)
area("Back strip", (0, 11, 7.0), 380, (1.0, 0.92, 0.82), 10, 1.2)

bpy.ops.object.camera_add()
cam = bpy.context.object
cam.data.type = "PERSP"
cam.data.lens = LENS
scene.camera = cam


def aim_camera(target, dist, shx, shy):
    cam.location = target + Vector((0, -math.sin(TILT) * dist, math.cos(TILT) * dist))
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.shift_x = shx
    cam.data.shift_y = shy
    bpy.context.view_layer.update()


def pixel(pos):
    v = world_to_camera_view(scene, cam, Vector(pos))
    w, h = scene.render.resolution_x, scene.render.resolution_y
    return [round(w * v.x, 2), round(h * (1 - v.y), 2)]


def knob_anchor(x, y, z, r):
    return dict(c=pixel((x, y, z)), ex=pixel((x + r, y, z)), ey=pixel((x, y + r, z)))


# ==== --parts: one knob and one footswitch alone, seen at the pedal's tilt (for the deck) ========================
if PARTS:
    scene.render.resolution_x = scene.render.resolution_y = 384
    R, Rc = 1.0, 149 / 166.0
    ztop = knob("Deck knob", 0.0, 0.0, 0.0, R * 0.55, Rc * 0.55, G.KNOB_H * 1.1)
    bpy.ops.mesh.primitive_plane_add(size=8, location=(0, 0, 0))
    catcher = bpy.context.object
    catcher.is_shadow_catcher = True
    # a long lens so the small part has no wide-angle lean: it fills 1.3 knob diameters
    cam.data.lens = 36.0 * 24.0 / 1.5
    aim_camera(Vector((0, 0, ztop * 0.7)), 24.0, 0.0, 0.0)
    parts = {"knob": knob_anchor(0.0, 0.0, ztop, Rc * 0.55)}
    scene.render.filepath = str(OUT / "deck_knob.png")
    bpy.ops.render.render(write_still=True)
    for o in list(scene.collection.objects):
        if o.name.startswith("Deck knob"):
            bpy.data.objects.remove(o, do_unlink=True)
    Rn = G.FOOT_R * G.UNIT
    cam.data.lens = 36.0 * 24.0 / (Rn * 2.55)
    for press, out in ((0.0, "deck_fs.png"), (0.035, "deck_fs_down.png")):
        footswitch("Deck switch", 0.0, 0.0, 0.0, press)
        aim_camera(Vector((0, 0, 0.14)), 24.0, 0.0, 0.0)
        scene.render.filepath = str(OUT / out)
        bpy.ops.render.render(write_still=True)
        for o in list(scene.collection.objects):
            if o.name.startswith("Deck switch"):
                bpy.data.objects.remove(o, do_unlink=True)
    (OUT / "parts.json").write_text(json.dumps(parts, indent=1) + "\n")
    sys.exit(0)

# ==== the desk (an oiled butcher-block top, tools/desk_wood.py), shadow catcher under the pedal ===================
TABLE_W, TABLE_H, TABLE_CX = 18.0, 10.0, CAMX
wood = bpy.data.materials.new("Butcher block")
wood.use_nodes = True
wn = wood.node_tree
wb = wn.nodes["Principled BSDF"]
if DESK:
    wtc = node(wn, "ShaderNodeTexCoord")
    wmp = node(wn, "ShaderNodeMapping")
    wmp.inputs["Location"].default_value = (0.5 - TABLE_CX / TABLE_W, 0.5, 0)
    wmp.inputs["Scale"].default_value = (1.0 / TABLE_W, 1.0 / TABLE_H, 1)
    wcol = image(wn, OUT / "desk_albedo.png")
    whgt = image(wn, OUT / "desk_height.png", data=True)
    wbump = node(wn, "ShaderNodeBump")
    wbump.inputs["Strength"].default_value = 0.22
    wbump.inputs["Distance"].default_value = 0.012
    wrough = node(wn, "ShaderNodeMapRange")           # pores and seams stay matt, the sanded wood takes the oil
    wrough.inputs["To Min"].default_value = 0.68
    wrough.inputs["To Max"].default_value = 0.50
    wn.links.new(wtc.outputs["Object"], wmp.inputs["Vector"])
    wn.links.new(wmp.outputs["Vector"], wcol.inputs["Vector"])
    wn.links.new(wmp.outputs["Vector"], whgt.inputs["Vector"])
    wn.links.new(wcol.outputs["Color"], wb.inputs["Base Color"])
    wn.links.new(whgt.outputs["Color"], wbump.inputs["Height"])
    wn.links.new(wbump.outputs["Normal"], wb.inputs["Normal"])
    wn.links.new(whgt.outputs["Color"], wrough.inputs["Value"])
    wn.links.new(wrough.outputs["Result"], wb.inputs["Roughness"])
    wb.inputs["Coat Weight"].default_value = 0.10
    wb.inputs["Coat Roughness"].default_value = 0.34
else:
    wb.inputs["Base Color"].default_value = (*srgb((120, 84, 55)), 1)     # the wood's bounce on the walls
    wb.inputs["Roughness"].default_value = 0.6

H = G.PED_H
bpy.ops.mesh.primitive_plane_add(size=80, location=(0, 0, 0))
catcher = bpy.context.object
catcher.name = "Desk"
catcher.data.materials.append(wood)
catcher.is_shadow_catcher = not DESK


def rounded_box(name, w, l, z0, z1, corner, mat, bevel):
    """A die-cast body: rounded corners in plan, a rolled top edge."""
    bm = bmesh.new()
    pts = []
    for cx, cy, a0 in ((w / 2 - corner, l / 2 - corner, 0), (-w / 2 + corner, l / 2 - corner, 90),
                       (-w / 2 + corner, -l / 2 + corner, 180), (w / 2 - corner, -l / 2 + corner, 270)):
        for i in range(13):
            a = math.radians(a0 + i * 7.5)
            pts.append((cx + corner * math.cos(a), cy + corner * math.sin(a)))
    low = [bm.verts.new((x, y, z0)) for x, y in pts]
    high = [bm.verts.new((x, y, z1)) for x, y in pts]
    for i in range(len(pts)):
        j = (i + 1) % len(pts)
        bm.faces.new((low[i], low[j], high[j], high[i]))
    bm.faces.new(high)
    bm.faces.new(list(reversed(low)))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for f in me.polygons:
        f.use_smooth = True
    o = bpy.data.objects.new(name, me)
    scene.collection.objects.link(o)
    return finish(o, name, mat, bevel, 10)


rounded_box("Die-cast box", G.PED_W, G.PED_L, 0.02, H, 0.24, paint_mat, 0.11)
rounded_box("Base plate", G.PED_W - 0.08, G.PED_L - 0.08, 0.0, 0.05, 0.22, rubber, 0.01)
# the parting line round the foot of the box
rounded_box("Seam", G.PED_W + 0.015, G.PED_L + 0.015, 0.30, 0.33, 0.245, material("Seam", (0.002, 0.002, 0.002), 0, 0.6), 0.004)

# ---- six knobs ----
KN = {}
for name, (a, b, rb, rc) in G.KNOBS.items():
    x, y = G.model_xy(a, b)
    R, Rc = rb * G.UNIT, rc * G.UNIT
    ztop = knob("Knob " + name, x, y, H + 0.004, R, Rc, G.KNOB_H)
    KN[name] = (x, y, ztop, Rc)
# ---- lamp holes (the skin's 2D lenses light them) ----
LAMPS = {}
for name, (a, b, r) in [("Hold", G.HOLD_LAMP), ("Engage", G.ENGAGE_LAMP)] + [("Seq%d" % i, s) for i, s in enumerate(G.SEQ_LAMPS)]:
    x, y = G.model_xy(a, b)
    rr = r * G.UNIT
    lathe("Lamp " + name, (x, y, H), [(0.0, rr * 1.30, 0), (0.016, rr * 1.27, 0), (0.026, rr * 1.12, 0), (0.014, rr * 1.0, 0),
                                       (0.012, rr * 0.5, 0)], hole, seg=72)
    LAMPS[name] = (x, y, H + 0.02, rr)
# ---- the two footswitches ----
FSW = {}
for name, (a, b) in G.FOOT.items():
    x, y = G.model_xy(a, b)
    FSW[name] = (x, y, footswitch(name, x, y, H))
# ---- jacks in the side walls and the power inlet at the back ----
for side in (1, -1):
    for jy in (G.PED_L * 0.22, -G.PED_L * 0.02):
        jx = side * G.PED_W / 2
        rot = (0, side * math.pi / 2, 0)
        cyl("Jack washer", (jx + side * 0.008, jy, 0.80), 0.27, 0.016, rubber, rot, bevel=0.004)
        cyl("Jack nut", (jx + side * 0.045, jy, 0.80), 0.24, 0.060, chrome, rot, bevel=0.012, n=6)
        cyl("Jack sleeve", (jx + side * 0.11, jy, 0.80), 0.16, 0.08, nickel, rot, bevel=0.012)
        cyl("Jack bore", (jx + side * 0.152, jy, 0.80), 0.11, 0.004, rubber, rot, bevel=0)

aim_camera(Vector((CAMX, 0.0, H * 0.55)), DIST, SHX, SHY)
layout = {"knobs": {k: knob_anchor(x, y, z, r) for k, (x, y, z, r) in KN.items()}}
layout["lamps"] = {k: dict(c=pixel((x, y, z)), r=round(pixel((x + r, y, z))[0] - pixel((x, y, z))[0], 2))
                   for k, (x, y, z, r) in LAMPS.items()}
layout["foot"] = {k: pixel((x, y, z - 0.06)) for k, (x, y, z) in FSW.items()}
corners = [pixel((sx * G.PED_W / 2, sy * G.PED_L / 2, z)) for sx in (-1, 1) for sy in (-1, 1) for z in (0, H)]
layout["box"] = [min(c[0] for c in corners), min(c[1] for c in corners), max(c[0] for c in corners), max(c[1] for c in corners)]
print("BOX", layout["box"])
if DRY:
    sys.exit(0)
name = "desk.png" if DESK else ("pedal_draft.png" if DRAFT else "pedal.png")
if not DESK:
    (OUT / "anchors.json").write_text(json.dumps(layout, indent=1) + "\n")
else:
    for ob in scene.objects:
        if ob.type == "MESH" and ob is not catcher:
            ob.hide_render = True
scene.render.filepath = str(OUT / name)
bpy.ops.render.render(write_still=True)
