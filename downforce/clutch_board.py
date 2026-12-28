"""A paused pit-wall comparison of the two cars' transmissions."""

import pygame as pg

from .brake_board import HOT, MINT, SILVER, WIDTH, _location
from .clutch import FADE, MAX_BITE, MIN_BITE
from .clutch import HOT as HOT_LIMIT
from .draw import (
    DARK,
    DIM,
    GOLD,
    INK,
    LINE,
    PAPER,
    RED,
    TEAL,
    WHITE,
    H,
    W,
    drawing_board,
    lap_time,
    rule,
    text,
    toggle,
)
from .gear_setup import SHIFT_MODES
from .identity import current

PANELS = (48, 654)
UNLIT = (52, 79, 78)


def _controls(run, i, x):
    """Keep the hit map and the static controls on the same grid."""
    c = run.cars[i].clutch
    if c is None:
        return
    active = (
        i in run.race.active
        if hasattr(run, "race")
        else run.status[i] not in ("STOP", "DONE")
    )
    for mode, label in enumerate(SHIFT_MODES):
        box = (x + 146 + 140 * mode, 502, 133, 39)
        yield f"shift-{i}-{mode}", box, label.upper(), mode == c.mode, active
    yield (
        f"bite-{i}-down",
        (x + 218, 568, 44, 39),
        "−5",
        False,
        active and c.bite > MIN_BITE,
    )
    yield (
        f"bite-{i}-up",
        (x + 515, 568, 44, 39),
        "+5",
        False,
        active and c.bite < MAX_BITE,
    )


def buttons(run):
    return [
        (cmd, box, label)
        for i, x in enumerate(PANELS)
        for cmd, box, label, _, enabled in _controls(run, i, x)
        if enabled
    ]


def _percent(value):
    # Tiny wear or a sliver of remaining life should not read as a fresh or failed part.
    if 0 < value < 0.01:
        return "<1%"
    if 0.99 < value < 1:
        return ">99%"
    return f"{value:.0%}"


def _heat(dst, x, temp):
    """Each segment spans 20 degrees. The two warning zones stay visible when cold."""
    dial = pg.Surface((396, 396), pg.SRCALPHA)
    centre = pg.Vector2(198, 198)
    for j in range(30):
        lo = j * 20
        colour = HOT if lo >= FADE else GOLD if lo >= HOT_LIMIT else MINT
        if temp <= lo:
            colour = pg.Color(DARK).lerp(colour, 0.24)
        a = pg.Vector2(1, 0).rotate(136 + 9 * j)
        b = a.rotate(7)
        points = [centre + v * r for v, r in ((a, 156), (a, 195), (b, 195), (b, 156))]
        pg.draw.polygon(dial, colour, points)
    dst.blit(pg.transform.smoothscale(dial, (132, 132)), (x - 66, 206))
    if temp > FADE:
        state, ink = "FADING", HOT
    elif temp >= HOT_LIMIT:
        state, ink = "HOT", GOLD
    else:
        state, ink = "IN RANGE", MINT
    text(dst, "CLUTCH", x, 248, 15, "code", SILVER, "center", spacing=1)
    text(dst, f"{temp:.0f}°C", x, 274, 29, "code", WHITE, "center", 91)
    text(dst, state, x, 317, 16, "code", ink, "center", 69)


def _gears(dst, x, car):
    c = car.clutch
    rev = car.rpm / car.REDLINE_RPM
    text(
        dst,
        f"{car.rpm:,.0f}",
        x + 277,
        226,
        33,
        "code",
        HOT if rev > 1 else WHITE,
        "right",
    )
    text(dst, "RPM", x + 287, 230, 16, "code", SILVER)
    for j in range(21):
        ink = HOT if j >= 19 else GOLD if j >= 16 else MINT
        pg.draw.rect(
            dst, ink if rev * 21 > j else UNLIT, (x + 330 + 11 * j, 215, 9, 22)
        )
    gears = sorted(car.REDLINE_SPEED)
    for slot, gear in enumerate(gears):
        left = 172 + round(slot * 392 / len(gears))
        right = 172 + round((slot + 1) * 392 / len(gears))
        box = pg.Rect(x + left, 253, right - left - 5, 40)
        lost = gear > 0 and gear == c.lost
        active = gear == car.gear
        pg.draw.rect(dst, RED if lost else GOLD if active else UNLIT, box)
        label = {-1: "R", 0: "N"}.get(gear, str(gear))
        text(
            dst,
            label,
            *box.center,
            25,
            "code",
            DARK if active and not lost else WHITE,
            "center",
        )
        if lost:
            rule(
                dst, box.left + 5, box.bottom - 4, box.right - 5, box.top + 4, WHITE, 2
            )
    event = c.failure.upper() or ("STALLED" if c.stalled else c.event)
    ink = HOT if c.failure or c.stalled else GOLD if c.event_time > 0 else WHITE
    text(dst, "LAST EVENT", x + 172, 318, 16, "code", SILVER, spacing=1)
    text(dst, event or "NONE", x + 559, 318, 18, "code", ink, "right", 261)


def _readings(dst, x, car):
    c = car.clutch
    rule(dst, x + 18, 341, x + 559, 341, DIM)
    for j, (label, value, ink) in enumerate(
        (
            ("CLUTCH WEAR", _percent(c.wear), HOT if c.wear >= 0.8 else WHITE),
            ("SLIP", _percent(c.slip), GOLD if c.slip else WHITE),
            ("ENGAGED", _percent(c.engagement), WHITE),
            ("MISSED SHIFTS", str(c.misses), HOT if c.misses else WHITE),
        )
    ):
        cx = x + 73 + j * 144
        if j:
            rule(dst, cx - 72, 352, cx - 72, 392, DIM)
        text(dst, label, cx, 360, 15, "code", SILVER, "center", 130, spacing=1)
        text(dst, value, cx, 385, 23, "code", ink, "center")

    text(dst, "HEALTH", x + 19, 447, 17, "code", INK, spacing=1)
    rule(dst, x + 102, 420, x + 102, 474, LINE)
    for j, (label, wear) in enumerate(
        (
            ("GEARBOX", car.gear_wear),
            ("DRIVESHAFT", c.shaft),
            ("DIFFERENTIAL", c.differential),
        )
    ):
        cx = x + 184 + j * 151
        ink = RED if wear >= 0.8 else TEAL
        text(dst, label, cx, 426, 15, "code", DIM, "center", 139, spacing=1)
        text(dst, _percent(1 - wear), cx, 451, 23, "code", ink, "center")
        pg.draw.rect(dst, LINE, (cx - 60, 468, 120, 5))
        pg.draw.rect(dst, ink, (cx - 60, 468, round(120 * (1 - wear)), 5))


def _orders(dst, run, i, x):
    c = run.cars[i].clutch
    rule(dst, x + 18, 488, x + 559, 488)
    text(dst, "SHIFT MODE", x + 19, 521, 16, "code", INK, spacing=1)
    text(dst, "LAUNCH BITE", x + 19, 587, 16, "code", INK, spacing=1)
    text(dst, f"{c.bite}%", x + 179, 587, 24, "code", TEAL, "center")
    for _, box, label, selected, enabled in _controls(run, i, x):
        toggle(
            dst,
            pg.Rect(box),
            label,
            False,
            selected,
            inactive=not enabled and not selected,
        )
    rule(dst, x + 279, 587, x + 499, 587, LINE, 2)
    for bite in range(MIN_BITE, MAX_BITE + 1, 5):
        px = x + 279 + round((bite - MIN_BITE) * 220 / (MAX_BITE - MIN_BITE))
        if bite == c.bite:
            pg.draw.rect(dst, TEAL, (px - 5, 576, 11, 23))
        else:
            length = 7 if bite % 10 == 0 else 4
            rule(dst, px, 587 - length, px, 587 + length, DIM, 2)
        if bite in (MIN_BITE, MAX_BITE):
            text(dst, f"{bite}%", px, 610, 14, "code", DIM, "center")


def _car(dst, run, i, x):
    car = run.cars[i]
    driver = "YOU" if getattr(run, "human", None) == i else run.field[i].name.upper()
    kind = "PADDLES" if car.gear_setup and car.gear_setup.paddles else "MANUAL"
    pg.draw.rect(dst, PAPER, (x, 151, WIDTH, 481))
    pg.draw.rect(dst, INK, (x, 151, WIDTH, 481), 1)
    pg.draw.rect(dst, current().colours[0], (x, 151, WIDTH, 45))
    pg.draw.rect(dst, DARK, (x, 151, 58, 45))
    text(dst, f"{i + 7:02}", x + 29, 173, 27, "title", WHITE, "center")
    text(dst, driver, x + 74, 173, 24, "title", WHITE, max_w=205)
    text(dst, _location(run, i), x + 349, 173, 16, "code", GOLD, "center")
    text(
        dst,
        f"{max(car.REDLINE_SPEED)}-SPEED {kind}",
        x + 559,
        173,
        17,
        "code",
        WHITE,
        "right",
        150,
    )
    if car.clutch is None:
        text(dst, "NO CLUTCH READINGS", x + WIDTH // 2, 409, 20, "code", DIM, "center")
        return
    pg.draw.rect(dst, DARK, (x, 196, WIDTH, 209))
    _heat(dst, x + 85, car.clutch.temperature)
    _gears(dst, x, car)
    _readings(dst, x, car)
    _orders(dst, run, i, x)


def report(run, name):
    """Render an independent snapshot without touching either driver's settings."""
    dst = pg.Surface((W, H))
    drawing_board(dst, "PAUSED   F4", "CLUTCH & TRANSMISSION    /    PIT WALL")
    text(dst, name, 48, 115, 38, "title", INK, max_w=404)
    if hasattr(run, "race"):
        session = f"LAP {run.lap:02} / {run.laps:02}"
        elapsed = run.race.elapsed
    else:
        session = "QUALIFYING" if run.qualifying else "FREE PRACTICE"
        elapsed = run.elapsed
    text(dst, session, 626, 116, 18, "code", DIM, "right")
    text(dst, f"CLUTCH FADE ABOVE {FADE}°C", 654, 116, 18, "code", TEAL)
    text(dst, f"ELAPSED   {lap_time(elapsed)}", 1232, 116, 18, "code", DIM, "right")
    for i, x in enumerate(PANELS):
        _car(dst, run, i, x)
    pg.draw.rect(dst, INK, (48, 632, 1184, 46))
    text(dst, "SHIFT", 67, 655, 16, "code", GOLD, spacing=1)
    text(
        dst,
        "Gentle reduces missed shifts. Attack shifts faster.",
        143,
        655,
        17,
        "strong",
        WHITE,
        max_w=476,
    )
    rule(dst, 640, 643, 640, 667, DIM)
    text(dst, "BITE", 673, 655, 16, "code", GOLD, spacing=1)
    text(
        dst,
        "Less bite adds slip. More bite engages sooner.",
        743,
        655,
        17,
        "strong",
        WHITE,
        max_w=468,
    )
    return dst
