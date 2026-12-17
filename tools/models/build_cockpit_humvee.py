"""Builds the HMMWV M1151's crew stations as the game's cockpit models:

    python tools/models/humvee_dash_faces.py assets-src/textures/humvee
    blender -b --factory-startup --python-exit-code 1 --python tools/models/build_cockpit_humvee.py -- \
        assets/models/cockpit_humvee.glb assets/models/cockpit_humvee_gunner.glb \
        [assets-src/blend/cockpit_humvee.blend]

* `cockpit_humvee.glb`: the driver's seat (left front). After the operator's manual (TM
  9-2320-387-10, 2-2: the driver's compartment's three plates) and photographs of the cab: the
  flat instrument panel with the ENG STOP / RUN / START rotary switch, the WAIT and BRAKE lamps,
  the light switch and the air restriction indicator left of the steering column, the gauge
  cluster right of it (the speedometer, fuel, oil pressure, coolant temperature, voltmeter, the
  high beam and transmission lamps), the M1151's heater and air conditioner strip, the warning
  placards; the three-spoke steering wheel and its turn signal lever, the brake pedal hung
  from the dash and the accelerator on the floor, the dimmer switch; the transmission tunnel
  with the shift lever in its P R N D 2 1 gate, the transfer case lever, the parking brake
  lever along its side, the radio rack and the Blue Force Tracker's screen on its arm; the
  seats, the armoured doors with their thick glass, the windshield's two panes in their
  armoured frame and its wipers.
* `cockpit_humvee_gunner.glb`: the gunner's station in the turret ring: the M2's spade grips,
  butterfly trigger and back plate, its ammunition can, the turret's traverse handle and the
  ring's inner face, turning with the turret (`vehicle: turret`, its gun `vehicle: gun`).

The exterior (tools/models/humvee.py) is drawn round them from inside (src/aircraft.rs
`HUMVEE`: its glass and its own simple interior left out), so no roof or outer walls here.

Blender frame: the eye at the origin (the driver's: the exterior's (-0.48, -0.12, 1.62); the
gunner's: (0, -0.62, 2.42)), x right, y forward, z up, metres. Moving parts carry the `vehicle`
extra (src/cockpit3d/vehicle.rs): their origin is the pivot; the steering wheel, the needles
and the wipers turn about their local -Y (towards the driver in the game's frame: its +Z), the
pedals and the levers about their local X.
"""

import math
import os
import sys

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
TEX = os.path.join(ROOT, "assets-src", "textures", "humvee")

DRIVER_EYE = Vector((-0.48, -0.12, 1.62))
GUNNER_EYE = Vector((0.0, -0.62, 2.42))
# The turret ring's centre on the roof and the M2's trunnion over it (humvee.py `RING`,
# `TRUNNION`).
RING = Vector((0.0, -0.12, 1.91))
TRUNNION = RING + Vector((0.0, 0.30, 0.36))

# The windshield: its plane through (y, z) = (0.86, 1.38) leaning back 0.196 m a metre up
# (humvee.py `KEY` 0.86 .. 0.76), its two panes (x, z).
LEAN = math.atan(0.196)


def shield_y(z):
    return 0.86 - (z - 1.38) * 0.196


PANES = [(-1.00, -0.06), (0.06, 1.00)]
PANE_Z = (1.43, 1.82)
# The doors' windows (y, z) on either side (humvee.py `shell`).
DOOR_WINDOWS = [(0.15, 0.56), (-0.77, -0.36)]
WINDOW_Z = (1.36, 1.66)
WALL_X = 1.04

N = 20  # round parts' sides


# ---------------------------------------------------------------------------------------------
# Materials


def material(name, rgb, rough=0.7, metal=0.0, tex=None, alpha=1.0, emit=None):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    if tex:
        img = bpy.data.images.load(os.path.join(TEX, tex), check_existing=True)
        node = nt.nodes.new("ShaderNodeTexImage")
        node.image = img
        nt.links.new(node.outputs["Color"], bsdf.inputs["Base Color"])
    if alpha < 1.0:
        bsdf.inputs["Alpha"].default_value = alpha
        m.surface_render_method = "BLENDED"
        m.use_backface_culling = False
    if emit:
        bsdf.inputs["Emission Color"].default_value = (*emit, 1.0)
        bsdf.inputs["Emission Strength"].default_value = 1.0
    return m


def lin(c):
    """sRGB 0..255 to linear."""
    def f(v):
        v /= 255.0
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return tuple(f(v) for v in c)


M = {}


def materials():
    M["tan"] = material("tan_paint", lin((176, 156, 118)), 0.75)
    M["tan_dark"] = material("tan_dark", lin((132, 116, 86)), 0.8)
    M["olive"] = material("olive_drab", lin((78, 82, 58)), 0.75)
    M["black"] = material("black_paint", lin((22, 22, 21)), 0.6)
    M["rubber"] = material("rubber", lin((16, 16, 16)), 0.9)
    M["steel"] = material("steel", lin((120, 120, 118)), 0.45, 0.8)
    M["dark_steel"] = material("dark_steel", lin((52, 52, 50)), 0.5, 0.6)
    M["seat"] = material("seat_canvas", lin((40, 40, 36)), 0.95)
    M["floor"] = material("floor_tread", lin((96, 88, 70)), 0.85, 0.2)
    M["red"] = material("red_paint", lin((150, 24, 20)), 0.5)
    M["glass"] = material("armour_glass", lin((150, 170, 160)), 0.05, 0.0, alpha=0.14)
    M["glass_edge"] = material("glass_edge", lin((60, 90, 80)), 0.2)
    M["needle"] = material("needle", lin((240, 236, 220)), 0.4, emit=lin((60, 58, 52)))
    M["lens_green"] = material("lens_green", lin((40, 160, 70)), 0.2, emit=lin((10, 60, 20)))
    M["lens_blue"] = material("lens_blue", lin((40, 80, 200)), 0.2)
    M["lens_amber"] = material("lens_amber", lin((210, 140, 30)), 0.2)
    M["screen"] = material("screen_bft", (1, 1, 1), 0.3, tex="bft.png", emit=lin((70, 70, 70)))
    for face in ("speed", "fuel", "temp", "oil", "volt", "rotary", "hvac", "warn_throttle", "warn_park",
                 "steering_lock", "data_plate", "lamp_wait", "lamp_brake", "shift_gate", "transfer_gate"):
        M[face] = material("face_" + face, (1, 1, 1), 0.5, tex=face + ".png")


# ---------------------------------------------------------------------------------------------
# Objects


def link(o, parent):
    bpy.context.scene.collection.objects.link(o)
    if parent is not None:
        o.parent = parent
    return o


def empty(name, loc, parent, props=None, rot=(0, 0, 0)):
    o = bpy.data.objects.new(name, None)
    o.location = loc
    o.rotation_euler = Euler(rot)
    for k, v in (props or {}).items():
        o[k] = v
    return link(o, parent)


def mesh(name, bm, mat, parent, loc=(0, 0, 0), rot=(0, 0, 0), props=None):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    o.location = loc
    o.rotation_euler = Euler(rot)
    for k, v in (props or {}).items():
        o[k] = v
    return link(o, parent)


def bm_box(size, centre=(0, 0, 0)):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    bmesh.ops.translate(bm, vec=Vector(centre), verts=bm.verts)
    return bm


def bm_cyl(r1, r2, depth, n=N, centre=(0, 0, 0), axis="Z"):
    """A cylinder (cone) along `axis` (Z, Y or X) centred on `centre`."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=n, radius1=r1, radius2=r2, depth=depth)
    if axis == "Y":
        bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(-math.pi / 2, 3, "X"))
    elif axis == "X":
        bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "Y"))
    bmesh.ops.translate(bm, vec=Vector(centre), verts=bm.verts)
    return bm


def bm_rod(a, b, r, n=8):
    """A round rod from `a` to `b`."""
    a, b = Vector(a), Vector(b)
    d = b - a
    bm = bm_cyl(r, r, d.length, n)
    q = Vector((0, 0, 1)).rotation_difference(d.normalized())
    bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=q.to_matrix())
    bmesh.ops.translate(bm, vec=(a + b) / 2, verts=bm.verts)
    return bm


def bm_torus(R, r, n=36, m=8):
    """A ring of radius `R` (tube `r`) in the XZ plane (facing -Y)."""
    bm = bmesh.new()
    rings = []
    for i in range(n):
        a = 2 * math.pi * i / n
        c = Vector((R * math.cos(a), 0, R * math.sin(a)))
        out = Vector((math.cos(a), 0, math.sin(a)))
        rings.append([bm.verts.new(c + out * r * math.cos(2 * math.pi * j / m) + Vector((0, r * math.sin(2 * math.pi * j / m), 0))) for j in range(m)])
    for i in range(n):
        for j in range(m):
            bm.faces.new([rings[i][j], rings[(i + 1) % n][j], rings[(i + 1) % n][(j + 1) % m], rings[i][(j + 1) % m]])
    return bm


def bm_quad(w, h, uv=True):
    """A w x h quad in the XZ plane facing -Y, its UVs 0..1."""
    bm = bmesh.new()
    vs = [bm.verts.new((x, 0, z)) for x, z in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2))]
    f = bm.faces.new(vs)
    if f.normal.y > 0:
        f.normal_flip()
    if uv:
        layer = bm.loops.layers.uv.new("UVMap")
        for loop in f.loops:
            v = loop.vert.co
            loop[layer].uv = (v.x / w + 0.5, v.z / h + 0.5)
    return bm


def bm_disc(r, n=32):
    """A disc of radius r in the XZ plane facing -Y, its UVs over the 0..1 square."""
    bm = bmesh.new()
    vs = [bm.verts.new((r * math.cos(2 * math.pi * k / n), 0, r * math.sin(2 * math.pi * k / n))) for k in range(n)]
    f = bm.faces.new(vs)
    if f.normal.y > 0:
        f.normal_flip()
    layer = bm.loops.layers.uv.new("UVMap")
    for loop in f.loops:
        v = loop.vert.co
        loop[layer].uv = (v.x / (2 * r) + 0.5, v.z / (2 * r) + 0.5)
    return bm


def bm_poly(pts, depth):
    """A slab: the outline `pts` (x, z) in the XZ plane, `depth` along +Y."""
    bm = bmesh.new()
    front = [bm.verts.new((x, 0, z)) for x, z in pts]
    back = [bm.verts.new((x, depth, z)) for x, z in pts]
    bm.faces.new(front)
    bm.faces.new(list(reversed(back)))
    n = len(pts)
    for k in range(n):
        bm.faces.new([front[k], front[(k + 1) % n], back[(k + 1) % n], back[k]])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def merge(*bms):
    """One bmesh of several."""
    out = bmesh.new()
    for b in bms:
        me = bpy.data.meshes.new("_tmp")
        b.to_mesh(me)
        b.free()
        out.from_mesh(me)
        bpy.data.meshes.remove(me)
    return out


class Station:
    """Places parts given in the exterior's frame (metres) round an eye."""

    def __init__(self, name, eye):
        self.eye = eye
        self.root = empty(name, (0, 0, 0), None)

    def p(self, x, y, z):
        return Vector((x, y, z)) - self.eye

    def box(self, name, mat, x0, x1, y0, y1, z0, z1, parent=None, rot=None):
        c = self.p((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)
        bm = bm_box((x1 - x0, y1 - y0, z1 - z0))
        return mesh(name, bm, mat, parent or self.root, c, rot or (0, 0, 0))

    def at(self, name, bm, mat, x, y, z, rot=(0, 0, 0), parent=None, props=None):
        return mesh(name, bm, mat, parent or self.root, self.p(x, y, z), rot, props)


# ---------------------------------------------------------------------------------------------
# The driver's seat


PANEL_Y = 0.62  # the instrument panel's face


def dashboard(s):
    tan, black = M["tan"], M["black"]
    # The instrument panel: a flat face across the cab, its top shelf to the windshield's foot
    # (with the defroster's slots), the knee panel under it and the toe board to the floor.
    s.box("panel", tan, -0.98, 0.98, PANEL_Y, PANEL_Y + 0.06, 0.98, 1.31)
    shelf = bmesh.new()
    y1 = shield_y(1.40)
    vs = [shelf.verts.new(s.p(x, y, z)) for x, y, z in ((-0.98, PANEL_Y, 1.31), (0.98, PANEL_Y, 1.31), (0.98, y1, 1.38), (-0.98, y1, 1.38))]
    shelf.faces.new(vs)
    bmesh.ops.recalc_face_normals(shelf, faces=shelf.faces)
    for f in shelf.faces:
        if f.normal.z < 0:
            f.normal_flip()
    mesh("panel_shelf", shelf, M["tan_dark"], s.root)
    for x in (-0.60, 0.60):
        s.box("defrost_slot", black, x - 0.16, x + 0.16, 0.74, 0.79, 1.343, 1.352)
    s.box("knee_panel", tan, -0.98, -0.24, PANEL_Y + 0.02, PANEL_Y + 0.08, 0.80, 0.98)
    s.box("knee_panel_r", tan, 0.24, 0.98, PANEL_Y + 0.02, PANEL_Y + 0.08, 0.80, 0.98)
    toe = bmesh.new()
    vs = [toe.verts.new(s.p(x, y, z)) for x, y, z in ((-0.98, 0.66, 0.80), (0.98, 0.66, 0.80), (0.98, 0.86, 0.56), (-0.98, 0.86, 0.56))]
    toe.faces.new(vs)
    bmesh.ops.recalc_face_normals(toe, faces=toe.faces)
    for f in toe.faces:
        if f.normal.y > 0:
            f.normal_flip()
    mesh("toe_board", toe, M["floor"], s.root)
    face = lambda name, mat, x, z, w, h: s.at(name, bm_quad(w, h), mat, x, PANEL_Y - 0.002, z)  # noqa: E731

    # --- left of the steering column: the rotary switch's plate and knob, the WAIT and BRAKE
    # lamps over it, the air restriction indicator, the light switch under it.
    face("rotary_plate", M["rotary"], -0.80, 1.175, 0.15, 0.14)
    knob = merge(bm_cyl(0.017, 0.015, 0.03, 16, (0, -0.015, 0), "Y"), bm_box((0.006, 0.012, 0.028), (0, -0.032, 0.0)))
    s.at("rotary_knob", knob, M["dark_steel"], -0.80, PANEL_Y - 0.004, 1.147, rot=(0, math.radians(-30), 0))
    for name, mat, x in (("lamp_wait", M["lamp_wait"], -0.86), ("lamp_brake", M["lamp_brake"], -0.76)):
        s.at(name + "_bezel", bm_cyl(0.016, 0.016, 0.012, 16, (0, -0.006, 0), "Y"), M["dark_steel"], x, PANEL_Y, 1.275)
        s.at(name, bm_disc(0.012, 16), mat, x, PANEL_Y - 0.0125, 1.275)
    s.at("air_restriction", bm_cyl(0.026, 0.026, 0.02, 20, (0, -0.01, 0), "Y"), M["dark_steel"], -0.64, PANEL_Y, 1.18)
    s.at("air_restriction_window", bm_disc(0.018, 20), M["lens_green"], -0.64, PANEL_Y - 0.0205, 1.18)
    face("warn_park", M["warn_park"], -0.64, 1.272, 0.10, 0.039)
    # The light switch: its box, the selector lever and the unlock lever.
    s.box("light_switch", black, -0.86, -0.74, PANEL_Y - 0.03, PANEL_Y, 1.00, 1.07)
    s.at("light_selector", bm_rod((0, 0, 0), (0.035, -0.03, 0.02), 0.005), M["steel"], -0.82, PANEL_Y - 0.03, 1.035)
    s.at("light_unlock", bm_rod((0, 0, 0), (-0.02, -0.025, 0.025), 0.004), M["steel"], -0.77, PANEL_Y - 0.03, 1.045)

    # --- the gauge cluster right of the column: its black plate, the dials, their needles
    s.box("cluster_plate", black, -0.45, -0.14, PANEL_Y - 0.008, PANEL_Y, 1.02, 1.245)
    face("steering_lock", M["steering_lock"], -0.34, 1.282, 0.075, 0.0225)
    gauges = [
        # (name, centre x, z, radius, the needle's pivot on the face (v down from the centre
        # as a fraction of the radius), its length as a fraction of the radius)
        ("speed", -0.285, 1.110, 0.050, 0.0, 0.88),
        ("fuel", -0.405, 1.080, 0.029, 0.40, 1.05),
        ("oil", -0.395, 1.195, 0.027, 0.40, 1.05),
        ("temp", -0.180, 1.195, 0.027, 0.40, 1.05),
        ("volt", -0.175, 1.075, 0.027, 0.40, 1.05),
    ]
    for name, x, z, r, pivot, length in gauges:
        s.at(name + "_bezel", bm_cyl(r * 1.15, r * 1.15, 0.016, 24, (0, -0.008, 0), "Y"), M["dark_steel"], x, PANEL_Y - 0.008, z)
        s.at(name + "_face", bm_disc(r, 32), M[name], x, PANEL_Y - 0.0245, z)
        pz = z - pivot * r
        needle = merge(
            bm_poly([(-0.0018, -0.004), (0.0018, -0.004), (0.0007, r * length), (-0.0007, r * length)], 0.0012),
            bm_cyl(0.004, 0.004, 0.003, 10, (0, 0.0005, 0), "Y"),
        )
        s.at(name + "_needle", needle, M["needle"], x, PANEL_Y - 0.028, pz, props={"vehicle": name})
    # The high beam (blue) and transmission (amber) lamps between the dials.
    s.at("lamp_high_beam", bm_disc(0.007, 12), M["lens_blue"], -0.29, PANEL_Y - 0.009, 1.205)
    s.at("lamp_transmission", bm_disc(0.007, 12), M["lens_amber"], -0.245, PANEL_Y - 0.009, 1.225)
    # The hand throttle's T handle under the panel, and its red placard over the HVAC strip.
    s.at("hand_throttle", merge(bm_rod((0, 0, 0), (0, -0.05, 0), 0.004), bm_rod((-0.025, -0.05, 0), (0.025, -0.05, 0), 0.007)), M["black"], -0.16, PANEL_Y, 0.95)
    face("warn_throttle", M["warn_throttle"], -0.09, 1.275, 0.10, 0.036)
    # The M1151's heater and air conditioner: its strip and three knobs.
    face("hvac", M["hvac"], -0.075, 1.140, 0.040, 0.105)
    for z in (1.176, 1.141, 1.106):
        s.at("hvac_knob", merge(bm_cyl(0.008, 0.007, 0.014, 12, (0, -0.007, 0), "Y"), bm_box((0.003, 0.004, 0.012), (0, -0.015, 0))), M["black"], -0.075, PANEL_Y - 0.002, z)
    # The fording control's switch plate low on the panel.
    s.box("ford_switch", black, -0.25, -0.20, PANEL_Y - 0.004, PANEL_Y, 0.99, 1.03)
    # --- the passenger's side: the data plate, the grab handle over the glove panel, the
    # A/C vents.
    face("data_plate", M["data_plate"], 0.46, 1.20, 0.10, 0.06)
    s.at("grab_handle", merge(bm_rod((0.28, 0, 0), (0.28, -0.05, 0), 0.008), bm_rod((0.72, 0, 0), (0.72, -0.05, 0), 0.008), bm_rod((0.28, -0.05, 0), (0.72, -0.05, 0), 0.01)), M["black"], 0.0, PANEL_Y, 1.27)
    for x in (-0.58, 0.20, 0.78):
        s.at("vent", bm_cyl(0.03, 0.03, 0.02, 16, (0, -0.01, 0), "Y"), M["black"], x, PANEL_Y, 1.05 if x < 0 else 1.10)
        for k in range(3):
            s.box("vent_vane", M["dark_steel"], x - 0.025, x + 0.025, PANEL_Y - 0.022, PANEL_Y - 0.018, (1.05 if x < 0 else 1.10) - 0.012 + k * 0.012, (1.05 if x < 0 else 1.10) - 0.008 + k * 0.012)


def steering(s):
    """The steering wheel on its column, leaning back, the turn signal lever off the column."""
    hub = Vector((-0.48, 0.40, 1.22))
    beta = math.radians(32)  # the column's dive below the horizontal
    axis = Vector((0, math.cos(beta), -math.sin(beta)))
    # The column into the panel, under the wheel.
    col = bm_rod(hub + axis * 0.04, hub + axis * 0.34, 0.032, 12)
    mesh("steering_column", col, M["black"], s.root, -s.eye)
    s.at("turn_signal", merge(bm_rod((0, 0, 0), (-0.16, -0.03, -0.01), 0.005), bm_cyl(0.009, 0.009, 0.03, 8, (-0.16, -0.03, -0.01), "X")), M["black"], *(hub + axis * 0.12 + Vector((-0.03, 0, 0))))
    # The wheel: rim, three spokes (two up either side, one down), the hub and its horn
    # button. Built in its plane (XZ, facing -Y), turned so its local Y runs down the column.
    R = 0.225
    rim = bm_torus(R, 0.014, 40, 8)
    spokes = [bm_rod((0, 0, 0), (R * math.cos(a), 0.01, R * math.sin(a)), 0.011, 8) for a in (math.radians(20), math.radians(160), math.radians(270))]
    hub_bm = merge(bm_cyl(0.045, 0.04, 0.04, 20, (0, 0.01, 0), "Y"), bm_cyl(0.034, 0.034, 0.012, 20, (0, -0.016, 0), "Y"))
    wheel = merge(rim, *spokes)
    obj = s.at("steering_wheel", wheel, M["rubber"], *hub, rot=(-beta, 0, 0), props={"vehicle": "steering"})
    mesh("steering_hub", hub_bm, M["black"], obj)
    horn = bm_disc(0.022, 16)
    mesh("horn_button", horn, M["dark_steel"], obj, (0, -0.023, 0))


def pedals(s):
    # The brake pedal hung from its pivot under the panel, its wide pad low before the driver.
    pivot = Vector((-0.50, 0.66, 0.94))
    arm = bm_rod((0, 0, 0), (0, -0.08, -0.22), 0.009, 8)
    pad = bm_box((0.13, 0.025, 0.07), (0, -0.09, -0.25))
    s.at("brake_pedal", merge(arm, pad), M["rubber"], *pivot, rot=(0, 0, 0), props={"vehicle": "brake"})
    # The accelerator on its floor hinge, its pad leaning back towards the driver's foot.
    hinge = Vector((-0.30, 0.70, 0.62))
    pad = bm_box((0.075, 0.018, 0.17), (0, -0.0, 0.085))
    bmesh.ops.rotate(pad, verts=pad.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(40), 3, "X"))
    s.at("accelerator", pad, M["dark_steel"], *hinge, props={"vehicle": "accelerator"})
    # The headlights' dimmer switch on the floor left of the brake.
    s.at("dimmer_switch", merge(bm_cyl(0.022, 0.022, 0.02, 12, (0, 0, 0.01)), bm_cyl(0.008, 0.008, 0.02, 8, (0, 0, 0.03))), M["dark_steel"], -0.72, 0.62, 0.70, rot=(math.radians(-40), 0, 0))
    # The floor: the driver's footwell and under the seats.
    s.box("floor", M["floor"], -0.98, 0.98, -1.08, 0.86, 0.54, 0.56)


def tunnel(s):
    """The engine's and the transmission's tunnel between the front seats, its levers, the
    radio rack and the Blue Force Tracker's screen."""
    tan = M["tan"]
    s.box("tunnel", tan, -0.24, 0.24, -0.55, PANEL_Y, 0.56, 0.98)
    s.box("tunnel_top", M["floor"], -0.24, 0.24, -0.55, PANEL_Y, 0.98, 0.99)
    # The shift lever in its gate (P at the front .. 1 at the back), the gate plate on the
    # tunnel's top, the lever turning fore and aft about its pivot under it.
    gate_c = Vector((-0.14, 0.44, 0.992))
    gate = bm_quad(0.04, 0.12)
    s.at("shift_gate", gate, M["shift_gate"], *gate_c, rot=(math.radians(-90), 0, 0))
    lever = merge(bm_rod((0, 0, 0), (0, -0.02, 0.24), 0.008, 8), bm_cyl(0.018, 0.016, 0.05, 12, (0, -0.02, 0.26)))
    s.at("shift_lever", lever, M["black"], -0.12, 0.44, 0.97, props={"vehicle": "shift"})
    # The transfer case lever (in H) beside it.
    s.at("transfer_gate", bm_quad(0.035, 0.08), M["transfer_gate"], -0.04, 0.42, 0.992, rot=(math.radians(-90), 0, 0))
    s.at("transfer_lever", merge(bm_rod((0, 0, 0), (0, -0.04, 0.20), 0.007, 8), bm_cyl(0.015, 0.015, 0.04, 10, (0, -0.04, 0.22))), M["black"], -0.02, 0.42, 0.98)
    # The parking brake lever along the tunnel's driver side, its handle back by the knee and
    # its release button on the end; raised while the brakes are set.
    lever = merge(bm_rod((0, 0, 0), (0, -0.26, 0.06), 0.011, 8), bm_cyl(0.016, 0.016, 0.07, 10, (0, -0.28, 0.065), "Y"), bm_cyl(0.008, 0.008, 0.01, 8, (0, -0.32, 0.065), "Y"))
    s.at("parking_brake", lever, M["black"], -0.26, 0.36, 0.86, props={"vehicle": "park"})
    # The radio rack on the tunnel between the seats, two radios' faces leaning back towards
    # the crew, the fire suppression system's control module on its driver's side.
    s.box("radio_rack", M["olive"], -0.20, 0.20, -0.30, 0.22, 0.99, 1.24)
    for k, z in enumerate((1.06, 1.17)):
        s.box("radio_face", M["dark_steel"], -0.18, 0.18, -0.305, -0.30, z - 0.045, z + 0.045)
        for j in range(5):
            s.at("radio_knob", bm_cyl(0.011, 0.011, 0.016, 10, (0, -0.008, 0), "Y"), M["black"], -0.14 + j * 0.07, -0.305, z + (0.012 if j % 2 else -0.012))
    s.box("afes_module", M["black"], -0.215, -0.20, -0.10, 0.06, 1.02, 1.12)
    s.at("afes_ok", bm_disc(0.006, 10), M["lens_green"], -0.216, -0.02, 1.10, rot=(0, 0, math.radians(90)))
    # The Blue Force Tracker's screen on its arm over the tunnel's front, turned to the
    # driver and the commander.
    s.at("bft_arm", bm_rod((0, 0, 0), (0, 0.0, 0.24), 0.015, 8), M["black"], 0.0, 0.40, 0.99)
    bft = s.at("bft_case", bm_box((0.30, 0.04, 0.23)), M["black"], 0.0, 0.42, 1.32, rot=(math.radians(12), 0, 0))
    screen = bm_quad(0.26, 0.195)
    mesh("bft_screen", screen, M["screen"], bft, (0, -0.0205, 0.0))


def seat(s, x, y, name):
    """A crew seat: its cushion and back (black canvas), its frame."""
    s.box(name + "_cushion", M["seat"], x - 0.24, x + 0.24, y - 0.22, y + 0.26, 0.82, 0.93)
    s.box(name + "_frame", M["dark_steel"], x - 0.22, x + 0.22, y - 0.20, y + 0.22, 0.56, 0.82)
    back = bm_box((0.48, 0.10, 0.58), (0, 0, 0.29))
    s.at(name + "_back", back, M["seat"], x, y - 0.27, 0.93, rot=(math.radians(14), 0, 0))


def seats(s):
    seat(s, -0.48, 0.0, "driver")
    seat(s, 0.48, 0.0, "commander")
    seat(s, -0.48, -0.82, "rear_left")
    seat(s, 0.48, -0.82, "rear_right")
    # The gunner's platform under the ring and its sling.
    s.at("gunner_platform", bm_cyl(0.22, 0.22, 0.03, 20, (0, 0, 0)), M["floor"], 0.0, RING.y, 0.80)
    s.at("gunner_post", bm_cyl(0.03, 0.03, 0.24, 8, (0, 0, 0)), M["steel"], 0.0, RING.y, 0.68)
    s.box("gunner_sling", M["seat"], -0.22, 0.22, RING.y - 0.08, RING.y + 0.08, 1.20, 1.23)
    # The fire extinguisher by the commander's knee.
    s.at("extinguisher", merge(bm_cyl(0.05, 0.05, 0.34, 16, (0, 0, 0.17)), bm_cyl(0.015, 0.015, 0.05, 8, (0, 0, 0.36))), M["red"], 0.33, 0.55, 0.57)


def doors(s):
    """The armoured doors' insides: their panels, the thick glass in its frame, the handles."""
    for side in (-1, 1):
        x_in = side * (WALL_X - 0.08)
        x_out = side * WALL_X
        lo, hi = sorted((x_in, x_out))
        for k, (y0, y1) in enumerate(DOOR_WINDOWS):
            front, back = (0.74, -0.12) if k == 0 else (-0.14, -1.06)
            name = ("front" if k == 0 else "rear") + ("_left" if side < 0 else "_right")
            # The panel under the window, the posts and the header round it.
            s.box(name + "_door", M["tan"], lo, hi, back, front, 0.60, WINDOW_Z[0])
            s.box(name + "_post_f", M["tan"], lo, hi, y1, front, WINDOW_Z[0], 1.80)
            s.box(name + "_post_b", M["tan"], lo, hi, back, y0, WINDOW_Z[0], 1.80)
            s.box(name + "_header", M["tan"], lo, hi, y0, y1, WINDOW_Z[1], 1.80)
            # The glass: thick armoured glass, its edge showing round the pane.
            gx = side * (WALL_X - 0.04)
            g = bm_box((0.06, y1 - y0, WINDOW_Z[1] - WINDOW_Z[0]))
            s.at(name + "_glass", g, M["glass"], gx, (y0 + y1) / 2, sum(WINDOW_Z) / 2, props={"glass": True})
            # The inside handle, the combat lock lever, the armrest strap.
            hx = side * (WALL_X - 0.10)
            s.at(name + "_handle", bm_rod((0, -0.08, 0), (0, 0.08, 0), 0.010, 8), M["black"], hx, (y0 + y1) / 2, 1.18)
            s.at(name + "_lock", merge(bm_cyl(0.02, 0.02, 0.02, 10, (0, 0, 0), "X"), bm_rod((0, 0, 0), (0, 0.06, 0.03), 0.006)), M["steel"], hx, y0 - 0.06, 1.28)
            s.box(name + "_trim", M["rubber"], hx - 0.005, hx + 0.005, y0 - 0.02, y1 + 0.02, WINDOW_Z[0] - 0.02, WINDOW_Z[0])


def windshield(s):
    """The windshield's two panes in their armoured frame, its centre post, the wipers."""
    for k, (x0, x1) in enumerate(PANES):
        z0, z1 = PANE_Z
        zc = (z0 + z1) / 2
        h = (z1 - z0) / math.cos(LEAN)
        g = bm_box((x1 - x0, 0.05, h))
        s.at("windshield_" + "lr"[k], g, M["glass"], (x0 + x1) / 2, shield_y(zc) - 0.02, zc, rot=(LEAN, 0, 0), props={"glass": True})
        # The frame inside round the pane.
        for name, (fx0, fx1, fz0, fz1) in (("bottom", (x0, x1, z0 - 0.05, z0)), ("top", (x0, x1, z1, z1 + 0.05))):
            zf = (fz0 + fz1) / 2
            s.at("shield_frame_" + name, bm_box((fx1 - fx0 + 0.04, 0.06, fz1 - fz0)), M["tan_dark"], (fx0 + fx1) / 2, shield_y(zf) - 0.05, zf, rot=(LEAN, 0, 0))
        # The wiper: its pivot on the frame over the pane's middle, its arm and blade lying
        # along the top at rest (to the left), swinging down over the glass.
        pivot_x = (x0 + x1) / 2 + 0.20
        pz = z1 + 0.02
        arm = merge(bm_box((0.36, 0.008, 0.012), (-0.18, 0, 0)), bm_box((0.36, 0.01, 0.018), (-0.20, 0.004, -0.012)), bm_cyl(0.012, 0.012, 0.02, 10, (0, 0, 0), "Y"))
        s.at("wiper_" + "lr"[k], arm, M["black"], pivot_x, shield_y(pz) + 0.02, pz, rot=(LEAN, 0, 0), props={"vehicle": "wiper"})
    # The centre post and the frame's posts at the sides (the A pillars).
    for x0, x1 in ((-0.06, 0.06), (-1.06, -1.00), (1.00, 1.06)):
        zc = sum(PANE_Z) / 2
        s.at("shield_post", bm_box((x1 - x0, 0.07, (PANE_Z[1] - PANE_Z[0] + 0.10) / math.cos(LEAN))), M["tan_dark"], (x0 + x1) / 2, shield_y(zc) - 0.05, zc, rot=(LEAN, 0, 0))
    # The dome light and the grab handles on the roof's edge over the doors.
    s.box("dome_light", M["black"], -0.06, 0.06, -0.20, -0.12, 1.77, 1.80)
    for side in (-1, 1):
        s.at("roof_grab", merge(bm_rod((0, -0.14, 0), (0, 0.14, 0), 0.011), bm_rod((0, -0.14, 0), (0, -0.14, 0.05), 0.01), bm_rod((0, 0.14, 0), (0, 0.14, 0.05), 0.01)), M["black"], side * 0.90, 0.30, 1.72)


def driver():
    s = Station("cockpit", DRIVER_EYE)
    dashboard(s)
    steering(s)
    pedals(s)
    tunnel(s)
    seats(s)
    doors(s)
    windshield(s)
    return s.root


# ---------------------------------------------------------------------------------------------
# The gunner's station


def hexa_bm(pts):
    """A closed six-sided solid of 8 corners (the bottom four, then the top four)."""
    bm = bmesh.new()
    v = [bm.verts.new(p) for p in pts]
    for f in ((0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
        bm.faces.new([v[i] for i in f])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def gpk_plate(parent, name, a, b, z0, z1, t, lean=0.0, window=None):
    """One of the gunner protection kit's plates in the ring's frame (humvee.py `plate`): from
    `a` to `b` (x, y), `t` thick outward (to its left along it), its top `lean` back. `window`
    (u0, u1, wz0, wz1): an armoured glass window through it, between those fractions along it
    and those heights, the plate built round it."""
    a, b = Vector((a[0], a[1], 0)), Vector((b[0], b[1], 0))
    d = (b - a).normalized()
    off = Vector((-d.y, d.x, 0)) * t

    def at(u, z, k=0.0):
        return a + (b - a) * u + Vector((0, -lean * (z - z0) / (z1 - z0), z)) + off * k

    def piece(u0, u1, za, zb, k0=0.0, k1=1.0):
        return hexa_bm([at(u0, za, k0), at(u1, za, k0), at(u1, za, k1), at(u0, za, k1),
                        at(u0, zb, k0), at(u1, zb, k0), at(u1, zb, k1), at(u0, zb, k1)])

    if window is None:
        mesh(name, piece(0, 1, z0, z1), M["tan"], parent)
        return
    u0, u1, wz0, wz1 = window
    mesh(name, merge(piece(0, 1, z0, wz0), piece(0, 1, wz1, z1), piece(0, u0, wz0, wz1), piece(u1, 1, wz0, wz1)),
         M["tan"], parent)
    # The glass, thick, in the middle of the plate's thickness; its dark edge round it.
    mesh(name + "_glass", piece(u0, u1, wz0, wz1, 0.2, 0.8), M["glass"], parent, props={"glass": True})


def gunner():
    s = Station("cockpit", GUNNER_EYE)
    # The turret, turning about the ring's centre (local Z up), and the M2 elevating about its
    # trunnion (local X); built in the exterior's frame round them.
    turret = empty("turret", RING - s.eye, s.root, {"vehicle": "turret"})
    gun = empty("gun", TRUNNION - RING, turret, {"vehicle": "gun"})
    # (The gun's parts given from the trunnion: x right, y forward, z up.)
    g = lambda x, y, z: Vector((x, y, z))  # noqa: E731
    # The M2's receiver's back: the back plate, the spade grips and the butterfly trigger,
    # the charging handle, the feed cover's latch; the ammunition can on its tray left.
    mesh("m2_receiver", bm_box((0.11, 0.45, 0.14), g(0, -0.20, 0)), M["dark_steel"], gun)
    mesh("m2_back_plate", bm_box((0.13, 0.03, 0.16), g(0, -0.44, 0)), M["dark_steel"], gun)
    for x in (-0.055, 0.055):
        mesh("m2_grip", merge(bm_rod(g(x, -0.45, 0.02), g(x, -0.56, -0.02), 0.012), bm_rod(g(x, -0.56, -0.02), g(x, -0.56, -0.12), 0.015)), M["black"], gun)
    mesh("m2_trigger", bm_box((0.06, 0.012, 0.03), g(0, -0.47, -0.04)), M["steel"], gun)
    mesh("m2_charging", bm_rod(g(0.06, -0.15, 0.02), g(0.12, -0.15, 0.02), 0.008), M["steel"], gun)
    mesh("m2_sight", bm_box((0.012, 0.02, 0.05), g(0, -0.36, 0.09)), M["black"], gun)
    mesh("m2_front_sight", bm_box((0.01, 0.01, 0.05), g(0, 0.62, 0.05)), M["black"], gun)
    mesh("ammo_can", bm_box((0.11, 0.30, 0.19), g(-0.15, -0.10, -0.02)), M["olive"], gun)
    # The barrel out to the muzzle (aircraft.rs `HUMVEE_BARREL`), its perforated jacket at the
    # receiver and the flash hider at the end.
    mesh("m2_barrel", bm_rod(g(0, 0.02, 0), g(0, 1.38, 0), 0.022, 10), M["dark_steel"], gun)
    mesh("m2_jacket", bm_rod(g(0, 0.02, 0), g(0, 0.22, 0), 0.036, 12), M["dark_steel"], gun)
    mesh("m2_flash_hider", bm_rod(g(0, 1.38, 0), g(0, 1.45, 0), 0.030, 10), M["black"], gun)
    # The shields round the ring (the O-GPK, humvee.py `turret`): the front shield with the
    # gun's slot and its armoured windows either side, the wings angled back with theirs, the
    # side shields, the low plate at the back.
    front, lean = 0.54, 0.08
    gpk_plate(turret, "shield_front_l", (-0.36, front), (-0.10, front), 0.06, 0.66, 0.035, lean, (0.14, 0.86, 0.30, 0.54))
    gpk_plate(turret, "shield_front_r", (0.10, front), (0.36, front), 0.06, 0.66, 0.035, lean, (0.14, 0.86, 0.30, 0.54))
    gpk_plate(turret, "shield_slot_low", (-0.10, front), (0.10, front), 0.06, 0.22, 0.035, lean * 0.27)
    top = lean * (0.56 - 0.06) / 0.60
    gpk_plate(turret, "shield_slot_top", (-0.10, front - top), (0.10, front - top), 0.56, 0.66, 0.035, lean - top)
    gpk_plate(turret, "shield_wing_l", (-0.66, 0.30), (-0.36, front), 0.06, 0.62, 0.035, lean * 0.6, (0.13, 0.87, 0.30, 0.56))
    gpk_plate(turret, "shield_wing_r", (0.36, front), (0.66, 0.30), 0.06, 0.62, 0.035, lean * 0.6, (0.13, 0.87, 0.30, 0.56))
    gpk_plate(turret, "shield_side_r", (0.67, 0.30), (0.67, -0.32), 0.06, 0.50, 0.035)
    gpk_plate(turret, "shield_side_l", (-0.67, -0.32), (-0.67, 0.30), 0.06, 0.50, 0.035)
    gpk_plate(turret, "shield_rear", (-0.45, -0.52), (0.45, -0.52), 0.06, 0.24, 0.03)
    for x in (-0.55, 0.55):
        mesh("shield_hook", bm_box((0.06, 0.06, 0.04), (x, 0.43, 0.64)), M["steel"], turret)
    # The ring's inside, its traverse handle and the hatch's back under the shields.
    ring = bm_torus(0.66, 0.035, 48, 6)
    bmesh.ops.rotate(ring, verts=ring.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "X"))
    mesh("turret_ring", ring, M["tan_dark"], turret)
    mesh("traverse_handle", merge(bm_rod(Vector((0.0, -0.62, 0.0)), Vector((0.0, -0.62, 0.20)), 0.012), bm_rod(Vector((-0.05, -0.62, 0.20)), Vector((0.05, -0.62, 0.20)), 0.012)), M["black"], turret)
    return s.root


# ---------------------------------------------------------------------------------------------


def clear():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for m in list(bpy.data.meshes):
        bpy.data.meshes.remove(m)


def export(path):
    bpy.ops.export_scene.gltf(
        filepath=path,
        export_format="GLB",
        export_extras=True,
        export_yup=True,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_image_format="AUTO",
        use_visible=False,
        export_animations=False,
        export_apply=False,
    )


def main():
    args = sys.argv[sys.argv.index("--") + 1:]
    clear()
    materials()
    driver()
    export(args[0])
    if len(args) > 2:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(args[2]))
    clear()
    gunner()
    export(args[1])
    tris = sum(len(o.data.polygons) for o in bpy.data.objects if o.type == "MESH")
    print("gunner station faces:", tris)


if __name__ == "__main__":
    main()
