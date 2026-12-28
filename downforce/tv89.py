"""Character generator and timing panels for DF-89 television coverage."""

from functools import lru_cache

import pygame as pg

WHITE = (250, 248, 237)
GOLD = (255, 212, 87)
MINT = (113, 243, 186)
ORANGE = (255, 123, 70)
NAVY = (9, 31, 66)
BLUE = (22, 140, 199)
RULE = (4, 46, 91)
_BLACK = (8, 6, 10)


@lru_cache(maxsize=32)
def _face(size, slanted):
    # Render Arial Black at double resolution with a heavy sans fallback.
    path = pg.font.match_font("arialblack")
    if not path:
        path = pg.font.match_font("dejavusans,liberationsans,arial", bold=True)
    face = pg.font.Font(path, size * 2 if path else round(size * 2.7))
    face.italic = slanted
    return face


@lru_cache(maxsize=512)
def _key(msg, size, family, col, max_w, spacing):
    face = _face(size, family != "title")
    if spacing:
        letters = [face.render(c, True, col) for c in msg]
        # Character surfaces include the italic overhang. Use pen advances
        # so that spacing doesn't accumulate the overhang between letters.
        steps = [(m[-1] if m else c.get_width()) + spacing * 2
                 for c, m in zip(letters, face.metrics(msg))]
        width = sum(steps[:-1]) + letters[-1].get_width()
        raw = pg.Surface((width, face.get_height()), pg.SRCALPHA)
        x = 0
        for c, step in zip(letters, steps):
            raw.blit(c, (x, 0))
            x += step
    else:
        raw = face.render(msg, True, col)
    raw = raw.subsurface(raw.get_bounding_rect())
    # The narrow face and hard offset key survive busy trackside backgrounds.
    width = max(1, round(raw.get_width() * .43))
    if max_w:
        width = min(width, max_w)
    height = max(1, round(raw.get_height() * .5))
    ink = pg.transform.smoothscale(raw, (width, height))
    shade = ink.copy()
    shade.fill((*_BLACK, 255), special_flags=pg.BLEND_RGBA_MULT)
    dx = max(2, round(size * .11))
    dy = max(2, round(size * (.18 if family == "title" else .10)))
    key = pg.Surface((width + dx + 2, height + dy + 2), pg.SRCALPHA)
    key.blit(shade, (0, 1))
    key.blit(shade, (1, 0))
    for step in range(1, max(dx, dy) + 1):
        key.blit(shade, (1 + min(step, dx), 1 + min(step, dy)))
    key.blit(ink, (1, 1))
    return key, width, height


def text(dst, msg, x, y, size, family="code", col=WHITE, align="left", max_w=None,
         spacing=0, cache=True):
    """Use draw.text's ink-centred anchors. Keep live clocks out of the label cache."""
    msg = str(msg)
    if not msg.strip():
        return
    make = _key if cache else _key.__wrapped__
    try:
        key, w, h = make(msg, size, family, col, max_w, spacing)
    except pg.error:
        # A restarted SDL font subsystem invalidates old Font handles, but
        # the cached raster images remain usable.
        _face.cache_clear()
        key, w, h = make(msg, size, family, col, max_w, spacing)
    rect = pg.Rect(0, 0, w, h)
    setattr(rect, {"left": "midleft", "right": "midright", "center": "center"}[align], (x, y))
    dst.blit(key, (rect.left - 1, rect.top - 1))
    return rect


@lru_cache(maxsize=24)
def _panel(size, fill):
    w, h = size
    panel = pg.Surface((w + 4, h + 4), pg.SRCALPHA)
    pg.draw.rect(panel, (4, 8, 24, 175), (3, 4, w, h))
    start = pg.Color(fill)
    end = start.lerp(NAVY, .34)
    for y in range(h):
        pg.draw.line(panel, start.lerp(end, y / h), (0, y), (w - 1, y))
    for i in range(4):
        pg.draw.rect(panel, pg.Color(RULE).lerp(start, i / 4), (i, i, w - 2*i, h - 2*i), 1)
    pg.draw.line(panel, _BLACK, (0, 0), (w - 1, 0), 2)
    pg.draw.line(panel, start.lerp(WHITE, .34), (4, 3), (w - 5, 3))
    return panel


def plate(dst, box, fill=None):
    """Bevelled blue classification panel, with a dark edge for bright scenery."""
    rect = pg.Rect(box)
    dst.blit(_panel(rect.size, fill or BLUE), rect)
    return rect


@lru_cache(maxsize=24)
def _strip(size, alpha):
    bar = pg.Surface(size, pg.SRCALPHA)
    bar.fill((*NAVY, alpha))
    return bar


def strip(dst, box, *, alpha=198):
    """Quieter backing for keyboard cues and long commentary lines."""
    rect = pg.Rect(box)
    dst.blit(_strip(rect.size, alpha), rect)
    return rect


def checks(dst, x, y, width, cell=5):
    for i in range(width // cell):
        for j in (0, 1):
            colour = WHITE if (i + j) % 2 else _BLACK
            pg.draw.rect(dst, colour, (x + cell*i, y + cell*j, cell, cell))


def result_button(dst, rect, label, hover, side=None):
    box = pg.Rect(rect)
    plate(dst, box, BLUE if hover else NAVY)
    key_width = 66 if side else 0
    text(dst, label, box.centerx - key_width // 2, box.centery, 21, "title",
         GOLD if hover else WHITE, "center", box.width - 30 - key_width)
    if side:
        text(dst, side, box.right - 20, box.centery, 17, "code", GOLD, "right")


@lru_cache(maxsize=26)
def helmet(number):
    """A small broadcast illustration in the same colours as the driver's 3D helmet."""
    from .driver_1989_mesh import helmet_colours

    paint, band, stripe = (pg.Color(c << 8 | 255) for c in helmet_colours(number))
    pic = pg.Surface((88, 88), pg.SRCALPHA)
    polygon = pg.draw.polygon
    polygon(pic, _BLACK, [(1, 45), (4, 25), (14, 11), (31, 3), (53, 3), (66, 9),
                         (75, 24), (85, 59), (82, 77), (69, 85), (19, 83), (5, 75)])
    polygon(pic, paint, [(5, 44), (8, 26), (17, 14), (32, 7), (51, 7), (63, 12),
                         (71, 24), (81, 58), (78, 74), (68, 81), (21, 79), (9, 72)])
    polygon(pic, paint.lerp(_BLACK, .4), [(6, 40), (40, 79), (20, 78), (9, 72)])
    polygon(pic, band, [(8, 26), (15, 15), (33, 7), (51, 7), (68, 18), (39, 13), (19, 18)])
    polygon(pic, stripe, [(9, 24), (17, 13), (35, 6), (48, 6), (59, 10), (35, 11)])
    polygon(pic, band, [(6, 49), (23, 46), (49, 64), (79, 58), (78, 72), (66, 78),
                       (41, 77), (22, 60), (7, 60)])
    polygon(pic, stripe, [(6, 51), (24, 48), (43, 67), (75, 65), (74, 70),
                         (41, 72), (21, 54), (6, 56)])
    polygon(pic, _BLACK, [(23, 28), (48, 21), (71, 21), (81, 51), (76, 60),
                         (47, 62), (37, 54), (33, 42), (24, 40)])
    polygon(pic, (29, 37, 63), [(35, 31), (69, 25), (76, 55), (52, 58)])
    polygon(pic, (105, 134, 176), [(47, 28), (54, 27), (68, 55), (64, 56)])
    pg.draw.circle(pic, WHITE, (29, 34), 3)
    pg.draw.line(pic, WHITE, (25, 15), (43, 10), 3)
    return pg.transform.smoothscale(pic, (56, 56))
