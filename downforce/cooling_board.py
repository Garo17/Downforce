"""F6 · Cooling hardware at scrutineering, then both cars' pit-wall instruments."""

from dataclasses import replace

import pygame as pg

from .brake_board import HOT, MINT, SILVER, WIDTH, _location
from .clutch_board import _percent
from .cooling import (
    COOLANT_LIMIT,
    COOLANT_RESET,
    COOLANT_WARN,
    LIMITS,
    OIL_LIMIT,
    OIL_RESET,
    OIL_WARN,
    Cooling,
    setup_at,
)
from .damage import REPAIR_TIME
from .draw import (
    DARK,
    DIM,
    GOLD,
    INK,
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
from .engine_specs import for_number
from .grand_prix import PACE
from .identity import current
from .sunlight import Climate
from .weather import Weather

PANELS = (48, 654)
SIZES = ("SMALL", "STANDARD", "LARGE")
FACE = (9, 27, 29)
MIN_OPEN, MAX_OPEN, STEP = LIMITS["opening"]


def _editable(w):
    return w.phase in ("entry", "briefing") and not w.weekend.grid


def _can_order(w, i):
    return w.phase == "live" and i in w.gp.race.active


def _controls(w):
    """The same controls drive the report, hover state and command validation."""
    for i, x in enumerate(PANELS):
        if _editable(w):
            s = setup_at(w.cooling_setup, i)
            rows = (("radiator", 415, SIZES, s.radiator), ("oil", 466, SIZES, s.oil))
            for key, offset, sign, enabled in (
                ("down", 354, f"−{STEP}", s.opening > MIN_OPEN),
                ("up", 499, f"+{STEP}", s.opening < MAX_OPEN),
            ):
                yield f"cool-opening-{i}-{key}", (x + offset, 245, 60, 42), sign, False, enabled, True
        elif _can_order(w, i):
            rows = (("pace", 524, PACE, w.gp.pace[i]),)
        else:
            continue
        for key, y, labels, selected in rows:
            for j, label in enumerate(labels):
                box = x + 145 + j * 140, y, 134, 41
                yield f"cool-{key}-{i}-{j}", box, label.upper(), j == selected, True, False


def buttons(w):
    return [(cmd, box, label) for cmd, box, label, _, enabled, _ in _controls(w) if enabled]


def control(dst, w, cmd, over):
    if over:
        for key, box, label, selected, enabled, dark in _controls(w):
            if key == cmd and enabled:
                toggle(dst, pg.Rect(box), label, True, selected, dark)
                break


def action(w, cmd):
    if not any(key == cmd for key, *_ in buttons(w)):
        return False
    _, key, index, value = cmd.split("-")
    i = int(index)
    if key == "pace":
        w.gp.set_pace(i, int(value))
    else:
        pair = [setup_at(w.cooling_setup, j) for j in range(2)]
        if key == "opening":
            value = pair[i].opening + (STEP if value == "up" else -STEP)
        pair[i] = replace(pair[i], **{key: int(value)})
        w.cooling_setup = tuple(pair)
    return True


def _core(dst, cx, size, opening, oil):
    """Front elevation with a pair of blanking plates showing the inlet aperture."""
    colour = GOLD if oil else MINT
    w, h = (82 + size * 12, 56 + size * 10) if oil else (126 + size * 20, 90 + size * 12)
    x, y = cx - w // 2, 351 - h
    if oil:
        for px in (x + 8, x + w - 21):
            pg.draw.rect(dst, SILVER, (px, y - 14, 13, 15))
            pg.draw.rect(dst, DIM, (px - 3, y - 9, 19, 6))
    else:
        pg.draw.rect(dst, DIM, (cx - 13, y - 11, 26, 12))
        pg.draw.rect(dst, SILVER, (cx - 18, y - 13, 36, 5))
        for px, py in ((x - 11, y + h - 14), (x + w - 1, y + 3)):
            pg.draw.rect(dst, SILVER, (px, py, 12, 11))
            rule(dst, px + 6, py + 1, px + 6, py + 9, DIM, 2)
    pg.draw.rect(dst, DIM, (x, y, w, h), border_radius=5)
    pg.draw.rect(dst, SILVER, (x, y, w, h), 2, border_radius=5)
    face = pg.Rect(x + 3, y + 11, w - 6, h - 22)
    pg.draw.rect(dst, FACE, face)
    for px in range(face.left + 3, face.right, 5):
        rule(dst, px, face.top, px, face.bottom - 1, DIM)
    for py in range(face.top + 2, face.bottom, 5):
        rule(dst, face.left, py, face.right - 1, py, colour)
    cover = round(face.w * (100 - opening) / 200)
    for px in (face.left, face.right - cover):
        pg.draw.rect(dst, INK, (px, face.top, cover, face.h))
        if cover >= 4:
            pg.draw.rect(dst, SILVER, (px, face.top, cover, face.h), 1)
    for px in (x + 7, x + w - 8):
        for py in (y + 5, y + h - 6):
            pg.draw.circle(dst, WHITE, (px, py), 2)
    text(dst, "OIL COOLER" if oil else "RADIATOR", cx, 375, 16, "code", colour, "center", spacing=1)


def _setup(dst, w, i, x):
    s = setup_at(w.cooling_setup, i)
    _core(dst, x + 109, s.radiator, s.opening, False)
    _core(dst, x + 266, s.oil, s.opening, True)
    rule(dst, x + 334, 213, x + 334, 381, DIM)
    text(dst, "INLET OPENING", x + 456, 221, 16, "code", SILVER, "center", spacing=1)
    text(dst, f"{s.opening}%", x + 456, 266, 30, "code", WHITE, "center")
    for j in range(20):
        lit = s.opening >= 5 * (j + 1)
        pg.draw.rect(dst, MINT if lit else DIM, (x + 357 + 10 * j, 304, 8, 8))
    text(dst, "DRAG AT 200 KM/H", x + 456, 339, 16, "code", SILVER, "center", spacing=1)
    drag = round(Cooling(s).drag * (200 / 3.6) ** 2)
    text(dst, f"{drag:+d} N" if drag else "0 N", x + 456, 371, 26, "code", GOLD, "center")
    for y, label, size in ((435, "RADIATOR", s.radiator), (486, "OIL COOLER", s.oil)):
        text(dst, label, x + 20, y, 16, "code", INK, spacing=1)
        if not _editable(w):
            text(dst, SIZES[size], x + 558, y, 20, "code", TEAL, "right")
    rule(dst, x + 20, 520, x + 558, 520)
    if s.opening <= 55:
        note = "Restricted airflow. Watch both temperatures in traffic."
    elif s.radiator == 0:
        note = "Small radiator. Watch the coolant on long runs."
    elif s.oil == 0:
        note = "Small oil cooler. Check the oil after a run at Push pace."
    elif drag > 0:
        note = "Extra cooling costs straight-line speed."
    else:
        note = "Check both temperatures before closing the inlet further."
    text(dst, note, x + 20, 549, 17, "strong", RED if s.opening <= 55 else TEAL, max_w=538)


def _heat(value, warning, limit):
    return HOT if value >= limit else GOLD if value >= warning else MINT


def _gauge(dst, cx, label, value, start, warning, limit):
    """A 100-degree sweep, with amber and red bands fixed to the model limits."""
    dial = pg.Surface((540, 540), pg.SRCALPHA)
    centre = pg.Vector2(270, 270)
    pg.draw.circle(dial, DIM, centre, 268, 5)
    pg.draw.circle(dial, FACE, centre, 257)

    def axis(index):
        return pg.Vector2(1, 0).rotate(166 + 2.08 * index)

    for j in range(100):
        vector, nxt = axis(j), axis(j + 1)
        ink = _heat(start + j, warning, limit)
        points = [centre + v * r for v, r in ((vector, 229), (vector, 243), (nxt, 243), (nxt, 229))]
        pg.draw.polygon(dial, ink, points)
    for j in range(0, 101, 5):
        v = axis(j)
        ink = _heat(start + j, warning, limit)
        major = j % 20 == 0
        pg.draw.line(dial, ink, centre + v * (198 if major else 216), centre + v * 231, 5)
        if major:
            text(dial, start + j, *(centre + v * 151), 43, "code", WHITE, "center")
    unit = axis(max(0, min(100, value - start)))
    side = unit.rotate(90)
    pg.draw.polygon(
        dial, HOT, [centre + unit * 110, centre + side * 10, centre - unit * 45, centre - side * 10]
    )
    tip = centre + unit * 207
    pg.draw.polygon(dial, HOT, [tip - unit * 17, tip + side * 9, tip - side * 9])
    pg.draw.circle(dial, SILVER, centre, 21)
    pg.draw.circle(dial, DARK, centre, 14)
    dst.blit(pg.transform.smoothscale(dial, (180, 180)), (cx - 90, 207))
    text(dst, label, cx, 327, 16, "code", SILVER, "center", spacing=1)
    text(dst, f"{value:.1f}°C", cx, 355, 24, "code", _heat(value, warning, limit), "center")


def _diagnosis(c, gp, i, needs_service):
    if c.failure:
        return c.failure.upper(), RED
    if needs_service:
        if not gp:
            return "Inspect the radiator and refill the cooling system.", RED
        visit = gp.pits.visits[i]
        if visit and "Radiator" in visit.stop.repairs:
            return "Radiator repair scheduled at this stop.", TEAL
        for stop in gp.pits.plans[i]:
            if "Radiator" in stop.repairs:
                return f"Radiator repair on lap {stop.lap}. Use Save until then.", TEAL
        if gp.pits.next_lap(i) >= gp.laps or gp.race.winner is not None:
            return "No stop left. Use Save and watch the coolant level.", RED
        if visit:
            return "Pit orders locked. Use Save and check the next stop.", RED
        seconds = REPAIR_TIME["Radiator"]
        return f"Use Save. Add a Radiator repair (+{seconds} s) in Workshop.", RED
    if c.protected:
        if gp:
            return "Power limited. Your pace order applies after reset.", RED
        return "Power limited to protect the engine.", RED
    if c.warning:
        if c.oil < OIL_WARN and c.coolant < COOLANT_WARN:
            return "Cooling down. Keep the engine load low.", TEAL
        hot = "Oil" if c.oil >= OIL_WARN else "Coolant"
        if gp:
            return f"{hot} hot. Use Save pace and find clear air.", RED
        return f"{hot} hot. Try a wider inlet or a larger core.", RED
    if c.wake >= 0.1:
        return "Following another car restricts cooling airflow.", TEAL
    return "Both temperatures are below the warning marks.", TEAL


def _readings(dst, w, i, x):
    c = w.tyre_run.cars[i].thermal
    _gauge(dst, x + 105, "COOLANT", c.coolant, 40, COOLANT_WARN, COOLANT_LIMIT)
    _gauge(dst, x + 298, "OIL", c.oil, 60, OIL_WARN, OIL_LIMIT)
    for y, name, value, ink in (
        (227, "AIRFLOW", c.airflow, MINT),
        (287, "WAKE LOSS", c.wake, GOLD),
        (347, "POWER", c.power, HOT if c.protected else GOLD if c.warning else MINT),
    ):
        text(dst, name, x + 407, y, 16, "code", SILVER)
        text(dst, _percent(value), x + 557, y, 19, "code", ink, "right")
        pg.draw.rect(dst, DIM, (x + 407, y + 16, 150, 7))
        pg.draw.rect(dst, ink, (x + 407, y + 16, round(value * 150), 7))
    s = c.setup
    pg.draw.rect(dst, INK, (x, 398, WIDTH, 30))
    text(dst, f"{SIZES[s.radiator]} RADIATOR", x + 19, 413, 16, "code", WHITE)
    text(dst, f"INLET  {s.opening}%", x + 289, 413, 16, "code", WHITE, "center")
    text(dst, f"{SIZES[s.oil]} OIL COOLER", x + 559, 413, 16, "code", WHITE, "right")
    condition = (
        ("COOLANT", c.level, c.level < 0.95),
        ("BLOCKAGE", c.blockage, c.blockage >= 0.15),
        ("DAMAGE", c.damage, c.damage >= 0.1),
    )
    for j, (name, value, warn) in enumerate(condition):
        left = x + 20 + 191 * j
        text(dst, name, left, 452, 16, "code", DIM, spacing=1)
        text(dst, _percent(value), left + 156, 452, 21, "code", RED if warn else INK, "right")
    rule(dst, x + 20, 474, x + 558, 474)
    racing = _can_order(w, i)
    message, ink = _diagnosis(c, w.gp if racing else None, i, any(warn for _, _, warn in condition))
    text(dst, message, x + 20, 498, 17, "strong", ink, max_w=538)
    if racing:
        text(dst, "NEXT PACE" if c.protected else "PACE", x + 20, 545, 16, "code", INK, spacing=1)
    else:
        rule(dst, x + 20, 520, x + 558, 520)
        text(dst, "ENGINE PROTECTION", x + 20, 546, 16, "code", INK, spacing=1)
        label = "FAILED" if c.failure else "ACTIVE" if c.protected else "STANDBY"
        text(dst, label, x + 558, 546, 17, "code", RED if c.protected else DIM, "right")


def _header(dst, w):
    run = w.tyre_run
    if run:
        title = "ENGINE COOLING    /    INSTRUMENTS"
        phase = "RESULT" if w.phase in ("result", "times") else "PAUSED"
        if hasattr(run, "race"):
            session = f"LAP {run.lap:02} / {run.laps:02}"
            elapsed = run.race.elapsed
        else:
            session = "QUALIFYING" if run.qualifying else "FREE PRACTICE"
            elapsed = run.elapsed
        air = run.climate.ambient
        note = f"ELAPSED   {lap_time(elapsed)}"
    else:
        title = "ENGINE COOLING    /    WORKSHOP"
        phase = "GARAGE"
        note = "SETUP LOCKED" if not _editable(w) else "LOCKS AFTER QUALIFYING"
        if w.phase == "briefing":
            session = "QUALIFYING" if w.weekend.is_q else "FREE PRACTICE"
            air = w.climate_preview(w.weekend.is_q, w.weekend.weather).ambient
        else:
            session = "GRAND PRIX"
            air = Climate(Weather(w.track, w.forecast), w.start_hour).ambient
    drawing_board(dst, f"{phase}    F6", title)
    text(dst, w.name, 48, 115, 38, "title", INK, max_w=390)
    text(dst, session, 626, 116, 18, "code", DIM, "right")
    text(dst, f"AIR  {air:.1f}°C", 654, 116, 18, "code", TEAL)
    text(dst, note, 1232, 116, 17, "code", DIM, "right", spacing=1)


def _notes(dst, live):
    pg.draw.rect(dst, INK, (48, 593, 1184, 88))
    rule(dst, 640, 605, 640, 669, DIM)
    for x, label, a, b, ink in (
        (283, "WARN", COOLANT_WARN, OIL_WARN, GOLD),
        (422, "LIMIT", COOLANT_LIMIT, OIL_LIMIT, HOT),
        (561, "RESET", COOLANT_RESET, OIL_RESET, MINT),
    ):
        text(dst, label, x, 613, 16, "code", ink, "center", spacing=1)
        text(dst, f"{a:g}°C", x, 637, 17, "code", WHITE, "center")
        text(dst, f"{b:g}°C", x, 661, 17, "code", WHITE, "center")
    text(dst, "COOLANT", 68, 637, 16, "code", SILVER, spacing=1)
    text(dst, "OIL", 68, 661, 16, "code", SILVER, spacing=1)
    if live:
        a = "At either limit the engine cuts power to reduce heat."
        b = "Power returns when both readings reach the reset values."
    else:
        a = "Larger cores and a wider inlet improve cooling but add drag."
        b = "Drag shown against standard cores with the inlet 75% open."
    text(dst, a, 674, 621, 17, "strong", WHITE, max_w=538)
    text(dst, b, 674, 653, 17, "strong", SILVER, max_w=538)


def report(w):
    """Compare hardware or read the current session without advancing either car."""
    dst = pg.Surface((W, H))
    run = w.tyre_run
    _header(dst, w)
    for i, x in enumerate(PANELS):
        driver = (run.field if run else current().field)[i].name.upper()
        if run and getattr(run, "human", None) == i:
            driver = "YOU"
        if run:
            location = _location(run, i)
        else:
            spec = for_number(i + 7, w.team_engine)
            location = f"{spec.litres:g} L  {spec.code}" + (" TURBO" if spec.turbo else "")
        pg.draw.rect(dst, PAPER, (x, 150, WIDTH, 428))
        pg.draw.rect(dst, INK, (x, 150, WIDTH, 428), 1)
        pg.draw.rect(dst, current().colours[0], (x, 150, WIDTH, 45))
        pg.draw.rect(dst, DARK, (x, 150, 58, 45))
        pg.draw.rect(dst, DARK, (x, 195, WIDTH, 204))
        text(dst, f"{i + 7:02}", x + 29, 172, 26, "title", WHITE, "center")
        text(dst, driver, x + 74, 172, 24, "title", WHITE, max_w=215)
        text(dst, location, x + 558, 172, 17, "code", GOLD, "right", spacing=1)
        if run:
            _readings(dst, w, i, x)
        else:
            _setup(dst, w, i, x)
    for _, box, label, selected, enabled, dark in _controls(w):
        toggle(dst, pg.Rect(box), label, False, selected, dark, inactive=not enabled)
    _notes(dst, run is not None)
    return dst
