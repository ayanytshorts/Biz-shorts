"""Frame renderer: supersampled Pillow drawing, icons, stalls, animated scenes."""
import math
import os
import random

from PIL import Image, ImageDraw, ImageFont

from urdu import fmt_num

W, H = 1080, 1920
FPS = 20
SS = 2

WHITE = (246, 248, 252)
GOLD = (255, 200, 61)
GOLD_D = (201, 143, 0)
GREEN = (74, 222, 128)
RED = (248, 113, 113)
BLUE = (96, 165, 250)
INK = (22, 32, 58)

PALETTES = [  # top, bottom, panel
    ((12, 28, 58), (22, 62, 112), (255, 255, 255)),
    ((10, 50, 44), (18, 96, 78), (255, 255, 255)),
    ((44, 26, 76), (80, 46, 128), (255, 255, 255)),
    ((58, 24, 36), (112, 40, 60), (255, 255, 255)),
    ((16, 40, 70), (28, 90, 126), (255, 255, 255)),
]

# ---------------------------------------------------------------- fonts
_FONTS = {}
FONT_FILES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
]


def font(size):
    size = max(6, int(size))
    if size not in _FONTS:
        for p in FONT_FILES:
            if os.path.exists(p):
                _FONTS[size] = ImageFont.truetype(p, size)
                break
        else:
            _FONTS[size] = ImageFont.load_default(size)
    return _FONTS[size]


# ---------------------------------------------------------------- easing
def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ease(x):
    x = clamp(x)
    return 1 - (1 - x) ** 3


def back(x):
    x = clamp(x)
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


def lerp(a, b, k):
    return a + (b - a) * k


# ---------------------------------------------------------------- canvas wrapper
class G:
    """Draws in logical 1080x1920 coordinates onto an SS-times larger image (anti-aliased after reduce)."""

    def __init__(self, img):
        self.img = img
        self.d = ImageDraw.Draw(img)
        self.ox = 0.0
        self.oy = 0.0

    def P(self, x, y):
        return ((x + self.ox) * SS, (y + self.oy) * SS)

    def pts(self, pts):
        return [self.P(x, y) for x, y in pts]

    def box(self, b):
        x0, y0, x1, y1 = b
        if x1 < x0:
            x0, x1 = x1, x0
        if y1 < y0:
            y0, y1 = y1, y0
        return [*self.P(x0, y0), *self.P(x1, y1)]

    def line(self, pts, fill, width=4):
        p = self.pts(pts)
        w = max(1, int(width * SS))
        self.d.line(p, fill=fill, width=w, joint="curve")
        r = w / 2
        for x, y in (p[0], p[-1]):
            self.d.ellipse([x - r, y - r, x + r, y + r], fill=fill)

    def ellipse(self, b, fill=None, outline=None, width=1):
        self.d.ellipse(self.box(b), fill=fill, outline=outline,
                       width=max(1, int(width * SS)) if outline else 0)

    def circle(self, x, y, r, fill=None, outline=None, width=1):
        self.ellipse([x - r, y - r, x + r, y + r], fill, outline, width)

    def rect(self, b, fill=None, outline=None, width=1):
        self.d.rectangle(self.box(b), fill=fill, outline=outline,
                         width=max(1, int(width * SS)) if outline else 0)

    def rrect(self, b, r, fill=None, outline=None, width=1):
        self.d.rounded_rectangle(self.box(b), radius=max(1, r * SS), fill=fill, outline=outline,
                                 width=max(1, int(width * SS)) if outline else 0)

    def poly(self, pts, fill=None, outline=None):
        self.d.polygon(self.pts(pts), fill=fill, outline=outline)

    def arc(self, b, a0, a1, fill, width=4):
        self.d.arc(self.box(b), a0, a1, fill=fill, width=max(1, int(width * SS)))

    def text(self, xy, s, size, fill, anchor="la", shadow=False):
        x, y = self.P(*xy)
        f = font(size * SS)
        if shadow:
            self.d.text((x + 3 * SS, y + 3 * SS), s, font=f, fill=(0, 0, 0), anchor=anchor)
        self.d.text((x, y), s, font=f, fill=fill, anchor=anchor)

    def tw(self, s, size):
        return self.d.textlength(s, font=font(size * SS)) / SS


def wrap(g, text, size, maxw):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if g.tw(t, size) <= maxw or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def text_block(g, cx, top, text, size, fill, maxw, gap=1.16, shadow=True):
    y = top
    for line in wrap(g, text, size, maxw):
        g.text((cx, y), line, size, fill, anchor="ma", shadow=shadow)
        y += size * gap
    return y


def pill(g, cx, cy, text, size, fill, tc, padx=30, pady=14):
    w = g.tw(text, size) + padx * 2
    h = size + pady * 2
    g.rrect([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2], h / 2, fill=fill)
    g.text((cx, cy), text, size, tc, anchor="mm")


# ---------------------------------------------------------------- background
def make_bg(pal_idx):
    top, bot, _ = PALETTES[pal_idx % len(PALETTES)]
    img = Image.new("RGB", (W * SS, H * SS))
    d = ImageDraw.Draw(img)
    for y in range(0, H * SS, SS):
        k = y / (H * SS)
        c = tuple(int(top[j] + (bot[j] - top[j]) * k) for j in range(3))
        d.rectangle([0, y, W * SS, y + SS], fill=c)
    # faint dot grid
    dc = tuple(min(255, int(bot[j] + 22)) for j in range(3))
    for gy in range(200, H, 120):
        for gx in range(60, W, 120):
            d.ellipse([(gx - 3) * SS, (gy - 3) * SS, (gx + 3) * SS, (gy + 3) * SS], fill=dc)
    return img


# ---------------------------------------------------------------- icons
def coin(g, x, y, r):
    g.circle(x, y, r, fill=GOLD, outline=GOLD_D, width=max(2, r * 0.12))
    g.circle(x, y, r * 0.66, outline=GOLD_D, width=max(1.5, r * 0.07))
    g.text((x, y), "Rs", r * 0.7, GOLD_D, anchor="mm")


def ic_cup(g, x, y, r, t=0.0, steam=True):
    g.ellipse([x - r * 0.95, y + r * 0.5, x + r * 0.95, y + r * 0.78], fill=(205, 210, 222))
    g.poly([(x - r * 0.7, y - r * 0.5), (x + r * 0.7, y - r * 0.5), (x + r * 0.5, y + r * 0.62),
            (x - r * 0.5, y + r * 0.62)], fill=WHITE)
    g.ellipse([x - r * 0.7, y - r * 0.6, x + r * 0.7, y - r * 0.4], fill=(150, 92, 52))
    g.ellipse([x + r * 0.46, y - r * 0.3, x + r * 1.0, y + r * 0.22], outline=WHITE, width=max(2, r * 0.13))
    if steam:
        for i, dx in enumerate((-0.3, 0.0, 0.3)):
            pts = [(x + dx * r + math.sin(t * 3 + i + k * 0.9) * r * 0.1, y - r * 0.75 - k * r * 0.17)
                   for k in range(5)]
            g.line(pts, fill=(222, 232, 244), width=max(2, r * 0.07))


def ic_glass(g, x, y, r, t=0.0):
    g.poly([(x - r * 0.55, y - r * 0.8), (x + r * 0.55, y - r * 0.8), (x + r * 0.42, y + r * 0.8),
            (x - r * 0.42, y + r * 0.8)], fill=(235, 245, 255))
    g.poly([(x - r * 0.5, y - r * 0.3), (x + r * 0.5, y - r * 0.3), (x + r * 0.41, y + r * 0.76),
            (x - r * 0.41, y + r * 0.76)], fill=(255, 168, 60))
    g.line([(x + r * 0.1, y - r * 1.1), (x + r * 0.3, y - r * 0.2)], fill=(80, 200, 120), width=max(3, r * 0.1))


def ic_plate(g, x, y, r, t=0.0):  # samosa plate
    g.ellipse([x - r, y + r * 0.2, x + r, y + r * 0.7], fill=(230, 232, 240))
    g.poly([(x - r * 0.7, y + r * 0.35), (x - r * 0.15, y - r * 0.55), (x + r * 0.4, y + r * 0.35)],
           fill=(214, 148, 64))
    g.poly([(x - r * 0.05, y + r * 0.4), (x + r * 0.45, y - r * 0.35), (x + r * 0.9, y + r * 0.4)],
           fill=(196, 128, 48))


def ic_roti(g, x, y, r, t=0.0):
    g.circle(x, y, r * 0.85, fill=(238, 200, 140))
    for dx, dy in ((-0.3, -0.2), (0.25, 0.1), (-0.05, 0.35), (0.3, -0.35)):
        g.circle(x + dx * r, y + dy * r, r * 0.07, fill=(190, 140, 80))


def ic_burger(g, x, y, r, t=0.0):
    g.ellipse([x - r * 0.8, y - r * 0.8, x + r * 0.8, y - r * 0.05], fill=(222, 152, 72))
    g.rrect([x - r * 0.85, y - r * 0.05, x + r * 0.85, y + r * 0.2], r * 0.1, fill=(90, 200, 90))
    g.rrect([x - r * 0.8, y + r * 0.2, x + r * 0.8, y + r * 0.45], r * 0.1, fill=(120, 70, 50))
    g.rrect([x - r * 0.8, y + r * 0.45, x + r * 0.8, y + r * 0.75], r * 0.15, fill=(222, 152, 72))


def ic_fruit(g, x, y, r, t=0.0):
    g.circle(x, y + r * 0.1, r * 0.7, fill=(230, 70, 70))
    g.line([(x, y - r * 0.6), (x + r * 0.1, y - r * 0.9)], fill=(110, 80, 50), width=max(3, r * 0.1))
    g.ellipse([x + r * 0.1, y - r * 0.95, x + r * 0.55, y - r * 0.65], fill=(90, 200, 90))


def ic_phone(g, x, y, r, t=0.0):
    g.rrect([x - r * 0.45, y - r * 0.85, x + r * 0.45, y + r * 0.85], r * 0.12, fill=(40, 46, 66))
    g.rrect([x - r * 0.37, y - r * 0.7, x + r * 0.37, y + r * 0.6], r * 0.05, fill=(120, 190, 250))


def ic_scissors(g, x, y, r, t=0.0):
    g.line([(x - r * 0.6, y + r * 0.6), (x + r * 0.5, y - r * 0.7)], fill=(210, 215, 225), width=max(4, r * 0.12))
    g.line([(x + r * 0.6, y + r * 0.6), (x - r * 0.5, y - r * 0.7)], fill=(210, 215, 225), width=max(4, r * 0.12))
    g.circle(x - r * 0.55, y + r * 0.62, r * 0.2, outline=RED, width=max(3, r * 0.08))
    g.circle(x + r * 0.55, y + r * 0.62, r * 0.2, outline=RED, width=max(3, r * 0.08))


def ic_bag(g, x, y, r, t=0.0):
    g.rrect([x - r * 0.6, y - r * 0.3, x + r * 0.6, y + r * 0.8], r * 0.1, fill=(196, 140, 90))
    g.arc([x - r * 0.35, y - r * 0.75, x + r * 0.35, y + r * 0.05], 180, 360, (140, 96, 60), r * 0.1)


def ic_milk(g, x, y, r, t=0.0):
    g.rect([x - r * 0.45, y - r * 0.45, x + r * 0.45, y + r * 0.8], fill=WHITE)
    g.poly([(x - r * 0.45, y - r * 0.45), (x, y - r * 0.85), (x + r * 0.45, y - r * 0.45)], fill=(220, 226, 238))
    g.rect([x - r * 0.45, y + r * 0.0, x + r * 0.45, y + r * 0.4], fill=BLUE)
    g.circle(x, y + r * 0.2, r * 0.13, fill=WHITE)


def ic_sugar(g, x, y, r, t=0.0):
    g.rrect([x - r * 0.6, y - r * 0.5, x + r * 0.6, y + r * 0.8], r * 0.2, fill=(240, 236, 224))
    g.line([(x - r * 0.35, y - r * 0.5), (x + r * 0.35, y - r * 0.5)], fill=(190, 180, 160), width=max(3, r * 0.1))
    for dx, dy in ((-0.25, 0.1), (0.15, 0.0), (-0.05, 0.4), (0.3, 0.45)):
        g.rect([x + dx * r - r * 0.1, y + dy * r - r * 0.1, x + dx * r + r * 0.1, y + dy * r + r * 0.1],
               outline=(170, 160, 140), width=2)


def ic_tea(g, x, y, r, t=0.0):
    pts = []
    for k in range(24):
        a = k / 24 * 2 * math.pi
        px, py = math.cos(a) * r * 0.8, math.sin(a) * r * 0.42
        c, s = math.cos(0.7), math.sin(0.7)
        pts.append((x + px * c - py * s, y + px * s + py * c))
    g.poly(pts, fill=(80, 190, 100))
    g.line([(x - r * 0.55, y + r * 0.55), (x + r * 0.55, y - r * 0.55)], fill=(40, 120, 60), width=max(3, r * 0.08))


def ic_gas(g, x, y, r, t=0.0):
    g.rrect([x - r * 0.5, y - r * 0.55, x + r * 0.5, y + r * 0.85], r * 0.25, fill=(210, 70, 56))
    g.rect([x - r * 0.18, y - r * 0.8, x + r * 0.18, y - r * 0.55], fill=(120, 120, 130))
    g.arc([x - r * 0.4, y - r * 1.05, x + r * 0.4, y - r * 0.5], 180, 360, (150, 150, 160), r * 0.1)
    g.line([(x - r * 0.5, y + r * 0.05), (x + r * 0.5, y + r * 0.05)], fill=(240, 240, 240), width=max(2, r * 0.07))
    y2 = y - r * 0.2 + math.sin(t * 8) * r * 0.03
    g.poly([(x, y2 - r * 0.2), (x + r * 0.2, y2 + r * 0.25), (x - r * 0.2, y2 + r * 0.25)], fill=(255, 190, 60))


def ic_oil(g, x, y, r, t=0.0):
    g.rect([x - r * 0.18, y - r * 0.85, x + r * 0.18, y - r * 0.45], fill=(250, 210, 80))
    g.rrect([x - r * 0.5, y - r * 0.5, x + r * 0.5, y + r * 0.85], r * 0.2, fill=(250, 200, 60))
    g.rect([x - r * 0.5, y - r * 0.05, x + r * 0.5, y + r * 0.45], fill=(230, 90, 60))


def ic_flour(g, x, y, r, t=0.0):
    g.rrect([x - r * 0.6, y - r * 0.6, x + r * 0.6, y + r * 0.85], r * 0.15, fill=(232, 214, 176))
    g.text((x, y + r * 0.15), "ATTA", r * 0.3, (140, 100, 60), anchor="mm")


def ic_veg(g, x, y, r, t=0.0):
    g.circle(x - r * 0.25, y + r * 0.15, r * 0.5, fill=(226, 70, 60))
    g.ellipse([x + r * 0.05, y - r * 0.15, x + r * 0.85, y + r * 0.65], fill=(190, 140, 90))
    g.ellipse([x - r * 0.4, y - r * 0.5, x - r * 0.1, y - r * 0.3], fill=(70, 170, 80))


def ic_meat(g, x, y, r, t=0.0):
    g.line([(x + r * 0.1, y + r * 0.1), (x + r * 0.7, y + r * 0.7)], fill=(240, 232, 214), width=max(6, r * 0.22))
    g.circle(x + r * 0.78, y + r * 0.78, r * 0.14, fill=(240, 232, 214))
    g.ellipse([x - r * 0.7, y - r * 0.6, x + r * 0.3, y + r * 0.3], fill=(190, 96, 64))


def ic_bolt(g, x, y, r, t=0.0):
    g.poly([(x + r * 0.15, y - r * 0.9), (x - r * 0.5, y + r * 0.1), (x - r * 0.05, y + r * 0.1),
            (x - r * 0.2, y + r * 0.9), (x + r * 0.5, y - r * 0.15), (x + r * 0.05, y - r * 0.15)], fill=GOLD)


def ic_house(g, x, y, r, t=0.0):
    g.poly([(x - r * 0.85, y - r * 0.05), (x, y - r * 0.8), (x + r * 0.85, y - r * 0.05)], fill=(226, 110, 90))
    g.rect([x - r * 0.62, y - r * 0.05, x + r * 0.62, y + r * 0.8], fill=(238, 232, 216))
    g.rect([x - r * 0.15, y + r * 0.3, x + r * 0.15, y + r * 0.8], fill=(140, 96, 60))


def ic_person(g, x, y, r, t=0.0):
    g.circle(x, y - r * 0.4, r * 0.32, fill=WHITE)
    g.ellipse([x - r * 0.6, y + r * 0.0, x + r * 0.6, y + r * 1.1], fill=WHITE)


def ic_water(g, x, y, r, t=0.0):
    g.poly([(x, y - r * 0.85), (x - r * 0.5, y + r * 0.1), (x + r * 0.5, y + r * 0.1)], fill=BLUE)
    g.circle(x, y + r * 0.15, r * 0.5, fill=BLUE)


def ic_ice(g, x, y, r, t=0.0):
    g.rrect([x - r * 0.55, y - r * 0.55, x + r * 0.55, y + r * 0.55], r * 0.12, fill=(190, 230, 250))
    g.line([(x - r * 0.35, y - r * 0.3), (x - r * 0.05, y - r * 0.3)], fill=WHITE, width=max(3, r * 0.1))


def ic_egg(g, x, y, r, t=0.0):
    g.ellipse([x - r * 0.5, y - r * 0.7, x + r * 0.5, y + r * 0.7], fill=(250, 240, 222))


def ic_box(g, x, y, r, t=0.0):
    g.rect([x - r * 0.6, y - r * 0.5, x + r * 0.6, y + r * 0.6], fill=(190, 140, 90))
    g.rect([x - r * 0.1, y - r * 0.5, x + r * 0.1, y + r * 0.6], fill=(222, 196, 150))


def ic_stall(g, x, y, r, t=0.0):
    g.rect([x - r * 0.7, y - r * 0.1, x + r * 0.7, y + r * 0.5], fill=(133, 84, 48))
    g.poly([(x - r * 0.85, y - r * 0.1), (x - r * 0.6, y - r * 0.7), (x + r * 0.6, y - r * 0.7),
            (x + r * 0.85, y - r * 0.1)], fill=RED)
    g.circle(x - r * 0.4, y + r * 0.62, r * 0.2, fill=(60, 60, 70))
    g.circle(x + r * 0.4, y + r * 0.62, r * 0.2, fill=(60, 60, 70))


def ic_clock(g, x, y, r, t=0.0):
    g.circle(x, y, r * 0.9, fill=WHITE, outline=GOLD, width=max(4, r * 0.1))
    a = t * 3.0
    g.line([(x, y), (x + math.sin(a) * r * 0.6, y - math.cos(a) * r * 0.6)], fill=INK, width=max(4, r * 0.08))
    a2 = t * 0.4
    g.line([(x, y), (x + math.sin(a2) * r * 0.4, y - math.cos(a2) * r * 0.4)], fill=INK, width=max(5, r * 0.1))
    g.circle(x, y, r * 0.07, fill=INK)


def ic_weather(g, x, y, r, t=0.0):
    sx, sy = x - r * 0.3, y - r * 0.25
    for k in range(10):
        a = k / 10 * 2 * math.pi + t
        g.line([(sx + math.cos(a) * r * 0.5, sy + math.sin(a) * r * 0.5),
                (sx + math.cos(a) * r * 0.72, sy + math.sin(a) * r * 0.72)], fill=GOLD, width=max(3, r * 0.06))
    g.circle(sx, sy, r * 0.38, fill=GOLD)
    cx, cy = x + r * 0.15, y + r * 0.2
    for dx, dy, rr in ((-0.35, 0.05, 0.3), (0.0, -0.12, 0.38), (0.4, 0.05, 0.3)):
        g.circle(cx + dx * r, cy + dy * r, rr * r, fill=(225, 232, 244))
    g.rect([cx - 0.35 * r, cy, cx + 0.4 * r, cy + 0.34 * r], fill=(225, 232, 244))


def ic_people(g, x, y, r, t=0.0):
    for dx, sh in ((-0.4, 0.8), (0.4, 0.8), (0.0, 1.0)):
        g.circle(x + dx * r, y - r * 0.3 * sh, r * 0.26 * sh, fill=WHITE)
        g.ellipse([x + dx * r - r * 0.45 * sh, y + r * 0.05, x + dx * r + r * 0.45 * sh, y + r * 0.9 * sh],
                  fill=WHITE)


def ic_warning(g, x, y, r, t=0.0):
    s = 1 + 0.05 * math.sin(t * 6)
    g.poly([(x, y - r * 0.9 * s), (x - r * 0.95 * s, y + r * 0.7 * s), (x + r * 0.95 * s, y + r * 0.7 * s)], fill=GOLD)
    g.text((x, y + r * 0.2), "!", r * 1.0, INK, anchor="mm")


def ic_bottle(g, x, y, r, t=0.0):
    g.rect([x - r * 0.12, y - r * 0.9, x + r * 0.12, y - r * 0.7], fill=(60, 120, 200))
    g.rrect([x - r * 0.32, y - r * 0.72, x + r * 0.32, y + r * 0.85], r * 0.14, fill=(190, 228, 250))
    g.rect([x - r * 0.32, y - r * 0.1, x + r * 0.32, y + r * 0.35], fill=(60, 120, 200))


def ic_corn(g, x, y, r, t=0.0):
    g.poly([(x - r * 0.75, y + r * 0.7), (x - r * 0.2, y - r * 0.2), (x + r * 0.05, y + r * 0.7)], fill=(120, 190, 100))
    g.poly([(x + r * 0.75, y + r * 0.7), (x + r * 0.2, y - r * 0.2), (x - r * 0.05, y + r * 0.7)], fill=(96, 170, 84))
    g.ellipse([x - r * 0.3, y - r * 0.85, x + r * 0.3, y + r * 0.45], fill=(255, 208, 64))
    for i in range(3):
        for j in range(4):
            g.circle(x - r * 0.14 + i * r * 0.14, y - r * 0.6 + j * r * 0.28, r * 0.04, fill=(214, 160, 20))


def ic_wheel(g, x, y, r, t=0.0):
    g.circle(x, y, r * 0.85, fill=(40, 42, 54))
    g.circle(x, y, r * 0.52, fill=(180, 184, 196))
    for k in range(5):
        a = k * 2 * math.pi / 5 + t
        g.line([(x, y), (x + math.cos(a) * r * 0.5, y + math.sin(a) * r * 0.5)], fill=(70, 72, 84), width=max(2, r * 0.06))


def ic_paper(g, x, y, r, t=0.0):
    g.rect([x - r * 0.55, y - r * 0.75, x + r * 0.55, y + r * 0.75], fill=WHITE)
    for k in range(5):
        g.line([(x - r * 0.38, y - r * 0.5 + k * r * 0.28), (x + r * 0.38, y - r * 0.5 + k * r * 0.28)],
               fill=(150, 160, 190), width=max(2, r * 0.05))


ICONS = {
    "cup": ic_cup, "glass": ic_glass, "plate": ic_plate, "roti": ic_roti, "burger": ic_burger,
    "fruit": ic_fruit, "phone": ic_phone, "scissors": ic_scissors, "bag": ic_bag,
    "milk": ic_milk, "sugar": ic_sugar, "tea": ic_tea, "gas": ic_gas, "oil": ic_oil, "flour": ic_flour,
    "veg": ic_veg, "meat": ic_meat, "bolt": ic_bolt, "house": ic_house, "person": ic_person,
    "water": ic_water, "ice": ic_ice, "egg": ic_egg, "box": ic_box, "stall": ic_stall,
    "bottle": ic_bottle, "corn": ic_corn, "wheel": ic_wheel, "paper": ic_paper,
    "clock": ic_clock, "weather": ic_weather, "people": ic_people, "warning": ic_warning,
}
ICON_NAMES = sorted(ICONS)


def icon(g, name, x, y, r, t=0.0):
    fn = ICONS.get(name) or ic_box
    try:
        fn(g, x, y, r, t)
    except TypeError:
        fn(g, x, y, r)


# ---------------------------------------------------------------- characters
ARMS = {
    "idle": (-0.55, 0.85, 0.55, 0.85),
    "talk": (-0.60, 0.80, 0.85, -0.10),
    "happy": (-0.85, -0.75, 0.85, -0.75),
    "sad": (-0.25, 0.95, 0.25, 0.95),
    "think": (-0.50, 0.85, 0.30, -0.55),
    "shock": (-1.00, 0.10, 1.00, 0.10),
    "point": (-0.55, 0.85, 0.80, -0.75),
    "serve": (-0.9, -0.1, 0.9, -0.1),
}


def stick(g, cx, cy, s, pose="idle", t=0.0, talking=False, hat=None, col=WHITE, walk=0.0):
    lw = max(6, s * 0.17)
    bounce = math.sin(t * 9) * s * 0.12 if pose == "happy" else math.sin(t * 3) * s * 0.03
    cy += bounce
    head = (cx, cy)
    neck = (cx, cy + s)
    hip = (cx, neck[1] + 2.3 * s)
    sh = (cx, neck[1] + 0.35 * s)
    alen = 1.9 * s
    lx, ly, rx, ry = ARMS.get(pose, ARMS["idle"])
    if walk:
        sw = math.sin(t * walk)
        lx, ly, rx, ry = -0.35 - 0.2 * sw, 0.9, 0.35 + 0.2 * sw, 0.9
    elif pose in ("talk", "point", "happy", "serve"):
        w = math.sin(t * 8) * 0.12
        ry += w
        if pose in ("happy", "serve"):
            ly += w
    lh = (sh[0] + lx * alen, sh[1] + ly * alen)
    rh = (sh[0] + rx * alen, sh[1] + ry * alen)
    swing = math.sin(t * walk) * 0.8 * s if walk else 0
    ll = (hip[0] - 0.7 * s + swing, hip[1] + 2.5 * s)
    rl = (hip[0] + 0.7 * s - swing, hip[1] + 2.5 * s)
    for a, b in ((neck, hip), (sh, lh), (sh, rh), (hip, ll), (hip, rl)):
        g.line([a, b], fill=col, width=lw)
    g.circle(head[0], head[1], s, fill=col)
    ink = INK
    ey = head[1] - s * 0.1
    for sx in (-1, 1):
        g.circle(head[0] + sx * s * 0.38, ey, s * (0.16 if pose == "shock" else 0.11), fill=ink)
    my = head[1] + s * 0.42
    mw = s * 0.4
    if talking:
        oh = s * (0.08 + 0.2 * abs(math.sin(t * 13)))
        g.ellipse([head[0] - mw * 0.6, my - oh, head[0] + mw * 0.6, my + oh], fill=ink)
    elif pose in ("happy", "serve"):
        g.arc([head[0] - mw, my - mw * 0.6, head[0] + mw, my + mw * 0.6], 15, 165, ink, max(3, s * 0.08))
    elif pose == "sad":
        g.arc([head[0] - mw, my - mw * 0.2, head[0] + mw, my + mw], 200, 340, ink, max(3, s * 0.08))
    elif pose == "shock":
        g.ellipse([head[0] - s * 0.18, my - s * 0.18, head[0] + s * 0.18, my + s * 0.24], fill=ink)
    else:
        g.line([(head[0] - mw * 0.6, my), (head[0] + mw * 0.6, my)], fill=ink, width=max(3, s * 0.08))
    if hat == "cap":
        pts = [(head[0] + math.cos(math.radians(a)) * s * 1.02, head[1] - s * 0.12 + math.sin(math.radians(a)) * s * 1.0)
               for a in range(180, 361, 15)]
        g.poly(pts, fill=(226, 70, 60))
        g.line([(head[0] - s * 1.0, head[1] - s * 0.12), (head[0] + s * 1.5, head[1] - s * 0.12)],
               fill=(180, 40, 36), width=max(4, s * 0.14))
    if pose == "think":
        for k, rr in enumerate((8, 13, 22)):
            g.circle(head[0] + s * (1.2 + k * 0.55), head[1] - s * (1.0 + k * 0.5), rr, outline=WHITE, width=3)


# ---------------------------------------------------------------- stalls
_SHADOW = [(0, 0, 0)]
KETTLE = {"cup", "glass", "tea"}
PAN = {"plate", "roti", "burger", "corn", "egg", "meat"}


def _wheel(g, x, y, r, ang=0.0):
    g.circle(x, y, r, fill=(40, 42, 54))
    g.circle(x, y, r * 0.72, fill=(180, 184, 196))
    for k in range(6):
        a = ang + k * math.pi / 3
        g.line([(x, y), (x + math.cos(a) * r * 0.7, y + math.sin(a) * r * 0.7)], fill=(70, 72, 84), width=max(2, r * 0.06))
    g.circle(x, y, r * 0.12, fill=(40, 42, 54))


def _awning(g, x0, x1, top, h, n, c1, c2):
    sw = (x1 - x0) / n
    for i in range(n):
        c = c1 if i % 2 == 0 else c2
        a, b = x0 + i * sw, x0 + (i + 1) * sw
        g.rect([a, top, b, top + h], fill=c)
        g.ellipse([a, top + h - sw * 0.28, b, top + h + sw * 0.28], fill=c)


def _kettle(g, x, y, r, t):
    g.ellipse([x - r * 0.7, y - r * 0.5, x + r * 0.7, y + r * 0.6], fill=(190, 196, 208))
    g.rect([x - r * 0.35, y - r * 0.7, x + r * 0.35, y - r * 0.45], fill=(150, 156, 170))
    g.line([(x + r * 0.6, y), (x + r * 1.0, y - r * 0.55)], fill=(190, 196, 208), width=max(4, r * 0.15))
    g.arc([x - r * 0.65, y - r * 1.0, x + r * 0.2, y - r * 0.2], 180, 360, (120, 126, 140), max(3, r * 0.1))
    for i in range(3):
        pts = [(x + r * 1.0 + math.sin(t * 3 + i + k) * r * 0.12, y - r * 0.6 - k * r * 0.2 - i * r * 0.1) for k in range(5)]
        g.line(pts, fill=(222, 232, 244), width=max(2, r * 0.07))


def _pan(g, x, y, r, t):
    g.ellipse([x - r * 0.9, y - r * 0.2, x + r * 0.9, y + r * 0.35], fill=(60, 62, 74))
    g.ellipse([x - r * 0.75, y - r * 0.15, x + r * 0.75, y + r * 0.2], fill=(214, 148, 64))
    g.line([(x + r * 0.9, y + r * 0.05), (x + r * 1.5, y + r * 0.05)], fill=(60, 62, 74), width=max(4, r * 0.14))
    for i in range(2):
        pts = [(x - r * 0.2 + i * r * 0.5 + math.sin(t * 3 + k + i) * r * 0.1, y - r * 0.3 - k * r * 0.18) for k in range(4)]
        g.line(pts, fill=(222, 232, 244), width=max(2, r * 0.06))


def _appliance(g, product, x, y, r, t):
    if product in KETTLE:
        _kettle(g, x, y, r, t)
    elif product in PAN:
        _pan(g, x, y, r, t)
    else:
        icon(g, product, x, y - r * 0.1, r * 0.95, t)


def _fit_text(g, text, cx, cy, maxw, size, fill=WHITE):
    size = int(size)
    while size > 14 and g.tw(text, size) > maxw:
        size -= 2
    g.text((cx, cy), text, size, fill, anchor="mm", shadow=True)


def draw_stall(g, cx, by, sc, t, style="thela", product="cup", accent=(226, 70, 60), keeper=True, sign=""):
    if style == "dukaan":
        _dukaan(g, cx, by, sc, t, product, accent, keeper, sign)
    elif style == "stall":
        _table(g, cx, by, sc, t, product, accent, keeper, sign)
    else:
        _thela(g, cx, by, sc, t, product, accent, keeper, sign)


def _thela(g, cx, by, sc, t, product, accent, keeper, sign):
    w = 640 * sc
    wr = 70 * sc
    bb = by - wr * 1.3
    bt = bb - 190 * sc
    x0, x1 = cx - w / 2, cx + w / 2
    pole_top = bt - 340 * sc
    g.ellipse([cx - w * 0.62, by - 12 * sc, cx + w * 0.62, by + 14 * sc], fill=_SHADOW[0])
    for wx in (cx - w * 0.3, cx + w * 0.3):
        _wheel(g, wx, by - wr, wr)
    for px in (x0 + 12 * sc, x1 - 12 * sc):
        g.line([(px, bt), (px, pole_top)], fill=(96, 98, 110), width=9 * sc)
    _awning(g, x0 - 36 * sc, x1 + 36 * sc, pole_top, 70 * sc, 8, accent, WHITE)
    if keeper:
        stick(g, cx, bt - 150 * sc, 34 * sc, "serve", t, hat="cap")
    g.rrect([x0, bt, x1, bb], 14 * sc, fill=(133, 84, 48))
    for k in range(1, 4):
        g.line([(x0 + 10 * sc, bt + k * 47 * sc), (x1 - 10 * sc, bt + k * 47 * sc)], fill=(104, 64, 36), width=3 * sc)
    if sign:
        g.rrect([x0 + 34 * sc, bt + 52 * sc, x1 - 34 * sc, bt + 140 * sc], 14 * sc, fill=accent)
        _fit_text(g, sign, cx, bt + 96 * sc, w * 0.78, 62 * sc)
    g.rrect([x0 - 16 * sc, bt - 24 * sc, x1 + 16 * sc, bt], 8 * sc, fill=(176, 120, 70))
    icon(g, product, cx - w * 0.24, bt - 24 * sc - 52 * sc, 52 * sc, t)
    _appliance(g, product, cx + w * 0.2, bt - 24 * sc - 48 * sc, 50 * sc, t)


def _dukaan(g, cx, by, sc, t, product, accent, keeper, sign):
    w, h = 720 * sc, 470 * sc
    x0, x1 = cx - w / 2, cx + w / 2
    top = by - h
    g.rect([x0, top, x1, by], fill=(206, 176, 128))
    g.rect([x0 + w * 0.12, top + h * 0.34, x1 - w * 0.12, by], fill=(52, 44, 60))
    if keeper:
        stick(g, cx, top + h * 0.5, 36 * sc, "serve", t, hat="cap")
    g.rrect([x0 + w * 0.1, by - h * 0.28, x1 - w * 0.1, by], 6 * sc, fill=(176, 120, 70))
    icon(g, product, cx - w * 0.22, by - h * 0.28 - 44 * sc, 48 * sc, t)
    _appliance(g, product, cx + w * 0.2, by - h * 0.28 - 40 * sc, 46 * sc, t)
    g.rrect([x0 - 10 * sc, top - 90 * sc, x1 + 10 * sc, top], 10 * sc, fill=accent)
    if sign:
        _fit_text(g, sign, cx, top - 45 * sc, w * 0.9, 56 * sc)
    else:
        icon(g, product, cx, top - 45 * sc, 40 * sc, t)
    _awning(g, x0, x1, top + h * 0.12, 54 * sc, 8, accent, WHITE)
    g.ellipse([cx - w * 0.6, by - 10 * sc, cx + w * 0.6, by + 12 * sc], fill=_SHADOW[0])


def _table(g, cx, by, sc, t, product, accent, keeper, sign):
    w = 560 * sc
    x0, x1 = cx - w / 2, cx + w / 2
    ty = by - 190 * sc
    g.ellipse([cx - w * 0.62, by - 12 * sc, cx + w * 0.62, by + 14 * sc], fill=_SHADOW[0])
    ut = ty - 420 * sc
    g.line([(cx, ty), (cx, ut)], fill=(96, 98, 110), width=10 * sc)
    pts = [(cx + math.cos(math.radians(a)) * w * 0.62, ut + 120 * sc + math.sin(math.radians(a)) * 150 * sc)
           for a in range(180, 361, 10)]
    g.poly(pts, fill=accent)
    for i in range(1, 6, 2):
        a0, a1 = 180 + i * 30, 180 + (i + 1) * 30
        seg = [(cx, ut + 120 * sc)] + [(cx + math.cos(math.radians(a)) * w * 0.62,
                                         ut + 120 * sc + math.sin(math.radians(a)) * 150 * sc) for a in range(a0, a1 + 1, 6)]
        g.poly(seg, fill=WHITE)
    if keeper:
        stick(g, cx, ty - 150 * sc, 34 * sc, "serve", t, hat="cap")
    g.rrect([x0, ty, x1, ty + 24 * sc], 6 * sc, fill=(176, 120, 70))
    g.rect([x0 + 30 * sc, ty + 24 * sc, x1 - 30 * sc, by - 10 * sc], fill=(133, 84, 48))
    if sign:
        g.rrect([x0 + 52 * sc, ty + 56 * sc, x1 - 52 * sc, ty + 130 * sc], 12 * sc, fill=accent)
        _fit_text(g, sign, cx, ty + 93 * sc, w * 0.68, 54 * sc)
    icon(g, product, cx - w * 0.22, ty - 50 * sc, 50 * sc, t)
    _appliance(g, product, cx + w * 0.2, ty - 46 * sc, 48 * sc, t)


# ---------------------------------------------------------------- scene helpers
def bstart(sc, k):
    return sc["beats"][k]["start"]


def bdur(sc, k):
    return sc["beats"][k]["dur"]


def cur_beat(sc, t):
    k = 0
    for i, b in enumerate(sc["beats"]):
        if t >= b["start"]:
            k = i
    return k


def counter_text(v):
    return fmt_num(v)


def chip_title(g, text, y=215, size=64, color=GOLD):
    text_block(g, W / 2, y, text, size, color, 940)


def source_tag(g, text, y=1585):
    g.text((W / 2, y), text, 30, (205, 214, 230), anchor="ma")


# ---------------------------------------------------------------- 2.5D street (parallax layers)
STREETS = {
    "day": dict(sky=((92, 170, 235), (205, 234, 250)), far=(150, 176, 205),
                mids=[(226, 190, 150), (200, 150, 120), (170, 190, 200), (232, 214, 170)],
                win=(150, 200, 235), sun=(255, 244, 190), ground=(196, 188, 176), shadow=(150, 142, 130),
                road=(74, 76, 84), lit=False),
    "evening": dict(sky=((84, 96, 176), (255, 176, 110)), far=(120, 112, 150),
                    mids=[(205, 140, 110), (176, 112, 100), (150, 130, 150), (214, 170, 120)],
                    win=(255, 214, 120), sun=(255, 225, 160), ground=(184, 168, 156), shadow=(130, 112, 108),
                    road=(66, 64, 76), lit=True),
    "night": dict(sky=((10, 16, 44), (36, 48, 96)), far=(34, 44, 82),
                  mids=[(52, 60, 104), (60, 52, 96), (44, 66, 100), (70, 58, 90)],
                  win=(255, 214, 120), sun=(240, 244, 255), ground=(70, 74, 96), shadow=(40, 42, 62),
                  road=(32, 34, 44), lit=True),
}
STREET_KEYS = ["evening", "day", "night"]
SETTINGS = ["road", "bazaar", "park", "busstop", "highway", "school"]


def tone(c, key):
    """Re-tint a daylight colour for the time of day."""
    if key == "day":
        return tuple(int(v) for v in c)
    if key == "evening":
        return (min(255, int(c[0] * 0.95 + 10)), int(c[1] * 0.85), int(c[2] * 0.78))
    return (int(c[0] * 0.34), int(c[1] * 0.38), min(255, int(c[2] * 0.5 + 16)))


def _skyline(seed, wmin, wmax, hmin, hmax, total):
    rnd = random.Random(seed)
    out, x = [], 0
    while x < total:
        w = rnd.randint(wmin, wmax)
        out.append((x, w, rnd.randint(hmin, hmax), rnd.randint(0, 3), rnd.random()))
        x += w + rnd.randint(0, 14)
    return out, x


_SKY_FAR = _skyline(11, 90, 170, 110, 250, 2300)
_SKY_MID = _skyline(29, 150, 260, 220, 430, 2600)


# ---- vehicles -------------------------------------------------------------
def _vcar(g, x, y, s, d, col):
    def X(dx):
        return x + dx * d * s
    x0, x1 = sorted((X(-82), X(82)))
    g.rrect([x0, y - 48 * s, x1, y - 10 * s], 8 * s, fill=col)
    g.poly([(X(-48), y - 48 * s), (X(-30), y - 82 * s), (X(34), y - 82 * s), (X(56), y - 48 * s)], fill=col)
    g.poly([(X(-40), y - 50 * s), (X(-26), y - 76 * s), (X(-2), y - 76 * s), (X(-2), y - 50 * s)], fill=(190, 225, 245))
    g.poly([(X(4), y - 50 * s), (X(4), y - 76 * s), (X(30), y - 76 * s), (X(48), y - 50 * s)], fill=(190, 225, 245))
    for wx in (-48, 48):
        g.circle(X(wx), y - 10 * s, 21 * s, fill=(28, 30, 38))
        g.circle(X(wx), y - 10 * s, 9 * s, fill=(170, 174, 186))


def _vrickshaw(g, x, y, s, d):
    def X(dx):
        return x + dx * d * s
    x0, x1 = sorted((X(-62), X(52)))
    g.rrect([x0, y - 52 * s, x1, y - 12 * s], 10 * s, fill=(60, 170, 90))
    g.poly([(X(-62), y - 52 * s), (X(-52), y - 100 * s), (X(40), y - 100 * s), (X(52), y - 52 * s)], fill=(30, 36, 44))
    g.poly([(X(-44), y - 56 * s), (X(-38), y - 90 * s), (X(30), y - 90 * s), (X(38), y - 56 * s)], fill=(170, 205, 225))
    stick(g, X(-6), y - 56 * s - 18 * s, 10 * s, "idle", 0, col=(255, 214, 170))
    for wx in (-38, 44):
        g.circle(X(wx), y - 14 * s, 17 * s, fill=(28, 30, 38))
        g.circle(X(wx), y - 14 * s, 7 * s, fill=(170, 174, 186))


def _vbike(g, x, y, s, d, t=0.0):
    def X(dx):
        return x + dx * d * s
    for wx in (-34, 34):
        g.circle(X(wx), y - 18 * s, 18 * s, outline=(28, 30, 38), width=6 * s)
    g.line([(X(-34), y - 18 * s), (X(-6), y - 52 * s), (X(26), y - 52 * s), (X(34), y - 18 * s)], fill=(210, 60, 60), width=7 * s)
    g.line([(X(-4), y - 52 * s), (X(-12), y - 76 * s)], fill=(40, 40, 50), width=6 * s)
    g.circle(X(-8), y - 108 * s, 12 * s, fill=(255, 214, 170))
    g.line([(X(-8), y - 96 * s), (X(-10), y - 62 * s)], fill=(60, 90, 160), width=10 * s)
    g.line([(X(-8), y - 90 * s), (X(26), y - 62 * s)], fill=(60, 90, 160), width=6 * s)


def _vtruck(g, x, y, s, d):
    def X(dx):
        return x + dx * d * s

    def box(a, b, c, e, fill, r=0):
        x0, x1 = sorted((X(a), X(b)))
        g.rrect([x0, y + c * s, x1, y + e * s], r * s, fill=fill)
    cols = [(226, 70, 60), (255, 200, 61), (60, 170, 120), (96, 165, 250)]
    box(-150, 60, -150, -26, (240, 236, 224), 6)
    for i in range(7):
        x0 = -150 + i * 30
        box(x0 + 2, x0 + 28, -146, -30, cols[i % 4], 4)
    box(66, 130, -112, -26, (60, 120, 200), 8)
    g.poly([(X(96), y - 108 * s), (X(124), y - 108 * s), (X(130), y - 70 * s), (X(96), y - 70 * s)], fill=(190, 225, 245))
    box(-150, 130, -26, -14, (50, 52, 60))
    for wx in (-110, -70, 90):
        g.circle(X(wx), y - 20 * s, 24 * s, fill=(28, 30, 38))
        g.circle(X(wx), y - 20 * s, 10 * s, fill=(170, 174, 186))


def _vbus(g, x, y, s, d, col):
    def X(dx):
        return x + dx * d * s

    def box(a, b, c, e, fill, r=0):
        x0, x1 = sorted((X(a), X(b)))
        g.rrect([x0, y + c * s, x1, y + e * s], r * s, fill=fill)
    box(-130, 130, -124, -18, col, 12)
    for i in range(6):
        wx = -116 + i * 38
        box(wx, wx + 30, -106, -64, (190, 225, 245), 4)
    box(-130, 130, -52, -46, (255, 255, 255))
    box(102, 126, -106, -40, (190, 225, 245), 4)
    for wx in (-82, 84):
        g.circle(X(wx), y - 18 * s, 22 * s, fill=(28, 30, 38))
        g.circle(X(wx), y - 18 * s, 9 * s, fill=(170, 174, 186))


# ---- people / nature ---------------------------------------------------------
def _walkers(g, t, y_ground, n, speed, seed, scale=1.0, packs=False):
    rnd = random.Random(seed)
    for i in range(n):
        d = 1 if rnd.random() < 0.5 else -1
        off = rnd.uniform(0, 1500)
        sp = speed * rnd.uniform(0.7, 1.3)
        p = (t * sp + off) % (W + 300)
        x = p - 150 if d > 0 else W + 150 - p
        s = 11 * scale
        col = rnd.choice([(255, 214, 170), (200, 230, 255), (255, 200, 220), (210, 255, 210), (255, 235, 160)])
        top = y_ground - 5.8 * s
        if packs:
            g.rrect([x - d * s * 1.5 - 5, top + s * 1.1, x - d * s * 0.5 + 5, top + s * 3.1], 3,
                    fill=rnd.choice([(226, 70, 60), (60, 120, 220), (255, 200, 61)]))
        stick(g, x, top, s, "idle", t + i, walk=7, col=col)


def _tree(g, x, base, s, key):
    g.rect([x - 9 * s, base - 95 * s, x + 9 * s, base], fill=tone((110, 76, 50), key))
    for dx, dy, r in ((-42, -135, 52), (0, -175, 62), (44, -132, 50), (0, -112, 56)):
        g.circle(x + dx * s, base + dy * s, r * s, fill=tone((64, 150, 80), key))
    for dx, dy, r in ((-18, -190, 26), (22, -150, 20)):
        g.circle(x + dx * s, base + dy * s, r * s, fill=tone((96, 184, 104), key))


def _bunting(g, t, key, y0, sag, phase=0.0):
    pts = [(x, y0 + sag * math.sin(math.pi * x / W)) for x in range(0, W + 1, 30)]
    g.line(pts, fill=tone((80, 70, 60), key), width=4)
    for i, k in enumerate(range(0, W, 40)):
        y = y0 + sag * math.sin(math.pi * (k + 20) / W) + math.sin(t * 2 + i) * 3
        c = tone((20, 120, 70), key) if i % 2 == 0 else tone((250, 250, 250), key)
        g.poly([(k, y), (k + 34, y), (k + 17, y + 50)], fill=c)


def _mosque(g, x, base, s, col):
    g.rect([x - 90 * s, base - 120 * s, x + 90 * s, base], fill=col)
    g.ellipse([x - 78 * s, base - 230 * s, x + 78 * s, base - 50 * s], fill=col)
    g.rect([x - 6 * s, base - 270 * s, x + 6 * s, base - 225 * s], fill=col)
    for sx in (-1, 1):
        mx = x + sx * 130 * s
        g.rect([mx - 12 * s, base - 300 * s, mx + 12 * s, base], fill=col)
        g.poly([(mx - 16 * s, base - 300 * s), (mx, base - 350 * s), (mx + 16 * s, base - 300 * s)], fill=col)


# ---- shared layers -------------------------------------------------------------
def _sky(g, t, key, st):
    hz = 780
    (r0, g0, b0), (r1, g1, b1) = st["sky"]
    for y in range(14, hz + 130, 8):
        k = (y - 14) / (hz + 116)
        g.rect([0, y, W, y + 9], fill=(int(r0 + (r1 - r0) * k), int(g0 + (g1 - g0) * k), int(b0 + (b1 - b0) * k)))
    if key == "night":
        rnd = random.Random(3)
        for i in range(40):
            x, y = rnd.randint(0, W), rnd.randint(30, 640)
            r = 2 + (1.5 if math.sin(t * 3 + i) > 0.6 else 0)
            g.circle(x, y, r, fill=(255, 255, 255))
    sx, sy = 820 - t * 3, 520
    halo = tuple(min(255, int(v * 0.55 + st["sky"][1][j] * 0.45)) for j, v in enumerate(st["sun"]))
    g.circle(sx, sy, 150, fill=halo)
    g.circle(sx, sy, 95, fill=st["sun"])
    for i, (cx0, cy0, sc) in enumerate(((120, 330, 1.0), (620, 250, 1.3), (900, 420, 0.8))):
        cx = (cx0 + t * (10 + i * 4)) % (W + 400) - 200
        cc = (250, 250, 255) if key != "night" else (70, 80, 128)
        for dx, dy, rr in ((-50, 10, 40), (0, -10, 55), (55, 8, 42)):
            g.circle(cx + dx * sc, cy0 + dy * sc, rr * sc, fill=cc)


def _far_skyline(g, t, st, mosque=False):
    bl, per = _SKY_FAR
    off = -(t * 6) % per
    for k in (-1, 0, 1, 2):
        for bx, bw, bh, ci, rnd_ in bl:
            x0 = bx + off + k * per
            if -300 < x0 < W + 50:
                g.rect([x0, 840 - bh, x0 + bw, 860], fill=st["far"])
        if mosque:
            mx = 900 + off + k * per
            if -300 < mx < W + 300:
                _mosque(g, mx, 860, 0.9, tuple(max(0, c - 18) for c in st["far"]))


def _mid_buildings(g, t, st, hs=1.0):
    bl, per = _SKY_MID
    off = -(t * 16) % per
    for k in (-1, 0, 1, 2):
        for bx, bw, bh, ci, rnd_ in bl:
            x0 = bx + off + k * per
            if not (-300 < x0 < W + 50):
                continue
            bh = bh * hs
            top = 905 - bh
            body = st["mids"][ci % len(st["mids"])]
            g.rect([x0, top, x0 + bw, 905], fill=body)
            g.rect([x0, top, x0 + bw, top + 14], fill=tuple(max(0, c - 40) for c in body))
            cols, rows = max(2, int(bw / 46)), max(2, int(bh / 62))
            for r_ in range(rows):
                for c_ in range(cols):
                    lit = st["lit"] and ((int(bx) + r_ * 7 + c_ * 3) % 3 != 0)
                    wc = st["win"] if (lit or not st["lit"]) else tuple(max(0, v - 90) for v in body)
                    wx = x0 + 14 + c_ * ((bw - 28) / cols)
                    wy = top + 36 + r_ * 56
                    if wy + 30 < 890:
                        g.rect([wx, wy, wx + 22, wy + 32], fill=wc)
            g.rect([x0 + bw * 0.1, 905 - 64, x0 + bw * 0.9, 905 - 40], fill=(240, 240, 240) if ci % 2 else (255, 200, 61))


def _road(g, t, st, top=900, bot=1130, dashes=True, edges=False, divider=False):
    g.rect([0, 880, W, top + 6], fill=st["ground"])
    g.rect([0, top, W, bot], fill=st["road"])
    g.rect([0, bot, W, bot + 14], fill=tuple(min(255, c + 40) for c in st["ground"]))
    mid = (top + bot) / 2
    dash = (t * 260) % 160
    if dashes:
        for i in range(-1, 8):
            g.rect([i * 160 - dash, mid - 6, i * 160 - dash + 80, mid + 6], fill=(235, 235, 225))
    if divider:
        g.rect([0, mid - 12, W, mid - 7], fill=(255, 200, 61))
        g.rect([0, mid + 7, W, mid + 12], fill=(255, 200, 61))
    if edges:
        g.rect([0, top + 12, W, top + 18], fill=(235, 235, 225))
        g.rect([0, bot - 18, W, bot - 12], fill=(235, 235, 225))


def _poles(g, t):
    for i in range(3):
        px = (i * 520 + 100 - t * 40) % (W + 520) - 160
        g.line([(px, 880), (px, 560)], fill=(70, 66, 74), width=10)
        g.line([(px - 70, 590), (px + 70, 590)], fill=(70, 66, 74), width=8)
        g.line([(px - 70, 592), (px - 70 - 260, 640), (px - 70 - 520, 592)], fill=(50, 48, 56), width=3)


def _pos(t, speed, off_, dirn, span=1700):
    p = (t * speed + off_) % span
    return (p - 300) if dirn > 0 else (W + 300 - p)


def _near_ground(g, st, color=None, tiles=True):
    gc = color or st["ground"]
    g.rect([0, 1144, W, 1650], fill=gc)
    if tiles:
        dark = tuple(max(0, c - 16) for c in gc)
        for ty in range(1200, 1650, 110):
            g.rect([0, ty, W, ty + 4], fill=dark)
        for tx in range(-60, W + 120, 180):
            for j, ty in enumerate(range(1144, 1650, 110)):
                xx = tx + (90 if j % 2 else 0)
                g.rect([xx, ty, xx + 4, ty + 110], fill=dark)
    return gc


def _lamp(g, st):
    lx = 130
    g.line([(lx, 1180), (lx, 640)], fill=(60, 60, 70), width=14)
    g.line([(lx, 650), (lx + 90, 640)], fill=(60, 60, 70), width=10)
    if st["lit"]:
        g.circle(lx + 96, 650, 70, fill=tuple(int(v * 0.35 + st["sky"][1][j] * 0.65) for j, v in enumerate((255, 230, 150))))
    g.circle(lx + 96, 646, 20, fill=(255, 236, 170))


# ---- settings ----------------------------------------------------------------
def _set_road(g, t, key, st):
    _far_skyline(g, t, st)
    _mid_buildings(g, t, st)
    _road(g, t, st)
    _poles(g, t)
    _vtruck(g, _pos(t, 150, 100, 1), 1100, 0.78, 1)
    _vrickshaw(g, _pos(t, 210, 700, -1), 1105, 0.9, -1)
    _vcar(g, _pos(t, 260, 1200, 1), 1060, 0.78, 1, (60, 120, 220))
    _vbike(g, _pos(t, 330, 400, -1), 1062, 0.8, -1, t)
    return _near_ground(g, st)


def _set_bazaar(g, t, key, st):
    _far_skyline(g, t, st, mosque=True)
    _mid_buildings(g, t, st, 0.8)
    _bunting(g, t, key, 600, 70)
    _bunting(g, t, key, 690, 50)
    _road(g, t, st)
    _walkers(g, t, 902, 6, 24, 5)
    _vrickshaw(g, _pos(t, 150, 300, 1), 1105, 0.9, 1)
    _vbike(g, _pos(t, 240, 900, -1), 1062, 0.8, -1, t)
    _vbike(g, _pos(t, 190, 1400, 1), 1090, 0.85, 1, t)
    return _near_ground(g, st)


def _set_park(g, t, key, st):
    # distant tree line + mid trees
    rnd = random.Random(8)
    per = 2000
    off = -(t * 5) % per
    for k in (-1, 0, 1):
        for i in range(14):
            x = i * 150 + off + k * per + rnd.randint(-20, 20)
            g.circle(x, 860, rnd.randint(70, 100), fill=tone((44, 110, 66), key))
    off = -(t * 14) % per
    rnd = random.Random(21)
    spots = [(rnd.randint(0, per), rnd.uniform(0.8, 1.15)) for _ in range(7)]
    grass = tone((96, 176, 96), key)
    g.rect([0, 860, W, 1144], fill=grass)
    for k in (-1, 0, 1):
        for x, sc in spots:
            xx = x + off + k * per
            if -200 < xx < W + 200:
                _tree(g, xx, 930, sc, key)
    g.rect([0, 1090, W, 1130], fill=tone((214, 200, 170), key))
    # bench
    bx = 800
    g.rect([bx - 90, 1000, bx + 90, 1014], fill=tone((130, 90, 60), key))
    g.rect([bx - 90, 960, bx + 90, 974], fill=tone((130, 90, 60), key))
    for dx in (-80, 80):
        g.rect([bx + dx - 5, 1000, bx + dx + 5, 1056], fill=tone((60, 60, 70), key))
        g.rect([bx + dx - 5, 960, bx + dx + 5, 1000], fill=tone((60, 60, 70), key))
    _walkers(g, t, 1075, 4, 18, 13, 1.3)
    return _near_ground(g, st, color=tone((206, 196, 178), key))


def _set_busstop(g, t, key, st):
    _far_skyline(g, t, st)
    _mid_buildings(g, t, st, 0.75)
    _road(g, t, st, 900, 1130)
    # shelter
    sx0 = 690
    g.rect([sx0, 780, sx0 + 340, 800], fill=tone((70, 74, 90), key))
    for px in (sx0 + 12, sx0 + 328):
        g.rect([px - 6, 800, px + 6, 905], fill=tone((90, 94, 110), key))
    g.rect([sx0 + 24, 806, sx0 + 316, 888], fill=tuple(min(255, int(v)) for v in (170, 215, 240)) if key == "day" else tone((150, 195, 225), key))
    g.rect([sx0 + 40, 872, sx0 + 300, 884], fill=tone((130, 90, 60), key))
    g.rect([sx0 - 40, 640, sx0 - 28, 905], fill=tone((90, 94, 110), key))
    g.rrect([sx0 - 110, 640, sx0 + 40, 700], 8, fill=tone((30, 110, 190), key))
    g.text((sx0 - 35, 670), "BUS STOP", 24, WHITE, anchor="mm")
    _poles(g, t)
    _vbus(g, _pos(t, 140, 200, 1), 1100, 0.8, 1, (226, 70, 60))
    _vcar(g, _pos(t, 250, 1000, -1), 1075, 0.78, -1, (250, 190, 40))
    _vbike(g, _pos(t, 320, 500, 1), 1062, 0.8, 1, t)
    _walkers(g, t, 902, 3, 8, 3)
    return _near_ground(g, st)


def _set_highway(g, t, key, st):
    sand = tone((216, 188, 142), key)
    for layer, (col, sp, hs) in enumerate(((tone((150, 140, 156), key), 3, 1.0), (tone((178, 150, 124), key), 9, 0.7))):
        per = 1800
        off = -(t * sp) % per
        rnd = random.Random(40 + layer)
        peaks = [(i * 260 + rnd.randint(-30, 30), rnd.randint(120, 260) * hs) for i in range(8)]
        for k in (-1, 0, 1):
            for px, ph in peaks:
                x = px + off + k * per
                if -400 < x < W + 400:
                    g.poly([(x - 230, 870), (x, 870 - ph), (x + 230, 870)], fill=col)
    g.rect([0, 860, W, 1144], fill=sand)
    # dhaba shed + charpai
    g.poly([(70, 800), (470, 800), (520, 845), (30, 845)], fill=tone((150, 80, 60), key))
    for px in (90, 450):
        g.rect([px - 5, 845, px + 5, 905], fill=tone((90, 70, 60), key))
    for cx_ in (170, 330):
        g.rect([cx_, 880, cx_ + 110, 892], fill=tone((190, 120, 70), key))
        for lx in (cx_ + 8, cx_ + 94):
            g.rect([lx, 892, lx + 6, 912], fill=tone((110, 70, 40), key))
    # billboard
    g.rect([820, 700, 830, 880], fill=tone((90, 94, 110), key))
    g.rect([980, 700, 990, 880], fill=tone((90, 94, 110), key))
    g.rrect([780, 610, 1030, 720], 10, fill=tone((30, 130, 80), key))
    g.text((905, 665), "DHABA", 50, WHITE, anchor="mm")
    _road(g, t, st, 905, 1140, dashes=False, edges=True, divider=True)
    _poles(g, t)
    _vtruck(g, _pos(t, 200, 100, 1), 1105, 0.82, 1)
    _vbus(g, _pos(t, 170, 900, -1), 1008, 0.62, -1, (60, 160, 120))
    _vcar(g, _pos(t, 300, 1300, 1), 1060, 0.7, 1, (220, 220, 230))
    return _near_ground(g, st, color=tone((206, 180, 138), key), tiles=False)


def _set_school(g, t, key, st):
    _far_skyline(g, t, st)
    wall = tone((242, 206, 96), key)
    g.rect([0, 790, W, 905], fill=wall)
    g.rect([0, 790, W, 810], fill=tone((255, 255, 255), key))
    g.rect([0, 880, W, 905], fill=tone((90, 150, 90), key))
    for px in (420, 610):
        g.rect([px, 690, px + 50, 905], fill=tone((220, 180, 70), key))
    g.rrect([400, 650, 680, 730], 12, fill=tone((30, 110, 190), key))
    g.text((540, 690), "SCHOOL", 52, WHITE, anchor="mm")
    for tx in (140, 960):
        _tree(g, tx, 905, 0.9, key)
    _road(g, t, st)
    _walkers(g, t, 902, 8, 16, 9, 1.15, packs=True)
    _vbus(g, _pos(t, 150, 300, 1), 1100, 0.8, 1, (255, 200, 40))
    _vrickshaw(g, _pos(t, 210, 1100, -1), 1105, 0.9, -1)
    _vbike(g, _pos(t, 300, 600, 1), 1062, 0.8, 1, t)
    return _near_ground(g, st)


SET_FNS = {"road": _set_road, "bazaar": _set_bazaar, "park": _set_park, "busstop": _set_busstop,
           "highway": _set_highway, "school": _set_school}


def draw_street(g, t, key="evening", setting="road"):
    st = STREETS[key]
    _sky(g, t, key, st)
    ground = SET_FNS.get(setting, _set_road)(g, t, key, st)
    _lamp(g, st)
    _SHADOW[0] = tuple(int(v * 0.74) for v in ground)


# ---------------------------------------------------------------- scenes
def sc_hook(g, sc, t, ctx):
    m, c = ctx["model"], ctx["calc"]
    pop = back(t / 0.55)
    draw_street(g, t, ctx.get("street", "evening"), ctx.get("setting", "road"))
    draw_stall(g, 540, 1330, 0.98 * max(0.02, pop), t, m["shop"], m["product_icon"], ctx["accent"],
               sign=str(m.get("sign", ""))[:18])
    t0 = t - bstart(sc, 0)
    if t0 > 0:
        k = back(t0 / 0.45)
        w, h = 520 * k, 250 * k
        cy = 520 + math.sin(t * 3) * 6
        g.rrect([540 - w / 2, cy - h / 2, 540 + w / 2, cy + h / 2], 36 * k, fill=WHITE, outline=GOLD, width=10)
        g.circle(540 - w / 2 + 40 * k, cy, 14 * k, fill=(60, 80, 120))
        g.text((560, cy - 6), f"Rs {fmt_num(c['sell'])}", 112 * k, INK, anchor="mm")
        g.text((560, cy + 78 * k), f"1 {m['unit_roman']}", 44 * k, (90, 100, 130), anchor="mm")
    t1 = t - bstart(sc, 1)
    if t1 > 0:
        xs = [230, 400, 690, 850]
        for i, xe in enumerate(xs):
            p = ease((t1 - i * 0.22) / 1.1)
            xstart = -120 if i % 2 == 0 else W + 120
            x = lerp(xstart, xe, p)
            moving = p < 1
            stick(g, x, 1580 - 5.8 * 46, 46, "idle", t + i, hat=None, walk=9 if moving else 0,
                  col=[(255, 214, 170), (200, 230, 255), (255, 200, 220), (210, 255, 210)][i])
        n = int(c["units"] * ease(t1 / (bdur(sc, 1) * 0.8)))
        pill(g, 540, 300, f"{fmt_num(n)} {m['unit_roman']} / din", 62, (255, 255, 255), INK)
        pill(g, 540, 395, "farzi andaza", 34, (80, 100, 150), WHITE, 24, 8)


def sc_revenue(g, sc, t, ctx):
    m, c = ctx["model"], ctx["calc"]
    t0 = t - bstart(sc, 0)
    t1 = t - bstart(sc, 1)
    prod = m["product_icon"]
    cols, rows = 8, 4
    for i in range(cols * rows):
        d = t0 - i * 0.03
        if d <= 0:
            continue
        k = back(d / 0.3)
        x = 540 + (i % cols - (cols - 1) / 2) * 118
        y = 300 + (i // cols) * 118
        icon(g, prod, x, y, 40 * k, t)
    # equation
    a = fmt_num(c["units"])
    b = f"Rs {fmt_num(c['sell'])}"
    fs = 110
    wa, wx, wb = g.tw(a, fs), g.tw("x", fs), g.tw(b, fs)
    gap = 36
    total = wa + wx + wb + gap * 2
    x = 540 - total / 2
    if t0 > 0.15:
        k = back((t0 - 0.15) / 0.4)
        g.text((x, 700 - 60 * (1 - k)), a, fs, WHITE, anchor="la", shadow=True)
        g.text((x + wa + gap, 700 - 60 * (1 - k)), "x", fs, GOLD, anchor="la")
        g.text((x + wa + gap * 2 + wx, 700 - 60 * (1 - k)), b, fs, WHITE, anchor="la", shadow=True)
    if t1 > 0:
        v = int(c["rev"] * ease(t1 / (bdur(sc, 1) * 0.75)))
        g.text((540, 880), "din ki bikri", 52, (205, 214, 230), anchor="ma")
        g.text((540, 950), f"Rs {fmt_num(v)}", 150 + 8 * math.sin(t1 * 6) if t1 < 1 else 150, GOLD, anchor="ma", shadow=True)
        rnd = random.Random(7)
        for i in range(16):
            x0 = rnd.randint(80, W - 80)
            sp = rnd.uniform(500, 900)
            delay = rnd.uniform(0, 1.2)
            y = (t1 - delay) * sp - 100
            if 0 < y < 1500:
                coin(g, x0, y, 26)
        coin_y = 1370 + math.sin(t * 5) * 8
        g.ellipse([300, 1330, 780, 1520], fill=(150, 110, 40))
        g.ellipse([300, 1290, 780, 1480], fill=GOLD)
        g.text((540, 1390), "Rs", 120, GOLD_D, anchor="mm")


def sc_rows(g, sc, t, ctx):
    """Generic list scene: intro, rows (icon, name, value, src), total."""
    chip_title(g, sc.get("title", ""), 200, 62)
    rows = sc.get("rows") or []
    y0, rh = 340, 138
    seg_colors = [(248, 113, 113), (251, 146, 60), (250, 204, 21), (96, 165, 250), (192, 132, 252), (74, 222, 128)]
    revealed_total = 0.0
    maxv = sum(r.get("value", 0) for r in rows) or 1
    bar_x0, bar_w, bar_y = 90, 900, 1230
    g.rrect([bar_x0, bar_y, bar_x0 + bar_w, bar_y + 44], 22, fill=(40, 52, 86))
    run = 0.0
    for i, r in enumerate(rows):
        k = r.get("beat", 0)
        tt = t - bstart(sc, k)
        if tt <= 0:
            continue
        p = back(tt / 0.4)
        y = y0 + i * rh
        xoff = (1 - ease(tt / 0.35)) * -500
        g.rrect([60 + xoff, y, W - 60 + xoff, y + rh - 18], 30, fill=(255, 255, 255))
        drop = (1 - ease(tt / 0.45)) * -260
        icon(g, r.get("icon", "box"), 150 + xoff, y + (rh - 18) / 2 + drop * 0.3, 46, t)
        src_txt = r.get("src", "")
        if src_txt:
            g.text((250 + xoff, y + 24), r.get("name", ""), 50, INK, anchor="la")
            g.text((250 + xoff, y + 82), src_txt, 28, (120, 130, 160), anchor="la")
        else:
            g.text((250 + xoff, y + (rh - 18) / 2), r.get("name", ""), 50, INK, anchor="lm")
        if tt > bdur(sc, k) * 0.45:
            kk = back((tt - bdur(sc, k) * 0.45) / 0.35)
            val = r.get("value", 0)
            g.text((W - 100, y + (rh - 18) / 2), f"Rs {fmt_num(val)}", 62 * max(0.2, kk), (200, 50, 60) if sc.get("neg", True) else (30, 140, 80), anchor="rm")
            frac = val / maxv * kk
            seg_w = bar_w * frac
            g.rrect([bar_x0 + run, bar_y, bar_x0 + run + seg_w, bar_y + 44], 18, fill=seg_colors[i % len(seg_colors)])
            run += bar_w * (val / maxv)
            revealed_total += val
    tk = sc.get("total_beat")
    if tk is not None:
        tt = t - bstart(sc, tk)
        if tt > 0:
            k = back(tt / 0.45)
            g.rrect([100, 1300, W - 100, 1530], 40, fill=(255, 255, 255), outline=GOLD, width=8)
            g.text((540, 1330), sc.get("total_label", ""), 44, (90, 100, 130), anchor="ma")
            g.text((540, 1385), f"Rs {fmt_num(sc.get('total_value', 0))}", 112 * max(0.3, k), (200, 50, 60) if sc.get("neg", True) else (30, 140, 80), anchor="ma")
    if sc.get("source"):
        source_tag(g, sc["source"], 1560)


def sc_unit_profit(g, sc, t, ctx):
    c = ctx["calc"]
    sell, cost, prof = c["sell"], c["unit_cost"], c["unit_profit"]
    t0 = t - bstart(sc, 0)
    t1 = t - bstart(sc, 1)
    bx, bw = 400, 280
    top, bot = 330, 1130
    hgt = bot - top
    if t0 > 0:
        k = ease(t0 / 0.6)
        g.rrect([bx, bot - hgt * k, bx + bw, bot], 16, fill=(74, 222, 128))
        cost_h = hgt * (cost / sell) if sell else 0
        kc = ease((t0 - 0.5) / 0.8)
        if kc > 0:
            g.rrect([bx, bot - cost_h * kc, bx + bw, bot], 16, fill=(248, 113, 113))
        g.text((bx - 30, top + 6), f"Bikri", 46, WHITE, anchor="ra")
        g.text((bx - 30, top + 62), f"Rs {fmt_num(sell)}", 66, GREEN, anchor="ra", shadow=True)
        if kc > 0.5:
            midy = bot - cost_h / 2
            g.text((bx + bw + 30, midy - 50), "Kharcha", 46, WHITE, anchor="la")
            g.text((bx + bw + 30, midy), f"Rs {fmt_num(cost)}", 66, RED, anchor="la", shadow=True)
    if t1 > 0:
        cost_h = hgt * (cost / sell) if sell else 0
        py0, py1 = bot - hgt, bot - cost_h
        pulse = 1 + 0.04 * math.sin(t1 * 8)
        g.rrect([bx - 8 * pulse, py0 - 8, bx + bw + 8 * pulse, py1], 16, fill=GOLD)
        g.text((540, 1210), "bachat / " + ctx["model"]["unit_roman"], 46, (205, 214, 230), anchor="ma")
        v = int(prof * ease(t1 / (bdur(sc, 1) * 0.6)))
        g.text((540, 1265), f"Rs {fmt_num(v)}", 150, GOLD, anchor="ma", shadow=True)
        if sell:
            pill(g, 540, 1480, f"margin ~ {round(prof / sell * 100)}%", 44, (255, 255, 255), INK)


def sc_counter(g, sc, t, ctx):
    """Daily scene: a wallet counter that goes up then down as fixed costs are taken out."""
    chip_title(g, sc.get("title", ""), 200, 62)
    k = cur_beat(sc, t)
    b = sc["beats"][k]
    tt = t - b["start"]
    p = ease((tt - b["dur"] * 0.1) / (b["dur"] * 0.55))
    v = lerp(b["val_from"], b["val_to"], p)
    final = b.get("final")
    col = GOLD if final or b["val_to"] >= b["val_from"] else RED
    g.rrect([160, 330, 920, 640], 50, fill=(255, 255, 255), outline=GOLD if final else None, width=8)
    g.text((540, 360), b.get("label", "kamai"), 40, (110, 120, 150), anchor="ma")
    g.text((540, 430), f"Rs {fmt_num(int(v))}", 128 + (10 * math.sin(tt * 8) if final and tt < 0.8 else 0),
           (30, 150, 90) if (v >= 0 and col == GOLD) else (200, 50, 60), anchor="ma")
    # wallet
    g.rrect([330, 760, 750, 1010], 40, fill=(156, 98, 52))
    g.rrect([330, 760, 750, 850], 40, fill=(190, 126, 70))
    g.circle(690, 930, 34, fill=GOLD, outline=GOLD_D, width=6)
    # fixed-cost rows
    y = 1090
    for kk, bb in enumerate(sc["beats"]):
        r = bb.get("row")
        if not r or t < bb["start"]:
            continue
        ttk = t - bb["start"]
        xo = (1 - ease(ttk / 0.35)) * -500
        g.rrect([80 + xo, y, W - 80 + xo, y + 112], 28, fill=(255, 255, 255))
        icon(g, r.get("icon", "box"), 160 + xo, y + 56, 36, t)
        g.text((230 + xo, y + 56), r.get("name", ""), 46, INK, anchor="lm")
        g.text((W - 120 + xo, y + 56), f"- Rs {fmt_num(r.get('value', 0))}", 52, (200, 50, 60), anchor="rm")
        y += 128
    if k == 0 and tt > 0.2:
        for i in range(10):
            x0 = 360 + (i * 37) % 360
            yy = 700 - ((tt * 400 + i * 60) % 360)
            coin(g, x0, yy, 24)


def sc_month(g, sc, t, ctx):
    c = ctx["calc"]
    chip_title(g, sc.get("title", ""), 200, 62)
    tt = t - bstart(sc, 0)
    dur = bdur(sc, 0)
    days = c["days"]
    prog = ease((tt - dur * 0.08) / (dur * 0.65))
    filled = int(round(days * prog))
    cols, rows = 6, 5
    cw, ch = 150, 128
    x0 = 540 - cols * cw / 2
    y0 = 330
    for i in range(cols * rows):
        x = x0 + (i % cols) * cw
        y = y0 + (i // cols) * ch
        if i < days:
            if i < filled:
                g.rrect([x + 6, y + 6, x + cw - 6, y + ch - 6], 16, fill=(255, 255, 255))
                coin(g, x + cw / 2, y + ch / 2, 34)
            else:
                g.rrect([x + 6, y + 6, x + cw - 6, y + ch - 6], 16, fill=(60, 76, 112))
        else:
            g.rrect([x + 6, y + 6, x + cw - 6, y + ch - 6], 16, fill=(40, 52, 86))
            g.text((x + cw / 2, y + ch / 2), "off", 34, (120, 134, 170), anchor="mm")
    v = int(c["month_profit"] * prog)
    g.text((540, 1050), "mahine ki kamai", 48, (205, 214, 230), anchor="ma")
    g.text((540, 1110), f"Rs {fmt_num(v)}", 150, GOLD, anchor="ma", shadow=True)
    pill(g, 540, 1340, f"{days} din x Rs {fmt_num(c['daily_profit'])}", 50, (255, 255, 255), INK)


def sc_payback(g, sc, t, ctx):
    c = ctx["calc"]
    chip_title(g, sc.get("title", ""), 200, 62)
    tt = t - bstart(sc, 0)
    dur = bdur(sc, 0)
    prog = ease((tt - dur * 0.1) / (dur * 0.7))
    pb = c["payback"]
    bx0, bx1, by0 = 120, 960, 700
    g.rrect([bx0, by0, bx1, by0 + 120], 60, fill=(40, 52, 86))
    g.rrect([bx0, by0, bx0 + (bx1 - bx0) * prog, by0 + 120], 60, fill=GREEN)
    shown = max(0, min(pb, int(math.ceil(pb * prog))))
    g.text((540, 880), "mahine", 48, (205, 214, 230), anchor="ma")
    g.text((540, 940), f"{shown}", 240, GOLD, anchor="ma", shadow=True)
    pill(g, 540, 560, f"Shuruaati kharcha Rs {fmt_num(c['setup_total'])}", 46, (255, 255, 255), INK)
    pill(g, 540, 1280, "lagat wapas hone me lagne wale mahine", 38, (80, 100, 150), WHITE)


def sc_reality(g, sc, t, ctx):
    k = cur_beat(sc, t)
    b = sc["beats"][k]
    tt = t - b["start"]
    pop = back(tt / 0.5)
    chip_title(g, "Lekin zara ruko...", 210, 66, WHITE)
    icon(g, b.get("icon", "warning"), 540, 760, 230 * max(0.1, pop), t)
    if b.get("big"):
        text_block(g, 540, 1090, b["big"], 70, GOLD, 900)


def sc_outro(g, sc, t, ctx):
    k = cur_beat(sc, t)
    b = sc["beats"][k]
    tt = t - b["start"]
    if b.get("kind") == "takeaway":
        pop = back(tt / 0.5)
        pill(g, 540, 330, "yaad rakho", 44, GOLD, INK)
        text_block(g, 540, 470, b.get("big", ""), 80 * (0.8 + 0.2 * pop), WHITE, 940)
        stick(g, 540, 1130, 82, "think", t)
    else:
        pop = back(tt / 0.5)
        stick(g, 540, 1130, 82, "talk", t, talking=True)
        g.text((540, 420), "?", 330 * max(0.2, pop), GOLD, anchor="ma", shadow=True)
        pill(g, 540, 800, "COMMENT me batao", 62 * max(0.3, pop), WHITE, INK)


SCENES = {
    "hook": sc_hook, "revenue": sc_revenue, "rows": sc_rows, "unit_profit": sc_unit_profit,
    "counter": sc_counter, "month": sc_month, "payback": sc_payback, "reality": sc_reality, "outro": sc_outro,
}


# ---------------------------------------------------------------- frame
def draw_caption(g, sc, t):
    b = sc["beats"][cur_beat(sc, t)]
    cap = b.get("caption", "")
    top, bot = 1650, 1870
    g.rrect([50, top, W - 50, bot], 36, fill=(8, 14, 30), outline=GOLD, width=5)
    size = 62
    lines = wrap(g, cap, size, W - 190)
    while len(lines) > 3 and size > 40:
        size -= 4
        lines = wrap(g, cap, size, W - 190)
    block = len(lines) * size * 1.16
    y = top + ((bot - top) - block) / 2
    for line in lines:
        g.text((W / 2, y), line, size, WHITE, anchor="ma")
        y += size * 1.16


def render_frame(bg, sc, t, ctx, gprog):
    img = bg.copy()
    g = G(img)
    g.rect([0, 0, W, 14], fill=(20, 30, 50))
    g.rect([0, 0, int(W * gprog), 14], fill=GOLD)
    g.oy = (1 - ease(t / 0.32)) * 80
    SCENES[sc["type"]](g, sc, t, ctx)
    g.oy = 0
    draw_caption(g, sc, t)
    return img.reduce(SS)
