"""Aerodynamics department. Engineering drawings, wing settings and matched test reports."""

from math import exp

import pygame as pg

from . import __version__
from .car_art import draw_car
from .draw import (
    DARK,
    DIM,
    INK,
    LINE,
    PAPER,
    RED,
    TEAL,
    WHITE,
    drawing_board,
    lap_time,
    rule,
    text,
    toggle,
)
from .garage import button
from .identity import current
from .technology import BUILD_ROUNDS, SETTINGS, STAGES, low_rule, standard, trim

BLUE = (24, 66, 88)
GRID = (37, 82, 101)
CYAN = (148, 226, 232)
BRASS = (255, 206, 109)
MINT = (155, 238, 200)
TESTS = (0, 6, 5)
TITLES = ("BARE CAR", "HIGH REAR WING", "FRONT & REAR", "LOW MOUNTS")


def buttons(a):
    if a.page in ("running", "report") and a.trial.reference is not None:
        if a.page == "running":
            return [("back-tunnel", (51, 687, 224, 44), "CANCEL TEST  ESC")]
        return [
            ("back-tunnel", (51, 687, 230, 44), "ESC  TEST RESULTS"),
            ("back-tunnel", (891, 679, 330, 58), "WIND TUNNEL", "ENTER"),
        ]
    if a.page == "running":
        return [("cancel-trial", (51, 687, 224, 44), "CANCEL TEST  ESC")]
    if a.page == "report":
        return [
            ("back-setup", (51, 687, 230, 44), "ESC  WING SETUP"),
            ("back-setup", (891, 679, 330, 58), "TUNE AGAIN", "ENTER"),
        ]
    items = [("leave-aero", (51, 687, 168, 44), "ESC  BACK")]
    c = a.career
    if a.page == "research":
        items.append(("tunnel", (530, 481, 223, 35), "WIND TUNNEL   N"))
        blocked = a.blocked
        if c.aero.stage and not blocked:
            items.append(("back-setup", (236, 687, 224, 44), "WING SETUP"))
        if not blocked:
            items.extend(
                [("basic", (802, 341, 192, 47), "WORKSHOP"), ("rig", (1002, 341, 197, 47), "TEST RIG")]
            )
            if c.available >= c.aero.price(c, a.project):
                items.append(("fund", (854, 679, 367, 58), "APPROVE BUILD", "ENTER"))
        elif c.aero.stage:
            items.append(("back-setup", (854, 679, 367, 58), "WING SETUP", "ENTER"))
        return items
    items.append(("inspect", (596, 98, 158, 48), "INSPECT  J"))
    if c:
        items.append(("research", (51, 98, 178, 48), "RESEARCH   R"))
    else:
        for j, label in enumerate(("1968   REAR", "1968   PAIR", "1969   LOW")):
            items.append((f"spec-{j + 1}", (51 + j * 179, 98, 170, 48), label))
    for i, w in enumerate(a.pair):
        items.append((f"car-{i}", (775 + 227 * i, 98, 219, 48), f"0{7 + i}   /   {trim(w)}"))
    for i, v in enumerate((100, 150, 200, 250)):
        items.append((f"speed-{v}", (365 + i * 94, 501, 85, 37), str(v)))
    if a.editable:
        for j, k in enumerate(("front", "rear")):
            if not j and a.wing.stage < 2:
                continue
            for i, t in enumerate(SETTINGS):
                items.append((f"{k}-{i}", (775 + i * 113, 253 + 88 * j, 106, 41), t))
        items.extend(
            [
                ("bare", (775, 405, 183, 39), "REMOVE WINGS"),
                ("copy", (968, 405, 253, 39), f"COPY TO CAR 0{8 - a.car}"),
            ]
        )
    items.extend(
        [("previous-track", (775, 504, 46, 41), "<"), ("next-track", (1175, 504, 46, 41), ">")]
    )
    for i, k in enumerate(TESTS):
        name = a.circuits[k].replace("_", " ").upper()
        items.append((f"circuit-{k}", (775 + 151 * i, 559, 144, 34), name))
    items.append(("tunnel", (775, 604, 217, 48), "WIND TUNNEL   N"))
    if a.wing.fitted:
        items.append(("test", (1003, 604, 218, 48), "LAP TEST   T"))
    if not c:
        items.append(("aero-race", (862, 679, 359, 58), "RACE THIS SETUP", "ENTER"))
        items.append(("race-3d", (635, 686, 216, 45), "3D GRAND PRIX   3"))
    elif a.editable:
        items.append(("fit", (862, 679, 359, 58), "APPLY BOTH", "ENTER"))
    return items


def _controls(a, dst, mouse):
    pointer = False
    chosen = {
        f"car-{a.car}",
        f"front-{a.wing.front}",
        f"rear-{a.wing.rear}",
        f"speed-{a.speed}",
        f"circuit-{a.circuits.index(a.track)}",
        f"spec-{a.phase}",
        "rig" if a.project == "aero-rig" else "basic",
    }
    for cmd, box, label, *side in buttons(a):
        rect = pg.Rect(box)
        over = rect.collidepoint(mouse)
        pointer |= over
        if cmd.startswith(("car-", "spec-", "front-", "rear-", "circuit-", "speed-")) or cmd in (
            "basic",
            "rig",
        ):
            toggle(dst, rect, label, over, cmd in chosen)
        elif cmd == "test":
            pg.draw.rect(dst, INK if over else TEAL, rect)
            text(dst, label, *rect.center, 18, "code", WHITE, "center", spacing=1)
        else:
            button(dst, rect, label, over, bool(side), *side)
    return pointer


def _plan(dst, wing, number, x, y, w, h, ppm, heading):
    pg.draw.rect(dst, BLUE, (x, y, w, h))
    cx = x + w // 2 - 25
    cy = y + h // 2 + 14
    for xx in range(x + 16, x + w, 23):
        rule(dst, xx, y, xx, y + h - 1, GRID)
    for yy in range(y + 18, y + h, 23):
        rule(dst, x, yy, x + w - 1, yy, GRID)
    # Schematic airflow. Numerical loads below come directly from the simulation.
    for j in range(-5, 6):
        if not j:
            continue
        pts = []
        for xx in range(x + 5, x + w - 2, 4):
            pos = (xx - cx) / ppm
            radius = abs(j) * 0.186 + (0.91 - abs(j) * 0.084) * exp(-(((pos - 0.12) / 2.7) ** 4))
            yy = cy + (1 if j > 0 else -1) * ppm * radius
            pts.append((xx, int(yy)))
        pg.draw.aalines(dst, (61, 127, 147), False, pts)
        if abs(j) % 2:
            u, v = pts[6]
            pg.draw.lines(dst, CYAN, False, [(u + 7, v - 3), (u, v), (u + 7, v + 3)], 2)
    text(dst, heading, x + 20, y + 25, 16, "code", BRASS, spacing=2)
    text(dst, "AIRFLOW   <<", x + w - 20, y + 25, 14, "code", CYAN, "right", spacing=1)
    draw_car(dst, (cx, cy), ppm, 0, number=number, wing=wing)
    for front, side in ((True, 1), (False, -1)):
        angle = wing.front if front else wing.rear
        axle = round(cx + ppm * (1.98 if front else -1.55))
        ty = cy + round(ppm * 0.78)
        end = x + w - 16 if front else x + 16
        ly = y + h - 23
        col = BRASS if angle else CYAN
        label = ("F" if front else "R") + str(angle)
        pg.draw.circle(dst, col, (axle, ty), 4)
        pg.draw.lines(dst, col, False, [(axle, ty), (axle + side * 22, ly), (end - side * 40, ly)], 1)
        text(dst, label, end, ly, 18, "code", col, "right" if front else "left")


def _advice(w, speed):
    f, r = w.front_force(speed), w.rear_force(speed)
    if not w.fitted:
        return "Bare car. No added load or drag."
    if f / (f + r) < 0.24:
        return "Rear bias. Watch for understeer in fast bends."
    if f / (f + r) > 0.50:
        return "Front bias. Watch for oversteer on entry."
    if w.drag(speed) > (f + r) * 0.48:
        return "Heavy drag. Try less angle on long straights."
    return "Balanced load. Compare the lap against the bare car."


def _setup(a, dst):
    c = a.career
    wing = a.wing
    if c:
        text(dst, STAGES[wing.stage].upper(), 254, 121, 23, "title", TEAL, max_w=276)
    text(dst, a.driver.name.upper(), 752, 122, 17, "code", DIM, "right", 199, 1)
    _plan(dst, wing, 7 + a.car, 51, 163, 702, 319, 100, "TYPE    /    " + TITLES[wing.stage])
    text(dst, "REFERENCE SPEED   KM/H", 51, 520, 16, "code", DIM, spacing=1)
    speed = a.speed / 3.6
    f, r = wing.front_force(speed), wing.rear_force(speed)
    rule(dst, 51, 553, 753, 553, INK)
    for i, (label, num) in enumerate(
        (("FRONT", f), ("REAR", r), ("DOWNFORCE", f + r), ("ADDED DRAG", wing.drag(speed)))
    ):
        x = 52 + i * 177
        col = RED if i == 3 else TEAL if i == 2 else INK
        text(dst, label, x, 580, 15, "code", DIM, spacing=1)
        text(dst, f"{num:.0f} N", x, 624, 32, "title", col)
    text(dst, "WING ANGLES", 775, 184, 31, "title")
    text(dst, f"CAR   0{7 + a.car}", 1220, 184, 17, "code", TEAL, "right", spacing=1)
    for j, label in enumerate(("FRONT", "REAR")):
        y = 231 + j * 88
        text(dst, label, 775, y, 16, "code", DIM, spacing=1)
        if j == 0 and wing.stage < 2:
            text(dst, "Front winglets require a new design.", 775, y + 45, 18, "strong", RED)
        elif not a.editable:
            angle = wing.rear if j else wing.front
            text(dst, SETTINGS[angle] + "   /   LOCKED", 775, y + 45, 20, "code", TEAL)
    if not a.editable:
        text(dst, "The registered configuration is locked.", 775, 425, 17, "strong", RED)
    rule(dst, 775, 460, 1220, 460)
    text(dst, "TEST CIRCUIT", 775, 483, 16, "code", DIM, spacing=1)
    text(dst, a.track.replace("_", " ").upper(), 998, 525, 26, "title", align="center", max_w=321)
    if not wing.fitted:
        text(dst, "Fit wings for lap test", 1112, 627, 17, "strong", TEAL, "center", 205)
    text(
        dst,
        a.message or _advice(wing, speed),
        237,
        710,
        16,
        "code",
        TEAL if a.message else DIM,
        max_w=380 if not c else 601,
    )


def _research(a, dst):
    c = a.career
    model = c.aero
    n = len(c.season.records)
    target = model.target(c)
    low = low_rule(c.year, n)
    refine = model.stage == target and target > 0
    for i, (date, name, active) in enumerate(
        (
            ("1967", "BARE CHASSIS", c.year == 1967),
            ("1968", "INVERTED WINGS", target and not low),
            ("1969   R03", "LOW MOUNTS", low),
        )
    ):
        x = 51 + 395 * i
        pg.draw.rect(dst, TEAL if active else PAPER, (x, 99, 380, 49))
        if not active:
            pg.draw.rect(dst, LINE, (x, 99, 380, 49), 1)
        text(dst, date, x + 15, 124, 16, "code", BRASS if active else DIM)
        text(dst, name, x + 362, 124, 17, "code", WHITE if active else INK, "right", spacing=1)
    preview = standard(target) if not refine else a.wing
    _plan(dst, preview, 7, 51, 167, 703, 302, 91, "PROPOSAL   /   " + TITLES[target])
    text(dst, "PADDOCK REPORT", 52, 504, 22, "title")
    for i, w in enumerate(model.wings[::2]):
        y = 542 + i * 42
        rule(dst, 52, y - 20, 754, y - 20)
        text(dst, c.teams[i], 57, y, 18, "strong", current().colours[i], max_w=180)
        text(dst, TITLES[w.stage], 266, y, 16, "code", INK)
        for j in range(2):
            text(
                dst,
                f"{7 + i * 2 + j:02}  {trim(model.wings[i * 2 + j])}",
                500 + 126 * j,
                y,
                15,
                "code",
                DIM,
            )
    text(dst, "DRAWING OFFICE", 786, 185, 16, "code", RED, spacing=2)
    text(
        dst,
        "WING REFINEMENT"
        if refine
        else ("WINGLESS FORMULA", "HIGH REAR WING", "FRONT WINGLETS", "LOW WINGS")[target],
        785,
        230,
        37,
        "title",
        max_w=432,
    )
    lines = (
        ("Improve the existing profile to produce", "more load with less drag.")
        if refine
        else (
            ("Your car relies on mechanical grip.", "New proposals arrive in winter 1968."),
            ("Invert a wing to load the rear tyres.", "More grip at speed costs straight-line pace."),
            ("Add a pair of foils at the nose to bring", "the load forward and sharpen turn-in."),
            ("The height limit rules out tall pylons.", "Fit low wings directly to the body."),
        )[target]
    )
    for j, line in enumerate(lines):
        text(dst, line, 786, 278 + j * 28, 18, "strong", DIM, max_w=430)
    blocked = a.blocked
    if not blocked:
        rig = a.project == "aero-rig"
        text(
            dst,
            "Extra testing reduces design uncertainty."
            if rig
            else "Less expensive. Efficiency can vary widely.",
            787,
            411,
            17,
            "strong",
            TEAL,
            max_w=434,
        )
        office = c.technical
        rule(dst, 786, 436, 1221, 436)
        text(dst, "Staff contribution", 786, 456, 18, "strong")
        text(dst, f"Up to +{office.aero_bonus} quality", 1214, 456, 19, "code", TEAL, "right")
        text(
            dst,
            f"Designer {office.designer.name}   /   Director {office.director.name}",
            786,
            481,
            15,
            "code",
            DIM,
            max_w=428,
        )
        tunnel_bonus = c.factory.wing_bonus
        if tunnel_bonus:
            text(dst, "Wind tunnel contribution", 786, 503, 18, "strong")
            text(dst, f"Up to +{tunnel_bonus} quality", 1214, 503, 19, "code", TEAL, "right")
        price = model.price(c, a.project)
        rounds = c.project_rounds("aero", BUILD_ROUNDS)
        for i, (label, value) in enumerate(
            [
                ("Available", f"£{c.available}k"),
                ("Cost for both cars", f"£{price}k"),
                ("Delivery", f"Round {n + rounds + 1:02}" if rounds else "This winter"),
            ]
        ):
            y = (538 if tunnel_bonus else 524) + 39 * i
            rule(dst, 786, y - 20, 1221, y - 20)
            text(dst, label, 786, y, 18, "strong")
            text(dst, value, 1214, y, 19, "code", TEAL, "right")
        if c.available < price:
            text(
                dst,
                "Insufficient funds after driver reserves.",
                785,
                652 if tunnel_bonus else 640,
                17,
                "strong",
                RED,
            )
    else:
        rule(dst, 785, 347, 1220, 347)
        text(dst, "WORKS NOTE", 785, 389, 17, "code", TEAL, spacing=1)
        text(dst, blocked, 785, 433, 18, "strong", INK, max_w=433)
        due = c.due_round("aero")
        if due is not None:
            text(dst, f"Wing order due R{due:02}", 785, 485, 17, "code", DIM)
    if model.first:
        y, r, i = model.first
        note = f"First wing   /   {c.teams[i]}   /   {y} R{r:02}"
    elif target:
        note = "No wing has raced yet."
    else:
        note = "The 1967 grid is wingless."
    text(
        dst,
        a.message or note,
        479 if model.stage else 243,
        709,
        16,
        "code",
        TEAL,
        max_w=350 if model.stage else 580,
    )


def _running(a, dst):
    t = a.trial
    compare = t.reference is not None
    _plan(
        dst,
        t.wing if t.bare else t.reference if compare else standard(0),
        7 + a.car,
        51,
        118,
        1170,
        318,
        104,
        ("TRACK VALIDATION" if compare else "CONTROLLED TEST")
        + "    /    " + t.track_name.replace("_", " ").upper(),
    )
    text(dst, t.status.upper(), 54, 499, 40, "title", INK)
    text(dst, f"{t.progress:.0%}", 1221, 499, 36, "title", TEAL, "right")
    pg.draw.rect(dst, LINE, (52, 546, 1168, 17))
    pg.draw.rect(dst, TEAL, (52, 546, round(1168 * t.progress), 17))
    if compare:
        text(dst, f"A  REFERENCE  /  {trim(t.reference)}", 53, 597, 17, "code", INK)
        text(dst, f"B  CANDIDATE  /  {trim(t.wing)}", 1221, 597, 17, "code", INK, "right")
    text(
        dst,
        "Same driver, chassis, floor, tyres and fuel. Each run includes an out lap and one flying lap."
        if compare
        else "Same driver, car, tyres and fuel. Each run includes a warm-up and one flying lap.",
        53,
        634 if compare else 610,
        18,
        "strong",
        DIM,
    )
    text(
        dst,
        "MEASURED LAPS    /    DRY    /    SOFT    /    4 FUEL",
        1221,
        710,
        16,
        "code",
        DIM,
        "right",
    )


def _plot(dst, x, y, w, h, measurements, *, compare=False):
    floor = min(min(m.trace) for m in measurements) // 20 * 20
    ceil = (max(max(m.trace) for m in measurements) // 20 + 1) * 20
    pg.draw.rect(dst, DARK, (x, y, w, h))
    text(dst, "SPEED   /   KM/H", x + 19, y + 26, 16, "code", CYAN, spacing=1)
    labels = ("A REF", "B CAND") if compare else ("BARE", "WING")
    for i, (label, col) in enumerate(zip(labels, (BRASS, MINT))):
        xx = x + w - 257 + 123 * i
        rule(dst, xx, y + 26, xx + 30, y + 26, col, 3)
        text(dst, label, xx + 40, y + 26, 15, "code", col)
    for i in range(5):
        yy = y + 64 + i * (h - 106) // 4
        rule(dst, x + 63, yy, x + w - 20, yy, (51, 91, 93))
        text(dst, str(round(ceil - i * (ceil - floor) / 4)), x + 50, yy, 14, "code", WHITE, "right")
    for i, reading in enumerate(measurements):
        coords = [
            (
                x + 63 + j * (w - 83) / (len(reading.trace) - 1),
                y + 64 + (ceil - v) * (h - 106) / (ceil - floor),
            )
            for j, v in enumerate(reading.trace)
        ]
        col = BRASS if i == 0 else MINT
        pg.draw.lines(dst, col, False, coords, 3 if not i else 2)
        pg.draw.aalines(dst, col, False, coords)
    text(dst, "START", x + 62, y + h - 17, 13, "code", CYAN)
    text(dst, "LAP DISTANCE", x + w // 2, y + h - 17, 13, "code", CYAN, "center")
    text(dst, "FINISH", x + w - 18, y + h - 17, 13, "code", CYAN, "right")
    if compare and measurements[0].trace == measurements[1].trace:
        text(dst, "TRACES COINCIDE", x + w // 2, y + 45, 13, "code", CYAN, "center")


def _report(a, dst):
    t = a.trial
    bare, fitted = t.bare, t.fitted
    difference = fitted.lap - bare.lap
    compare = t.reference is not None
    circuit = t.track_name.replace("_", " ").upper()
    text(
        dst,
        circuit + ("   /   TRACK VALIDATION" if compare else "   /   TEST REPORT"),
        51,
        129,
        38,
        "title",
        INK,
        max_w=630,
    )
    if compare:
        floor = f"FLOOR   {t.floor.height_mm} MM" if t.floor and t.floor.active else "NO FLOOR TUNNELS"
        text(dst, f"{t.driver.name.upper()}    /    {floor}", 1221, 131, 17, "code", TEAL, "right", 526)
        pg.draw.rect(dst, DARK, (51, 177, 1170, 125))
        for x, label, wing, result, col in (
            (76, "A REFERENCE", t.reference, bare, BRASS),
            (406, "B CANDIDATE", t.wing, fitted, MINT),
        ):
            text(dst, f"{label}  /  {trim(wing)}", x, 204, 15, "code", col, spacing=1)
            text(dst, lap_time(result.lap), x - 2, 247, 41, "title", WHITE)
            text(dst, f"{TITLES[wing.stage]}  /  QUALITY {wing.quality}", x, 281, 13, "code", col)
        # Use the same millisecond rounding as the two displayed lap times.
        delta_ms = int(fitted.lap * 1000 + 0.5) - int(bare.lap * 1000 + 0.5)
        verdict = "B FASTER" if delta_ms < 0 else "A FASTER" if delta_ms else "TIED AT 0.001 S"
        text(dst, f"{abs(delta_ms) / 1000:.3f} s", 1192, 222, 46, "title", WHITE, "right")
        text(dst, verdict, 1192, 271, 18, "code", BRASS, "right", spacing=2)
        draw_car(dst, (794, 239), 51, 0, number=a.car + 7, wing=t.wing)
        columns = ("MEASURE", "A REF", "B CAND", "B − A")
    else:
        text(
            dst,
            f"{t.driver.name.upper()}    /    {TITLES[t.wing.stage]}    /    {trim(t.wing)}",
            1221,
            131,
            17,
            "code",
            TEAL,
            "right",
            526,
        )
        pg.draw.rect(dst, TEAL if difference < 0 else RED, (51, 177, 1170, 125))
        text(dst, "LAP TIME WITH WINGS", 76, 205, 15, "code", BRASS, spacing=1)
        text(dst, lap_time(fitted.lap), 74, 259, 47, "title", WHITE)
        text(dst, "BARE CAR", 370, 206, 15, "code", WHITE, spacing=1)
        text(dst, lap_time(bare.lap), 368, 258, 35, "title", WHITE)
        text(dst, f"{abs(difference):.3f} s", 1192, 222, 46, "title", WHITE, "right")
        text(
            dst, "FASTER" if difference < 0 else "SLOWER", 1192, 271, 18, "code", BRASS, "right", spacing=2
        )
        draw_car(dst, (740, 239), 51, 0, number=a.car + 7, wing=t.wing)
        columns = ("MEASURE", "BARE", "WING", "CHANGE")
    _plot(dst, 51, 324, 589, 267, (bare, fitted), compare=compare)
    for x, label in zip((662, 916, 1056, 1219), columns):
        text(dst, label, x, 345, 16, "code", DIM, "left" if x == 662 else "right", spacing=1)
    for i, (label, v1, v2) in enumerate(
        [
            *((f"Sector {j + 1}  s", bare.sectors[j], fitted.sectors[j]) for j in range(3)),
            ("Peak km/h", bare.top, fitted.top),
            ("Bends km/h", bare.corner, fitted.corner),
        ]
    ):
        cy = 387 + i * 45
        rule(dst, 661, cy - 23, 1221, cy - 23)
        text(dst, label, 662, cy, 18, "strong")
        better = v2 < v1 if i < 3 else v2 > v1
        decimals = 3 if i < 3 else 2
        text(dst, f"{v1:.{decimals}f}", 916, cy, 18, "code", DIM, "right")
        text(dst, f"{v2:.{decimals}f}", 1056, cy, 18, "code", INK, "right")
        delta = v2 - v1
        colour = TEAL if better else RED
        if compare and not round(delta, decimals):
            delta, colour = 0.0, DIM
        elif compare and i >= 3:
            colour = INK
        text(dst, f"{delta:+.{decimals}f}", 1219, cy, 18, "code", colour, "right")
    rule(dst, 661, 590, 1221, 590, INK)
    remark = (
        "Try a lower angle to recover speed on the straights."
        if difference >= 0
        else "The cornering gain outweighs the speed lost on the straights."
        if fitted.top < bare.top and fitted.corner > bare.corner
        else "The fitted car set the faster lap on this circuit."
    )
    if not compare:
        text(dst, remark, 52, 631, 20, "strong", TEAL if difference < 0 else RED, max_w=1150)
    text(
        dst,
        "DRY   /   SOFT   /   85 C   /   4 FUEL   /   NO TRAFFIC",
        300,
        709,
        16,
        "code",
        DIM,
        max_w=561,
    )


def draw(a, dst, mouse):
    label = {
        "setup": "WING SETUP",
        "running": "TEST SESSION",
        "report": "TELEMETRY",
        "research": "TECHNOLOGY",
    }[a.page]
    drawing_board(
        dst, "CAREER   /   GP1" if a.career else f"GP1   /   v{__version__}", "AERODYNAMICS    /    " + label
    )
    {"setup": _setup, "running": _running, "report": _report, "research": _research}[a.page](a, dst)
    rule(dst, 23, 668, 1257, 668, INK)
    return _controls(a, dst, mouse)
