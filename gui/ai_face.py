"""AI face hero graphic: half real face + half circuit wireframe + animated ECG.
Usage: draw_ai_face(width, height, t=frame_count) -> PIL.Image (RGB)
If <repo>/assets/ai_face.png exists, that image is used instead (cover-crop).
"""
import math
import os
import random

from PIL import Image, ImageChops, ImageDraw

BG_TOP, BG_BOT = "#06101f", "#0d2140"
PANEL_BG = "#0a1730"
SKIN, SKIN_DK, HAIR = "#cf9a72", "#a8724e", "#241a15"
RIGHT_BG, WIRE, NODE_HI = "#0a1c33", "#3aa0ff", "#bfeaff"
ACCENT_ORANGE = "#ff7a2f"
ECG = "#4fd8ff"


def hx(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def mix(c1, c2, a):
    a = max(0.0, min(1.0, a))
    r1, g1, b1 = hx(c1) if isinstance(c1, str) else c1
    r2, g2, b2 = hx(c2) if isinstance(c2, str) else c2
    return (int(r1 + (r2 - r1) * a), int(g1 + (g2 - g1) * a), int(b1 + (b2 - b1) * a))


def paste_hero(base, hero, x0, y0, rad=14, outline="#1e3a5f", width=2):
    w, h = hero.size
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([(0, 0), (w - 1, h - 1)], radius=rad, fill=255)
    rgba = hero.convert("RGBA")
    rgba.putalpha(m)
    base.paste(rgba, (x0, y0), rgba)
    ImageDraw.Draw(base).rounded_rectangle(
        [(x0, y0), (x0 + w - 1, y0 + h - 1)], radius=rad, outline=outline, width=width)


def _geo(w, h):
    cx = w * 0.5
    cy = h * 0.46
    rx = min(w * 0.24, h * 0.33)
    ry = rx * 1.22
    return cx, cy, rx, ry


def _head_mask(w, h, cx, cy, rx, ry):
    m = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(m)
    d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=255)
    chin = cy + ry * 1.15
    d.polygon([(cx - rx * 0.85, cy + ry * 0.15), (cx + rx * 0.85, cy + ry * 0.15),
               (cx + rx * 0.28, chin), (cx - rx * 0.28, chin)], fill=255)
    d.rounded_rectangle([cx - rx * 0.34, cy + ry * 0.6, cx + rx * 0.34, h], radius=6, fill=255)
    d.rounded_rectangle([cx - rx * 1.45, h * 0.88, cx + rx * 1.45, h + 12], radius=18, fill=255)
    return m


def _half(mask, w, h, cx, side):
    half = Image.new("L", (w, h), 0)
    box = [(0, 0), (cx, h)] if side == "left" else [(cx, 0), (w, h)]
    ImageDraw.Draw(half).rectangle(box, fill=255)
    return ImageChops.multiply(mask, half)


def draw_ai_face(w, h, t=0, path=None):
    if path and os.path.exists(path):
        im = Image.open(path).convert("RGB")
        sw, sh = im.size
        s = max(w / sw, h / sh)
        im = im.resize((int(sw * s) + 1, int(sh * s) + 1), Image.LANCZOS)
        ox, oy = (im.size[0] - w) // 2, (im.size[1] - h) // 2
        return im.crop((ox, oy, ox + w, oy + h))

    img = Image.new("RGB", (w, h), BG_TOP)
    d = ImageDraw.Draw(img)

    # gradient background
    for y in range(h):
        d.line([(0, y), (w, y)], fill=mix(BG_TOP, BG_BOT, y / h))

    # bokeh particles
    rnd = random.Random(11)
    for _ in range(24):
        bx, by = rnd.randint(0, w), rnd.randint(0, h)
        r = rnd.randint(4, 15)
        col = (25, 70, 150) if rnd.random() < 0.65 else (215, 115, 50)
        for k, al in ((r, 0.5), (r * 0.66, 0.32), (r * 0.33, 0.18)):
            d.ellipse([bx - k, by - k, bx + k, by + k], fill=mix(PANEL_BG, col, al))

    cx, cy, rx, ry = _geo(w, h)
    head = _head_mask(w, h, cx, cy, rx, ry)
    left_mask = _half(head, w, h, cx, "left")
    right_mask = _half(head, w, h, cx, "right")

    # --- left half: real face ---
    img.paste(Image.new("RGB", (w, h), SKIN), (0, 0), left_mask)

    hair = Image.new("RGB", (w, h), "#000000")
    ImageDraw.Draw(hair).pieslice(
        [cx - rx * 1.02, cy - ry * 1.06, cx + rx * 1.02, cy - ry * 0.02], 180, 360, fill=HAIR)
    img.paste(hair, (0, 0), left_mask)

    shirt = Image.new("RGB", (w, h), "#000000")
    ImageDraw.Draw(shirt).rectangle([(0, h * 0.86), (w, h)], fill="#1b2b4a")
    img.paste(shirt, (0, 0), left_mask)

    # cheek / side shading (soft, clipped to left head)
    sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([cx - rx, cy - ry * 0.2, cx - rx * 0.3, cy + ry * 0.75],
                               fill=(130, 75, 45, 70))
    sh_a = ImageChops.multiply(sh.split()[3], left_mask)
    img.paste(sh, (0, 0), sh_a)

    # eye
    ex, ey = cx - rx * 0.45, cy - ry * 0.10
    d.ellipse([ex - rx * 0.26, ey - ry * 0.11, ex + rx * 0.26, ey + ry * 0.11], fill="#f2ece4")
    d.ellipse([ex - 9, ey - 9, ex + 9, ey + 9], fill="#4a6b8a")
    d.ellipse([ex - 4, ey - 4, ex + 4, ey + 4], fill="#101418")
    d.ellipse([ex + 1, ey - 6, ex + 5, ey - 2], fill="white")
    d.arc([ex - rx * 0.28, ey - ry * 0.16, ex + rx * 0.28, ey + ry * 0.10],
          180, 360, fill="#3a2a1e", width=3)

    # eyebrow
    d.line([(cx - rx * 0.70, cy - ry * 0.26), (cx - rx * 0.45, cy - ry * 0.30),
            (cx - rx * 0.20, cy - ry * 0.27)], fill="#2e211a", width=4, joint="curve")

    # nose + nostril
    d.line([(cx - rx * 0.12, cy - ry * 0.02), (cx - rx * 0.08, cy + ry * 0.28),
            (cx - rx * 0.02, cy + ry * 0.34)], fill=SKIN_DK, width=3, joint="curve")
    d.ellipse([cx - rx * 0.20, cy + ry * 0.33, cx - rx * 0.10, cy + ry * 0.38], fill="#8a5c3e")

    # lips
    d.line([(cx - rx * 0.38, cy + ry * 0.57), (cx - rx * 0.18, cy + ry * 0.54),
            (cx - rx * 0.02, cy + ry * 0.57)], fill="#a85a48", width=4, joint="curve")
    d.line([(cx - rx * 0.30, cy + ry * 0.63), (cx - rx * 0.10, cy + ry * 0.64)],
           fill="#c07060", width=3)

    # --- right half: circuit face ---
    img.paste(Image.new("RGB", (w, h), RIGHT_BG), (0, 0), right_mask)

    line_mask = Image.new("L", (w, h), 0)
    lm = ImageDraw.Draw(line_mask)
    for k in range(1, 5):
        x = cx + rx * k / 4
        lm.line([(x, cy - ry * 1.05), (x, cy + ry * 1.1)], fill=255, width=2)
    for j in range(-4, 5):
        y = cy + ry * j / 4
        lm.line([(cx - 2, y), (cx + rx * 1.1, y)], fill=255, width=2)
    lm.line([(cx, cy - ry * 0.9), (cx + rx * 0.9, cy + ry * 0.5)], fill=255, width=2)
    lm.line([(cx + rx * 0.2, cy - ry), (cx + rx, cy + ry * 0.3)], fill=255, width=2)
    img.paste(Image.new("RGB", (w, h), WIRE), (0, 0),
              ImageChops.multiply(line_mask, right_mask))

    # circuit nodes (blink)
    idx = 0
    for k in range(1, 5):
        for j in range(-4, 5):
            x, y = cx + rx * k / 4, cy + ry * j / 4
            if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 > 0.92:
                continue
            b = 0.5 + 0.5 * math.sin(t / 5.0 + k * 1.3 + j * 0.7)
            d.ellipse([x - 6, y - 6, x + 6, y + 6],
                      outline=mix(RIGHT_BG, ECG, 0.25 + 0.45 * b))
            d.ellipse([x - 3, y - 3, x + 3, y + 3], fill=mix(WIRE, NODE_HI, b))
            idx += 1

    # circuit traces to right edge + chip
    traces = [
        [(cx + rx * 0.75, cy - ry * 0.55), (cx + rx * 1.15, cy - ry * 0.55),
         (cx + rx * 1.15, cy - ry * 0.9), (w - 70, cy - ry * 0.9)],
        [(cx + rx * 0.95, cy - ry * 0.05), (w - 80, cy - ry * 0.05),
         (w - 80, cy + ry * 0.30), (w - 64, cy + ry * 0.30)],
        [(cx + rx * 0.8, cy + ry * 0.45), (cx + rx * 1.3, cy + ry * 0.45),
         (cx + rx * 1.3, cy + ry * 0.78), (w - 60, cy + ry * 0.78)],
    ]
    for i, pts in enumerate(traces):
        d.line(pts, fill=WIRE, width=2, joint="curve")
        b = 0.5 + 0.5 * math.sin(t / 4.0 + i * 2.1)
        ex2, ey2 = pts[-1]
        d.ellipse([ex2 - 4, ey2 - 4, ex2 + 4, ey2 + 4], fill=mix(WIRE, NODE_HI, b))

    chip0 = (w - 62, cy + ry * 0.12)
    chip1 = (w - 26, cy + ry * 0.62)
    d.rounded_rectangle([chip0, chip1], radius=4, outline=WIRE, width=2)
    for i in range(4):
        py = chip0[1] + 10 + i * 12
        d.line([(chip0[0] - 8, py), (chip0[0], py)], fill=WIRE, width=2)
        d.line([(chip1[0], py), (chip1[0] + 8, py)], fill=WIRE, width=2)

    # scan line on right side
    ys = (t * 2.5) % h
    d.line([(cx, ys), (w, ys)], fill=mix(RIGHT_BG, "#8fe8ff", 0.4), width=1)

    # --- orange face-landmark mesh (left) ---
    pts = [(cx - rx * 0.30, cy - ry * 0.66), (cx - rx * 0.55, cy - ry * 0.50),
           (cx - rx * 0.66, cy - ry * 0.30), (cx - rx * 0.36, cy - ry * 0.24),
           (cx - rx * 0.62, cy - ry * 0.06), (cx - rx * 0.30, cy - ry * 0.02),
           (cx - rx * 0.14, cy + ry * 0.12), (cx - rx * 0.10, cy + ry * 0.36),
           (cx - rx * 0.58, cy + ry * 0.24), (cx - rx * 0.68, cy + ry * 0.44),
           (cx - rx * 0.24, cy + ry * 0.58), (cx - rx * 0.48, cy + ry * 0.62),
           (cx - rx * 0.34, cy + ry * 0.88), (cx - rx * 0.08, cy + ry * 0.96)]
    mesh = [(i, i + 1) for i in range(len(pts) - 1)] + \
           [(0, 4), (1, 5), (4, 7), (6, 9), (9, 11), (2, 8)]
    mcol = mix(SKIN, ACCENT_ORANGE, 0.55)
    for a, b2 in mesh:
        d.line([pts[a], pts[b2]], fill=mcol, width=1)
    for i, (px, py) in enumerate(pts):
        if i % 3 == 0:
            b = 0.5 + 0.5 * math.sin(t / 6.0 + i)
            col = mix(ACCENT_ORANGE, "#ffd0a0", b)
        else:
            col = ACCENT_ORANGE
        d.ellipse([px - 3, py - 3, px + 3, py + 3], fill=col)

    # --- ECG pulse (scrolls, spikes on right side) ---
    P = 160
    shape = [0.0] * P
    for i, v in ((52, -7), (57, -4), (60, 2), (63, -14), (66, 34),
                 (69, -12), (92, 7), (97, 11), (102, 5)):
        shape[i] = v
    y0 = h * 0.66
    off = int(t * 3) % P
    poly = []
    for x in range(0, w, 2):
        amp = 1.0 if x >= cx else 0.10
        poly.append((x, y0 - shape[(x + off) % P] * amp))
    d.line(poly, fill=mix(RIGHT_BG, ECG, 0.35), width=6, joint="curve")
    d.line(poly, fill=mix(ECG, "#ffffff", 0.35), width=2, joint="curve")

    # --- glowing divider ---
    g = 0.6 + 0.4 * math.sin(t / 8.0)
    d.line([(cx, 0), (cx, h)], fill=mix(BG_BOT, ECG, 0.25 * g), width=6)
    d.line([(cx, 0), (cx, h)], fill=mix(ECG, "#ffffff", 0.4 * g), width=2)
    return img
