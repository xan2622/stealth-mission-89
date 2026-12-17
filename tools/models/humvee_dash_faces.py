"""Draws the HMMWV M1151's dashboard faces (the gauges' dials, the placards, the switch
plates, the Blue Force Tracker's screen) for its driver's seat model:

    python tools/models/humvee_dash_faces.py assets-src/textures/humvee

then tools/models/build_cockpit_humvee.py, which maps them on the dashboard. After the M1151's
operator's manual (TM 9-2320-387-10, 2-2: the driver's compartment) and photographs of the
instrument panel: the 0-60 mph speedometer with its km/h scale and its cross country and
overspeed bands, the fuel, coolant temperature, oil pressure and battery gauges round it, the
ENG STOP / RUN / START rotary switch's plate, the red warning placards.

Each dial is drawn with its scale as the game turns its needle (src/cockpit3d/vehicle.rs): the
speedometer's 0..60 mph over 240 degrees, the small gauges' over 90, the middle of each scale
straight up.
"""

import math
import os
import random
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, "..", "..", "assets-src", "fonts", "barlow")
BOLD = os.path.join(FONTS, "BarlowSemiCondensed-SemiBold.ttf")
MEDIUM = os.path.join(FONTS, "BarlowSemiCondensed-Medium.ttf")

WHITE = (236, 236, 228)
BLACK = (14, 14, 14)
RED = (190, 30, 26)
YELLOW = (226, 186, 32)
GREEN = (52, 150, 70)
AMBER = (232, 150, 30)

# The speedometer's and the small gauges' sweeps (degrees, the middle up).
SPEED_SWEEP = 240.0
SMALL_SWEEP = 90.0


def font(size, bold=True):
    return ImageFont.truetype(BOLD if bold else MEDIUM, size)


def text(d, xy, s, size, fill=WHITE, bold=True, anchor="mm"):
    d.text(xy, s, font=font(size, bold), fill=fill, anchor=anchor)


def polar(c, r, deg):
    """A point `r` from `c` at `deg` clockwise from up."""
    a = math.radians(deg)
    return (c[0] + r * math.sin(a), c[1] - r * math.cos(a))


def tick(d, c, r0, r1, deg, width, fill=WHITE):
    d.line([polar(c, r0, deg), polar(c, r1, deg)], fill=fill, width=width)


def band(d, c, r0, r1, deg0, deg1, fill):
    """A coloured band of the scale from `deg0` to `deg1` (clockwise from up)."""
    n = max(int(abs(deg1 - deg0) / 2) + 1, 2)
    arc = [deg0 + (deg1 - deg0) * k / (n - 1) for k in range(n)]
    d.polygon([polar(c, r1, a) for a in arc] + [polar(c, r0, a) for a in reversed(arc)], fill=fill)


def dial(size=512):
    im = Image.new("RGB", (size, size), (30, 30, 28))
    d = ImageDraw.Draw(im)
    c = (size / 2, size / 2)
    r = size / 2 - 4
    d.ellipse([c[0] - r, c[1] - r, c[0] + r, c[1] + r], fill=BLACK)
    return im, d, c, r


def speedometer(path):
    im, d, c, r = dial()
    deg = lambda mph: (mph / 60.0 - 0.5) * SPEED_SWEEP  # noqa: E731
    # The cross country band (yellow, up to 40 mph off the road with a trailer) and the
    # overspeed one (red, past 55).
    band(d, c, r * 0.74, r * 0.84, deg(25), deg(40), YELLOW)
    band(d, c, r * 0.74, r * 0.84, deg(55), deg(60), RED)
    for mph in range(0, 61):
        if mph % 10 == 0:
            tick(d, c, r * 0.80, r * 0.97, deg(mph), 9)
            text(d, polar(c, r * 0.62, deg(mph)), str(mph), 54)
        elif mph % 5 == 0:
            tick(d, c, r * 0.84, r * 0.97, deg(mph), 6)
        else:
            tick(d, c, r * 0.90, r * 0.97, deg(mph), 3)
    # The km/h scale inside, in red, every 20 km/h.
    for kmh in range(0, 97, 10):
        a = deg(kmh / 1.609)
        tick(d, c, r * 0.40, r * 0.47, a, 3, RED)
        if kmh % 20 == 0:
            text(d, polar(c, r * 0.32, a), str(kmh), 24, RED)
    text(d, (c[0], c[1] + r * 0.44), "MPH", 40)
    text(d, (c[0], c[1] - r * 0.17), "km/h", 22, RED)
    # The odometer's window.
    w, h = r * 0.52, r * 0.13
    y = c[1] + r * 0.66
    d.rectangle([c[0] - w / 2, y - h / 2, c[0] + w / 2, y + h / 2], fill=(4, 4, 4), outline=(90, 90, 90), width=2)
    text(d, (c[0], y), "0 1 6 9 6", 30)
    im.save(path)


def small(path, label, marks, sub=None, bands=()):
    """A small gauge: `marks` (fraction of the scale 0..1, legend or None) over 90 degrees,
    `bands` (from, to, colour) of the scale."""
    im, d, c, r = dial(256)
    deg = lambda f: (f - 0.5) * SMALL_SWEEP  # noqa: E731
    # The needle's pivot is low on the face: the scale arcs over it.
    pc = (c[0], c[1] + r * 0.40)
    rr = r * 1.15
    for f0, f1, col in bands:
        band(d, pc, rr * 0.80, rr * 0.92, deg(f0), deg(f1), col)
    for f, legend in marks:
        tick(d, pc, rr * 0.78, rr * 0.95, deg(f), 6 if legend else 3)
        if legend:
            text(d, polar(pc, rr * 0.62, deg(f)), legend, 30)
    text(d, (c[0], c[1] + r * 0.02), label, 30)
    if sub:
        text(d, (c[0], c[1] + r * 0.72), sub, 22, bold=False)
    d.ellipse([pc[0] - 14, pc[1] - 14, pc[0] + 14, pc[1] + 14], fill=(60, 60, 60))
    im.save(path)


def plate(path, size, lines, fill=BLACK, ink=WHITE, border=None):
    """A placard: `lines` of (text, size, bold), centred one under the other."""
    im = Image.new("RGB", size, fill)
    d = ImageDraw.Draw(im)
    total = sum(s for _, s, _ in lines) * 1.18
    y = (size[1] - total) / 2
    for s, px, bold in lines:
        y += px * 0.59
        text(d, (size[0] / 2, y), s, px, ink, bold)
        y += px * 0.59
    if border:
        d.rectangle([3, 3, size[0] - 4, size[1] - 4], outline=border, width=4)
    im.save(path)


def rotary(path):
    """The rotary switch's plate: ENG STOP, RUN and START round the knob."""
    im = Image.new("RGB", (320, 300), BLACK)
    d = ImageDraw.Draw(im)
    d.rectangle([4, 4, 315, 295], outline=WHITE, width=4)
    text(d, (68, 60), "ENG", 34)
    text(d, (68, 96), "STOP", 34)
    text(d, (160, 46), "RUN", 34)
    text(d, (256, 78), "START", 34)
    c = (160, 210)
    d.arc([c[0] - 110, c[1] - 110, c[0] + 110, c[1] + 110], 215, 325, fill=WHITE, width=5)
    for deg in (-55, 0, 55):
        tick(d, c, 100, 122, deg, 6)
    im.save(path)


def hvac(path):
    """The M1151's heater and air conditioner strip: AIR, TEMP and FAN with their marks."""
    im = Image.new("RGB", (160, 420), BLACK)
    d = ImageDraw.Draw(im)
    d.rectangle([3, 3, 156, 416], outline=(120, 120, 120), width=3)
    for y, label, marks in ((70, "AIR", ("RECIRC", "FRESH")), (205, "TEMP", ("COLD", "HOT")), (340, "FAN", ("OFF", "HI"))):
        text(d, (80, y - 44), label, 30)
        text(d, (40, y + 50), marks[0], 16, bold=False)
        text(d, (120, y + 50), marks[1], 16, bold=False)
        d.arc([50, y - 30, 110, y + 30], 150, 30, fill=WHITE, width=3)
    im.save(path)


def gate(path, legends, size=(120, 360)):
    """A lever's gate plate: its positions from front to back."""
    im = Image.new("RGB", size, (24, 24, 22))
    d = ImageDraw.Draw(im)
    d.rectangle([size[0] / 2 - 10, 20, size[0] / 2 + 10, size[1] - 20], fill=(6, 6, 6))
    step = (size[1] - 60) / max(len(legends) - 1, 1)
    for k, s in enumerate(legends):
        text(d, (size[0] * 0.2, 30 + k * step), s, 26)
    im.save(path)


def bft(path):
    """The Blue Force Tracker's screen (FBCB2 / JBC-P): a map with the roads, the grid, the
    friendly units in blue and the reported enemy in red, the menu bar."""
    w, h = 640, 480
    im = Image.new("RGB", (w, h), (196, 186, 150))
    d = ImageDraw.Draw(im)
    rnd = random.Random(1151)
    # Terrain shading and contour lines.
    for k in range(9):
        x, y, rr = rnd.randrange(w), rnd.randrange(h), rnd.randrange(60, 200)
        for s in range(0, rr, 18):
            d.ellipse([x - rr + s, y - (rr - s) * 0.7, x + rr - s, y + (rr - s) * 0.7], outline=(170, 150, 110), width=1)
    # Grid.
    for x in range(0, w, 80):
        d.line([(x, 30), (x, h)], fill=(120, 120, 140), width=1)
    for y in range(30, h, 80):
        d.line([(0, y), (w, y)], fill=(120, 120, 140), width=1)
    # Roads and a river.
    d.line([(0, 330), (180, 300), (330, 260), (470, 270), (640, 210)], fill=(60, 60, 60), width=6)
    d.line([(250, 480), (290, 360), (330, 260), (360, 120), (420, 30)], fill=(90, 70, 40), width=4)
    d.line([(0, 140), (120, 170), (220, 150), (300, 190), (640, 120)], fill=(70, 110, 190), width=7)
    # Friendly units (blue rectangles), the own vehicle in the middle, the enemy (red diamonds).
    for x, y in ((330, 262), (300, 300), (410, 250), (360, 330)):
        d.rectangle([x - 14, y - 9, x + 14, y + 9], fill=(60, 120, 230), outline=BLACK, width=2)
    d.polygon([(330, 240), (342, 266), (318, 266)], fill=(250, 250, 60), outline=BLACK)
    for x, y in ((520, 160), (560, 190), (210, 90)):
        d.polygon([(x, y - 14), (x + 14, y), (x, y + 14), (x - 14, y)], fill=(220, 40, 40), outline=BLACK)
    # Menu bar.
    d.rectangle([0, 0, w, 30], fill=(30, 40, 60))
    for k, s in enumerate(("MAP", "MSG", "SA", "NAV", "ALERTS", "JBC-P")):
        text(d, (50 + k * 100, 15), s, 18)
    d.rectangle([0, h - 26, w, h], fill=(30, 40, 60))
    text(d, (w / 2, h - 13), "38S MB 4512 8803   GRID   ELEV 312 m   DTG 151230Z", 16, bold=False)
    im.save(path)


def main():
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    p = lambda name: os.path.join(out, name)  # noqa: E731
    speedometer(p("speed.png"))
    small(p("fuel.png"), "FUEL", [(0.0, "E"), (0.25, None), (0.5, "1/2"), (0.75, None), (1.0, "F")], "LEVEL", [(0.0, 0.12, RED)])
    small(p("temp.png"), "TEMP", [(0.0, "100"), (0.33, None), (0.6, "200"), (1.0, "250")], "°F", [(0.85, 1.0, RED)])
    small(p("oil.png"), "OIL", [(0.0, "0"), (0.25, None), (0.5, "40"), (0.75, None), (1.0, "80")], "PSI", [(0.0, 0.08, RED)])
    small(p("volt.png"), "VOLTS", [(0.0, "18"), (0.43, "24"), (0.71, "28"), (1.0, "32")], None, [(0.0, 0.25, RED), (0.57, 0.86, GREEN)])
    rotary(p("rotary.png"))
    hvac(p("hvac.png"))
    plate(p("warn_throttle.png"), (420, 150), [("WARNING", 34, True), ("DO NOT USE HAND THROTTLE AS AN", 17, False), ("AUTOMATIC SPEED OR CRUISE CONTROL.", 17, False), ("THROTTLE WILL NOT DISENGAGE", 17, False), ("WHEN BRAKE IS APPLIED", 17, False)], RED, WHITE)
    plate(p("warn_park.png"), (360, 140), [("WARNING", 32, True), ("PLACE TRANSMISSION IN PARK", 17, False), ("AND SET PARKING BRAKE BEFORE", 17, False), ("LEAVING VEHICLE", 17, False)], RED, WHITE)
    plate(p("steering_lock.png"), (300, 90), [("STEERING WHEEL LOCKING", 20, True), ("DEVICE LOCATED UNDER", 20, True), ("INSTRUMENT PANEL", 20, True)], BLACK, WHITE, WHITE)
    plate(p("data_plate.png"), (300, 180), [("TRUCK, UTILITY", 22, True), ("ARMAMENT CARRIER, ARMORED", 18, False), ("M1151A1  4X4", 26, True), ("AM GENERAL", 18, False), ("GVW 12,100 LB", 18, False)], (170, 170, 160), BLACK, BLACK)
    plate(p("lamp_wait.png"), (96, 96), [("WAIT", 30, True)], AMBER, BLACK)
    plate(p("lamp_brake.png"), (96, 96), [("BRAKE", 26, True)], RED, WHITE)
    gate(p("shift_gate.png"), ["P", "R", "N", "D", "2", "1"])
    gate(p("transfer_gate.png"), ["H/L", "H", "N", "L"], (140, 300))
    bft(p("bft.png"))


if __name__ == "__main__":
    main()
