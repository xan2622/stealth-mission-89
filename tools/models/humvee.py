"""Builds the HMMWV M1151 (the up-armoured Humvee armament carrier, the first drivable ground
vehicle) in Blender:

    blender -b --factory-startup --python-exit-code 1 --python tools/models/humvee.py -- \
        assets/models/vehicles.glb [--variants assets-src/blend/humvee_m1151.blend]

* `vehicles.glb` holds the game's model `vehicles_300` (`src/model_files.rs`): the detail level
  of about 10000 triangles as `_lod0`, two coarser levels for the distance, the gunner's turret
  (`_part1`, state slot 30, turning about z) with its M2 (`_part1_part2`, slot 31, elevating
  about x) and the four wheels (`_part3`..`_part6`, slot 17, rolling about x).
* `--variants` also saves a .blend with that mesh in metres, about 10000 triangles
  (`HMMWV_M1151_10000`).

Proportions after the AM General M1151 data sheet and a three-view drawing: 4.93 m long over
the bumpers, 2.18 m wide over the body (2.31 m with the mirrors), 1.91 m over the roof, wheelbase
3.30 m, track 1.82 m, 37 x 12.5R16.5 tyres (0.94 m). The gunner protection kit's shields stand
about 2.6 m over the ground. The origin is on the ground midway between the axles, so the
tyres touch at z 0. Model space: x right, y forward, z up; built in metres, scaled to aircraft
model units (K per metre) for the game.
"""

import math
import os
import sys

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)

import mklib  # noqa: E402
from mklib import Geo, Ramp, block, cut, frustum, hexa, normal, tube, v3  # noqa: E402

# Model units per metre (aircraft units: a unit is WU / 8).
K = 8.0 * 1_048_576 / 512_000
# The game's model number (vehicles.glb, src/model_files.rs `VEHICLE_MODELS`).
HUMVEE = 300
NAME = "vehicles_%03d" % HUMVEE
# max_dist of each level (the game draws them 4x further): about 1 km and 4 km.
LOD_DISTS = [4000, 16000, 32769]
# The state slots the game sets on the player's vehicle (src/aircraft.rs `HUMVEE_*_SLOT`).
TURRET_SLOT = 30
GUN_SLOT = 31
WHEEL_SLOT = 17



class Shades:
    """A paint from an explicit list of palette colours, lit to shadowed (as `mklib.Ramp`)."""

    def __init__(self, *colours):
        self.colours = colours
        self.hi = colours[-1]

    def pick(self, n):
        t = (1.0 - n.dot(mklib.LIGHT)) / 2.0
        t = min(max((t - 0.05) / 0.9, 0.0), 1.0)
        return self.colours[min(int(t * len(self.colours)), len(self.colours) - 1)]


# Desert tan: the palette has no tan ramp (its khaki one turns green in the desert theaters'
# palettes), so the lit faces take the sand ramp's palest colours and the shadowed ones its
# greys, the same in every theater. The darker underside, black rubber and fittings.
TAN = Shades(0xC2, 0xC1, 0xE2, 0xE4, 0xE6)
TAN_DARK = Shades(0xC1, 0xE3, 0xE5, 0xE7)
UNDER = Ramp(0xE7, 0xEC)
RUBBER = Ramp(0xED, 0xEF)
RIM = Ramp(0xE9, 0xEE)
STEEL = Ramp(0xE9, 0xEE)
GUNMETAL = Ramp(0xEB, 0xEF)
INTERIOR = Ramp(0xE6, 0xEC)
SEAT = Ramp(0xA8, 0xAD)
DARK = 0xEE
DARK_FILL = Ramp(0xEC, 0xEF)
GLASS_FRONT = 144
GLASS_SIDE = 145
LAMP = 0xE1
RED = 147
AMBER = 0xC9
OLIVE = Ramp(0xAB, 0xAF)
SEAM = 0xA9

# Axles: y of the front and rear wheel centres, wheel centre height, track half width.
AXLE_Y = 1.65
WHEEL_Z = 0.47
TRACK_X = 0.91
TYRE_R = 0.47
ARCH_R = 0.60
# The turret ring's centre on the roof.
RING = Vector((0.0, -0.12, 1.91))
RING_R = 0.66
# The M2's trunnion in the turret's frame, and its bore line height there.
TRUNNION = Vector((0.0, 0.30, 0.36))

# The detail of each level: q 2 the game's near mesh (about 10000 triangles), -1 and -2 its far
# levels.
DETAIL = {
    2: dict(arch=13, rings=3, wheel_n=44, tyre=7, tread=False, lugs=20, rim_n=20, ring_n=48, gun_n=12, cyl_n=12, extras=2),
    -1: dict(arch=2, rings=0, wheel_n=10, tyre=3, tread=False, lugs=0, rim_n=6, ring_n=10, gun_n=4, cyl_n=5, extras=-1),
    -2: dict(arch=0, rings=-1, wheel_n=6, tyre=2, tread=False, lugs=0, rim_n=0, ring_n=6, gun_n=3, cyl_n=4, extras=-2),
}


# ---------------------------------------------------------------------------------------------
# The body shell: a loft through cross-sections along y


def station(y, zb, hw, zbelt, zs, hws, zt, hwt, zc, hwc):
    return dict(y=y, zb=zb, hw=hw, zbelt=zbelt, zs=zs, hws=hws, zt=zt, hwt=hwt, zc=zc, hwc=hwc)


# Front to back: the grille face, the hood, the cowl and the windshield's foot, the roof from
# the windshield's top to the rear doors, the sloping rear deck and the tailgate.
KEY = [
    station(2.30, 0.78, 1.00, 0.95, 1.08, 0.99, 1.13, 0.93, 1.17, 0.62),
    station(2.22, 0.78, 1.07, 0.98, 1.12, 1.06, 1.16, 1.00, 1.20, 0.62),
    station(0.92, 0.70, 1.09, 1.10, 1.26, 1.08, 1.31, 1.02, 1.37, 0.62),
    station(0.86, 0.70, 1.09, 1.12, 1.27, 1.08, 1.32, 1.02, 1.38, 0.62),
    station(0.76, 0.51, 1.09, 1.30, 1.80, 1.08, 1.86, 1.03, 1.89, 0.62),
    station(-1.06, 0.51, 1.09, 1.30, 1.80, 1.08, 1.86, 1.03, 1.89, 0.62),
    station(-1.12, 0.51, 1.09, 1.30, 1.78, 1.08, 1.84, 1.03, 1.86, 0.62),
    station(-2.28, 0.78, 1.06, 1.10, 1.42, 1.04, 1.47, 0.98, 1.50, 0.62),
    station(-2.32, 0.80, 1.03, 1.10, 1.40, 1.01, 1.44, 0.95, 1.47, 0.60),
]


def interpolate(y):
    for a, b in zip(KEY, KEY[1:]):
        if b["y"] <= y <= a["y"]:
            t = 0.0 if a["y"] == b["y"] else (a["y"] - y) / (a["y"] - b["y"])
            s = {k: a[k] + (b[k] - a[k]) * t for k in a}
            s["y"] = y
            return s
    raise ValueError(y)


def arch_z(y):
    """The wheel arches' edge over the tyres (the shell's underside there)."""
    z = 0.0
    for ya in (AXLE_Y, -AXLE_Y):
        d = y - ya
        if abs(d) < ARCH_R:
            z = max(z, WHEEL_Z + math.sqrt(ARCH_R * ARCH_R - d * d))
    return z


def stations(q):
    """The loft's stations: the key ones, and the arches sampled `arch` times each."""
    ys = {round(s["y"], 4) for s in KEY}
    n = DETAIL[q]["arch"]
    for ya in (AXLE_Y, -AXLE_Y):
        for k in range(n + 2):
            a = math.pi * k / (n + 1)
            ys.add(round(ya + ARCH_R * math.cos(a) * 0.999, 4))
    out = []
    for y in sorted(ys, reverse=True):
        if y > KEY[0]["y"] or y < KEY[-1]["y"]:
            continue
        s = interpolate(y)
        s["zb"] = max(s["zb"], arch_z(y))
        s["zbelt"] = max(s["zbelt"], s["zb"] + 0.10)
        s["zs"] = max(s["zs"], s["zbelt"] + 0.04)
        out.append(s)
    return out


def half_profile(s, q):
    """The right half of a cross-section, from the bottom's centre round to the top's."""
    rings = DETAIL[q]["rings"]
    if rings < 0:
        # The far level's box: bottom, side, roof edge, roof.
        return [(0.0, s["zb"]), (s["hw"], s["zb"]), (s["hws"], s["zs"]), (s["hwt"], s["zt"]), (0.0, s["zc"])]
    pts = [(0.0, s["zb"]), (s["hw"] - 0.05, s["zb"]), (s["hw"], s["zb"] + 0.06), (s["hw"], s["zbelt"])]
    if rings >= 2:
        # The door's crease under the windows.
        pts.append((s["hw"] - 0.005, (s["zbelt"] + s["zs"]) / 2))
    pts.append((s["hws"], s["zs"]))
    if rings >= 1:
        # The roof's (the fenders') rounded edge.
        pts.append(((s["hws"] + s["hwt"]) / 2 + 0.008, (s["zs"] + s["zt"]) / 2 + 0.008))
    pts.append((s["hwt"], s["zt"]))
    if rings >= 3:
        pts.append(((s["hwt"] + s["hwc"]) / 2, (s["zt"] + s["zc"]) / 2 + 0.006))
    pts.append((s["hwc"], s["zc"]))
    pts.append((0.0, s["zc"] + (0.004 if rings >= 1 else 0.0)))
    return pts


def ring_points(s, q):
    half = half_profile(s, q)
    right = [Vector((x, s["y"], z)) for x, z in half]
    left = [Vector((-x, s["y"], z)) for x, z in reversed(half[1:-1])]
    return right + left


def shell(q):
    """The body shell, its windows cut: (body faces, glass faces) as Geos."""
    rings = [ring_points(s, q) for s in stations(q)]
    g = tube(rings, TAN, wound=True)
    # Windows: the doors' (side view) and the windshield's two panes (front view).
    side = [
        [("side", [(0.56, 1.36), (0.15, 1.36), (0.15, 1.66), (0.56, 1.66)])],
        [("side", [(-0.36, 1.36), (-0.77, 1.36), (-0.77, 1.66), (-0.36, 1.66)])],
    ]
    front = [
        [("front", [(-1.00, 1.43), (-0.06, 1.43), (-0.06, 1.82), (-0.98, 1.82)])],
        [("front", [(0.06, 1.43), (1.00, 1.43), (0.98, 1.82), (0.06, 1.82)])],
    ]
    body, glass = Geo(), Geo()
    for pts, c in g.faces:
        n = normal(pts)
        centre = sum(pts, Vector()) / len(pts)
        windows = None
        if abs(n.x) > 0.8 and abs(centre.x) > 0.9 and -1.06 <= centre.y <= 0.76:
            windows, paint = side, GLASS_SIDE
        elif n.y > 0.6 and 0.74 <= centre.y <= 0.88 and centre.z > 1.4:
            windows, paint = front, GLASS_FRONT
        if windows is None:
            body.faces.append((pts, c))
            continue
        panes, rest = cut(pts, windows)
        for p in rest:
            if mklib.area(p) > 1e-6:
                body.face(p, TAN)
        for p in panes:
            if mklib.area(p) > 1e-6:
                glass.face(p, paint)
    return body, glass


# ---------------------------------------------------------------------------------------------
# Parts


def disc(c, r, n, axis, paint, centre_from):
    """A flat n-gon facing away from `centre_from`."""
    c = v3(c)
    pts = mklib.ring(c, r, r, n, axis=axis)
    g = Geo()
    g.face(pts, paint, centre_from)
    return g


def plate(x0, y0, x1, y1, z0, z1, t, paint, lean=0.0):
    """A plate standing from (x0, y0) to (x1, y1), `t` thick (to its left looking along it),
    its top `lean` back along y."""
    a, b = Vector((x0, y0, 0)), Vector((x1, y1, 0))
    d = (b - a).normalized()
    off = Vector((-d.y, d.x, 0)) * t
    lo = [a, b, b + off, a + off]
    return hexa([(p.x, p.y, z0) for p in lo] + [(p.x, p.y - lean, z1) for p in lo], paint)


def tyre(q):
    """A right-hand wheel round its hub (outer side +x): the tyre and the rim."""
    d = DETAIL[q]
    n = d["wheel_n"]
    g = Geo()
    # The tyre's profile (x, radius) from the inner bead round the tread to the outer one.
    prof = {
        7: [(-0.13, 0.25), (-0.16, 0.33), (-0.165, 0.41), (-0.14, 0.462), (0.14, 0.462), (0.165, 0.41), (0.16, 0.33), (0.13, 0.25)],
        6: [(-0.13, 0.25), (-0.16, 0.35), (-0.15, 0.45), (0.0, 0.468), (0.15, 0.45), (0.16, 0.35), (0.13, 0.25)],
        5: [(-0.13, 0.25), (-0.16, 0.38), (-0.14, 0.462), (0.14, 0.462), (0.16, 0.38), (0.13, 0.25)],
        3: [(-0.15, 0.27), (-0.15, 0.47), (0.15, 0.47), (0.15, 0.27)],
        2: [(-0.15, 0.47), (0.15, 0.47)],
    }[d["tyre"]]
    rings = []
    for k in range(n):
        a = 2 * math.pi * (k + 0.5) / n
        # Cross-country tread: every other lug stands proud.
        lug = 0.012 if d["tread"] and k % 2 else 0.0
        ring = []
        for i, (x, r) in enumerate(prof):
            tread = 0 < i < len(prof) - 1 and r > 0.44
            rr = r + (lug if tread else 0.0)
            ring.append(Vector((x, rr * math.cos(a), rr * math.sin(a))))
        rings.append(ring)
    m = len(prof)
    for k in range(n):
        a, b = rings[k], rings[(k + 1) % n]
        for i in range(m - 1):
            g.face([a[i], a[i + 1], b[i + 1], b[i]], RUBBER, Vector((a[i].x + b[i + 1].x, 0, 0)) * 0.5)
    if d["tyre"] == 2:
        # The far levels: the tyre's sides as discs.
        g.add(disc((0.15, 0, 0), 0.47, n, (1, 0, 0), RUBBER, (0, 0, 0)))
        g.add(disc((-0.15, 0, 0), 0.47, n, (1, 0, 0), RUBBER, (0, 0, 0)))
        return g
    if d["lugs"]:
        # Cross-country tread lugs, staggered either side of the tread's centre line.
        for k in range(d["lugs"]):
            a = 2 * math.pi * k / d["lugs"]
            for side in (-1, 1):
                a2 = a + (math.pi / d["lugs"] if side > 0 else 0.0)
                lug = block(0.0 if side > 0 else -0.135, 0.135 if side > 0 else 0.0, -0.035, 0.035, 0.455, 0.478, RUBBER)
                g.add(lug.transformed(lambda p, c=math.cos(a2), s=math.sin(a2): Vector((p.x, p.y * c - p.z * s, p.y * s + p.z * c))))
    rn = d["rim_n"]
    if rn:
        # The rim's face, a little in from the tyre's side, and its hub with the geared hub's
        # cap; a dished inner face.
        g.add(frustum((-0.12, 0, 0), (0.11, 0, 0), 0.255, 0.255, RIM, rn))
        g.add(frustum((0.11, 0, 0), (0.15, 0, 0), 0.11, 0.08, RIM, max(6, rn // 2)))
        if d["extras"] >= 0:
            # Wheel nuts round the hub.
            for k in range(8):
                a = 2 * math.pi * k / 8
                c = Vector((0.115, 0.165 * math.cos(a), 0.165 * math.sin(a)))
                g.add(block(c.x - 0.005, c.x + 0.02, c.y - 0.015, c.y + 0.015, c.z - 0.015, c.z + 0.015, STEEL))
        if d["extras"] >= 2:
            # The run-flat insert's ring seen between rim and tyre.
            g.add(frustum((0.112, 0, 0), (0.116, 0, 0), 0.24, 0.24, GUNMETAL, rn, caps=False))
    else:
        g.add(disc((0.15, 0, 0), 0.27, 6, (1, 0, 0), RIM, (0, 0, 0)))
    return g


def m2(q):
    """The M2 .50 cal heavy machine gun round its trunnion (bore along +y)."""
    d = DETAIL[q]
    n = d["gun_n"]
    g = Geo()
    if d["extras"] <= -2:
        g.add(block(-0.05, 0.05, -0.40, 0.15, -0.05, 0.06, GUNMETAL))
        g.add(block(-0.02, 0.02, 0.15, 1.10, -0.02, 0.02, GUNMETAL))
        return g
    # Receiver, back plate and spade grips, the barrel support and jacket, the barrel and the
    # flash hider.
    g.add(block(-0.07, 0.07, -0.45, 0.13, -0.06, 0.08, GUNMETAL))
    g.add(frustum((0, 0.13, 0.0), (0, 0.32, 0.0), 0.04, 0.04, GUNMETAL, n))
    g.add(frustum((0, 0.32, 0.0), (0, 1.06, 0.0), 0.02, 0.02, GUNMETAL, n))
    g.add(frustum((0, 1.06, 0.0), (0, 1.14, 0.0), 0.03, 0.03, GUNMETAL, n))
    if d["extras"] >= -1:
        for x in (-0.05, 0.05):
            g.add(block(x - 0.015, x + 0.015, -0.56, -0.45, -0.03, 0.05, STEEL))
        # The ammunition can on the left and the feed tray.
        g.add(block(-0.24, -0.08, -0.26, 0.05, -0.14, 0.06, OLIVE))
        g.add(block(-0.09, -0.06, -0.20, 0.00, 0.00, 0.06, STEEL))
    if d["extras"] >= 0:
        # The cradle under it, the rear sight's leaf, the cocking handle.
        g.add(block(-0.05, 0.05, -0.25, 0.10, -0.11, -0.06, STEEL))
        g.add(block(-0.012, 0.012, -0.30, -0.25, 0.08, 0.14, STEEL))
        g.add(block(0.07, 0.10, -0.20, -0.12, -0.01, 0.03, STEEL))
        g.add(block(-0.01, 0.01, 1.00, 1.03, 0.02, 0.06, STEEL))
    if d["extras"] >= 1:
        # The barrel's carrying handle.
        g.add(block(0.020, 0.032, 0.36, 0.42, -0.01, 0.10, STEEL))
        g.add(block(0.020, 0.032, 0.30, 0.48, 0.10, 0.12, STEEL))
    if d["extras"] >= 2:
        # The heat shield's cooling holes as rings on the jacket.
        for y in (0.17, 0.23, 0.29):
            g.add(frustum((0, y, 0.0), (0, y + 0.015, 0.0), 0.043, 0.043, STEEL, n, caps=False))
    return g


def turret(q):
    """The gunner protection kit round the ring (in the ring's frame): the ring, the front shield
    with the gun's slot, its wings, the side shields, the pedestal under the gun."""
    d = DETAIL[q]
    g, glass = Geo(), Geo()
    g.add(frustum((0, 0, 0.0), (0, 0, 0.07), RING_R, RING_R - 0.02, STEEL, d["ring_n"]))
    if d["extras"] <= -2:
        g.add(plate(-0.62, 0.52, 0.62, 0.52, 0.06, 0.60, 0.04, TAN, 0.08))
        g.add(plate(0.66, 0.30, 0.66, -0.30, 0.06, 0.48, 0.04, TAN))
        g.add(plate(-0.66, -0.30, -0.66, 0.30, 0.06, 0.48, 0.04, TAN))
        return g, glass
    lean = 0.08
    # The front shield round the gun's slot (x +-0.10, z 0.22..0.56: the gunner's sight line
    # through it, build_cockpit_humvee.py).
    g.add(plate(-0.36, 0.54, -0.10, 0.54, 0.06, 0.66, 0.035, TAN, lean))
    g.add(plate(0.10, 0.54, 0.36, 0.54, 0.06, 0.66, 0.035, TAN, lean))
    g.add(plate(-0.10, 0.54, 0.10, 0.54, 0.06, 0.22, 0.035, TAN, lean * 0.27))
    k = (0.56 - 0.06) / 0.60
    g.add(hexa([(-0.10, 0.54 - lean * k, 0.56), (0.10, 0.54 - lean * k, 0.56), (0.10, 0.575 - lean * k, 0.56),
                (-0.10, 0.575 - lean * k, 0.56), (-0.10, 0.54 - lean, 0.66), (0.10, 0.54 - lean, 0.66),
                (0.10, 0.575 - lean, 0.66), (-0.10, 0.575 - lean, 0.66)], TAN))
    # The wings, angled back, and the side shields.
    g.add(plate(-0.66, 0.30, -0.36, 0.54, 0.06, 0.62, 0.035, TAN, lean * 0.6))
    g.add(plate(0.36, 0.54, 0.66, 0.30, 0.06, 0.62, 0.035, TAN, lean * 0.6))
    g.add(plate(0.67, 0.30, 0.67, -0.32, 0.06, 0.50, 0.035, TAN))
    g.add(plate(-0.67, -0.32, -0.67, 0.30, 0.06, 0.50, 0.035, TAN))
    # The pedestal and the gun's mount.
    g.add(frustum((0, TRUNNION.y, 0.07), (0, TRUNNION.y, TRUNNION.z - 0.10), 0.05, 0.04, STEEL, d["cyl_n"]))
    g.add(block(-0.06, 0.06, TRUNNION.y - 0.06, TRUNNION.y + 0.06, TRUNNION.z - 0.12, TRUNNION.z - 0.08, STEEL))
    if d["extras"] >= 0:
        # The armoured windows in the wings (the O-GPK's), glass on both faces.
        for sx in (-1, 1):
            a = Vector((0.40 * sx, 0.51, 0))
            b = Vector((0.62 * sx, 0.33, 0))
            for k, (z0, z1) in enumerate(((0.30, 0.56),)):
                pts = [a + Vector((0, -lean * 0.6 * z0 / 0.56, z0)), b + Vector((0, -lean * 0.6 * z0 / 0.56, z0)),
                       b + Vector((0, -lean * 0.6, z1)), a + Vector((0, -lean * 0.6, z1))]
                out = Vector((sx * 0.6, 0.8, 0))
                outer = [p + out * 0.04 for p in pts]
                inner = [p - out * 0.004 for p in pts]
                glass.face(outer, GLASS_SIDE, Vector((0, 0, 0.4)))
                glass.face(inner, GLASS_SIDE, Vector((sx * 2.0, 2.0, 0.4)))
            # And either side of the gun's slot in the front shield.
            x0, x1 = sorted((0.136 * sx, 0.324 * sx))
            back = lambda z: 0.54 - lean * (z - 0.06) / 0.60  # noqa: E731
            pts = [(x0, back(0.30), 0.30), (x1, back(0.30), 0.30), (x1, back(0.54), 0.54), (x0, back(0.54), 0.54)]
            glass.face([Vector(p) + Vector((0, 0.04, 0)) for p in pts], GLASS_SIDE, Vector((0, 0, 0.4)))
            glass.face([Vector(p) - Vector((0, 0.004, 0)) for p in pts], GLASS_SIDE, Vector((0, 2.0, 0.4)))
        # The low rear plate behind the gunner's legs.
        g.add(plate(-0.45, -0.52, 0.45, -0.52, 0.06, 0.24, 0.03, TAN))
    if d["extras"] >= 1:
        # Ring bearing's bolts and the traverse lock; hooks on the shields' tops.
        g.add(frustum((0, 0, 0.07), (0, 0, 0.10), RING_R - 0.03, RING_R - 0.05, STEEL, d["ring_n"], caps=False))
        g.add(block(0.50, 0.58, -0.10, 0.06, 0.07, 0.15, STEEL))
        for x in (-0.55, 0.55):
            g.add(block(x - 0.03, x + 0.03, 0.40, 0.46, 0.62, 0.66, STEEL))
    if d["extras"] >= 2:
        # The gun's travel lock and the spent case chute.
        g.add(block(-0.03, 0.03, 0.62, 0.68, 0.07, 0.30, STEEL))
        g.add(block(0.04, 0.12, TRUNNION.y - 0.30, TRUNNION.y - 0.05, 0.10, TRUNNION.z - 0.12, STEEL))
    return g, glass


def underbody(q):
    """The frame, the engine's sump and the differentials, the A-arms out to the wheels."""
    e = DETAIL[q]["extras"]
    g = Geo()
    if e <= -2:
        g.add(block(-0.55, 0.55, -2.10, 2.15, 0.42, 0.62, UNDER))
        return g
    g.add(block(-0.45, -0.30, -2.25, 2.25, 0.44, 0.62, UNDER))
    g.add(block(0.30, 0.45, -2.25, 2.25, 0.44, 0.62, UNDER))
    if e >= -1:
        g.add(block(-0.30, 0.30, 0.95, 2.10, 0.55, 0.80, UNDER))
        g.add(block(-0.30, 0.30, -1.0, 0.95, 0.45, 0.58, UNDER))
    if e >= 0:
        n = DETAIL[q]["cyl_n"]
        for ya in (AXLE_Y, -AXLE_Y):
            g.add(frustum((0, ya - 0.15, 0.47), (0, ya + 0.15, 0.47), 0.13, 0.13, UNDER, n))
            for sx in (-1, 1):
                # Upper and lower A-arms and the half shaft.
                g.add(block(sx * 0.15 if sx > 0 else -0.78, 0.78 if sx > 0 else -0.15, ya - 0.10, ya + 0.10, 0.36, 0.40, UNDER))
                g.add(block(sx * 0.20 if sx > 0 else -0.74, 0.74 if sx > 0 else -0.20, ya - 0.06, ya + 0.06, 0.62, 0.66, UNDER))
                g.add(frustum((sx * 0.12, ya, 0.47), (sx * 0.78, ya, 0.47), 0.035, 0.035, STEEL, max(4, n // 2)))
                # The coil spring over the shock.
                g.add(frustum((sx * 0.55, ya - 0.18, 0.42), (sx * 0.55, ya - 0.18, 0.80), 0.07, 0.07, STEEL, max(5, n // 2)))
    if e >= 1:
        # The exhaust pipe on the right and the fuel tank.
        g.add(frustum((0.55, 0.9, 0.42), (0.55, -2.1, 0.42), 0.04, 0.04, STEEL, 6))
        g.add(block(0.10, 0.85, -2.10, -1.30, 0.52, 0.78, UNDER))
    return g


def front_end(q):
    """Grille, lights, bumper and tow fittings on the front; the hood's louvres and the cowl."""
    e = DETAIL[q]["extras"]
    n = DETAIL[q]["cyl_n"]
    g = Geo()
    y = 2.30
    if e <= -2:
        g.add(block(-0.95, 0.95, 2.30, 2.40, 0.56, 0.76, STEEL))
        return g
    # The bumper across the front, its shackles.
    g.add(block(-1.00, 1.00, 2.30, 2.42, 0.56, 0.78, TAN_DARK))
    # Seven grille slots and the two headlights in their bezels.
    slots = 7 if e >= 0 else 3
    for k in range(slots):
        x = -0.36 + 0.72 * (k + 0.5) / slots
        w = 0.72 / slots * 0.30
        g.face([(x - w, y + 0.003, 0.86), (x + w, y + 0.003, 0.86), (x + w, y + 0.003, 1.07), (x - w, y + 0.003, 1.07)],
               DARK, (x, 0, 0.96))
    for sx in (-1, 1):
        c = (sx * 0.55, y, 0.97)
        g.add(frustum(c, (c[0], y + 0.04, c[2]), 0.11, 0.10, TAN_DARK, n))
        g.add(disc((c[0], y + 0.043, c[2]), 0.085, n, (0, 1, 0), LAMP, (c[0], 0, c[2])))
    if e >= 0:
        # Turn and blackout lights by the headlights, the shackles.
        for sx in (-1, 1):
            g.add(block(sx * 0.82 - 0.06, sx * 0.82 + 0.06, y, y + 0.03, 0.92, 0.99, AMBER))
            g.add(block(sx * 0.55 - 0.05, sx * 0.55 + 0.05, 2.42, 2.48, 0.60, 0.72, STEEL))
        # The hood's louvred vent before the windshield.
        for k in range(8 if e < 2 else 12):
            t = (k + 0.5) / (8 if e < 2 else 12)
            yy = 2.05 - t * 0.70
            z = 1.20 + (2.22 - yy) / 1.30 * 0.17 + 0.004
            g.face([(-0.34, yy - 0.018, z), (0.34, yy - 0.018, z), (0.34, yy + 0.018, z), (-0.34, yy + 0.018, z)], DARK,
                   (0, yy, 0))
    if e >= 1:
        # The hood's latches and the brush guard's uprights and bar.
        for sx in (-1, 1):
            g.add(block(sx * 0.98 - 0.03, sx * 0.98 + 0.03, 1.80, 1.90, 1.12, 1.20, STEEL))
            g.add(frustum((sx * 0.70, 2.45, 0.62), (sx * 0.70, 2.45, 1.10), 0.03, 0.03, STEEL, 6))
        g.add(frustum((-0.75, 2.45, 1.10), (0.75, 2.45, 1.10), 0.03, 0.03, STEEL, 6))
    if e >= 2:
        g.add(frustum((-0.75, 2.45, 0.86), (0.75, 2.45, 0.86), 0.025, 0.025, STEEL, 6))
        # The winch drum behind the bumper.
        g.add(frustum((-0.25, 2.36, 0.70), (0.25, 2.36, 0.70), 0.07, 0.07, STEEL, 8))
    return g


def rear_end(q):
    e = DETAIL[q]["extras"]
    g = Geo()
    if e <= -2:
        return g
    y = -2.32
    g.add(block(-1.00, 1.00, y - 0.10, y, 0.56, 0.78, TAN_DARK))
    for sx in (-1, 1):
        g.add(block(sx * 0.82 - 0.07, sx * 0.82 + 0.07, y - 0.012, y, 0.98, 1.10, RED))
    if e >= 0:
        # The pintle hook, the tailgate's hinges and the step.
        g.add(block(-0.08, 0.08, y - 0.24, y - 0.10, 0.60, 0.72, STEEL))
        g.add(block(-0.25, 0.25, y - 0.02, y, 1.30, 1.36, STEEL))
    if e >= 1:
        # Two jerry cans in their racks on the rear deck.
        for sx in (-1, 1):
            g.add(block(sx * 0.60 - 0.09, sx * 0.60 + 0.09, -2.10, -1.75, 1.55, 1.82, OLIVE))
    if e >= 2:
        g.add(block(-0.32, 0.32, -1.80, -1.40, 1.66, 1.92, OLIVE))
    return g


def sides(q):
    """Mirrors, the air intake by the windshield, door handles, antennas' bases."""
    e = DETAIL[q]["extras"]
    n = DETAIL[q]["cyl_n"]
    g = Geo()
    if e <= -2:
        return g
    for sx in (-1, 1):
        # The mirror on its arm off the windshield's frame.
        g.add(block(sx * 1.09 if sx > 0 else -1.26, 1.26 if sx > 0 else -1.09, 0.80, 0.84, 1.40, 1.43, STEEL))
        g.add(block(sx * 1.22 - 0.03, sx * 1.22 + 0.03, 0.78, 0.86, 1.40, 1.70, STEEL))
        if e >= 0:
            g.face([(sx * 1.22, 0.86, 1.43), (sx * 1.22, 0.86, 1.67), (sx * 1.22 + sx * 0.0, 0.86, 1.67)][:2] + [(sx * 1.21, 0.861, 1.67)], STEEL)
    # The engine's air intake up the right of the windshield.
    g.add(frustum((0.93, 0.90, 1.28), (0.93, 0.90, 1.90), 0.065, 0.065, TAN_DARK, n))
    g.add(block(0.86, 1.00, 0.84, 0.98, 1.90, 1.96, TAN_DARK))
    if e >= 0:
        # The louvred strip on the rear quarters over the rear wheels (as on the photographs),
        # the mud flaps behind the wheels.
        for sx in (-1, 1):
            x = sx * 1.083
            for k in range(6 if e < 1 else 8):
                y0 = -1.25 - k * 0.11
                g.face([(x, y0, 1.37), (x, y0 - 0.07, 1.37), (x, y0 - 0.07, 1.43), (x, y0, 1.43)], DARK, (0, y0, 1.40))
            for ya in (-AXLE_Y,):
                g.add(block(sx * TRACK_X - 0.16, sx * TRACK_X + 0.16, ya - 0.52, ya - 0.50, 0.12, 0.62, RUBBER))
        # Door handles, the antennas' bases on the rear deck's corners.
        for sx in (-1, 1):
            for yy in (0.12, -0.80):
                g.add(block(sx * 1.09 if sx > 0 else -1.115, 1.115 if sx > 0 else -1.09, yy - 0.08, yy, 1.18, 1.22, STEEL))
            g.add(frustum((sx * 0.90, -2.05, 1.52), (sx * 0.90, -2.05, 1.62), 0.05, 0.04, STEEL, max(5, n // 2)))
    if e >= 1:
        # The door hinges.
        for sx in (-1, 1):
            for yy in (0.72, -0.14):
                for z in (0.80, 1.60):
                    g.add(block(sx * 1.09 if sx > 0 else -1.11, 1.11 if sx > 0 else -1.09, yy - 0.05, yy, z, z + 0.08, STEEL))
    if e >= 2:
        # Lifting eyes on the hood and the roof.
        for sx in (-1, 1):
            g.add(frustum((sx * 0.70, 1.85, 1.24), (sx * 0.70, 1.85, 1.30), 0.04, 0.04, STEEL, 6))
            g.add(frustum((sx * 0.85, -0.95, 1.89), (sx * 0.85, -0.95, 1.95), 0.04, 0.04, STEEL, 6))
    return g


def frames(q):
    """The armoured windows' frames standing proud of the doors, the windshield's centre post and
    frame, the doors' armour plates under the windows."""
    e = DETAIL[q]["extras"]
    g = Geo()
    if e <= -1:
        return g
    w, t = 0.045, 0.025
    for sx in (-1, 1):
        x0 = sx * 1.09
        x1 = sx * (1.09 + t)
        xa, xb = min(x0, x1), max(x0, x1)
        for y0, y1 in ((0.56, 0.15), (-0.36, -0.77)):
            g.add(block(xa, xb, y1 - w, y0 + w, 1.36 - w, 1.36, TAN_DARK))
            g.add(block(xa, xb, y1 - w, y0 + w, 1.66, 1.66 + w, TAN_DARK))
            g.add(block(xa, xb, y0, y0 + w, 1.36, 1.66, TAN_DARK))
            g.add(block(xa, xb, y1 - w, y1, 1.36, 1.66, TAN_DARK))
        if e >= 1:
            # The doors' armour plates, a little proud, under the windows.
            xc = sx * (1.09 + 0.012)
            xa2, xb2 = min(x0, xc), max(x0, xc)
            for y0, y1 in ((0.70, -0.10), (-0.17, -1.03)):
                g.add(block(xa2, xb2, y1, y0, 0.66, 1.26, TAN))
    # The windshield's centre post and its frame's foot, leaning back with the glass.
    def post(x0, x1, z0, z1):
        ya = lambda z: 0.86 - (z - 1.38) / (1.89 - 1.38) * 0.10  # noqa: E731
        return hexa([(x0, ya(z0), z0), (x1, ya(z0), z0), (x1, ya(z0) + 0.03, z0), (x0, ya(z0) + 0.03, z0),
                     (x0, ya(z1), z1), (x1, ya(z1), z1), (x1, ya(z1) + 0.03, z1), (x0, ya(z1) + 0.03, z1)], TAN_DARK)
    g.add(post(-0.06, 0.06, 1.39, 1.86))
    if e >= 1:
        g.add(post(-1.02, 1.02, 1.39, 1.43))
        g.add(post(-1.02, 1.02, 1.82, 1.86))
    if e >= 2:
        for sx in (-1, 1):
            g.add(post(sx * 1.06 - 0.04, sx * 1.06 + 0.04, 1.39, 1.86))
    return g


def interior(q):
    """The cab as seen through the glass from outside, kept simple: the interior seen from the
    seats is the cockpit models' (tools/models/build_cockpit_humvee.py), and the game leaves
    this out of the driver's view (src/aircraft.rs `HUMVEE` cut)."""
    e = DETAIL[q]["extras"]
    g = Geo()
    if e <= -1:
        return g
    # Floor, the dashboard, the transmission tunnel between the seats.
    g.face([(-1.05, 0.76, 0.56), (1.05, 0.76, 0.56), (1.05, -1.05, 0.56), (-1.05, -1.05, 0.56)], INTERIOR, (0, 0, 0))
    g.add(block(-1.05, 1.05, 0.58, 0.80, 1.02, 1.30, INTERIOR, 0.0, 0.05))
    g.add(block(-0.24, 0.24, -1.00, 0.58, 0.56, 0.98, INTERIOR))
    # Four seats: cushion and back, with headrests.
    for sx in (-1, 1):
        for yy in (0.05, -0.82):
            g.add(block(sx * 0.48 - 0.24, sx * 0.48 + 0.24, yy - 0.22, yy + 0.26, 0.56, 0.86, SEAT))
            g.add(block(sx * 0.48 - 0.24, sx * 0.48 + 0.24, yy - 0.30, yy - 0.20, 0.86, 1.48, SEAT, 0.0, 0.0))
            if e >= 1:
                g.add(block(sx * 0.48 - 0.12, sx * 0.48 + 0.12, yy - 0.30, yy - 0.22, 1.48, 1.64, SEAT))
    # The gunner on his platform under the ring: a dark shape seen through the glass.
    g.add(block(-0.22, 0.22, RING.y - 0.18, RING.y + 0.18, 0.56, 1.10, DARK_FILL))
    return g


def lines(q):
    """Door, hood and tailgate seams (loose edges in the game's model)."""
    g = Geo()
    if DETAIL[q]["extras"] <= -1:
        return g
    for sx in (-1, 1):
        x = sx * 1.095
        for y0, y1 in ((0.74, -0.12), (-0.14, -1.06)):
            pts = [(x, y0, 0.60), (x, y0, 1.80), (x, y1, 1.80), (x, y1, 0.70)]
            for a, b in zip(pts, pts[1:]):
                g.line(a, b, SEAM)
    # The hood's seam round its raised panel and the tailgate's outline.
    for sx in (-1, 1):
        g.line((sx * 0.62, 2.29, 1.175), (sx * 0.62, 0.90, 1.375), SEAM)
    g.line((-0.85, -2.325, 0.85), (0.85, -2.325, 0.85), SEAM)
    g.line((-0.85, -2.325, 1.38), (0.85, -2.325, 1.38), SEAM)
    return g


def antennas(q):
    """The two whip antennas (lines, in metres)."""
    g = Geo()
    for sx in (-1, 1):
        g.line((sx * 0.90, -2.05, 1.62), (sx * 0.90, -2.25, 3.40), STEEL.hi)
    return g


# ---------------------------------------------------------------------------------------------
# Assembly


WHEELS = [(TRACK_X, AXLE_Y), (-TRACK_X, AXLE_Y), (TRACK_X, -AXLE_Y), (-TRACK_X, -AXLE_Y)]


def build(q):
    """The vehicle at detail `q`: its hull (body, glass, fittings, interior) and lines, and its
    parts in their own frames: the turret (ring frame), the gun (trunnion frame), the wheels
    (hub frames)."""
    body, glass = shell(q)
    hull = Geo().add(body).add(glass)
    for part in (underbody(q), front_end(q), rear_end(q), sides(q), frames(q), interior(q)):
        hull.add(part)
    seams = lines(q).add(antennas(q))
    tur, tur_glass = turret(q)
    tur.add(tur_glass)
    gun = m2(q)
    right = tyre(q)
    left = right.mirrored()
    wheels = [right if x > 0 else left for x, _ in WHEELS]
    return hull, seams, tur, gun, wheels


def triangles(g):
    return sum(len(p) - 2 for p, _ in g.faces)


def count(q):
    hull, _, tur, gun, wheels = build(q)
    return triangles(hull) + triangles(tur) + triangles(gun) + sum(triangles(w) for w in wheels)


def merged(q):
    """The whole vehicle as one Geo in metres (the turret ahead, the gun level)."""
    hull, _, tur, gun, wheels = build(q)
    g = Geo().add(hull)
    g.add(tur.transformed(lambda p: p + RING))
    g.add(gun.transformed(lambda p: p + RING + TRUNNION))
    for (x, y), w in zip(WHEELS, wheels):
        g.add(w.transformed(lambda p, x=x, y=y: p + Vector((x, y, WHEEL_Z))))
    return g


# ---------------------------------------------------------------------------------------------
# Blender


def clear():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for m in list(bpy.data.meshes):
        bpy.data.meshes.remove(m)


def empty(name, parent=None, loc=(0, 0, 0), coll=None):
    ob = bpy.data.objects.new(name, None)
    (coll or bpy.context.scene.collection).objects.link(ob)
    ob.parent = parent
    ob.location = loc
    return ob


def mesh_obj(name, g, parent=None, loc=(0, 0, 0), coll=None):
    ob = bpy.data.objects.new(name, mklib.faces_mesh(name, g))
    (coll or bpy.context.scene.collection).objects.link(ob)
    ob.parent = parent
    ob.location = loc
    return ob


def lines_obj(name, g, parent):
    for c, segs in sorted(g.lines.items()):
        ln = "%s_lines_pal_%03d" % (name, c)
        lo = bpy.data.objects.new(ln, mklib.lines_mesh(ln, segs, c))
        bpy.context.scene.collection.objects.link(lo)
        lo.parent = parent


def radius(*geos):
    pts = [p for g in geos for f, _ in g.faces for p in f]
    return int(math.ceil(max(p.length for p in pts)))


def level(root, k, q):
    """Detail level `k` of the game's model from detail `q`, in model units."""
    hull, seams, tur, gun, wheels = build(q)
    s = lambda g: g.scaled(K)  # noqa: E731
    name = "%s_lod%d" % (NAME, k)
    lod = mesh_obj(name, s(hull), root)
    lod["max_dist"] = LOD_DISTS[k]
    lod["radius"] = radius(s(merged(q)))
    lines_obj(name, s(seams), lod)
    t = mesh_obj(name + "_part1", s(tur), lod, tuple(RING * K))
    t["state_slot"] = TURRET_SLOT
    t["axis"] = 0
    gp = mesh_obj(name + "_part1_part2", s(gun), t, tuple(TRUNNION * K))
    gp["state_slot"] = GUN_SLOT
    gp["axis"] = 1
    for i, ((x, y), w) in enumerate(zip(WHEELS, wheels)):
        loc = tuple(Vector((x, y, WHEEL_Z)) * K)
        if k == 0:
            wp = mesh_obj("%s_part%d" % (name, 3 + i), s(w), lod, loc)
            wp["state_slot"] = WHEEL_SLOT
            wp["axis"] = 1
        else:
            mesh_obj("%s_wheel%d" % (name, i + 1), s(w), lod, loc)


def game_model():
    root = empty(NAME)
    # Size class 1, a target, an aircraft-family object.
    root["attr"] = 0x91
    root["lod_dists"] = LOD_DISTS
    level(root, 0, 2)
    level(root, 1, -1)
    level(root, 2, -2)


def variants(path):
    """The game's near mesh in metres, one object."""
    for q, budget, x in ((2, 10000, 0.0),):
        coll = bpy.data.collections.new("HMMWV_M1151_%d" % budget)
        bpy.context.scene.collection.children.link(coll)
        g = merged(q)
        ob = mesh_obj("HMMWV_M1151_%d" % budget, g, None, (x, 0, 0), coll)
        ob["triangles"] = triangles(g)
        ob["faces"] = len(g.faces)
        print("HMMWV_M1151_%d: %d triangles, %d faces" % (budget, triangles(g), len(g.faces)))
    bpy.ops.wm.save_as_mainfile(filepath=path, compress=True)


def main():
    args = sys.argv[sys.argv.index("--") + 1:]
    mklib.load_palette(os.path.join(ROOT, "assets", "palettes", "tod_central_europe.ron"))
    for q in (2, -1, -2):
        print("detail %d: %d triangles" % (q, count(q)))
    if "--count" in args:
        return
    out = args[0]
    if "--variants" in args:
        clear()
        variants(args[args.index("--variants") + 1])
    clear()
    for c in list(bpy.data.collections):
        bpy.data.collections.remove(c)
    game_model()
    bpy.ops.export_scene.gltf(
        filepath=out, export_format="GLB", export_extras=True, export_yup=True, export_texcoords=False,
        export_normals=False, export_materials="EXPORT", use_visible=False, export_animations=False,
        use_mesh_edges=True, use_mesh_vertices=True,
    )


main()
