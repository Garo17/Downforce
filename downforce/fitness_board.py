"""Two-car driver condition, race pace and drinks controls."""

from dataclasses import dataclass

import pygame as pg

from . import fitness_service
from .brake_board import COOL, HOT, MINT, SILVER, WIDTH, _location
from .draw import (
    DARK,
    DIM,
    GOLD,
    INK,
    LINE,
    PAPER,
    TEAL,
    WHITE,
    H,
    W,
    drawing_board,
    lap_time,
    rule,
    text,
)
from .identity import current
from .physiology import BOTTLES

PANELS = (48, 654)
GARAGE = ("entry", "briefing")
FACE = (10, 28, 32)
GRID = (29, 49, 52)
TRACK = (46, 71, 73)
SUIT = (30, 58, 61)
SUIT_LINE = (95, 132, 132)


@dataclass(frozen=True)
class _Control:
    job: str
    box: tuple[int, int, int, int]
    label: str
    note: str
    enabled: bool
    selected: bool


def _controls(w, i, x, driver):
    def option(job, left, width, label, note, selected=False, toggle=False):
        enabled = (toggle or not selected) and fitness_service.available(w, i, job)
        return _Control(job, (x + left, 615, width, 40), label, note, enabled, selected)

    if w.phase in GARAGE:
        for j, (job, capacity) in enumerate(
            zip(fitness_service.SIZES, BOTTLES, strict=True)
        ):
            yield option(
                job, 18 + j * 86, 82, job.upper(), f"{capacity:.1f} L", j == driver.size
            )
    elif w.phase == "live" and w.gp is not None:
        pace = w.gp.pace[i]
        for j, (job, note) in enumerate(
            zip(fitness_service.PACES, ("EASE OFF", "RACE PACE", "ATTACK"), strict=True)
        ):
            yield option(job, 18 + j * 86, 82, job.upper(), note, j == pace)
        yield option("drink", 288, 130, "DRINK NOW", "MANUAL SIP")
    else:
        return

    left = 288 if w.phase in GARAGE else 424
    yield option(
        "auto",
        left,
        560 - left,
        "AUTO DRINK",
        "ON" if driver.auto else "OFF",
        driver.auto,
        toggle=True,
    )


def _buttons(w):
    if w.phase not in (*GARAGE, "live"):
        return
    for i, x in enumerate(PANELS):
        driver = fitness_service.state(w, i)
        if driver is not None:
            for item in _controls(w, i, x, driver):
                if item.enabled:
                    yield f"fitness-{item.job}-{i}", i, item


def buttons(w):
    items = [(key, item.box, item.label) for key, _, item in _buttons(w)]
    return items + [("fitness-close", (990, 701, 233, 37), "BACK   ESC")]


def action(w, cmd):
    for key, i, item in _buttons(w):
        if key == cmd:
            fitness_service.order(w, i, item.job)
            return True
    return False


def _draw_control(dst, item, over=False):
    rect = pg.Rect(item.box)
    dark = item.selected or over
    back = INK if over else TEAL if item.selected else PAPER
    ink = WHITE if dark else INK if item.enabled else DIM
    note_ink = GOLD if dark else DIM if item.enabled else LINE
    pg.draw.rect(dst, back, rect)
    if not item.selected:
        pg.draw.rect(dst, LINE, rect, 1)
    text(
        dst,
        item.label,
        rect.centerx,
        rect.y + 12,
        15,
        "code",
        ink,
        "center",
        rect.w - 8,
    )
    text(
        dst,
        item.note,
        rect.centerx,
        rect.y + 29,
        12,
        "code",
        note_ink,
        "center",
        rect.w - 8,
    )


def control(dst, w, cmd, over):
    if over:
        for key, _, item in _buttons(w):
            if key == cmd:
                _draw_control(dst, item, True)
                return


def _header(dst, w, run):
    phase = {
        "timed": "PAUSED",
        "live": "PAUSED",
        "times": "REVIEW",
        "result": "RESULT",
    }.get(w.phase, "GARAGE")
    drawing_board(dst, f"{phase}    END", "DRIVER FITNESS")
    text(dst, w.name, 48, 115, 38, "title", INK, max_w=430)
    session, elapsed = "GRAND PRIX", None
    if run is not None and hasattr(run, "race"):
        session = f"LAP {run.lap:02} / {run.laps:02}"
        elapsed = run.race.elapsed
    elif run is not None:
        session = "QUALIFYING" if run.qualifying else "FREE PRACTICE"
        elapsed = run.elapsed
    elif w.phase == "briefing":
        session = "QUALIFYING" if w.weekend.is_q else "FREE PRACTICE"
    text(dst, session, 640, 115, 18, "code", TEAL, "center", spacing=1)
    if elapsed is not None:
        text(
            dst,
            f"ELAPSED  {lap_time(elapsed)}",
            1232,
            115,
            17,
            "code",
            DIM,
            "right",
            spacing=1,
        )


def _load(value):
    return HOT if value >= 0.80 else GOLD if value >= 0.55 else MINT


def _gauge(dst, x, y, width, value, ink, height=4, track=TRACK):
    pg.draw.rect(dst, track, (x, y, width, height))
    fill = round(width * max(0.0, min(1.0, value)))
    if fill:
        pg.draw.rect(dst, ink, (x, y, fill, height))


def _readings(dst, x, driver, garage):
    text(dst, "DRIVER CONDITION", x + 18, 215, 14, "code", SILVER, spacing=1)
    status = (
        driver.fault.upper() if driver.fault else "BASELINE" if garage else "STABLE"
    )
    pg.draw.rect(dst, TRACK, (x + 352, 204, 208, 21))
    ink = _load(max(0.55, driver.strain)) if driver.fault else MINT
    pg.draw.circle(dst, ink, (x + 363, 214), 3)
    text(dst, status, x + 461, 215, 13, "code", ink, "center", 180)
    rule(dst, x + 18, 233, x + 560, 233, DIM)

    readings = (
        ("CORE TEMP", f"{driver.core:.1f}°C", WHITE),
        ("HEART RATE", f"{driver.heart:.0f} bpm", WHITE),
        ("HYDRATION", f"{driver.hydration:.0%}", COOL),
        ("FATIGUE", f"{driver.fatigue:.0%}", _load(driver.fatigue)),
    )
    for j, (label, value, ink) in enumerate(readings):
        left = x + 18 + 138 * j
        if j:
            rule(dst, left - 10, 242, left - 10, 282, DIM)
        text(dst, label, left, 250, 13, "code", SILVER, spacing=1)
        text(dst, value, left, 275, 25, "code", ink, max_w=124)


def _driver_shape(dst, x, y, driver):
    """Front view of the race suit with each loaded region marked in place."""
    origin = pg.Vector2(x, y)

    def outline(points, ink=SUIT_LINE):
        vertices = [origin + pg.Vector2(point) for point in points]
        pg.draw.polygon(dst, SUIT, vertices)
        pg.draw.polygon(dst, ink, vertices, 1)

    arms, neck, legs = _load(driver.arms), _load(driver.neck), _load(driver.legs)
    for side in (-1, 1):
        outline(
            [
                (side * a, b)
                for a, b in (
                    (9, 81),
                    (22, 81),
                    (20, 107),
                    (16, 134),
                    (5, 134),
                    (6, 109),
                )
            ],
            legs,
        )
        outline(
            [
                (side * a, b)
                for a, b in ((19, 36), (32, 41), (38, 69), (36, 88), (27, 88), (25, 66))
            ],
            arms,
        )
        rule(dst, x + side * 7, y + 135, x + side * 17, y + 135, legs, 2)

    outline(
        (
            (-21, 37),
            (-10, 33),
            (10, 33),
            (21, 37),
            (25, 51),
            (19, 64),
            (22, 82),
            (13, 90),
            (-13, 90),
            (-22, 82),
            (-19, 64),
            (-25, 51),
        )
    )
    rule(dst, x, y + 40, x, y + 86, SUIT_LINE)
    rule(dst, x - 19, y + 76, x + 19, y + 76, SUIT_LINE)
    rule(dst, x - 7, y + 35, x + 7, y + 35, neck, 3)
    pg.draw.ellipse(dst, SUIT, (x - 14, y, 28, 31))
    pg.draw.ellipse(dst, SILVER, (x - 14, y, 28, 31), 1)
    pg.draw.rect(dst, FACE, (x - 11, y + 11, 22, 8), border_radius=2)
    rule(dst, x - 9, y + 12, x + 8, y + 12, COOL)


def _fatigue_map(dst, x, driver):
    box = pg.Rect(x + 18, 296, 316, 188)
    pg.draw.rect(dst, FACE, box)
    pg.draw.rect(dst, DIM, box, 1)
    for offset in range(16, 144, 16):
        rule(dst, box.x + offset, box.y + 28, box.x + offset, box.bottom - 8, GRID)
    for offset in range(28, 181, 16):
        rule(dst, box.x + 8, box.y + offset, box.x + 145, box.y + offset, GRID)
    text(dst, "MUSCLE FATIGUE", box.x + 12, 314, 13, "code", SILVER, spacing=1)
    cx, cy = box.x + 73, 334
    _driver_shape(dst, cx, cy, driver)
    for label, level, point, y in (
        ("NECK", driver.neck, (11, 35), 345),
        ("ARMS", driver.arms, (35, 66), 396),
        ("LEGS", driver.legs, (18, 112), 447),
    ):
        ink = _load(level)
        anchor = (cx + point[0], cy + point[1])
        elbow = (box.x + 129, y)
        pg.draw.lines(dst, SUIT_LINE, False, [anchor, elbow, (box.x + 151, y)])
        pg.draw.circle(dst, ink, anchor, 3)
        text(dst, label, box.x + 161, y, 13, "code", SILVER)
        text(dst, f"{level:.0%}", box.right - 12, y, 18, "code", ink, "right")
        _gauge(dst, box.x + 161, y + 15, 143, level, ink)


def _stint_readings(dst, x, driver):
    box = pg.Rect(x + 346, 296, 214, 188)
    pg.draw.rect(dst, FACE, box)
    pg.draw.rect(dst, DIM, box, 1)
    left, right = box.x + 12, box.right - 12
    text(dst, "STINT TELEMETRY", left, 314, 13, "code", SILVER, spacing=1)
    rows = (
        ("COCKPIT", f"{driver.cockpit:.0f}°C", WHITE),
        ("LATERAL LOAD", f"{abs(driver.lateral):.1f} g", WHITE),
        ("BRAKE LOAD", f"{abs(driver.braking):.1f} g", WHITE),
        ("FOCUS LOSS", f"{driver.impairment:.0%}", _load(driver.impairment)),
        ("SWEAT LOSS", f"{driver.sweat:.2f} L", COOL),
    )
    for j, (label, value, ink) in enumerate(rows):
        y = 340 + 21 * j
        text(dst, label, left, y, 12, "code", SILVER)
        text(dst, value, right, y, 15, "code", ink, "right")
    rule(dst, left, 440, right, 440, DIM)
    text(dst, "BOTTLE", left, 454, 12, "code", SILVER)
    text(
        dst,
        f"{driver.bottle:.2f} / {driver.capacity:.2f} L",
        right,
        454,
        15,
        "code",
        COOL,
        "right",
    )
    level = driver.bottle / driver.capacity if driver.capacity > 0 else 0.0
    _gauge(dst, left, 469, right - left, level, COOL)


def _profile(dst, x, driver):
    text(dst, "DRIVER PROFILE", x + 18, 518, 13, "code", TEAL, spacing=1)
    profile = driver.profile
    traits = (
        ("STRENGTH", profile.strength),
        ("ENDURANCE", profile.endurance),
        ("HEAT TOL.", profile.heat),
        ("FOCUS", profile.concentration),
        ("RECOVERY", profile.recovery),
        ("EXPERIENCE", profile.experience),
    )
    for j, (label, value) in enumerate(traits):
        left = x + 18 + 92 * j
        text(dst, label, left, 544, 12, "code", DIM, max_w=81)
        text(dst, f"{value:.0%}", left, 564, 18, "code", INK)
        _gauge(dst, left, 578, 82, value, TEAL, height=3, track=LINE)


def _orders(dst, w, i, x, driver, location):
    controls = tuple(_controls(w, i, x, driver))
    if w.phase in GARAGE:
        title = (
            "BOTTLE SETUP"
            if any(c.enabled for c in controls[:3])
            else "BOTTLE SETUP LOCKED"
        )
        text(dst, title, x + 18, 604, 13, "code", TEAL, spacing=1)
        text(dst, "HYDRATION", x + 288, 604, 13, "code", TEAL, spacing=1)
    elif w.phase == "live":
        text(dst, "PACE ORDER", x + 18, 604, 13, "code", TEAL, spacing=1)
        text(dst, "HYDRATION", x + 288, 604, 13, "code", TEAL, spacing=1)
    else:
        status = "INSPECTION ONLY" if w.phase == "timed" else "FINAL READINGS"
        text(dst, status, x + 18, 604, 13, "code", TEAL, spacing=1)
        auto = "ON" if driver.auto else "OFF"
        pace = fitness_service.PACES[driver.pace].upper()
        text(
            dst,
            f"PACE  {pace}   /   AUTO DRINK  {auto}",
            x + 18,
            635,
            16,
            "code",
            INK,
        )
    for item in controls:
        _draw_control(dst, item)
    if w.phase == "live" and any(c.enabled for c in controls):
        if driver.bottle < 1e-6:
            note = "BOTTLE EMPTY"
        elif driver.cooldown > 0:
            note = f"NEXT SIP IN {int(driver.cooldown + 0.99)} s"
        elif not driver.can_drink:
            note = "DRINK IN PROGRESS"
        else:
            note = f"{min(100, round(driver.bottle * 1000))} ml PER SIP"
        text(dst, note, x + 288, 673, 13, "code", DIM)
    if w.phase == "live" and not any(c.enabled for c in controls):
        text(
            dst,
            f"{location}   /   COMMANDS LOCKED",
            x + 18,
            674,
            13,
            "code",
            DIM,
            spacing=1,
        )


def report(w):
    """Render stored readings and setup without advancing either driver's state."""
    dst = pg.Surface((W, H))
    run = w.tyre_run
    _header(dst, w, run)
    team = current()
    for i, x in enumerate(PANELS):
        driver = fitness_service.state(w, i)
        name = (run.field if run is not None else team.field)[i].name.upper()
        location = _location(run, i) if run is not None else "GARAGE"
        pg.draw.rect(dst, PAPER, (x, 149, WIDTH, 538))
        pg.draw.rect(dst, INK, (x, 149, WIDTH, 538), 1)
        pg.draw.rect(dst, team.colours[0], (x, 149, WIDTH, 45))
        pg.draw.rect(dst, DARK, (x, 149, 58, 45))
        text(dst, f"{i + 7:02}", x + 29, 171, 26, "title", WHITE, "center")
        text(dst, name, x + 74, 171, 24, "title", WHITE, max_w=321)
        text(
            dst, location, x + 560, 171, 16, "code", GOLD, "right", max_w=151, spacing=1
        )
        pg.draw.rect(dst, DARK, (x, 194, WIDTH, 303))
        if driver is None:
            text(
                dst,
                "NO DRIVER READINGS",
                x + WIDTH // 2,
                345,
                18,
                "code",
                SILVER,
                "center",
            )
            continue
        _readings(dst, x, driver, w.phase in GARAGE)
        _fatigue_map(dst, x, driver)
        _stint_readings(dst, x, driver)
        _profile(dst, x, driver)
        rule(dst, x + 18, 590, x + 560, 590, LINE)
        _orders(dst, w, i, x, driver, location)
    if getattr(w, "stint_test", False) and w.phase == "entry" and not w.weekend.attempt and not w.weekend.grid:
        hint = "1986 STINT TEST    /    07 starts tired. 08 is rested. Press Esc then R to race."
    elif w.phase in GARAGE:
        hint = "Standard load 0.8 L    /    Each extra 0.4 L adds 0.4 kg. Bottles refill between sessions."
    elif w.phase == "live":
        hint = "Save pace reduces physical effort. Drinks replenish hydration gradually."
    else:
        hint = "Readings only    /    Driver orders are available during the Grand Prix."
    text(dst, hint, 50, 720, 17, "strong", INK, max_w=900)
    return dst
