"""F8 • Two engine sections, their wear readings and the team's rev orders."""

import pygame as pg

from . import engine_life
from .brake_board import HOT, MINT, SILVER, WIDTH, _location
from .damage import ENGINE_JOBS as COMPONENTS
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
from .engine_pool import MODES, POWER
from .identity import current
from .internals import CRITICAL, FAILURES, WARN

PANELS = (48, 654)
NAMES = ("Pistons", "Piston rings", "Con rods", "Crankshaft", "Valves", "Head gasket", "Main bearings")
FACE = (9, 27, 29)


def _wear(car):
    # There is only one set of main bearings. F7 and F8 share the same reading.
    return {**car.internals.wear, "Bearings": car.lube.bearing_wear}


def _percent(value):
    # Reserve 0% and 100% for the actual limits, even on the final straight.
    if 0 < value < 0.001:
        return "<0.1%"
    if 0.999 < value < 1:
        return ">99.9%"
    return f"{value:.1%}"


def _defect(w, i):
    return w.gp.health[i].engine_defect if w.phase in ("live", "result") else None


def _selected(w, i):
    selected = getattr(w, "internal_selection", {}).get(i)
    if selected is None:
        wear = _wear(w.tyre_run.cars[i])
        # The sister car can expose a bad batch before this engine shows wear.
        defect = _defect(w, i)
        if defect and max(wear.values()) < WARN:
            return defect
        return max(wear, key=wear.get)
    return selected


def _can_order(w, i):
    return w.phase == "live" and i in w.gp.race.active


def buttons(w):
    if w.phase not in ("timed", "times", "live", "result"):
        return []
    controls = []
    for i, x in enumerate(PANELS):
        for j, label in enumerate(NAMES):
            controls.append((f"internal-part-{i}-{j}", (x + 224, 222 + 34 * j, 342, 32), label))
        if _can_order(w, i):
            for j, label in enumerate(("NORMAL", "REDUCED")):
                controls.append((f"internal-save-{i}-{j}", (x + 260 + 152 * j, 604, 146, 30), label))
        if w.tyre_run.cars[i].engine_unit and (
            _can_order(w, i) or (w.phase == "timed" and w.tyre_run.status[i] not in ("DONE", "STOP"))
        ):
            for j, label in enumerate(("SAVE", "STD", "PUSH", "QUAL")):
                controls.append((f"internal-mode-{i}-{j}", (x + 20 + 136 * j, 640, 130, 33),
                                 f"{label} {POWER[j]:.0%}"))
    return controls


def action(w, cmd):
    """Inspect any component. Only the two active race drivers can take orders."""
    if not any(key == cmd for key, *_ in buttons(w)):
        return False
    _, key, car, value = cmd.split("-")
    i, j = int(car), int(value)
    if key == "mode":
        if w.phase == "timed":
            return w.tyre_run.order_driver("engine", i, j)
        engine_life.set_mode(w.tyre_run, i, j)
    elif key == "save":
        w.gp.set_oil_save(i, bool(j))
    else:
        w.internal_selection = {**getattr(w, "internal_selection", {}), i: COMPONENTS[j]}
    return True


def _draw_control(dst, w, key, box, label, over):
    _, kind, driver, index = key.split("-")
    i, j = int(driver), int(index)
    car = w.tyre_run.cars[i]
    if kind == "mode":
        toggle(dst, pg.Rect(box), label, over, car.engine_mode == j)
        return
    if kind == "save":
        toggle(dst, pg.Rect(box), label, over, car.lube.save == j, False)
        return
    part = COMPONENTS[j]
    wear = _wear(car)[part]
    picked = _selected(w, i) == part
    x, y, width, height = box
    mid = y + height // 2
    colour = HOT if wear >= CRITICAL else GOLD if wear >= WARN else MINT
    pg.draw.rect(dst, (38, 75, 73) if over or picked else INK, box)
    if picked:
        pg.draw.rect(dst, GOLD, (x, y, 4, height))
    if over:
        pg.draw.rect(dst, SILVER, box, 1)
    suspect = _defect(w, i) == part
    if suspect:
        label += " !"
    text(dst, label, x + 12, mid, 17, "strong", GOLD if suspect else WHITE, max_w=135)
    for k in range(10):
        left = x + 152 + k * 11
        pg.draw.rect(dst, FACE, (left, mid - 4, 9, 8))
        fill = round(9 * max(0, min(1, 10 * (1 - wear) - k)))
        pg.draw.rect(dst, colour, (left, mid - 4, fill, 8))
    text(dst, _percent(1 - wear), x + width - 9, mid, 17, "code", colour, "right")


def control(dst, w, cmd, over):
    if over:
        for key, box, label in buttons(w):
            if key == cmd:
                _draw_control(dst, w, key, box, label, True)
                break


def _section(dst, x, wear, selected):
    """One cylinder in section. Follow the gold leader from a row to its part."""
    # Plate coordinates are measured about the bore centre, mirrored for each valve.
    plate = pg.Surface((220 * 3, 272 * 3))
    plate.fill(FACE)
    steel = (105, 135, 130)

    def point(u, v):
        return round((110 + u) * 3), round(v * 3)

    def line(ink, a, b, width=1):
        pg.draw.line(plate, ink, point(*a), point(*b), round(width * 3))

    def disc(ink, u, v, r, edge=0):
        pg.draw.circle(plate, ink, point(u, v), round(r * 3), round(edge * 3))

    def cast(ink, vertices, side=1):
        pts = [point(u * side, v) for u, v in vertices]
        pg.draw.polygon(plate, ink, pts)
        pg.draw.lines(plate, FACE, True, pts, 3)

    def metal(part):
        if wear[part] >= CRITICAL:
            return HOT
        if wear[part] >= WARN:
            return GOLD
        return MINT if selected == part else SILVER

    for u in range(-100, 101, 20):
        line(INK, (u, 0), (u, 272), 0.6)
    for v in range(16, 272, 20):
        line(INK, (-110, v), (110, v), 0.6)
    for v in range(4, 270, 12):
        line(DIM, (0, v), (0, v + 7))

    # Aluminium head, cooling jackets, cylinder liner and crankcase.
    for s in (-1, 1):
        cast(DIM, [(4, 32), (14, 22), (57, 22), (67, 32), (67, 77), (39, 77), (4, 61)], s)
        cast(FACE, [(18, 65), (41, 44), (73, 44), (73, 57), (46, 57), (31, 72)], s)
        cast(steel, [(39, 82), (69, 82), (69, 95), (60, 95), (60, 163),
                     (72, 188), (72, 228), (59, 228), (59, 191), (39, 163)], s)
        cast(INK, [(46, 91), (55, 91), (55, 160), (46, 152)], s)
        for v in range(96, 147, 6):
            line(DIM, (s * 46, v), (s * 55, v + 5))
        line(SILVER, (s * 39, 83), (s * 39, 161), 2)
        line(metal("Head gasket"), (s * 38, 79.5), (s * 72, 79.5), 3)
        for v in (40, 60, 66, 72, 89):
            line(steel, (s * 61, v), (s * 76, v), 3)
        for v in (185, 202, 219):
            disc(DIM, s * 65, v, 4)
            disc(FACE, s * 65, v, 2)
        # Overhead cams, valve springs and poppets.
        cast(steel, [(30, 20), (45, 6), (53, 7), (55, 13), (50, 25)], s)
        disc(steel, s * 40, 22, 11)
        disc(DARK, s * 40, 22, 6)
        disc(SILVER, s * 40, 22, 3)
        line(FACE, (s * 36, 33), (s * 23, 63), 8)
        for v in range(36, 58, 4):
            u = (71 - v) * 0.44 + 20
            line(SILVER, (s * (u - 6), v - 4), (s * (u + 6), v + 3), 1.6)
        valve = metal("Valves")
        line(valve, (s * 37, 32), (s * 20, 71), 3)
        line(valve, (s * 9, 66), (s * 31, 76), 4)
    line(WHITE, (0, 25), (0, 44), 6)
    for v in range(31, 41, 3):
        line(SILVER, (-5, v), (5, v), 2)
    line(steel, (0, 44), (0, 61), 10)
    line(WHITE, (0, 61), (0, 66), 2)
    cast(DIM, [(-73, 229), (73, 229), (53, 259), (-53, 259)])
    cast(FACE, [(-61, 230), (61, 230), (48, 252), (-48, 252)])
    line(steel, (-76, 230), (76, 230), 3)
    line(GOLD, (-51, 249), (51, 249), 3)

    # Crank web and counterweight, main bearing shell and offset big end.
    crank = metal("Crankshaft")
    disc(DIM, 0, 205, 42, 1)
    cast(crank, [(12, 172), (35, 194), (9, 227), (17, 242), (-12, 245),
                 (-33, 233), (-42, 211), (-23, 209)], 1)
    for u, v in ((-30, 218), (-17, 233), (0, 239)):
        disc(DIM, u, v, 3)
    disc(FACE, 0, 205, 20)
    disc(metal("Bearings"), 0, 205, 18)
    disc(DARK, 0, 205, 13)
    disc(steel, 0, 205, 10)
    disc(FACE, 0, 205, 5)
    line(DIM, (-19, 205), (19, 205))

    # Crown, ring lands, skirt, I-section rod and gudgeon pin.
    cast(metal("Pistons"), [(-37, 98), (-32, 94), (32, 94), (37, 98), (37, 143),
                            (22, 143), (15, 131), (-15, 131), (-22, 143), (-37, 143)])
    for v in (102, 108, 114):
        line(FACE, (-38, v), (38, v), 5)
        line(metal("Rings"), (-38, v), (38, v), 2.5)
    rod = metal("Rods")
    cast(rod, [(-8, 132), (8, 126), (36, 182), (11, 191)])
    line(DIM, (3, 137), (20, 178), 6)
    for u, v, r in ((0, 130, 12), (24, 185, 16)):
        for offset, ink in ((0, FACE), (1, rod), (5, DARK), (7, steel)):
            disc(ink, u, v, r - offset)
        disc(FACE, u, v, 3)

    targets = ((28, 128), (32, 108), (24, 185), (-17, 233), (23, 72), (59, 79), (15, 212))
    if selected not in COMPONENTS:
        dst.blit(pg.transform.smoothscale(plate, (220, 272)), (x, 195))
        return
    j = COMPONENTS.index(selected)
    a, b = targets[j]
    end = 43 + 34 * j
    corners = ((a, b), (77, b), (96, end), (110, end))
    for ink, width in ((FACE, 4), (GOLD, 1.6)):
        pg.draw.lines(plate, ink, False, [point(*p) for p in corners], round(width * 3))
    disc(FACE, a, b, 6)
    disc(GOLD, a, b, 4)
    dst.blit(pg.transform.smoothscale(plate, (220, 272)), (x, 195))


def _service(w, i, part, wear):
    """Compare booked work with the cost of replacing all the worn parts."""
    gp = w.gp if _can_order(w, i) else None
    visit = gp.pits.visits[i] if gp else None
    stops = (([visit.stop] if visit else []) + gp.pits.plans[i]) if gp else []
    for stop in stops:
        if "Engine" in stop.repairs or part in stop.repairs:
            job = "Engine rebuild" if "Engine" in stop.repairs else part + " service"
            when = "at this stop" if visit and stop is visit.stop else f"on lap {stop.lap}"
            return f"{job} booked {when}.", TEAL
    defect = _defect(w, i)
    if wear[part] < WARN and part != defect:
        worst = max(wear, key=wear.get)
        if wear[worst] >= WARN:
            return f"This part is sound. Check the {worst.lower()} ({_percent(wear[worst])} wear).", RED
        if defect:
            return f"Inspect the {defect.lower()} for a reported fault.", RED
        return f"No work needed. Replacing the {part.lower()} would take {REPAIR_TIME[part]} s.", TEAL
    if not gp:
        return f"Inspect the {part.lower()} before the next run.", RED
    if gp.pits.next_lap(i) >= gp.laps or gp.race.winner is not None:
        return "No stop left. Reduce revs and monitor oil pressure.", RED
    if visit:
        return "Pit orders locked. Review wear on the out lap.", RED
    if part == defect and wear[part] < WARN and gp.health[i].fault.origin == "Design":
        return f"Monitor the {part.lower()}. A replacement (+{REPAIR_TIME[part]} s) shares the same design.", RED
    cost = sum(REPAIR_TIME[p] for p, value in wear.items() if value >= WARN)
    if cost >= REPAIR_TIME["Engine"] and not any(set(COMPONENTS).intersection(s.repairs) for s in stops):
        return f"Several worn parts. Book a full engine rebuild (+{REPAIR_TIME['Engine']} s).", RED
    return f"Reduce revs. Replace the {part.lower()} in Workshop (+{REPAIR_TIME[part]} s).", RED


def _diagnosis(dst, w, x, i, car, wear, part):
    oil = car.lube
    fault = car.internals.failure or oil.failure
    value = wear[part]
    risk = "Engine seizure" if part == "Bearings" else FAILURES[part]
    if part == "Bearings":
        cause = "Low oil pressure" if oil.pressure < oil.required else "Oil pressure in range"
    else:
        cause = car.internals.cause[part]
    suspect = _defect(w, i) == part
    if suspect:
        origin = w.gp.health[i].fault.origin
        cause = "Part fault" if origin == "Part" else f"Shared {origin.lower()} fault"
    ink = RED if value >= WARN or suspect else TEAL
    title = NAMES[COMPONENTS.index(part)].upper()
    text(dst, title, x + 20, 524, 23, "title", INK, max_w=225)
    text(dst, f"{_percent(value)} WEAR", x + 558, 524, 18, "code", ink, "right", spacing=1)
    text(dst, cause or "No stress recorded", x + 20, 557, 17, "strong", DIM, max_w=250)
    failures = w.gp.reliability.mode if w.phase in ("live", "result") else w.tyre_run.reliability
    warning = "FAILURES OFF" if failures == "off" else f"RISK   {risk.upper()}"
    text(dst, warning, x + 558, 557, 16, "code", ink, "right", 265)
    if fault:
        note, colour = fault.upper(), RED
    else:
        note, colour = _service(w, i, part, wear)
    text(dst, note, x + 20, 585, 17, "strong", colour, max_w=538)
    rule(dst, x + 20, 599, x + 558, 599)
    label = "AUTO LIMIT" if oil.protected else "REV LIMIT"
    text(dst, f"{label}   {oil.rpm_limit:.0%}", x + 20, 620, 16, "code", RED if oil.protected else INK)
    if not _can_order(w, i):
        text(dst, f"{MODES[car.engine_mode].upper()}   {POWER[car.engine_mode]:.0%}", x + 558, 620,
             16, "code", TEAL, "right")
    if w.phase in ("times", "result") or (w.phase == "live" and not _can_order(w, i)) or (
        w.phase == "timed" and w.tyre_run.status[i] in ("DONE", "STOP")
    ):
        unit = car.engine_unit
        note = (f"{unit.km:.1f} KM   /   {unit.seconds / 3600:.2f} H   /   {unit.overrevs} OVER-REVS"
                if unit else "INSPECTION ONLY")
        text(dst, note, x + 20, 655, 16, "code", DIM)


def report(w):
    """Freeze the cars in team order, independent of their place on track."""
    dst = pg.Surface((W, H))
    run = w.tyre_run
    phase = "RESULT" if w.phase in ("times", "result") else "PAUSED"
    if hasattr(run, "race"):
        session, elapsed = f"LAP {run.lap:02} / {run.laps:02}", run.race.elapsed
    else:
        session, elapsed = "QUALIFYING" if run.qualifying else "FREE PRACTICE", run.elapsed
    drawing_board(dst, f"{phase}    F8", "ENGINE   /   INTERNALS")
    text(dst, w.name, 48, 115, 38, "title", INK, max_w=370)
    text(dst, session, 626, 116, 18, "code", DIM, "right")
    text(dst, "SELECT A PART TO INSPECT", 654, 116, 16, "code", TEAL, spacing=1)
    text(dst, f"ELAPSED   {lap_time(elapsed)}", 1232, 116, 17, "code", DIM, "right", spacing=1)
    for i, x in enumerate(PANELS):
        driver = "YOU" if getattr(run, "human", None) == i else run.field[i].name.upper()
        car = run.cars[i]
        wear, part = _wear(car), _selected(w, i)
        pg.draw.rect(dst, PAPER, (x, 150, WIDTH, 532))
        pg.draw.rect(dst, INK, (x, 150, WIDTH, 532), 1)
        pg.draw.rect(dst, current().colours[0], (x, 150, WIDTH, 45))
        pg.draw.rect(dst, DARK, (x, 150, 58, 45))
        text(dst, f"{i + 7:02}", x + 29, 172, 26, "title", WHITE, "center")
        text(dst, driver, x + 74, 172, 24, "title", WHITE, max_w=224)
        if car.engine_unit:
            unit = car.engine_unit
            label = f"{unit.serial} {unit.spec}" if unit.revision else unit.serial
            text(dst, label, x + 324, 172, 17, "code", WHITE, "center", 81)
        text(dst, _location(run, i), x + 558, 172, 17, "code", GOLD, "right", spacing=1)
        pg.draw.rect(dst, DARK, (x, 195, WIDTH, 272))
        _section(dst, x, wear, part)
        text(dst, "COMPONENT", x + 236, 209, 14, "code", SILVER, spacing=2)
        text(dst, "CONDITION", x + 558, 209, 14, "code", SILVER, "right", spacing=2)
        pg.draw.rect(dst, INK, (x, 467, WIDTH, 33))
        power = car.internals.power * POWER[car.engine_mode]
        text(dst, f"CORE POWER  {power:.1%}", x + 20, 483, 17, "code", WHITE if power >= 0.95 else HOT)
        text(dst, f"{car.rpm:.0f} RPM", x + 305, 483, 17, "code", WHITE, "center")
        pressure = HOT if car.lube.pressure < car.lube.required else WHITE
        text(dst, f"OIL  {car.lube.pressure:.2f} bar", x + 558, 483, 17, "code", pressure, "right")
        _diagnosis(dst, w, x, i, car, wear, part)
    for key, box, label in buttons(w):
        _draw_control(dst, w, key, box, label, False)
    return dst
