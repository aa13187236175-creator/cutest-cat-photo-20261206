#!/usr/bin/env python3
"""cutest-cat-photo-20261206 entrypoint.

Draws ONE picture of a cute cat with code (Pillow shapes only — no photo,
no copied artwork): a fluffy orange tabby kitten sitting in a wicker
basket, big round eyes, pink nose, a red ball of yarn at its paw and a
butterfly overhead, on a warm sunny background.

The program draws the picture with Pillow only: no network, no files read,
deterministic output. It writes /output/entry.png (or $MAKEFUN_OUTPUT_DIR)
and checks the result against the image gate (PNG, at most 1 MiB,
at most 1024x1024).
"""

import math
import os
import struct
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

MAX_BYTES = 1_048_576
MAX_DIM = 1024
W = 1024
H = 1024
SS = 2  # supersample factor for smooth edges

# palette
CREAM = (255, 244, 224)
PEACH = (255, 214, 178)
ORANGE = (244, 164, 96)
ORANGE_D = (222, 138, 66)
ORANGE_L = (252, 196, 140)
CREAM_FUR = (255, 232, 205)
PINK = (244, 150, 160)
PINK_D = (228, 110, 124)
BROWN = (96, 62, 40)
DARK = (52, 36, 28)
WICKER = (178, 132, 78)
WICKER_D = (146, 102, 56)
RED = (214, 72, 72)
GREEN = (120, 170, 110)


def s(v):
    return int(v * SS)


def ellipse(d, cx, cy, rx, ry, **kw):
    d.ellipse([s(cx - rx), s(cy - ry), s(cx + rx), s(cy + ry)], **kw)


def rrect(d, x0, y0, x1, y1, r, **kw):
    d.rounded_rectangle([s(x0), s(y0), s(x1), s(y1)], radius=s(r), **kw)


def poly(d, pts, **kw):
    d.polygon([(s(x), s(y)) for x, y in pts], **kw)


def line(d, pts, **kw):
    d.line([(s(x), s(y)) for x, y in pts], **kw)


def arc(d, box, a0, a1, **kw):
    d.arc([s(box[0]), s(box[1]), s(box[2]), s(box[3])], a0, a1, **kw)


def vgrad(img, top, bottom):
    """Vertical gradient over the whole canvas (every supersampled row)."""
    d = ImageDraw.Draw(img)
    rows = s(H)
    for i in range(rows):
        t = i / rows
        col = tuple(int(top[c] + (bottom[c] - top[c]) * t) for c in range(3))
        d.line([(0, i), (s(W), i)], fill=col)


def draw_eye(d, cx, cy, r):
    """One big round kitten eye with highlight."""
    ellipse(d, cx, cy, r, r * 1.08, fill=(255, 255, 255))
    ellipse(d, cx, cy + r * 0.08, r * 0.62, r * 0.66, fill=(122, 84, 44))
    ellipse(d, cx, cy + r * 0.08, r * 0.34, r * 0.38, fill=(30, 20, 16))
    ellipse(d, cx - r * 0.26, cy - r * 0.30, r * 0.22, r * 0.22, fill=(255, 255, 255))
    ellipse(d, cx + r * 0.30, cy + r * 0.28, r * 0.10, r * 0.10, fill=(255, 255, 255))


def stripe(d, cx, cy, length, width, angle_deg):
    """A short tabby stripe (rounded bar) rotated by angle_deg."""
    a = math.radians(angle_deg)
    dx, dy = math.cos(a), math.sin(a)
    px, py = -dy, dx
    hx, hy = dx * length / 2, dy * length / 2
    wx, wy = px * width / 2, py * width / 2
    poly(d, [(cx - hx - wx, cy - hy - wy), (cx + hx - wx, cy + hy - wy),
             (cx + hx + wx, cy + hy + wy), (cx - hx + wx, cy - hy + wy)],
         fill=ORANGE_D)


def heart(d, cx, cy, r, fill):
    """A small heart: two circles over a downward triangle."""
    ellipse(d, cx - r * 0.45, cy - r * 0.25, r * 0.55, r * 0.55, fill=fill)
    ellipse(d, cx + r * 0.45, cy - r * 0.25, r * 0.55, r * 0.55, fill=fill)
    poly(d, [(cx - r, cy - r * 0.05), (cx + r, cy - r * 0.05),
             (cx, cy + r)], fill=fill)


def build():
    img = Image.new("RGB", (s(W), s(H)))
    vgrad(img, (255, 238, 214), (255, 205, 168))
    d = ImageDraw.Draw(img, "RGBA")

    # soft sun glow, top right
    glow = Image.new("RGBA", (s(W), s(H)), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([s(700), s(-180), s(1180), s(300)], fill=(255, 226, 150, 130))
    glow = glow.filter(ImageFilter.GaussianBlur(s(60)))
    img.paste(Image.alpha_composite(img.convert("RGBA"), glow).convert("RGB"), (0, 0))
    d = ImageDraw.Draw(img, "RGBA")

    # faint polka dots in the background
    for cx, cy, r in [(120, 150, 16), (880, 420, 13), (90, 480, 12),
                      (930, 180, 15), (200, 820, 13), (140, 640, 10),
                      (860, 700, 11), (330, 110, 10), (700, 90, 12)]:
        ellipse(d, cx, cy, r, r, fill=(255, 255, 255, 60))

    # soft ground shadow under the basket
    shadow = Image.new("RGBA", (s(W), s(H)), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.ellipse([s(300), s(880), s(740), s(950)], fill=(150, 90, 50, 70))
    shadow = shadow.filter(ImageFilter.GaussianBlur(s(18)))
    img.paste(Image.alpha_composite(img.convert("RGBA"), shadow).convert("RGB"), (0, 0))
    d = ImageDraw.Draw(img, "RGBA")

    # ---------------- tail (behind body, curled around the basket's side)
    # a smooth quadratic-bezier curl from behind the body to a fluffy tip
    def bez(p0, p1, p2, n=40):
        pts = []
        for k in range(n + 1):
            t = k / n
            x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
            y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
            pts.append((x, y))
        return pts

    tail = Image.new("RGBA", (s(W), s(H)), (0, 0, 0, 0))
    td = ImageDraw.Draw(tail)
    curve = bez((640, 750), (820, 850), (806, 668))
    pts = [(s(x), s(y)) for x, y in curve]
    td.line(pts, fill=ORANGE_D, width=s(48), joint="curve")
    td.line(pts, fill=ORANGE, width=s(38), joint="curve")
    # stripes across the tail
    for t in (0.3, 0.55, 0.8):
        k = int(t * 40)
        x0, y0 = curve[k]
        x1, y1 = curve[min(k + 2, 40)]
        nx, ny = -(y1 - y0), (x1 - x0)
        nlen = math.hypot(nx, ny) or 1
        nx, ny = nx / nlen * 20, ny / nlen * 20
        td.line([(s(x0 - nx), s(y0 - ny)), (s(x0 + nx), s(y0 + ny))],
                fill=ORANGE_D, width=s(8))
    ellipse(td, 806, 668, 24, 24, fill=ORANGE_L)
    tail = tail.filter(ImageFilter.GaussianBlur(s(1)))
    img.paste(Image.alpha_composite(img.convert("RGBA"), tail).convert("RGB"), (0, 0))
    d = ImageDraw.Draw(img, "RGBA")

    # ---------------- basket (behind the kitten's body, rim in front later)
    # basket body: trapezoid with rounded bottom
    poly(d, [(330, 700), (700, 700), (668, 900), (362, 900)], fill=WICKER)
    ellipse(d, 515, 898, 153, 26, fill=WICKER_D)
    # wicker weave: horizontal bands + vertical strands
    for yy in (740, 782, 824, 866):
        line(d, [(336, yy), (694, yy)], fill=WICKER_D, width=s(7))
    for xx in range(360, 680, 40):
        line(d, [(xx, 706), (xx - 14, 892)], fill=(196, 152, 96), width=s(5))
    # basket rim
    ellipse(d, 515, 700, 198, 34, fill=WICKER_D)
    ellipse(d, 515, 698, 182, 28, fill=(206, 164, 108))

    # ---------------- kitten body (sitting in the basket)
    ellipse(d, 512, 640, 150, 150, fill=ORANGE)
    # lighter belly patch
    ellipse(d, 512, 690, 92, 96, fill=CREAM_FUR)
    # side stripes on the body
    stripe(d, 392, 600, 52, 13, 28)
    stripe(d, 388, 660, 56, 13, 12)
    stripe(d, 632, 600, 52, 13, -28)
    stripe(d, 636, 660, 56, 13, -12)

    # ---------------- head
    # ears (behind head circle)
    poly(d, [(392, 330), (420, 196), (500, 296)], fill=ORANGE)
    poly(d, [(632, 330), (604, 196), (524, 296)], fill=ORANGE)
    poly(d, [(414, 312), (428, 228), (476, 288)], fill=PINK)
    poly(d, [(610, 312), (596, 228), (548, 288)], fill=PINK)

    ellipse(d, 512, 420, 168, 158, fill=ORANGE)
    # forehead stripes
    stripe(d, 512, 286, 46, 12, 90)
    stripe(d, 462, 296, 40, 11, 115)
    stripe(d, 562, 296, 40, 11, 65)
    # cheek fur tufts
    poly(d, [(352, 470), (392, 500), (360, 512)], fill=ORANGE)
    poly(d, [(672, 470), (632, 500), (664, 512)], fill=ORANGE)
    # blush
    ellipse(d, 408, 500, 26, 16, fill=(255, 170, 170, 130))
    ellipse(d, 616, 500, 26, 16, fill=(255, 170, 170, 130))

    # eyes
    draw_eye(d, 448, 420, 36)
    draw_eye(d, 576, 420, 36)
    # nose + mouth
    poly(d, [(498, 470), (526, 470), (512, 488)], fill=PINK_D)
    arc(d, (486, 484, 512, 510), 0, 180, fill=DARK, width=s(4))
    arc(d, (512, 484, 538, 510), 0, 180, fill=DARK, width=s(4))
    # whiskers
    for side in (-1, 1):
        for dy, tilt in ((-8, -14), (4, 0), (16, 12)):
            x0 = 512 + side * 96
            line(d, [(x0, 486 + dy), (x0 + side * 96, 486 + dy + tilt)],
                 fill=(120, 100, 90, 200), width=s(3))

    # ---------------- front paws resting on the basket rim
    ellipse(d, 452, 700, 42, 30, fill=ORANGE)
    ellipse(d, 572, 700, 42, 30, fill=ORANGE)
    ellipse(d, 452, 706, 30, 18, fill=CREAM_FUR)
    ellipse(d, 572, 706, 30, 18, fill=CREAM_FUR)
    # toe lines
    for cx in (452, 572):
        for dx in (-12, 0, 12):
            line(d, [(cx + dx, 716), (cx + dx, 728)], fill=ORANGE_D, width=s(3))

    # ---------------- yarn ball (right of basket) with loose strand to paw
    ellipse(d, 800, 830, 62, 62, fill=RED)
    arc(d, (742, 782, 858, 878), 20, 160, fill=(170, 40, 40), width=s(5))
    arc(d, (742, 782, 858, 878), 200, 340, fill=(170, 40, 40), width=s(5))
    arc(d, (752, 792, 848, 868), 60, 200, fill=(255, 140, 140), width=s(4))
    arc(d, (752, 792, 848, 868), 240, 20, fill=(255, 140, 140), width=s(4))
    line(d, [(748, 842), (640, 780), (600, 724)], fill=RED, width=s(6))
    line(d, [(748, 842), (640, 780), (600, 724)], fill=(255, 140, 140), width=s(2))

    # ---------------- butterfly (top right)
    bx, by = 830, 250
    ellipse(d, bx - 26, by - 8, 24, 16, fill=(150, 120, 220, 230))
    ellipse(d, bx + 26, by - 8, 24, 16, fill=(150, 120, 220, 230))
    ellipse(d, bx - 20, by + 16, 17, 12, fill=(180, 150, 235, 230))
    ellipse(d, bx + 20, by + 16, 17, 12, fill=(180, 150, 235, 230))
    ellipse(d, bx, by, 5, 16, fill=DARK)
    arc(d, (bx - 12, by - 34, bx, by - 12), 180, 300, fill=DARK, width=s(3))
    arc(d, (bx, by - 34, bx + 12, by - 12), 240, 360, fill=DARK, width=s(3))

    # floating hearts near the kitten for warmth
    heart(d, 676, 296, 17, (244, 120, 140, 235))
    heart(d, 716, 246, 11, (244, 150, 165, 220))

    # small grass tufts at the base
    for gx, gy in [(300, 905), (720, 905), (250, 890), (780, 895)]:
        line(d, [(gx, gy), (gx - 10, gy - 22)], fill=GREEN, width=s(4))
        line(d, [(gx, gy), (gx, gy - 26)], fill=GREEN, width=s(4))
        line(d, [(gx, gy), (gx + 10, gy - 22)], fill=GREEN, width=s(4))

    return img.resize((W, H), Image.LANCZOS)


def png_size(data: bytes):
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", data[16:24])


def main() -> int:
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    dst = os.path.join(out_dir, "entry.png")
    build().save(dst, format="PNG", optimize=True)

    data = open(dst, "rb").read()
    size = png_size(data)
    if size is None:
        print("entry.png: not a PNG image", file=sys.stderr)
        return 1
    width, height = size
    if width > MAX_DIM or height > MAX_DIM:
        print(f"entry.png: {width}x{height} exceeds {MAX_DIM}", file=sys.stderr)
        return 1
    if len(data) > MAX_BYTES:
        print(f"entry.png: {len(data)} bytes exceeds {MAX_BYTES}", file=sys.stderr)
        return 1
    print(f"entry.png: {width}x{height}, {len(data)} bytes — OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
