"""Local driver photographs and original, period-tinted accreditation art."""

import re
from functools import lru_cache
from pathlib import Path
from random import Random

import pygame as pg

NOMINAL = (240, 238)
SKIN = ((210, 154, 107), (188, 121, 81), (235, 177, 130),
        (155, 101, 74), (113, 71, 51), (206, 139, 112))
HAIR = ((32, 27, 26), (61, 34, 26), (112, 79, 43), (144, 107, 64), (61, 56, 53))
SUITS = ((48, 92, 99), (116, 53, 43), (60, 71, 78), (115, 101, 72),
         (81, 65, 97), (53, 75, 62))


def _light(colour, offset):
    return tuple(max(0, min(255, c + offset)) for c in colour)


def _blend(a, b, weight):
    return tuple(round(c + weight * (d-c)) for c, d in zip(a, b, strict=True))


def _local(home, filename):
    if home is None or not filename or not re.fullmatch(r"[A-Za-z0-9 _-]{1,48}\.png", filename):
        return None
    try:
        base = Path(home).resolve()
        folder = (base / "portraits").resolve()
        path = (folder / filename).resolve()
        if not folder.is_relative_to(base) or not path.is_relative_to(folder) or not path.is_file():
            return None
        stat = path.stat()
        if not 33 <= stat.st_size <= 16_000_000:
            return None
        return _file(path, stat.st_mtime_ns, stat.st_size)
    except (OSError, ValueError, RuntimeError, pg.error):
        return None


@lru_cache(maxsize=24)
def _file(path, modified, size):
    with path.open("rb") as fp:
        head = fp.read(24)
        if head[:16] != b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR":
            return None
        w, h = int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")
        if min(w, h) < 1 or max(w, h) > 4096 or w * h > 8_000_000:
            return None
        fp.seek(0)
        original = pg.image.load(fp, "driver.png")
    w, h = original.get_size()
    scale = min(NOMINAL[0] / w, NOMINAL[1] / h)
    sized = pg.transform.smoothscale(original, (max(1, round(w*scale)), max(1, round(h*scale))))
    mat = pg.Surface(NOMINAL)
    mat.fill((30, 35, 36))
    mat.blit(sized, sized.get_rect(center=mat.get_rect().center))
    return mat


@lru_cache(maxsize=72)
def _art(name, period, veteran):
    rng = Random("GP1 accreditation " + name)
    width, height = NOMINAL
    art = pg.Surface(NOMINAL)
    size = rng.randint(-7, 10)
    tilt = rng.randint(-7, 8)
    cx = 120 + tilt
    skin = rng.choice(SKIN)
    hair = rng.choice(HAIR)
    suit = rng.choice(SUITS)
    trim = rng.choice(((192, 169, 115), (198, 193, 156), (166, 119, 79)))
    base = _blend((87, 111, 113), suit, .4)
    pale = _blend((195, 185, 153), base, .22)

    def shade(col):
        if period == 0:
            gray = round(.30 * col[0] + .52 * col[1] + .18 * col[2])
            return _blend(col, (min(255, gray+10), gray, max(0, gray-14)), .57)
        return col

    def poly(col, points):
        pg.draw.polygon(art, shade(col), points)

    def oval(col, rect, line=0):
        pg.draw.ellipse(art, shade(col), rect, line)

    def line(col, start, end, stroke=1):
        pg.draw.line(art, shade(col), start, end, stroke)

    for y in range(height):
        colour = _blend(pale, base, (y / height)**.8)
        line(colour, (0, y), (width - 1, y))
    # Soft studio vignette and arched fill light.
    for i in range(38, 0, -1):
        oval(_blend(pale, base, i / 72), (24 + i, -34 + i, 194 - 2*i, 253 - 3*i), 2)
    shoulder = 182 + rng.randint(-5, 5)
    poly(_light(suit, -34), [(1, 238), (17, 214), (35, shoulder+14), (92, shoulder-1),
                            (146, shoulder-3), (205, shoulder+17), (239, 235), (239, 238)])
    poly(suit, [(3, 238), (33, 205), (83, shoulder+2), (106, shoulder-9),
                (143, shoulder-7), (191, shoulder+11), (228, 238)])
    poly(_light(suit, 17), [(33, 213), (83, shoulder+2), (104, 191), (76, 238), (26, 238)])
    poly(_light(suit, -15), [(145, 181), (188, 195), (213, 219), (225, 238), (170, 238)])
    line(_light(suit, 29), (44, 214), (76, 203), 2)
    line(_light(suit, -32), (31, 235), (40, 215), 2)
    line(_light(suit, -30), (208, 236), (192, 207), 2)
    if period:
        poly(trim, [(54, 204), (68, 199), (61, 238), (45, 238)])
        poly(_light(trim, 22), [(54, 204), (57, 203), (47, 238), (44, 238)])
        poly(trim, [(162, 192), (173, 196), (192, 238), (179, 238)])
    else:
        poly(trim, [(39, 207), (59, 201), (56, 209), (36, 217)])
        poly(trim, [(180, 199), (198, 205), (204, 215), (184, 207)])
    left, right = cx - 37 - size, cx + 35 + size
    jaw = 164 + rng.randint(-4, 6)
    cheek = 112 + rng.randint(-5, 5)
    shadow = _light(skin, -37)
    highlight = _light(skin, 24)
    poly(shadow, [(cx-23, 139), (cx+25, 139), (cx+25, 174), (cx+35, 186),
                  (cx+1, 206), (cx-39, 183), (cx-24, 175)])
    poly(skin, [(cx-23, 149), (cx+10, 158), (cx+16, 186),
                (cx-3, 197), (cx-25, 178)])
    poly(_light(suit, -31), [(cx-43, 179), (cx-17, 190), (cx, 207), (cx+19, 187),
                            (cx+35, 178), (cx+43, 194), (cx+5, 216), (cx-6, 216), (cx-39, 195)])
    line(_light(trim, 10), (cx, 212), (cx+2, 238), 2)
    line(_light(suit, 5), (cx-44, 196), (cx-4, 216), 2)
    oval(skin, (left-10, cheek-9, 21, 31))
    oval(shadow, (right-8, cheek-8, 20, 33))
    oval(_light(skin, -28), (left-6, cheek-4, 9, 15))
    oval(_light(skin, -57), (right+1, cheek-4, 7, 16))
    top = 42 + rng.randint(-5, 7)
    face = [(left+5, 65), (cx-20, top+10), (cx+17, top+7), (right-3, 65), (right, cheek+5),
            (right-7, 145), (cx+23, jaw-4), (cx+5, jaw+9), (cx-12, jaw+8), (left+9, 141), (left, cheek+8)]
    poly(skin, face)
    poly(shadow, [(cx+11, 58), (right-3, 65), (right, cheek+5), (right-7, 145),
                  (cx+23, jaw-4), (cx+5, jaw+9), (cx+14, 147), (cx+19, cheek+9), (cx+17, 90)])
    poly(highlight, [(left+11, 71), (cx-16, top+19), (cx+10, 64), (cx+11, 88),
                     (cx-2, 112), (left+13, 130), (left+8, cheek+6)])
    poly(hair, [(left-7, cheek), (left-9, 71), (left+6, top+1), (cx-2, top-6),
                (right-14, top+4), (right+3, 63), (right+6, cheek-5), (right-7, cheek+4),
                (right-9, 78), (cx+15, 62), (cx-2, 71), (left+12, 70), (left+6, 99), (left+5, cheek+6)])
    part = -1 if rng.random() < .55 else 1
    for j in range(11):
        offset = rng.randrange(-14, 16)
        line(_light(hair, offset), (cx + part*(7+j), top + j//2),
             (cx - part*(10+j), top+12 + j//2), 2)
    eye_y = cheek - 12
    for side in (-1, 1):
        eye_x = cx + side * (18 + size // 4)
        line(_light(hair, 12), (eye_x-7, eye_y-8), (eye_x+7, eye_y-8+side), 3)
        oval(_light(skin, -38), (eye_x-8, eye_y-2, 16, 6))
        oval((211, 198, 173), (eye_x-6, eye_y, 12, 4))
        oval((61, 58, 47), (eye_x-2+part, eye_y-1, 5, 5))
        oval((239, 225, 189), (eye_x+part, eye_y, 1, 1))
    poly(highlight, [(cx-2, eye_y-3), (cx-8, cheek+12), (cx+2, cheek+13), (cx+2, eye_y+1)])
    line(_light(skin, -37), (cx+2, eye_y+8), (cx+8, cheek+13), 2)
    line(_light(skin, -49), (cx-6, cheek+15), (cx+7, cheek+15), 2)
    if rng.random() < .31:
        poly(_blend(hair, skin, .21), [(cx-3, cheek+19), (cx+5, cheek+18), (cx+15, cheek+23),
                                      (cx+11, cheek+26), (cx-1, cheek+24), (cx-14, cheek+27), (cx-13, cheek+22)])
    line(_light(skin, -55), (cx-13, cheek+27), (cx+11, cheek+26), 2)
    line(_light(skin, 13), (cx-8, cheek+31), (cx+8, cheek+30), 2)
    if veteran:
        for j in range(2):
            line(_light(skin, -18), (cx-13, 78+j*4), (cx+9, 79+j*4))
        line(shadow, (left+10, eye_y+8), (left+18, eye_y+11))
    oval(_light(trim, -34), (72, 219, 17, 14))
    oval(_light(trim, 24), (75, 220, 11, 11))
    line(_light(suit, -15), (78, 226), (83, 223), 2)
    # A printable grain stays on the image rather than the interface.
    for _ in range(3200):
        x, y = rng.randrange(width), rng.randrange(height)
        art.set_at((x, y), _light(art.get_at((x, y))[:3], rng.choice((-15, -9, 7, 12))))
    return art


def portrait(c, name, age):
    image = _local(c.world.home, c.world.config.portraits.get(name))
    return image if image is not None else _art(name, int(c.year >= 1978), age >= 33)
