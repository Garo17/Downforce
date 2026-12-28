"""Two independent grid orders and the six-car starting time sheet."""

from dataclasses import replace

import pygame as pg

from .brake_board import HOT, MINT, SILVER, WIDTH
from .clutch import MAX_BITE, MIN_BITE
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
    rule,
    text,
    toggle,
)
from .gear_setup import setup_at
from .grand_prix import starting_order
from .identity import current
from .launch import MAX_RPM, MIN_RPM, RPM_STEP, STYLES, LaunchPlan, lane
from .pack import grid
from .stint import TYRES

PANELS = (48, 654)


def _plans(w):
    if w.gp:
        # A live F4 command can change bite before another physics tick.
        return tuple(
            replace(row.plan, bite=w.gp.cars[i].clutch.bite)
            for i, row in enumerate(w.gp.launch.rows[:2])
        )
    return w.launch_plans or tuple(
        LaunchPlan(rpm=4000 if w.forecast.wet_start else 5000, bite=setup_at(w.gear_setup, i).bite)
        for i in range(2)
    )


def _editable(w):
    return not w.gp or (not w.gp.launch.legacy and w.gp.countdown > 30)


def _controls(w):
    if not _editable(w):
        return
    if not w.gp:
        yield (
            "grid-formation",
            (67, 604, 197, 44),
            ("SKIP WARM-UP" if w.formation else "RUN WARM-UP"),
            False,
            True,
            False,
        )
    human = w.gp.human if w.gp else w.race_driver
    for i, (x, plan) in enumerate(zip(PANELS, _plans(w), strict=True)):
        if i != human:
            for j, label in enumerate(STYLES):
                yield (
                    f"grid-style-{i}-{j}",
                    (x + 133 + 145 * j, 418, 136, 41),
                    label.upper(),
                    j == plan.style,
                    True,
                    False,
                )
        for key, y, step, value, low, high in (
            ("rpm", 236, RPM_STEP, plan.rpm, MIN_RPM, MAX_RPM),
            ("bite", 326, 5, plan.bite, MIN_BITE, MAX_BITE),
        ):
            if i == human and key == "rpm":
                continue
            for direction, sign, left, enabled in (
                ("down", "−", 244, value > low),
                ("up", "+", 485, value < high),
            ):
                yield (
                    f"grid-{key}-{i}-{direction}",
                    (x + left, y, 70, 44),
                    f"{sign}{step}",
                    False,
                    enabled,
                    True,
                )


def buttons(w):
    return [(cmd, box, label) for cmd, box, label, _, enabled, _ in _controls(w) if enabled]


def control(dst, w, cmd, over):
    """The static report contains all controls. Just redraw a hovered one."""
    if over:
        for key, box, label, selected, enabled, dark in _controls(w):
            if key == cmd and enabled:
                toggle(dst, pg.Rect(box), label, True, selected, dark)
                break


def action(w, cmd):
    if not any(key == cmd for key, *_ in buttons(w)):
        return False
    if cmd == "grid-formation":
        w.formation = not w.formation
        return True
    _, key, index, change = cmd.split("-")
    i = int(index)
    plans = list(_plans(w))
    if key == "style":
        plans[i] = replace(plans[i], style=int(change))
    else:
        step = RPM_STEP if key == "rpm" else 5
        value = getattr(plans[i], key) + (step if change == "up" else -step)
        plans[i] = replace(plans[i], **{key: value})
    if w.gp and not w.gp.launch.set_plan(w.gp, i, plans[i]):
        return False
    w.launch_plans = tuple(plans)
    return True


def _tach(dst, x, rpm):
    """Mechanical tachometer. Highlight the usable 3000–8500 RPM band."""
    dial = pg.Surface((570, 570), pg.SRCALPHA)
    centre = pg.Vector2(285, 285)
    pg.draw.circle(dial, DIM, centre, 283, 5)
    pg.draw.circle(dial, (10, 26, 28), centre, 271)
    for j in range(41):
        vector = pg.Vector2(1, 0).rotate(135 + 6.75 * j)
        ink = MINT if 12 <= j <= 34 else DIM
        major = j % 4 == 0
        pg.draw.line(
            dial,
            ink,
            centre + vector * (209 if major else 234),
            centre + vector * 252,
            6 if major else 4,
        )
        if major:
            text(dial, j // 4, *(centre + vector * 174), 44, "code", WHITE, "center")
    unit = pg.Vector2(1, 0).rotate(135 + 270 * rpm / 10000)
    side = unit.rotate(90)
    pg.draw.polygon(
        dial,
        HOT,
        (
            centre + 237 * unit,
            centre + 10 * side,
            centre - 52 * unit,
            centre - 10 * side,
        ),
    )
    pg.draw.circle(dial, SILVER, centre, 23)
    pg.draw.circle(dial, DARK, centre, 15)
    text(dial, "× 1000", centre.x, 385, 39, "code", SILVER, "center")
    text(dial, "RPM", centre.x, 444, 49, "code", WHITE, "center")
    dst.blit(pg.transform.smoothscale(dial, (190, 190)), (x + 21, 202))


def _advice(plan, wet, side):
    if plan.rpm <= 3750 and plan.bite >= 65:
        return "STALL RISK", "Add revs or soften the clutch bite.", RED
    if plan.rpm >= 6750 or plan.bite >= 65 or (wet and plan.rpm > 5000):
        return "WHEELSPIN", "Ease the bite or lower the starting revs.", RED
    if plan.bite <= 35:
        return "SLIP", "A soft bite keeps the plates slipping for longer.", RED
    if wet:
        return "WET GRID", "Try 3,750–4,500 RPM with 40–50% bite.", TEAL
    if side == "Dirty":
        return "LOW GRIP", "Ease the bite if the rear tyres break traction.", TEAL
    return "DRY GRID", "Try 4,500–5,500 RPM with 45–55% bite.", TEAL


def _setup(dst, w):
    gp = w.gp
    human = gp.human if gp else w.race_driver
    qualifying = w.weekend.grid
    order = gp.start if gp else qualifying.order if qualifying else starting_order(w.seed)
    slots = None if gp else grid(w.track)
    wet = w.forecast.wet_start
    state = "PROVISIONAL GRID" if not gp and not qualifying else "STARTING GRID"
    text(dst, state, 626, 116, 17, "code", DIM, "right", spacing=1)
    text(dst, "WET START" if wet else "DRY START", 654, 116, 17, "code", TEAL, spacing=1)
    message = "ORDERS LOCKED" if not _editable(w) else "DRIVER ORDERS"
    text(dst, message, 1232, 116, 17, "code", DIM, "right", spacing=1)
    for i, (x, plan) in enumerate(zip(PANELS, _plans(w), strict=True)):
        place = order.index(i)
        side = gp.launch.rows[i].lane if gp else lane(w.track, place, slots)
        driver = (gp.field if gp else current().field)[i]
        compound = gp.stints[i].compound if gp else w.plans[i][0].compound
        pg.draw.rect(dst, PAPER, (x, 150, WIDTH, 406))
        pg.draw.rect(dst, INK, (x, 150, WIDTH, 406), 1)
        pg.draw.rect(dst, current().colours[0], (x, 150, WIDTH, 45))
        pg.draw.rect(dst, DARK, (x, 150, 58, 45))
        text(dst, f"{7 + i:02}", x + 29, 172, 26, "title", WHITE, "center")
        text(dst, "YOU" if i == human else driver.name.upper(), x + 74, 172, 24, "title", WHITE, max_w=208)
        text(
            dst,
            f"P{place + 1}  /  {side.upper()}",
            x + 365,
            172,
            18,
            "code",
            GOLD,
            "center",
        )
        text(dst, TYRES[compound].upper(), x + 554, 172, 16, "code", WHITE, "right")
        pg.draw.rect(dst, DARK, (x, 195, WIDTH, 204))
        rpm = (gp.cars[i].rpm if gp else 0) if i == human else plan.rpm
        _tach(dst, x, rpm)
        for y, label, value in (
            (258, "THROTTLE" if i == human else "STARTING RPM", "W / ↑" if i == human else f"{plan.rpm:,}"),
            (348, "CLUTCH BITE", f"{plan.bite}%"),
        ):
            text(dst, label, x + 399, y - 38, 16, "code", SILVER, "center", spacing=1)
            text(dst, value, x + 399, y, 34, "code", WHITE, "center")
        rule(dst, x + 244, 292, x + 554, 292, DIM)
        if i == human:
            text(dst, "MANUAL START", x + 20, 439, 16, "code", TEAL, spacing=1)
            text(dst, "Wait for green, then feed in power in first gear.", x + 20, 481, 17, "strong", INK)
            continue
        text(dst, "APPROACH", x + 20, 439, 16, "code", INK, spacing=1)
        if not _editable(w):
            text(dst, STYLES[plan.style].upper(), x + 554, 439, 19, "code", TEAL, "right")
        note = (
            "Feed in power gently and protect the car into turn one.",
            "Build speed steadily and take a gap if one opens.",
            "Aim for a quick getaway at the risk of a jump start.",
        )[plan.style]
        text(dst, note, x + 20, 481, 17, "strong", INK, max_w=538)
        rule(dst, x + 20, 503, x + 556, 503)
        label, advice, ink = _advice(plan, wet, side)
        text(dst, label, x + 20, 529, 16, "code", ink, spacing=1)
        text(dst, advice, x + 553, 529, 16, "strong", ink, "right", max_w=396)

    pg.draw.rect(dst, PAPER, (48, 571, 1184, 110))
    pg.draw.rect(dst, INK, (48, 571, 1184, 110), 1)
    if gp:
        formation = gp.formation is not None
        state = "WARMING TYRES" if formation and gp.formation.active else "START LIGHTS"
        text(dst, state, 166, 626, 20, "code", TEAL, "center")
    else:
        formation = w.formation
    rule(dst, 282, 585, 282, 667)
    text(dst, "FORMATION LAP", 303, 605, 18, "code", INK, spacing=1)
    text(
        dst,
        "ON" if formation else "OFF",
        475,
        605,
        19,
        "code",
        TEAL if formation else RED,
    )
    text(dst, "JUMP START    +10 s", 1211, 605, 17, "code", RED, "right", spacing=1)
    if gp:
        text(dst, "TYRE TEMPERATURES", 303, 643, 16, "code", DIM, spacing=1)
        for i in range(2):
            x = 573 + i * 349
            text(dst, f"0{7 + i}  {gp.field[i].short}", x, 643, 18, "code", INK, max_w=178)
            text(dst, f"{gp.stints[i].temp:.0f}°C", x + 257, 643, 22, "code", TEAL, "right")
    else:
        note = (
            "Drivers warm the tyres on the way to the grid. Attack works them hardest."
            if formation
            else "The cars start on the grid. Run a formation lap to bring the tyres up to temperature."
        )
        text(dst, note, 303, 643, 18, "strong", INK, max_w=890)
    for _, box, label, selected, enabled, dark in _controls(w):
        toggle(dst, pg.Rect(box), label, False, selected, dark, inactive=not enabled)


def _timing(dst, gp):
    """Keep the tower in starting order even after an overtake or retirement."""
    text(dst, "GRID ORDER", 626, 116, 17, "code", DIM, "right", spacing=1)
    text(dst, "REACTION FROM GREEN", 654, 116, 17, "code", TEAL, spacing=1)
    text(dst, "JUMP START    +10 s", 1232, 116, 17, "code", RED, "right", spacing=1)
    pg.draw.rect(dst, DARK, (48, 150, 1184, 48))
    for x, label in (
        (76, "P"),
        (129, "NO"),
        (240, "DRIVER"),
        (395, "LANE"),
        (547, "REACTION"),
        (732, "GRIP"),
        (831, "PEAK SPIN"),
        (955, "0–100 KM/H"),
        (1125, "START"),
    ):
        text(dst, label, x, 174, 16, "code", SILVER, "center", spacing=1)
    for pos, i in enumerate(gp.start):
        row = gp.launch.rows[i]
        manual = i == gp.human
        y = 227 + 58 * pos
        pg.draw.rect(dst, current().tint if i < 2 else PAPER, (48, y - 29, 1184, 58))
        rule(dst, 48, y + 28, 1231, y + 28)
        text(dst, pos + 1, 76, y, 24, "title", INK, "center")
        pg.draw.rect(dst, current().colour(i), (107, y - 16, 44, 32))
        text(dst, f"{i + 7:02}", 129, y, 20, "code", WHITE, "center")
        text(dst, "YOU" if manual else gp.field[i].name.upper(), 167, y, 21, "title", INK, max_w=166)
        text(dst, row.lane.upper(), 395, y, 16, "code", DIM, "center")
        released = gp.race.elapsed >= row.reaction
        if manual:
            text(dst, "MANUAL", 665, y, 17, "code", TEAL, "right")
        elif released:
            ink = RED if row.jump else TEAL
            text(dst, f"{row.reaction:+.3f} s", 665, y, 19, "code", ink, "right")
            length = min(83, max(2, round(abs(row.reaction) * 170)))
            left = 484 - min(length, 31) if row.jump else 484
            rule(dst, 453, y, 567, y, LINE)
            pg.draw.rect(dst, ink, (left, y - 5, min(length, 31) if row.jump else length, 10))
            rule(dst, 484, y - 13, 484, y + 13, INK, 2)
        else:
            text(dst, "WAITING", 665, y, 17, "code", DIM, "right")
        text(dst, "—" if manual else f"{row.grip:.1%}", 732, y, 19, "code", DIM, "center")
        spin = f"{row.spin:.0%}" if released else "—"
        text(dst, spin, 831, y, 19, "code", INK, "center")
        sprint = f"{row.time100:.3f} s" if row.time100 is not None else "—"
        text(dst, sprint, 955, y, 19, "code", INK, "center")
        issue = "STALLED" if row.stalled else "BOGGED" if row.bogged else ""
        if row.jump:
            text(dst, "JUMP  +10 s", 1125, y - 9 if issue else y, 17, "code", RED, "center")
        if issue:
            text(dst, issue, 1125, y + 11 if row.jump else y, 17, "code", RED, "center")
        elif not row.jump:
            text(dst, "RELEASED" if released else "GRID", 1125, y, 17, "code", TEAL, "center")
    text(dst, "GRIP", 49, 567, 16, "code", TEAL, spacing=1)
    text(
        dst,
        "100% means neither lane has an advantage. Water and tyre temperature still affect traction.",
        117,
        567,
        16,
        "strong",
        INK,
    )
    pg.draw.rect(dst, DARK, (48, 589, 1184, 92))
    rule(dst, 640, 604, 640, 666, DIM)
    for i, x in enumerate(PANELS):
        plan = gp.launch.rows[i].plan
        text(
            dst,
            f"0{7 + i}   " + ("YOU" if i == gp.human else gp.field[i].short),
            x + 20,
            616,
            21,
            "code",
            GOLD,
            max_w=290,
        )
        style = "MANUAL" if i == gp.human else STYLES[plan.style].upper()
        text(dst, style, x + 554, 616, 19, "code", MINT, "right", spacing=1)
        controls = f"{plan.bite}% BITE"
        if i != gp.human:
            controls = f"{plan.rpm:,} RPM    /    {controls}"
        text(
            dst,
            controls,
            x + 20,
            654,
            20,
            "code",
            WHITE,
        )


def report(w):
    """Render only observed results. Pre-green orders never reveal a reaction."""
    dst = pg.Surface((W, H))
    gp = w.gp
    heading = "STARTING ORDERS" if not gp or gp.countdown else "LAUNCH ANALYSIS"
    phase = "GRID" if not gp else "RESULT" if gp.race.done else "PAUSED"
    drawing_board(dst, f"{phase}    F5", f"RACE START    /    {heading}")
    text(dst, w.name, 48, 115, 38, "title", INK, max_w=390)
    if gp and gp.launch.legacy:
        text(
            dst,
            "This race predates launch telemetry.",
            640,
            386,
            24,
            "strong",
            INK,
            "center",
        )
    elif not gp or gp.countdown:
        _setup(dst, w)
    else:
        _timing(dst, gp)
    return dst
