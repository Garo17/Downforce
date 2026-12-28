"""Drawing-office wind tunnel. One set of rectangles drives drawing and input."""

import pygame as pg

from .draw import (
    DARK,
    DIM,
    GOLD,
    INK,
    LINE,
    RED,
    TEAL,
    WHITE,
    drawing_board,
    rule,
    text,
    toggle,
)
from .garage import button
from .technology import SETTINGS, STAGES, trim
from .tunnel import SPEEDS
from .tunnel_art import draw_section

CYAN = (149, 218, 222)
MINT = (145, 235, 190)
BRASS = (255, 208, 110)
STEEL = (54, 92, 96)
PAGE = 7


def buttons(t):
    back = (51, 687, 189, 44)
    primary = (862, 679, 359, 58)
    if t.view == "sweep":
        return [("bench", back, "ESC  CANCEL"), ("skip", primary, "FINISH SWEEP", "SPACE")]
    if t.view == "log":
        rows = [("bench", back, "ESC  BENCH")]
        start = t.row // PAGE * PAGE
        for i in range(start, min(start + PAGE, len(t.log.runs))):
            rows.append((f"entry-{i}", (51, 213 + (i - start) * 60, 1170, 54), ""))
        if t.row:
            rows.append(("newer", (871, 104, 165, 44), "NEWER   ↑"))
        if t.row + 1 < len(t.log.runs):
            rows.append(("older", (1054, 104, 167, 44), "OLDER   ↓"))
        if t.log.runs:
            rows.append(("open", primary, "OPEN REPORT", "ENTER"))
        return rows
    if t.view == "results":
        rows = [("log", back, "ESC  RUN LOG") if t.from_log else ("bench", back, "ESC  BENCH")]
        rows.append(("plot", (523, 439, 212, 41), "SHOW DRAG   TAB" if t.load_plot else "SHOW LOAD   TAB"))
        if t.failed_save:
            rows.append(("retry", primary, "RETRY SAVE", "ENTER"))
        elif t.usable:
            rows.append(("validate", (579, 687, 263, 44), "VALIDATE ON TRACK   T"))
            rows.append(("use", primary, "USE MODEL B", "ENTER"))
        if t.from_log:
            rows.append(("bench", (1033, 103, 188, 44), "NEW TEST"))
        else:
            rows.append(("log", (1033, 103, 188, 44), "RUN LOG   L"))
    else:
        rows = [("leave-aero" if t.direct else "exit", back, "ESC  BACK")]
        for i in range(2):
            rows.append((f"model-{i}", (51 + 157 * i, 104, 146, 43), f"{i+1}   CAR 0{7+i}"))
        rows.append(("log", (1033, 103, 188, 44), "RUN LOG   L"))
        for i, part in enumerate(("front", "rear")):
            if t.models[t.car].stage >= 2 - i:
                for v, name in enumerate(SETTINGS):
                    rows.append((f"{part}-{v}", (242 + 125 * v, 478 + i * 57, 118, 44), name))
        if t.log.find(t.setup):
            rows.append(("recall", primary, "VIEW REPORT", "ENTER"))
        elif not t.issue:
            rows.append(("start", primary, "RUN SWEEP", "ENTER"))
    rows.extend([("slower", (781, 183, 51, 43), "<"), ("faster", (1146, 183, 51, 43), ">")])
    return rows


def _track(r):
    return r.track.replace("_", " ").upper()


def _facility(r):
    if r.level is None:
        return "EXHIBITION"
    return f"TUNNEL   L{r.level}" if r.level else "RENTED TUNNEL"


def _legend(dst, run, y):
    for x, model, w, col in ((51, "A   REFERENCE", run.reference, DIM), (425, "B   CANDIDATE", run.candidate, TEAL)):
        text(dst, model, x, y, 16, "code", col, spacing=1)
        text(dst, trim(w), x + 310, y, 19, "code", col, "right")
        rule(dst, x, y + 20, x + 310, y + 20)


def _section(t, dst, r, speed):
    draw_section(dst, (51, 166, 684, 250), r.candidate, 7 + r.car, speed, t.elapsed, floor=r.floor)


def _speed(dst, speed):
    pg.draw.rect(dst, DARK, (758, 166, 463, 413))
    text(dst, f"{speed} KM/H", 989, 204, 31, "title", WHITE, "center", spacing=1)
    rule(dst, 781, 243, 1197, 243, STEEL)


def _bench(t, dst):
    r = t.setup
    c = t.c
    text(dst, STAGES[r.reference.stage].upper(), 384, 126, 22, "title", INK, max_w=342)
    text(dst, _track(r), 1009, 126, 16, "code", TEAL, "right", 255, 1)
    _section(t, dst, r, t.speed)
    _legend(dst, r, 444)
    for i, label in enumerate(("B   FRONT   ↑", "B   REAR    ↓")):
        y = 500 + 57 * i
        text(dst, label, 51, y, 17, "code", DIM, spacing=1)
        if r.candidate.stage < 2 - i:
            text(dst, "Not fitted to this design", 242, y, 18, "strong", DIM)
    _speed(dst, t.speed)
    text(dst, "TEST PROGRAMME", 781, 274, 16, "code", MINT, spacing=1)
    text(dst, _facility(r), 1197, 274, 16, "code", BRASS, "right")
    floor = f"{r.floor.height_mm} mm   /   {r.year}" if r.floor else "Plain"
    entries = [
        ("Speed sweep", "100–300 km/h"),
        ("Balance resolution", f"{r.resolution} N"),
        ("Floor at rest", floor),
        ("Test slots left", str(t.log.remaining(c)) if c else "Unlimited"),
        ("Fee per sweep", f"£{r.fee}k" if c else "Free"),
        ("Available", f"£{c.available}k" if c else "Practice"),
    ]
    for i, (title, value) in enumerate(entries):
        y = 319 + 46 * i
        rule(dst, 781, y - 22, 1197, y - 22, STEEL)
        text(dst, title, 781, y, 19, "strong", WHITE)
        text(dst, value, 1197, y, 18, "code", MINT, "right")
    pg.draw.rect(dst, WHITE, (51, 599, 1170, 51))
    seen = t.log.find(r)
    note = ("This test is on file. Reopen it at no charge." if seen else t.issue or
            "Nine speeds, two trims. The setup on the car stays unchanged until you choose a result.")
    text(dst, note, 70, 625, 19, "strong", RED if not seen and t.issue else TEAL, max_w=1130)
    text(dst, "← / →   Preview speed     ↑ / ↓   Cycle front / rear", 260, 710, 16, "code", DIM, max_w=577)


def _balance(dst, run, speed):
    _speed(dst, speed)
    a, b = run.station(speed)
    for x, name, col in ((781, "BALANCE", CYAN), (994, "A", BRASS), (1091, "B", MINT), (1197, "B − A", WHITE)):
        text(dst, name, x, 270, 16, "code", col, "left" if x == 781 else "right")
    for i, (title, attr, digits) in enumerate((
        ("Front N", "front", 0), ("Rear N", "rear", 0), ("Load N", "load", 0),
        ("Drag N", "drag", 0), ("Front %", "bias", 1), ("Load / drag", "efficiency", 2),
    )):
        y = 311 + i * 46
        rule(dst, 781, y - 22, 1197, y - 22, STEEL)
        text(dst, title, 781, y, 18, "strong", WHITE)
        v, w = getattr(a, attr), getattr(b, attr)
        delta = w - v if v is not None and w is not None else None
        for x, val, col in ((994, v, BRASS), (1091, w, MINT), (1197, delta, WHITE)):
            msg = "—" if val is None else f"{val:+.{digits}f}" if x == 1197 else f"{val:.{digits}f}"
            text(dst, msg, x, y, 18, "code", col, "right", 88)


def _sweep(t, dst):
    r = t.setup
    i = t.station
    speed = SPEEDS[i]
    text(dst, "SPEED SWEEP", 51, 125, 35, "title")
    text(dst, f"STATION   {i+1:02} / {len(SPEEDS):02}", 1219, 126, 20, "code", TEAL, "right", spacing=1)
    _section(t, dst, r, speed)
    _balance(dst, r, speed)
    _legend(dst, r, 444)
    for j, v in enumerate(SPEEDS):
        x = 51 + 77 * j
        pg.draw.rect(dst, TEAL if j <= i else LINE, (x, 492, 68, 13))
        text(dst, v, x + 34, 531, 17, "code", TEAL if j <= i else DIM, "center")
        if i == j:
            pg.draw.rect(dst, GOLD, (x, 492, 68, 13))
    text(dst, "ADDED FORCES    /    WINGS AND FLOOR", 51, 615, 17, "code", TEAL, spacing=1)
    text(dst, "Level flow   /   zero yaw", 1220, 615, 17, "code", DIM, "right")
    text(dst, "Cancel before completion to keep your slot.", 260, 710, 16, "code", DIM)


def _plot(dst, run, speed, load):
    pg.draw.rect(dst, DARK, (51, 166, 684, 250))
    text(dst, "DOWNFORCE    N" if load else "ADDED DRAG    N", 71, 192, 16, "code", WHITE, spacing=1)
    for x, title, col in ((461, "A REF", BRASS), (577, "B MODEL", MINT)):
        rule(dst, x, 192, x + 28, 192, col, 3)
        text(dst, title, x + 37, 192, 16, "code", col)
    data = [tuple(s.load if load else s.drag for s in run.station(v)) for v in SPEEDS]
    scale = max(100, ((max(max(pair) for pair in data) + 99) // 100) * 100)
    for j in range(5):
        y = 369 - j * 37
        rule(dst, 121, y, 709, y, STEEL)
        text(dst, scale * j // 4, 109, y, 14, "code", CYAN, "right")
    for j, v in enumerate(SPEEDS):
        x = 124 + 72 * j
        text(dst, v, x, 394, 14, "code", WHITE if v == speed else CYAN, "center")
        rule(dst, x, 216, x, 372, WHITE if v == speed else STEEL)
    for i, col in enumerate((BRASS, MINT)):
        points = [(124 + j * 72, 369 - round(pair[i] * 148 / scale)) for j, pair in enumerate(data)]
        pg.draw.lines(dst, col, False, points, 4 if not i else 2)
        for j, p in enumerate(points):
            pg.draw.circle(dst, col, p, (7 if SPEEDS[j] == speed else 4) - i)


def _advice(run, speed):
    a, b = run.station(speed)
    if run.laps:
        delta = round(run.laps[1] - run.laps[0], 3)
        if not delta:
            return "The lap times match to the millisecond."
        winner = "B" if delta < 0 else "A"
        return f"Model {winner} was {abs(delta):.3f} s quicker on the flying lap at {run.track.replace('_', ' ')}."
    if b.bias is None:
        return "B has no measurable load. Check the loss of grip in fast bends."
    if a.bias is not None and abs(b.bias - a.bias) >= 5:
        direction = "forward" if b.bias > a.bias else "rearward"
        risk = "oversteer on entry" if b.bias > a.bias else "understeer in fast bends"
        return f"B shifts the balance {direction} at {speed} km/h. Check for {risk}."
    if a.load == b.load and a.drag == b.drag:
        return "The readings match at this speed. Try a higher speed or validate on track."
    return f"At {speed} km/h model B changes load by {b.load-a.load:+d} N and drag by {b.drag-a.drag:+d} N."


def _results(t, dst):
    r = t.result
    text(dst, "TUNNEL REPORT", 51, 124, 35, "title")
    text(dst, f"{r.year}   /   CAR 0{7+r.car}   /   {_track(r)}", 1008, 125, 16, "code", TEAL, "right", 589, 1)
    _plot(dst, r, t.speed, t.load_plot)
    _balance(dst, r, t.speed)
    text(dst, f"A   {trim(r.reference)}", 52, 459, 24, "title", DIM)
    text(dst, f"B   {trim(r.candidate)}", 263, 459, 24, "title", TEAL)
    rule(dst, 51, 493, 735, 493)
    text(dst, "TRACK VALIDATION", 52, 519, 15, "code", DIM, spacing=1)
    if r.laps:
        a, b = r.laps
        detail = f"A   {a:.3f} s      B   {b:.3f} s      B − A   {b-a:+.3f} s"
    else:
        detail = "No flying laps recorded."
    text(dst, detail, 52, 555, 19, "code", INK, max_w=680)
    pg.draw.rect(dst, WHITE, (51, 599, 1170, 51))
    note = (_advice(r, t.speed)
            if t.usable else "Archived test. The car or session has changed.")
    if t.failed_save:
        note = "Test held in memory. Retry the save before leaving."
    text(dst, note, 70, 624, 18, "strong", RED if t.failed_save else INK, max_w=907)
    text(dst, f"RESOLUTION   {r.resolution} N", 1198, 624, 16, "code", TEAL, "right")
    text(dst, "← / →   Inspect speed", 262, 710, 16, "code", DIM)


def _log(t, dst):
    text(dst, "RUN LOG", 51, 125, 36, "title")
    text(dst, f"{len(t.log.runs):02}   /   STORED TESTS", 246, 124, 17, "code", TEAL)
    for x, title in ((72, "SESSION"), (253, "CAR"), (333, "CIRCUIT"), (609, "A REF"),
                     (751, "B MODEL"), (893, "BALANCE"), (1050, "LAP B − A")):
        text(dst, title, x, 187, 16, "code", DIM, spacing=1)
    if not t.log.runs:
        text(dst, "Complete a speed sweep to record your first comparison.", 51, 269, 23, "strong", TEAL)
    text(dst, "↑ / ↓   Browse     Enter   View results", 269, 709, 16, "code", DIM)


def _entry(t, dst, index, rect, hover):
    active = index == t.row
    pg.draw.rect(dst, TEAL if active else LINE if hover else WHITE, rect)
    r = t.log.runs[-1-index]
    ink = WHITE if active else INK
    delta = f"{r.laps[1]-r.laps[0]:+.3f} s" if r.laps else "—"
    for x, title in ((72, f"{r.year}   R{r.round_no:02}"), (253, f"0{7+r.car}"), (333, _track(r)),
                     (609, trim(r.reference)), (751, trim(r.candidate)), (893, f"{r.resolution} N"),
                     (1050, delta)):
        text(dst, title, x, rect.centery, 18, "code", ink, max_w=249 if x == 333 else 160)


def draw(t, dst, mouse):
    sheet = _facility(t.result if t.view == "results" else t.setup) if t.view != "log" else "TEST ARCHIVE"
    drawing_board(dst, sheet, "AERODYNAMICS    /    WIND TUNNEL")
    {"bench": _bench, "results": _results, "log": _log, "sweep": _sweep}[t.view](t, dst)
    rule(dst, 23, 668, 1257, 668, INK)
    model = t.models[t.car]
    chosen = {f"model-{t.car}", f"front-{model.front}", f"rear-{model.rear}"}
    pointer = False
    for cmd, box, caption, *side in t.buttons():
        rect = pg.Rect(box)
        over = rect.collidepoint(mouse)
        pointer |= over
        if cmd.startswith("entry-"):
            _entry(t, dst, int(cmd.split("-")[1]), rect, over)
        elif cmd.startswith(("model-", "front-", "rear-")):
            toggle(dst, rect, caption, over, cmd in chosen)
        else:
            button(dst, rect, caption, over, bool(side), *side)
    return pointer
