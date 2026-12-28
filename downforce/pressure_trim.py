"""Cold inflation controls shared by the run cards and pit plans."""

import pygame as pg

from .damage import CORNERS
from .draw import DIM, INK, LINE, PAPER, TEAL, WHITE, text
from .pressure import MAX_PSI, MIN_PSI, cold_psi


def buttons(x, y, driver):
    """Click either side to adjust, or click the reading for keyboard focus."""
    for wheel, name in enumerate(CORNERS):
        left = x + 111 * wheel
        prefix = f"psi-{driver}-{wheel}-"
        yield prefix + "down", (left, y, 26, 41), "-"
        yield prefix + "pick", (left + 26, y, 54, 41), name
        yield prefix + "up", (left + 80, y, 26, 41), "+"


def key(key, driver, wheel):
    if key == pg.K_LEFT:
        return f"psi-{driver}-{(wheel - 1) % 4}-pick"
    if key == pg.K_RIGHT:
        return f"psi-{driver}-{(wheel + 1) % 4}-pick"
    if key in (pg.K_MINUS, pg.K_KP_MINUS):
        return f"psi-{driver}-{wheel}-down"
    if key in (pg.K_EQUALS, pg.K_PLUS, pg.K_KP_PLUS):
        return f"psi-{driver}-{wheel}-up"


def adjust(setup, wheel, action):
    if action == "pick":
        return setup
    values = list(cold_psi(setup))
    delta = 0.5 if action == "up" else -0.5
    values[wheel] = min(MAX_PSI, max(MIN_PSI, values[wheel] + delta))
    values = tuple(values)
    # Undoing a trim should also restore the matching preset and its highlight.
    for preset in range(3):
        if values == cold_psi(preset):
            return preset
    return values


def draw(dst, box, label, over, focused, psi):
    if label in ("-", "+"):
        limit = psi == (MIN_PSI if label == "-" else MAX_PSI)
        active = over and not limit
        pg.draw.rect(dst, INK if active else PAPER, box)
        pg.draw.rect(dst, LINE, box, 1)
        ink = LINE if limit else WHITE if active else INK
        text(dst, label, *box.center, 22, "code", ink, "center")
    else:
        pg.draw.rect(dst, TEAL if focused else INK if over else WHITE, box)
        code, number = (WHITE, WHITE) if focused or over else (DIM, INK)
        text(dst, label, box.centerx, box.y + 10, 13, "code", code, "center", spacing=1)
        text(dst, f"{psi:.1f}", box.centerx, box.y + 29, 18, "code", number, "center")
