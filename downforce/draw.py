"""Type, paper, instrument markings and reusable drawing primitives."""

import math
from functools import lru_cache

import numpy as np
import pygame as pg

from .identity import current

W, H = 1280, 768
INK = (23, 49, 54)
PAPER = (244, 239, 221)
DIM = (73, 94, 91)
LINE = (151, 152, 133)
RED = (175, 54, 29)
TEAL = (15, 84, 76)
GOLD = (244, 179, 63)
DARK = (15, 36, 39)
WHITE = (255, 250, 227)


def boost_meter(dst, car, x, y):
    """Show pressure relative to the fitted target and available torque gain."""
    t = car.turbo
    mint = (144, 248, 192)
    pg.draw.rect(dst, DARK, (x, y, 177, 54))
    text(dst, "BOOST", x + 11, y + 12, 13, "code", GOLD, spacing=1)
    text(dst, "TORQUE", x + 166, y + 12, 13, "code", GOLD, "right", spacing=1)
    text(dst, f"{t.boost:.2f} BAR", x + 11, y + 32, 18, "code", WHITE, cache=False)
    text(dst, f"{car.boost_factor - 1:+.0%}", x + 166, y + 32, 18, "code", mint, "right")
    pg.draw.rect(dst, (56, 78, 78), (x, y + 50, 177, 4))
    pg.draw.rect(dst, mint, (x, y + 50, round(177 * t.pressure), 4))
    limit = min(car.boost_limit, car.cooling_limit)
    if limit < 1:
        pg.draw.rect(dst, GOLD, (x + round(177 * limit), y + 47, 2, 7))


@lru_cache(maxsize=96)
def font(family, size):
    names = {
        "title": "impact,oswald,anton,dejavusanscondensed,liberationsans,dejavusans",
        "body": "segoeui,dejavusans,liberationsans",
        "mono": "consolas,liberationmono,dejavusansmono",
        "strong": "segoeui,dejavusans,liberationsans",
        "code": "consolas,liberationmono,dejavusansmono",
    }
    path = pg.font.match_font(names[family], bold=family in ("code", "strong"))
    if not path and family in ("code", "mono"):
        # Some Linux installs split DejaVu Mono into an optional package.
        path = pg.font.match_font("dejavusans,liberationsans", bold=family == "code")
        if path:
            size = round(size * .9)
    # pygame scales its built-in FreeSans down for historical compatibility.
    f = pg.font.Font(path, size if path else round(size * 1.3))
    if family == "title" and path and "impact" not in path.lower():
        f.bold = True
    return f


_ARROWS = {"↑": (0, -1), "↓": (0, 1), "←": (-1, 0), "→": (1, 0)}


def _key_arrow(f, symbol, colour):
    """Draw the direction when even the built-in font lacks the keyboard glyph."""
    height = f.get_height()
    width = max(9, round(.84 * height))
    glyph = pg.Surface((width, height), pg.SRCALPHA)
    middle = pg.Vector2(width // 2, height // 2)
    unit = pg.Vector2(_ARROWS[symbol])
    tip = middle + unit * (width // 2 - 1)
    base = tip - unit * (width // 3)
    side = unit.rotate(90) * (width // 3)
    pg.draw.line(glyph, colour, middle * 2 - tip, tip, max(1, height // 9))
    pg.draw.lines(glyph, colour, False, [base - side, tip, base + side], max(1, height // 9))
    return glyph


@lru_cache(maxsize=450)
def _label(text, size, family, col, max_w, spacing):
    f = font(family, size)
    fallback = (not text.isascii() and any(v in text for v in _ARROWS)
                and f.metrics("↑←") == f.metrics("\uffff\uffff"))
    if spacing or fallback:
        glyphs = [_key_arrow(f, v, col) if fallback and v in _ARROWS else f.render(v, True, col)
                  for v in text]
        image = pg.Surface(
            (sum(g.get_width() + spacing for g in glyphs), f.get_height() + 3), pg.SRCALPHA
        )
        x = 0
        for glyph in glyphs:
            image.blit(glyph, (x, 0))
            x += glyph.get_width() + spacing
    else:
        image = f.render(text, True, col)
    image = image.subsurface(image.get_bounding_rect())
    if max_w and image.get_width() > max_w:
        image = pg.transform.smoothscale(image, (max_w, image.get_height()))
    return image


def text(dst, msg, x, y, size, family="body", col=INK, align="left", max_w=None, spacing=0, cache=True):
    """Coordinates use the middle of the printed ink, independent of platform metrics."""
    msg = str(msg)
    if not msg.strip():
        return
    make = _label if cache else _label.__wrapped__
    glyph = make(msg, size, family, col, max_w, spacing)
    r = glyph.get_rect()
    setattr(r, {"left": "midleft", "right": "midright", "center": "center"}[align], (x, y))
    dst.blit(glyph, r)
    return r


def rule(dst, x, y, x2, y2, col=LINE, width=1):
    pg.draw.line(dst, col, (x, y), (x2, y2), width)


def toggle(dst, rect, label, hover, selected=False, dark=False, inactive=False):
    ink = WHITE if dark else INK
    back = DARK if dark else PAPER
    border = (65, 86, 83) if dark else LINE
    if selected:
        ink, back = (DARK, GOLD) if dark else (WHITE, TEAL)
    elif hover and not inactive:
        back, ink = (WHITE, DARK) if dark else (INK, WHITE)
    if inactive:
        ink = border
    pg.draw.rect(dst, back, rect)
    if not selected:
        pg.draw.rect(dst, border, rect, 1)
    text(dst, label, *rect.center, 16, "code", ink, "center", rect.w - 6, spacing=1)


def flag(dst, x, y, col=RED, s=6, other=None):
    for i in range(5):
        for j in range(3):
            if (i + j) % 2 == 0 or other is not None:
                pg.draw.rect(dst, col if not (i + j) % 2 else other, (x + i * s, y + j * s, s, s))


def arrow(dst, center, angle, col, size=10):
    point = pg.Vector2(center)
    unit = pg.Vector2(1, 0).rotate_rad(angle)
    side = unit.rotate(90)
    pg.draw.polygon(
        dst,
        col,
        [
            point + size * unit,
            point - size * (unit * 0.74 + side * 0.84),
            point - unit * size * 0.34,
            point + size * (side * 0.84 - unit * 0.74),
        ],
    )


def icon():
    s = pg.Surface((64, 64), pg.SRCALPHA)
    pg.draw.rect(s, INK, (0, 0, 64, 64), border_radius=10)
    pg.draw.polygon(s, RED, [(0, 45), (64, 27), (64, 43), (0, 61)])
    flag(s, 12, 17, WHITE, 8, INK)
    return s


@lru_cache(maxsize=1)
def paper():
    image = pg.Surface((W, H))
    image.fill(PAPER)
    for i in range(20, W, 20):
        rule(image, i, 0, i, H, (226, 223, 205) if i % 100 else (219, 217, 198))
    for i in range(20, H, 20):
        rule(image, 0, i, W, i, (226, 223, 205) if i % 100 else (219, 217, 198))
    idx = np.random.default_rng(1967)
    n = idx.normal(0, 2.9, (W, H, 1))
    px = pg.surfarray.pixels3d(image)
    px[:] = np.clip(px + n, 0, 255)
    del px
    return image


def drawing_board(dst, sheet, mode="TEAM GARAGE"):
    dst.blit(paper(), (0, 0))
    pg.draw.rect(dst, INK, (22, 20, W - 44, H - 40), 1)
    flag(dst, 44, 40)
    text(dst, "GRAND PRIX ONE", 88, 49, 18, "code", INK, spacing=2)
    rule(dst, 290, 20, 290, 78, INK)
    text(dst, mode, 316, 49, 17, "code", RED, max_w=568, spacing=3)
    text(dst, current().year, W - 317, 49, 23, "title", INK, "center")
    rule(dst, W - 373, 20, W - 373, 78, INK)
    rule(dst, W - 262, 20, W - 262, 78, INK)
    text(dst, sheet, W - 143, 49, 16, "code", DIM, "center", 205, 1)
    rule(dst, 22, 78, W - 23, 78, INK)


def cross(dst, x, y, r=8):
    pg.draw.circle(dst, LINE, (x, y), r, 1)
    rule(dst, x - r - 5, y, x + r + 5, y, DIM)
    rule(dst, x, y - r - 5, x, y + r + 5, DIM)


def keys(dst, x, y, cap, label, width=None, col=INK):
    width = width or max(33, 12 * len(cap) + 16)
    r = pg.Rect(x, y - 16, width, 32)
    pg.draw.rect(dst, col, r, 1, border_radius=3)
    text(dst, cap, r.centerx, y, 16, "code", col, "center", width - 8)
    text(dst, label, r.right + 10, y, 16, "strong", col)
    return r


def lap_time(seconds):
    if seconds is None:
        return "--:--.---"
    msec = max(0, int(seconds * 1000 + 0.5))
    return f"{msec // 60000:02}:{msec // 1000 % 60:02}.{msec % 1000:03}"


def route_image(track, rect, base, colour, start_col, show_gates=True, thickness=5):
    """Antialiased outline of the actual loaded centreline, in a fitted rectangle."""
    rect = pg.Rect(rect)
    pixels = pg.Surface((rect.w * 3, rect.h * 3), pg.SRCALPHA)
    vec = pg.Vector2
    points = track.route or [(0, 0), (track.width, track.height)]
    xs, ys = zip(*points)
    lo = vec(min(xs), min(ys))
    hi = vec(max(xs), max(ys))
    k = min((rect.w - 35) / max(hi.x - lo.x, 1), (rect.h - 35) / max(hi.y - lo.y, 1))

    def xy(v):
        return vec(rect.size) * 0.5 + (vec(v) - (lo + hi) / 2) * k

    if track.route:
        pts = [xy(p) * 3 for p in points]
        pg.draw.lines(pixels, colour, True, pts, thickness * 3)
        for p in pts:
            pg.draw.circle(pixels, colour, p, thickness * 1.5)
        if show_gates:
            for g in track.gates[1:]:
                pg.draw.circle(pixels, base, xy(g.center) * 3, 5)
            for i in [len(pts) // 4, 3 * len(pts) // 4]:
                a, b = pts[i - 2], pts[i]
                arrow(pixels, b, math.atan2(b.y - a.y, b.x - a.x), start_col, 27)
        g = track.gates[0]
        pg.draw.circle(pixels, base, xy(g.center) * 3, 24)
        pg.draw.circle(pixels, start_col, xy(g.center) * 3, 17)
    scale = pg.transform.smoothscale(pixels, rect.size)
    return scale, (vec(rect.center) - (lo + hi) * k * 0.5), k
