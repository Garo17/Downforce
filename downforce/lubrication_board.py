"""F7 • Dry-sump hardware, oil pressure and rev orders for the two team cars."""

from dataclasses import replace
from itertools import pairwise

import pygame as pg

from .brake_board import HOT, MINT, SILVER, WIDTH, _location
from .clutch_board import _percent
from .cooling import OIL_WARN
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
from .identity import current
from .lubrication import (
    COLD,
    GRADES,
    LEAK_WARN,
    LEVEL_WARN,
    LIMITS,
    PROTECT,
    PUMPS,
    RESET,
    SCAVENGE,
    STARVATION_WARN,
    SURGE_WARN,
    WEAR_WARN,
    Lubrication,
    setup_at,
)

PANELS = (48, 654)
ROWS = (("grade", "OIL GRADE", GRADES), ("pump", "FEED PUMP", PUMPS), ("scavenge", "SCAVENGE", SCAVENGE))
FACE = (9, 27, 29)
BRASS = (187, 116, 34)
MIN_L, MAX_L, STEP = LIMITS["capacity"]


def _editable(w):
    return w.phase in ("entry", "briefing") and not w.weekend.grid


def _can_order(w, i):
    return w.phase == "live" and i in w.gp.race.active


def _controls(w):
    for i, x in enumerate(PANELS):
        if _editable(w):
            s = setup_at(w.oil_setup, i)
            for key, dx, sign, enabled in (
                ("down", 360, f"−{STEP}", s.capacity > MIN_L),
                ("up", 503, f"+{STEP}", s.capacity < MAX_L),
            ):
                yield f"oil-capacity-{i}-{key}", (x + dx, 246, 55, 42), sign, False, enabled, True
            for row, (key, _, names) in enumerate(ROWS):
                for val, name in enumerate(names):
                    rect = x + 145 + 140 * val, 399 + 48 * row, 134, 39
                    yield f"oil-{key}-{i}-{val}", rect, name.upper(), getattr(s, key) == val, True, False
        elif _can_order(w, i):
            for val, label in enumerate(("NORMAL", "REDUCED")):
                rect = x + 230 + 167 * val, 533, 160, 40
                yield f"oil-save-{i}-{val}", rect, label, w.gp.cars[i].lube.save == val, True, False


def buttons(w):
    return [(cmd, box, label) for cmd, box, label, _, enabled, _ in _controls(w) if enabled]


def control(dst, w, cmd, over):
    if over:
        for key, box, label, selected, enabled, dark in _controls(w):
            if key == cmd and enabled:
                toggle(dst, pg.Rect(box), label, True, selected, dark)
                break


def action(w, cmd):
    """Only accept enabled controls on the current page, including after a retirement."""
    if not any(key == cmd for key, *_ in buttons(w)):
        return False
    _, key, car, value = cmd.split("-")
    i = int(car)
    if key == "save":
        w.gp.set_oil_save(i, bool(int(value)))
    else:
        pair = [setup_at(w.oil_setup, k) for k in range(2)]
        if key == "capacity":
            value = pair[i].capacity + (STEP if value == "up" else -STEP)
        pair[i] = replace(pair[i], **{key: int(value)})
        w.oil_setup = tuple(pair)
    return True


def _tank(dst, x, y, level):
    """Reservoir with sight glass, dip marks and a graduated fill."""
    pg.draw.rect(dst, SILVER, (x + 18, y - 8, 24, 8))
    pg.draw.rect(dst, DIM, (x + 14, y - 11, 32, 6))
    pg.draw.rect(dst, FACE, (x, y, 60, 115), border_radius=7)
    pg.draw.rect(dst, SILVER, (x, y, 60, 115), 2, border_radius=7)
    height = round(98 * level)
    pg.draw.rect(dst, BRASS, (x + 6, y + 106 - height, 48, height))
    pg.draw.rect(dst, GOLD, (x + 7, y + 106 - height, 32, height))
    if height:
        rule(dst, x + 6, y + 106 - height, x + 53, y + 106 - height, WHITE, 2)
    for j in range(11):
        mark = y + 106 - round(9.8 * j)
        rule(dst, x + (34 if j % 5 else 24), mark, x + 53, mark, INK if j < level * 10 else SILVER, 2)


def _circuit(dst, x, s):
    """Trace the feed from tank to crank journal and the return from the sump."""
    for y, size, ink, direction in ((261, s.pump, GOLD, 1), (331, s.scavenge, MINT, -1)):
        rule(dst, x + 79, y, x + 262, y, ink, 2 + size)
        for px in (x + 109, x + 228):
            pg.draw.polygon(dst, ink, [(px + 7 * direction, y), (px - 5 * direction, y - 6),
                                      (px - 5 * direction, y + 6)])
        # Two intermeshing gears inside the pump casing.
        radius = 9 + size * 2
        box = pg.Rect(0, 0, 4 * radius + 12, 2 * radius + 14)
        box.center = x + 171, y
        pg.draw.rect(dst, FACE, box, border_radius=box.h // 2)
        pg.draw.rect(dst, SILVER, box, 2, border_radius=box.h // 2)
        for side in (-1, 1):
            hub = pg.Vector2(box.centerx + side * radius, y)
            for turn in range(8):
                axis = pg.Vector2(1, 0).rotate(45 * turn + side * 11.25)
                pg.draw.line(dst, ink, hub + axis * 5, hub + axis * radius, 4)
            pg.draw.circle(dst, ink, hub, radius - 2)
            pg.draw.circle(dst, DARK, hub, 4)
    _tank(dst, x + 23, 240, s.capacity / MAX_L)
    pg.draw.circle(dst, SILVER, (x + 292, 270), 37)
    pg.draw.circle(dst, FACE, (x + 292, 270), 34)
    pg.draw.circle(dst, GOLD, (x + 292, 270), 28, 4)
    pg.draw.circle(dst, DIM, (x + 292, 270), 19)
    pg.draw.circle(dst, SILVER, (x + 292, 270), 7)
    for dx in (277, 306):
        rule(dst, x + dx, 304, x + dx, 322, GOLD, 2)
    pan = [(x + 250, 315), (x + 262, 339), (x + 322, 339), (x + 334, 315)]
    pg.draw.lines(dst, SILVER, False, pan, 3)
    pg.draw.polygon(dst, MINT, [(x + 260, 328), (x + 264, 336), (x + 320, 336), (x + 324, 328)])
    for dx, y, label, ink in ((53, 216, "TANK", SILVER), (171, 216, "FEED", GOLD),
                              (292, 216, "BEARING", SILVER), (171, 367, "RETURN", MINT),
                              (292, 367, "SUMP", SILVER)):
        text(dst, label, x + dx, y, 15, "code", ink, "center", spacing=1)


def _setup(dst, w, i, x):
    s = setup_at(w.oil_setup, i)
    oil = Lubrication(s, w.era.year if w.era else 1967)
    _circuit(dst, x, s)
    rule(dst, x + 346, 210, x + 346, 372, DIM)
    text(dst, "OIL CAPACITY", x + 459, 221, 16, "code", SILVER, "center", spacing=1)
    text(dst, f"{s.capacity} L", x + 459, 267, 28, "code", WHITE, "center")
    for y, label, value in ((322, "MASS", f"{oil.extra_mass:+.2f} kg" if oil.extra_mass else "0.00 kg"),
                            (356, "POWER", f"{-oil.parasitic:+.1%}" if oil.parasitic else "0.0%")):
        text(dst, label, x + 360, y, 16, "code", SILVER, spacing=1)
        text(dst, value, x + 558, y, 19, "code", GOLD, "right", 116)
    for j, (key, label, names) in enumerate(ROWS):
        y = 419 + 48 * j
        text(dst, label, x + 20, y, 16, "code", INK, spacing=1)
        if not _editable(w):
            text(dst, names[getattr(s, key)].upper(), x + 558, y, 19, "code", TEAL, "right")
    rule(dst, x + 20, 546, x + 558, 546)
    if s.scavenge == 0 or s.capacity == MIN_L:
        note = "Watch for oil surge under braking and in long corners."
    elif s.grade == 0 or s.pump == 0:
        note = "Check the pressure at high revs when the oil is hot."
    elif s.capacity > 10:
        note = "Extra oil reserve helps keep the feed steady in corners."
    elif s.scavenge == 2:
        note = "Faster scavenging returns oil to the tank sooner."
    elif s.grade == 2 or s.pump == 2:
        note = "More pressure costs engine power. Check the gauge on a long run."
    else:
        note = "Use practice to check the pressure at racing speed."
    text(dst, note, x + 20, 566, 17, "strong", TEAL, max_w=538)


def _gauge(dst, x, oil):
    """Mechanical 0–8 bar gauge. The red sector follows real pressure demand."""
    dial = pg.Surface((600, 600), pg.SRCALPHA)
    centre = pg.Vector2(300, 300)

    def axis(bar):
        return pg.Vector2(1, 0).rotate(145 + 31.25 * bar)

    for radius, ink in ((299, DIM), (295, SILVER), (286, DIM), (279, FACE)):
        pg.draw.circle(dial, ink, centre, radius)
    marks = sorted({j / 10 for j in range(81)} | {oil.required})
    for a, b in pairwise(marks):
        v, nxt = axis(a), axis(b)
        colour = HOT if a < oil.required else MINT
        pg.draw.polygon(dial, colour, [centre + u * r for u, r in ((v, 249), (v, 264), (nxt, 264), (nxt, 249))])
    for j in range(41):
        v = axis(j / 5)
        major = j % 5 == 0
        pg.draw.line(dial, WHITE, centre + v * (206 if major else 230), centre + v * 247, 6 if major else 3)
        if major:
            text(dial, j // 5, *(centre + v * 163), 48, "code", WHITE, "center")
    v = axis(max(0, min(8, oil.pressure)))
    side = v.rotate(90)
    # Keep the arc of printed numbers clear of the needle.
    pg.draw.polygon(dial, GOLD, [centre + side * 11, centre + v * 128, centre - side * 11, centre - v * 59])
    tip = centre + v * 242
    base = centre + v * 194
    pg.draw.polygon(dial, GOLD, [base + side * 14, tip, base - side * 14])
    pg.draw.circle(dial, DIM, centre, 23)
    pg.draw.circle(dial, SILVER, centre, 14)
    dst.blit(pg.transform.smoothscale(dial, (186, 186)), (x + 17, 204))
    ink = HOT if oil.pressure < oil.required else WHITE
    text(dst, f"{oil.pressure:.2f}", x + 110, 330, 26, "code", ink, "center")
    text(dst, "BAR", x + 110, 357, 15, "code", SILVER, "center", spacing=2)


def _jobs(oil):
    """An oil refill cannot replace a worn pump or damaged bearings."""
    if oil.leak >= LEAK_WARN or oil.level < LEVEL_WARN:
        yield "Oil"
    if oil.pump_wear >= WEAR_WARN:
        yield "Pump"
    if oil.bearing_wear >= WEAR_WARN:
        yield "Bearings"


def _advice(oil, temp, gp, i, jobs):
    if oil.failure:
        return oil.failure.upper(), RED
    if jobs:
        if not gp:
            return f"Check the {jobs[0].lower()} before the next run.", RED
        visit = gp.pits.visits[i]
        stops = ([visit.stop] if visit else []) + gp.pits.plans[i]
        def booked(stop, part):
            return part in stop.repairs or (part == "Bearings" and "Engine" in stop.repairs)

        outstanding = [p for p in jobs if not any(booked(stop, p) for stop in stops)]
        if not outstanding:
            if len(jobs) > 1:
                return "All oil system repairs booked. Keep revs down until serviced.", TEAL
            part = jobs[0]
            if visit and booked(visit.stop, part):
                return f"{part} service booked at this stop.", TEAL
            lap = next(s.lap for s in stops if booked(s, part))
            return f"{part} service on lap {lap}. Keep revs down until then.", TEAL
        if gp.pits.next_lap(i) >= gp.laps or gp.race.winner is not None:
            return "No stop left. Keep revs down and watch the pressure.", RED
        if visit:
            return "Pit orders locked. Check the car on the out lap.", RED
        cost = sum(REPAIR_TIME[p] for p in outstanding)
        work = " + ".join(outstanding)
        return f"Reduce revs and book {work} service (+{cost} s) in Workshop.", RED
    if oil.protected:
        return "Automatic rev limit active until oil starvation subsides.", RED
    if oil.pressure < oil.required or oil.starvation >= STARVATION_WARN:
        return "Oil feed at risk. Reduce revs to protect the bearings.", RED
    if temp < COLD:
        return "Cold oil. Keep the revs down until the engine warms up.", TEAL
    if temp >= OIL_WARN:
        return "Hot oil. Check cooling on F6 and ease off.", RED
    if oil.surge >= SURGE_WARN:
        return "Oil surge. Watch the pressure under braking and cornering.", TEAL
    return "The pump is supplying enough oil at these revs.", TEAL


def _instruments(dst, w, i, x):
    car = w.tyre_run.cars[i]
    oil = car.lube
    temp = car.thermal.oil
    _gauge(dst, x, oil)
    _tank(dst, x + 225, 235, oil.level)
    text(dst, _percent(oil.level), x + 255, 372, 17, "code", HOT if oil.level < LEVEL_WARN else GOLD, "center")
    jobs = list(_jobs(oil))
    bad = oil.pressure < oil.required
    lamp = HOT if oil.failure or bad or oil.protected else GOLD if oil.warning or jobs else MINT
    if oil.failure:
        status = "FAILED"
    elif not oil.required:
        status, lamp = "ENGINE OFF", GOLD
    else:
        status = "LOW PRESSURE" if bad else "CHECK OIL" if oil.warning or jobs else "PRESSURE OK"
    pg.draw.circle(dst, DIM, (x + 320, 220), 10)
    pg.draw.circle(dst, lamp, (x + 320, 220), 7)
    text(dst, status, x + 340, 220, 17, "code", lamp, spacing=1)
    text(dst, f"{car.rpm:.0f} RPM", x + 558, 220, 16, "code", WHITE, "right", 84)
    rule(dst, x + 310, 239, x + 558, 239, DIM)
    rows = (
        ("REQUIRED", f"{oil.required:.2f} bar", bad),
        ("OIL VOLUME", f"{oil.litres:.2f} L", oil.level < LEVEL_WARN),
        ("OIL TEMP", f"{temp:.1f}°C", temp >= OIL_WARN),
        ("LEAK", _percent(oil.leak), oil.leak >= LEAK_WARN),
        ("SURGE", _percent(oil.surge), oil.surge >= SURGE_WARN),
    )
    for j, (label, value, alert) in enumerate(rows):
        y = 258 + 29 * j
        text(dst, label, x + 310, y, 16, "code", SILVER, spacing=1)
        text(dst, value, x + 558, y, 18, "code", HOT if alert else WHITE, "right")
    s = oil.setup
    pg.draw.rect(dst, INK, (x, 398, WIDTH, 31))
    for j, (key, _, names) in enumerate(ROWS):
        label = names[getattr(s, key)].upper() + (" OIL", " PUMP", " RETURN")[j]
        text(dst, label, x + 96 + 192 * j, 413, 16, "code", WHITE, "center", max_w=180)
    for j, (label, value, warn) in enumerate((
        ("STARVATION", oil.starvation, STARVATION_WARN),
        ("PUMP WEAR", oil.pump_wear, WEAR_WARN),
        ("BEARING WEAR", oil.bearing_wear, WEAR_WARN),
    )):
        left = x + 20 + 184 * j
        colour = RED if value >= warn else TEAL
        text(dst, label, left, 450, 15, "code", DIM, spacing=1)
        text(dst, _percent(value), left + 169, 450, 18, "code", colour, "right")
        pg.draw.rect(dst, SILVER, (left, 466, 169, 7))
        pg.draw.rect(dst, colour, (left, 466, round(value * 169), 7))
    live = _can_order(w, i)
    note, ink = _advice(oil, temp, w.gp if live else None, i, jobs)
    text(dst, note, x + 20, 500, 17, "strong", ink, max_w=538)
    rule(dst, x + 20, 521, x + 558, 521)
    text(dst, f"REV LIMIT   {oil.rpm_limit:.0%}", x + 20, 553, 17, "code", RED if oil.protected else INK)
    if not live:
        label = "FAILED" if oil.failure else "PROTECTION ACTIVE" if oil.protected else "PROTECTION STANDBY"
        text(dst, label, x + 558, 553, 16, "code", RED if oil.failure or oil.protected else DIM, "right")


def _header(dst, w, run):
    if run:
        phase = "RESULT" if w.phase in ("times", "result") else "PAUSED"
        if hasattr(run, "race"):
            session, elapsed = f"LAP {run.lap:02} / {run.laps:02}", run.race.elapsed
        else:
            session, elapsed = "QUALIFYING" if run.qualifying else "FREE PRACTICE", run.elapsed
        caption = f"ELAPSED   {lap_time(elapsed)}"
    else:
        phase, session = "GARAGE", "GRAND PRIX"
        if w.phase == "briefing":
            session = "QUALIFYING" if w.weekend.is_q else "FREE PRACTICE"
        caption = "LOCKS AFTER QUALIFYING" if _editable(w) else "SETUP LOCKED"
    drawing_board(dst, f"{phase}    F7", "LUBRICATION   /   " + ("OIL PRESSURE" if run else "DRY SUMP"))
    text(dst, w.name, 48, 115, 38, "title", INK, max_w=370)
    text(dst, session, 626, 116, 18, "code", DIM, "right")
    text(dst, caption, 1232, 116, 17, "code", DIM, "right", spacing=1)


def _notes(dst, run):
    pg.draw.rect(dst, INK, (48, 603, 1184, 79))
    rule(dst, 640, 614, 640, 671, DIM)
    if run:
        notes = (
            ("OIL PRESSURE", "In the red sector, pressure is below the engine's current demand."),
            ("BEARING PROTECTION", f"Revs drop at {PROTECT:.0%} starvation. Normal control returns at {RESET:.0%}."),
        )
    else:
        notes = (
            ("WEIGHT AND POWER", "Changes are relative to standard hardware with 10 litres of oil."),
            ("SCAVENGE PUMP", "A stronger return pump keeps the tank supplied in fast corners."),
        )
    for x, (title, line) in zip((68, 660), notes):
        text(dst, title, x, 626, 16, "code", GOLD, spacing=2)
        text(dst, line, x, 656, 17, "strong", WHITE, max_w=548)


def report(w):
    """Freeze two independent columns in driver order, even when race positions swap."""
    dst = pg.Surface((W, H))
    run = w.tyre_run
    _header(dst, w, run)
    for i, x in enumerate(PANELS):
        driver = (run.field if run else current().field)[i].name.upper()
        if run:
            if getattr(run, "human", None) == i:
                driver = "YOU"
            location = _location(run, i)
        else:
            spec = for_number(i + 7, w.team_engine)
            location = f"{spec.litres:g} L  {spec.code}" + (" TURBO" if spec.turbo else "")
        pg.draw.rect(dst, PAPER, (x, 150, WIDTH, 438))
        pg.draw.rect(dst, INK, (x, 150, WIDTH, 438), 1)
        pg.draw.rect(dst, current().colours[0], (x, 150, WIDTH, 45))
        pg.draw.rect(dst, DARK, (x, 150, 58, 45))
        pg.draw.rect(dst, DARK, (x, 195, WIDTH, 204 if run else 190))
        text(dst, f"{i + 7:02}", x + 29, 172, 26, "title", WHITE, "center")
        text(dst, driver, x + 74, 172, 24, "title", WHITE, max_w=224)
        text(dst, location, x + 558, 172, 17, "code", GOLD, "right", spacing=1)
        if run:
            _instruments(dst, w, i, x)
        else:
            _setup(dst, w, i, x)
    for _, box, label, active, enabled, dark in _controls(w):
        toggle(dst, pg.Rect(box), label, False, active, dark, inactive=not enabled)
    _notes(dst, run)
    return dst
