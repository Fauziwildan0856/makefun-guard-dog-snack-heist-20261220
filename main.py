#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Room Service for the Raccoon.

Wordless flat-vector comedy illustration rendered with the Python standard
library only: a supersampled pixel buffer, hand-written shape rasterizers
(rectangles, ellipses, rotated ellipses, polygons, thick capsules, arcs)
and a hand-written PNG encoder (struct + zlib). No third-party packages,
and deliberately no lettering anywhere in the picture.

Scene (one frame, readable at thumbnail size): a big golden guard dog in a
plain orange vest stands proudly on its hind legs beside a kitchen counter,
beaming with closed happy eyes and tongue out, tail wagging, lifting the
glass cookie-jar lid high like a fancy waiter presenting a dish. Inside the
open jar sits a tiny raccoon, cheeks stuffed round with cookies, both paws
clutching yet another cookie, a loot sack overflowing beside it.
"""

import math
import os
import struct
import zlib

SIZE = 1024          # final image is SIZE x SIZE
SS = 2               # supersampling factor for smooth edges
W = SIZE * SS
H = SIZE * SS

# ---------------------------------------------------------------- palette
CREAM_BG = (248, 238, 219)
HALO = (252, 226, 176)
INK = (46, 34, 24)           # warm near-black outline
DOG = (240, 176, 84)         # golden coat
DOG_DARK = (205, 138, 52)    # ears / tail shading
DOG_CREAM = (253, 236, 205)  # muzzle / belly / paws
VEST = (244, 110, 36)        # guard vest orange
VEST_DARK = (214, 84, 22)
SILVER = (216, 222, 230)     # reflective stripe, no lettering
PINK = (244, 143, 160)       # tongue / heart
PINK_DARK = (224, 104, 128)
COUNTER_TOP = (176, 122, 78)
COUNTER = (140, 92, 58)
CABINET = (168, 196, 188)    # soft sage kitchen cabinets
CABINET_DARK = (132, 164, 156)
GLASS = (205, 232, 240)
GLASS_DEEP = (164, 208, 224)
COOKIE = (206, 144, 78)
COOKIE_DARK = (150, 94, 44)
CHOC = (96, 58, 34)
CHEESE = (250, 196, 64)
CHEESE_DARK = (232, 164, 36)
RACCOON = (138, 144, 156)
RACCOON_DARK = (84, 90, 104)
RACCOON_CREAM = (238, 240, 244)
SACK = (186, 152, 104)
SACK_DARK = (150, 118, 76)
WHITE = (255, 255, 255)
FLOOR = (232, 210, 182)

buf = bytearray(W * H * 3)


def _fill_span(y, x0, x1, color):
    """Fill pixels [x0, x1) on row y (buffer coordinates)."""
    if y < 0 or y >= H:
        return
    x0 = max(0, x0)
    x1 = min(W, x1)
    if x1 <= x0:
        return
    start = (y * W + x0) * 3
    buf[start:start + (x1 - x0) * 3] = bytes(color) * (x1 - x0)


def fill_all(color):
    buf[:] = bytes(color) * (W * H)


def rect(x, y, w, h, color):
    x0, x1 = int(x * SS), int((x + w) * SS)
    for yy in range(int(y * SS), int((y + h) * SS)):
        _fill_span(yy, x0, x1, color)


def ellipse(cx, cy, rx, ry, color):
    cyb, ryb = cy * SS, ry * SS
    y0, y1 = int(cyb - ryb), int(cyb + ryb) + 1
    for yy in range(y0, y1):
        t = (yy + 0.5 - cyb) / ryb
        if -1.0 <= t <= 1.0:
            dx = rx * SS * math.sqrt(1.0 - t * t)
            _fill_span(yy, int(cx * SS - dx), int(cx * SS + dx), color)


def circle(cx, cy, r, color):
    ellipse(cx, cy, r, r, color)


def ellipse_rot(cx, cy, rx, ry, deg, color):
    """Filled rotated ellipse (ears, tail, tilted lid)."""
    ang = math.radians(deg)
    ca, sa = math.cos(ang), math.sin(ang)
    reach = max(rx, ry)
    y0, y1 = int((cy - reach) * SS), int((cy + reach) * SS) + 1
    x0, x1 = int((cx - reach) * SS), int((cx + reach) * SS) + 1
    for yy in range(max(0, y0), min(H, y1)):
        py = (yy + 0.5) / SS - cy
        run_start = None
        for xx in range(max(0, x0), min(W, x1) + 1):
            inside = False
            if xx < min(W, x1):
                px = (xx + 0.5) / SS - cx
                u = px * ca + py * sa
                v = -px * sa + py * ca
                inside = (u / rx) ** 2 + (v / ry) ** 2 <= 1.0
            if inside and run_start is None:
                run_start = xx
            elif not inside and run_start is not None:
                _fill_span(yy, run_start, xx, color)
                run_start = None


def rrect(x, y, w, h, rad, color):
    rad = min(rad, w / 2.0, h / 2.0)
    y0, y1 = int(y * SS), int((y + h) * SS)
    for yy in range(y0, y1):
        cy = (yy + 0.5) / SS
        if cy < y + rad:
            dy = (y + rad) - cy
            inset = rad - math.sqrt(max(0.0, rad * rad - dy * dy))
        elif cy > y + h - rad:
            dy = cy - (y + h - rad)
            inset = rad - math.sqrt(max(0.0, rad * rad - dy * dy))
        else:
            inset = 0.0
        _fill_span(yy, int((x + inset) * SS), int((x + w - inset) * SS), color)


def polygon(points, color):
    ys = [p[1] for p in points]
    y0, y1 = int(min(ys) * SS), int(max(ys) * SS) + 1
    n = len(points)
    for yy in range(y0, y1):
        cy = (yy + 0.5) / SS
        nodes = []
        for i in range(n):
            x1, yy1 = points[i]
            x2, yy2 = points[(i + 1) % n]
            if (yy1 <= cy < yy2) or (yy2 <= cy < yy1):
                nodes.append(x1 + (cy - yy1) / (yy2 - yy1) * (x2 - x1))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            _fill_span(yy, int(nodes[i] * SS), int(nodes[i + 1] * SS), color)


def capsule(x1, y1, x2, y2, width, color):
    """Thick line with round caps (limbs, tail, smile strokes)."""
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / length * width / 2.0, dx / length * width / 2.0
    polygon([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
             (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], color)
    circle(x1, y1, width / 2.0, color)
    circle(x2, y2, width / 2.0, color)


def arc(cx, cy, r, a0, a1, width, color):
    """Thick arc; angles in degrees, 0 = east, growing clockwise (y down)."""
    steps = max(8, int(abs(a1 - a0) / 3))
    prev = None
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        p = (cx + r * math.cos(a), cy + r * math.sin(a))
        if prev is not None:
            capsule(prev[0], prev[1], p[0], p[1], width, color)
        prev = p


def outlined_ellipse(cx, cy, rx, ry, fill, outline=INK, ow=6):
    ellipse(cx, cy, rx + ow, ry + ow, outline)
    ellipse(cx, cy, rx, ry, fill)


def outlined_rrect(x, y, w, h, rad, fill, outline=INK, ow=6):
    rrect(x - ow, y - ow, w + 2 * ow, h + 2 * ow, rad + ow, outline)
    rrect(x, y, w, h, rad, fill)


def outlined_polygon(points, fill, outline=INK, ow=6):
    cx = sum(p[0] for p in points) / len(points)
    cy = sum(p[1] for p in points) / len(points)
    grown = []
    for px, py in points:
        d = math.hypot(px - cx, py - cy) or 1.0
        grown.append((px + (px - cx) / d * ow, py + (py - cy) / d * ow))
    polygon(grown, outline)
    polygon(points, fill)


def outlined_capsule(x1, y1, x2, y2, width, fill, outline=INK, ow=6):
    capsule(x1, y1, x2, y2, width + 2 * ow, outline)
    capsule(x1, y1, x2, y2, width, fill)


def cookie(cx, cy, r):
    outlined_ellipse(cx, cy, r, r * 0.92, COOKIE, ow=5)
    for dx, dy in ((-0.4, -0.3), (0.35, -0.45), (0.05, 0.1),
                   (-0.45, 0.35), (0.45, 0.3), (-0.05, -0.6)):
        circle(cx + dx * r, cy + dy * r, max(3.5, r * 0.14), CHOC)


def heart(cx, cy, s, color):
    circle(cx - s * 0.42, cy - s * 0.25, s * 0.48, color)
    circle(cx + s * 0.42, cy - s * 0.25, s * 0.48, color)
    polygon([(cx - s * 0.86, cy - s * 0.05), (cx + s * 0.86, cy - s * 0.05),
             (cx, cy + s * 0.95)], color)


# ------------------------------------------------------------------ scene
def draw_kitchen():
    fill_all(CREAM_BG)
    circle(520, 500, 470, HALO)
    rect(0, 900, SIZE, 124, FLOOR)
    capsule(0, 900, SIZE, 900, 6, INK)
    # Simple wall cabinets, top right, kept quiet.
    outlined_rrect(628, 64, 176, 150, 12, CABINET, ow=6)
    outlined_rrect(824, 64, 176, 150, 12, CABINET, ow=6)
    rrect(652, 88, 128, 102, 8, CABINET_DARK)
    rrect(848, 88, 128, 102, 8, CABINET_DARK)
    circle(788, 140, 9, INK)
    circle(840, 140, 9, INK)
    # Counter: body, doors, thick top slab the heist happens on.
    outlined_rrect(452, 612, 548, 300, 10, COUNTER, ow=7)
    rrect(492, 652, 216, 220, 10, CABINET_DARK)
    rrect(736, 652, 216, 220, 10, CABINET_DARK)
    capsule(688, 700, 688, 760, 12, INK)
    capsule(756, 700, 756, 760, 12, INK)
    outlined_rrect(424, 566, 600, 52, 14, COUNTER_TOP, ow=7)


def draw_sack_and_snacks():
    # Loot sack overflowing on the right of the counter.
    outlined_polygon([(856, 470), (972, 470), (992, 566), (836, 566)],
                     SACK, ow=6)
    polygon([(856, 470), (972, 470), (980, 512), (848, 512)], SACK_DARK)
    capsule(850, 478, 978, 478, 10, INK)
    capsule(884, 512, 878, 560, 7, SACK_DARK)   # sack seams
    capsule(944, 512, 950, 560, 7, SACK_DARK)
    outlined_ellipse(914, 540, 30, 22, SACK_DARK, ow=4)  # bulging loot
    cookie(884, 448, 34)
    cookie(946, 442, 30)
    # A wrapped sweet poking out of the sack.
    circle(914, 424, 20, PINK_DARK)
    polygon([(896, 424), (868, 408), (872, 440)], PINK)
    polygon([(932, 424), (960, 408), (956, 440)], PINK)
    # Cheese wedge and loose cookies scattered on the counter.
    outlined_polygon([(470, 566), (560, 566), (560, 506)], CHEESE, ow=6)
    circle(532, 544, 11, CHEESE_DARK)
    circle(504, 556, 8, CHEESE_DARK)
    circle(548, 522, 7, CHEESE_DARK)
    cookie(612, 552, 26)
    cookie(806, 556, 24)
    for cx, cy in ((648, 560), (768, 548), (588, 540)):
        circle(cx, cy, 5, COOKIE_DARK)          # crumbs


def draw_raccoon_in_jar():
    jx, jy = 706, 566                            # jar base centre / counter
    # Striped tail curling out behind the jar.
    arc(812, 500, 62, -70, 130, 40, INK)
    arc(812, 500, 62, -70, 130, 28, RACCOON)
    for a in (-40, 5, 50, 95):
        ar = math.radians(a)
        circle(812 + 62 * math.cos(ar), 500 + 62 * math.sin(ar), 15,
               RACCOON_DARK)
    # Jar body (glass) with cookies piled inside the bottom.
    outlined_rrect(jx - 104, 420, 208, 146, 26, GLASS, ow=7)
    cookie(jx - 52, 532, 34)
    cookie(jx + 8, 544, 36)
    cookie(jx + 62, 530, 32)
    rrect(jx - 104, 420, 208, 30, 14, GLASS_DEEP)   # jar rim band
    capsule(jx - 104, 452, jx + 104, 452, 6, INK)
    capsule(jx - 78, 470, jx - 78, 540, 10, WHITE)  # glass shine
    # Raccoon torso rising out of the jar mouth.
    outlined_ellipse(jx, 448, 66, 58, RACCOON, ow=6)
    ellipse(jx, 466, 40, 36, RACCOON_CREAM)
    # Ears, poking up clear of the head so the raccoon reads instantly.
    outlined_polygon([(jx - 82, 384), (jx - 62, 312), (jx - 8, 362)],
                     RACCOON, ow=6)
    outlined_polygon([(jx + 82, 384), (jx + 62, 312), (jx + 8, 362)],
                     RACCOON, ow=6)
    polygon([(jx - 64, 368), (jx - 54, 332), (jx - 26, 360)], PINK)
    polygon([(jx + 64, 368), (jx + 54, 332), (jx + 26, 360)], PINK)
    # Head with stuffed cheeks bulging either side.
    outlined_ellipse(jx, 396, 76, 62, RACCOON, ow=6)
    outlined_ellipse(jx - 62, 424, 34, 30, RACCOON_CREAM, ow=5)
    outlined_ellipse(jx + 62, 424, 34, 30, RACCOON_CREAM, ow=5)
    ellipse(jx, 428, 46, 34, RACCOON_CREAM)         # muzzle patch
    # Bandit mask across the eyes.
    ellipse_rot(jx, 384, 74, 26, 0, RACCOON_DARK)
    ellipse(jx, 404, 60, 30, RACCOON_CREAM)
    ellipse_rot(jx - 34, 382, 30, 20, -14, RACCOON_DARK)
    ellipse_rot(jx + 34, 382, 30, 20, 14, RACCOON_DARK)
    # Sly, thoroughly pleased eyes: happy arcs under the mask.
    arc(jx - 34, 388, 15, 200, 340, 8, WHITE)
    arc(jx + 34, 388, 15, 200, 340, 8, WHITE)
    # Nose and a smug little grin with a cookie crumb.
    outlined_ellipse(jx, 418, 13, 9, INK, ow=2)
    arc(jx, 424, 24, 25, 155, 7, INK)
    circle(jx + 30, 442, 6, COOKIE_DARK)
    # Both paws clutching one more cookie in front of its chest.
    cookie(jx, 486, 36)
    outlined_ellipse(jx - 40, 492, 20, 16, RACCOON_DARK, ow=5)
    outlined_ellipse(jx + 40, 492, 20, 16, RACCOON_DARK, ow=5)


def draw_dog():
    # Wagging tail behind the body, with motion arcs.
    arc(150, 700, 120, 130, 300, 54, INK)
    arc(150, 700, 120, 130, 300, 40, DOG)
    arc(150, 700, 120, 150, 235, 40, DOG_DARK)
    for r in (152, 178):
        arc(172, 700, r, 168, 242, 9, INK)
    # Hind legs and big proud feet.
    outlined_capsule(232, 800, 218, 918, 84, DOG, ow=7)
    outlined_capsule(392, 800, 406, 918, 84, DOG, ow=7)
    outlined_ellipse(206, 940, 74, 34, DOG_CREAM, ow=7)
    outlined_ellipse(420, 940, 74, 34, DOG_CREAM, ow=7)
    for fx in (168, 206, 244, 382, 420, 458):
        capsule(fx, 918, fx, 940, 7, INK)
    # Body.
    outlined_ellipse(312, 656, 172, 252, DOG, ow=8)
    ellipse(312, 700, 104, 178, DOG_CREAM)          # belly
    # Plain orange guard vest: two panels, silver stripe, no lettering.
    polygon([(196, 500), (288, 462), (300, 856), (214, 824),
             (168, 620)], VEST)
    polygon([(428, 500), (336, 462), (324, 856), (410, 824),
             (456, 620)], VEST)
    capsule(196, 500, 288, 462, 10, INK)
    capsule(428, 500, 336, 462, 10, INK)
    capsule(288, 462, 300, 856, 9, VEST_DARK)
    capsule(336, 462, 324, 856, 9, VEST_DARK)
    polygon([(176, 640), (290, 622), (294, 672), (182, 692)], SILVER)
    polygon([(448, 640), (334, 622), (330, 672), (442, 692)], SILVER)
    capsule(176, 640, 290, 622, 7, INK)
    capsule(448, 640, 334, 622, 7, INK)
    # Left front leg hanging relaxed, paw open in a cheerful wave.
    outlined_capsule(196, 540, 128, 712, 76, DOG, ow=7)
    outlined_ellipse(122, 738, 46, 52, DOG_CREAM, ow=7)
    for tx in (96, 122, 148):
        capsule(tx, 700, tx, 726, 7, INK)
    # Right arm raised high, presenting the jar lid like a waiter.
    outlined_capsule(424, 536, 566, 372, 76, DOG, ow=7)
    # The lifted glass lid, tilted, balanced over the paw.
    ellipse_rot(640, 316, 118, 34, -16, INK)
    ellipse_rot(640, 310, 112, 30, -16, GLASS)
    ellipse_rot(640, 296, 78, 30, -16, GLASS_DEEP)
    outlined_ellipse(648, 272, 24, 18, COOKIE, ow=5)   # lid knob
    capsule(606, 292, 560, 312, 9, WHITE)              # glass shine
    outlined_ellipse(578, 356, 48, 40, DOG_CREAM, ow=7)  # presenting paw
    for tx in (548, 578, 608):
        capsule(tx, 326, tx - 4, 350, 7, INK)
    # Head: big, beaming, utterly clueless.
    ellipse_rot(172, 330, 56, 118, 18, INK)         # floppy ears
    ellipse_rot(172, 330, 48, 110, 18, DOG_DARK)
    ellipse_rot(452, 330, 56, 118, -18, INK)
    ellipse_rot(452, 330, 48, 110, -18, DOG_DARK)
    outlined_ellipse(312, 300, 158, 142, DOG, ow=8)
    ellipse(312, 196, 92, 44, DOG)                  # brow dome softening
    # Muzzle, nose, wide open grin, tongue lolling out.
    outlined_ellipse(312, 372, 96, 68, DOG_CREAM, ow=6)
    outlined_ellipse(312, 330, 40, 28, INK, ow=3)
    ellipse(298, 320, 13, 8, WHITE)                 # nose shine
    arc(312, 356, 62, 18, 162, 11, INK)             # grin
    outlined_ellipse(312, 438, 34, 52, PINK, ow=6)  # tongue
    capsule(312, 404, 312, 468, 7, PINK_DARK)
    # Closed happy eyes (upside-down U arcs) and raised brows.
    arc(238, 282, 34, 180, 360, 13, INK)
    arc(386, 282, 34, 180, 360, 13, INK)
    arc(238, 246, 40, 200, 330, 10, DOG_DARK)
    arc(386, 246, 40, 200, 330, 10, DOG_DARK)
    # Rosy cheeks of pure misplaced pride.
    ellipse(196, 352, 30, 20, PINK)
    ellipse(428, 352, 30, 20, PINK)
    # Two little hearts: he adores his new best friend.
    heart(120, 168, 34, PINK_DARK)
    heart(512, 150, 26, PINK)


def render():
    draw_kitchen()
    draw_sack_and_snacks()
    draw_raccoon_in_jar()
    draw_dog()


# ------------------------------------------------------------- PNG output
def downsample():
    """Box-average the supersampled buffer down to SIZE x SIZE."""
    out = bytearray(SIZE * SIZE * 3)
    ss2 = SS * SS
    for y in range(SIZE):
        for x in range(SIZE):
            r = g = b = 0
            for dy in range(SS):
                base = ((y * SS + dy) * W + x * SS) * 3
                for dx in range(SS):
                    i = base + dx * 3
                    r += buf[i]
                    g += buf[i + 1]
                    b += buf[i + 2]
            o = (y * SIZE + x) * 3
            out[o] = r // ss2
            out[o + 1] = g // ss2
            out[o + 2] = b // ss2
    return bytes(out)


def png_bytes(rgb):
    raw = bytearray()
    stride = SIZE * 3
    for y in range(SIZE):
        raw.append(0)                                 # filter: none
        raw.extend(rgb[y * stride:(y + 1) * stride])

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
            + chunk(b"IEND", b""))


def main():
    render()
    data = png_bytes(downsample())
    outdir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    try:
        os.makedirs(outdir, exist_ok=True)
        path = os.path.join(outdir, "entry.png")
        with open(path, "wb") as fh:
            fh.write(data)
    except OSError:
        os.makedirs("output", exist_ok=True)
        path = os.path.join("output", "entry.png")
        with open(path, "wb") as fh:
            fh.write(data)
    print("wrote %s (%d bytes)" % (path, len(data)))


if __name__ == "__main__":
    main()
