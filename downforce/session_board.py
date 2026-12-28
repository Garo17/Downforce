"""Team run cards and the live timing stand for free practice and qualifying."""

import pygame as pg

from . import pressure_trim, tread_desk
from .car_art import draw_car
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
    flag,
    lap_time,
    paper,
    rule,
    text,
    toggle,
)
from .engine_specs import SHIFT_FRACTION_1989, dashboard_revs, is_1989
from .garage import button
from .grand_prix import PACE
from .identity import current
from .pressure import cold_psi, setup_name
from .stint import PRESSURE, TYRES
from .strategy_sheet import HINTS, badge
from .sun_board import clock

MINT = (139, 235, 189)
SILVER = (188, 204, 189)
HAIRLINE = (64, 89, 84)
SETS = (TYRES, PRESSURE, PACE)
LEFT = (51, 647)
ROW_Y = (299, 339, 426)
TRIM_Y = 379
RELEASE_Y = 561


def briefing(w):
    dst = pg.Surface((W, H))
    q = w.is_q
    drawing_board(dst, w.desk.name, "SESSION PLAN")
    text(dst, "QUALIFYING" if q else "FREE PRACTICE", 51, 133, 52, "title", max_w=317)
    climate = w.desk.climate_preview(q, w.weather)
    rule(dst, 388, 103, 388, 155, LINE)
    text(dst, f"{clock(climate.hour)} LOCAL", 405, 110, 15, "code", DIM, spacing=1)
    for y, label, value in ((129, "AIR", climate.ambient), (148, "TRACK", climate.road)):
        text(dst, label, 405, y, 16, "code", TEAL)
        text(dst, f"{value:.1f}°C", 530, y, 16, "code", INK, "right")
    text(
        dst,
        "SESSION WEATHER" if q else f"RUN {w.attempt + 1:02}   /   WEATHER",
        52,
        180,
        16,
        "code",
        TEAL,
        spacing=2,
    )
    steps = ("01    PRACTICE", "02    QUALIFYING", "03    GRAND PRIX")
    for n, label in enumerate(steps):
        x = 566 + 219 * n
        col = RED if n == int(q) else DIM
        rule(dst, x, 154, x + 210, 154, col, 5 if n == int(q) else 1)
        text(dst, label, x + 105, 130, 17, "code", col, "center", 209, 1)
    text(dst, w.surface.summary().upper(), 788, 180, 16, "code", TEAL, "center", 202)
    paint = current().colours[0]
    check = tuple(c + (255 - c) // 11 for c in paint)
    for i, x in enumerate(LEFT):
        pg.draw.rect(dst, paint, (x, 206, 575, 86))
        for j in range(4):
            for k in range(j % 2, 13, 2):
                pg.draw.rect(dst, check, (x + 553 - k * 21, 207 + j * 21, 21, 21))
        text(dst, f"0{7 + i}", x + 18, 249, 52, "title", WHITE)
        rule(dst, x + 89, 221, x + 89, 277, (87, 140, 119))
        text(dst, current().field[i].name.upper(), x + 108, 239, 30, "title", WHITE, max_w=254)
        text(dst, f"TRACK KNOWLEDGE  {min(3, w.learned[i])}/3", x + 108, 271, 15, "code", MINT)
        tune = w.desk.suspension[i] if w.desk.suspension else None
        if tune:
            text(dst, f"F {tune.front.height} / R {tune.rear.height} mm", x + 467, 249, 18, "code", WHITE, "center")
        else:
            draw_car(dst, (x + 457, 249), 39, 0, number=i + 7)
        for y, title in zip(ROW_Y, ("", "PSI PRESET", "PACE")):
            text(dst, title, x, y + 17, 17, "code", DIM, spacing=1)
        text(dst, "COLD PSI", x, TRIM_Y + 10, 17, "code", DIM, spacing=1)
        text(dst, f"CAR 0{i + 7}   [{i + 7}]", x, TRIM_Y + 30, 14, "code", TEAL)
        rule(dst, x, 470, x + 575, 470, INK)
        text(dst, "PRACTICE BEST", x, 490, 14, "code", DIM, spacing=1)
        text(dst, lap_time(w.best[i]), x, 519, 22, "code", TEAL)
        if w.best_setup[i]:
            tyre, pressure = w.best_setup[i]
            badge(dst, (x + 175, 506), tyre)
            text(dst, TYRES[tyre].upper(), x + 201, 492, 16, "code")
            text(dst, setup_name(pressure).upper() + " PRESSURE", x + 201, 518, 14, "code", DIM)
        else:
            text(dst, "No time recorded", x + 171, 509, 19, "strong", DIM)
    rule(dst, 51, 545, 1221, 545, INK)
    if q:
        for key, x in zip("JK", LEFT):
            text(dst, f"RELEASE [{key}]", x, RELEASE_Y + 18, 17, "code", DIM, spacing=1)
    else:
        text(dst, "FLYING LAPS", 51, 594, 17, "code", DIM, spacing=1)
        text(dst, "CONTROL", 648, 594, 17, "code", DIM, spacing=1)
    rule(dst, 51, 650, 1221, 650, LINE)
    return dst


def brief_buttons(w):
    result = [
        ("stock", (543, 30, 126, 38), "ENGINES F8"),
        ("lubrication", (677, 30, 83, 38), "OIL F7"),
        ("thermal", (768, 30, 122, 38), "COOLING F6"),
        ("session-dry", (292, 162, 108, 35), "DRY"),
        ("session-rain", (406, 162, 108, 35), "RAIN"),
        ("store", (527, 162, 149, 35), "TYRE STORE  I"),
        ("back-entry", (51, 673, 175, 49), "ESC  WEEKEND"),
        ("launch", (880, 666, 342, 63), "START SESSION", "ENTER"),
    ]
    if not w.desk.season or not w.desk.season.suspension_locked:
        result.append(("suspension", (900, 162, 99, 36), "SUSP. S"))
        result.append(("brake-setup", (1006, 162, 106, 36), "BRAKES F2"))
        result.append(("gear-setup", (1119, 162, 102, 36), "GEARS F3"))
    if not w.is_q:
        result.extend(
            (f"laps-{laps}", (188 + j * 111, 570, 105, 47), str(laps))
            for j, laps in enumerate((1, 3, 5, 10))
        )
        for j, who in enumerate(("team", "0", "1")):
            result.append(
                (
                    f"drive-{who}",
                    (749 + j * 160, 570, 153, 47),
                    ("MANAGE BOTH", "DRIVE 07", "DRIVE 08")[j],
                )
            )
    for i, x in enumerate(LEFT):
        selection = w.picks[i]
        chosen = w.allocation.choose(
            i, w.settings[i][0], "qualifying" if w.is_q else "practice",
            code=selection, laps=4 if w.is_q else w.laps + 1,
        )
        label = (selection or f"AUTO {chosen.code}") if chosen else "NO SET"
        result.append((f"store-{i}", (x, ROW_Y[0], 125, 35), label))
        for k, values in enumerate(SETS):
            if k == 2 and not w.is_q and w.human == i:
                continue
            width = 447 // len(values)
            for j, v in enumerate(values):
                result.append(
                    (f"set-{i}-{k}-{j}", (x + 132 + width * j, ROW_Y[k], width - 5, 35), v.upper())
                )
        result.extend(pressure_trim.buttons(x + 132, TRIM_Y, i))
        if w.is_q:
            for j, label in enumerate(("EARLY", "NORMAL", "LATE")):
                result.append((f"release-{i}-{j}", (x + 132 + j * 149, RELEASE_Y, 144, 36), label))
        if w.best_setup[i]:
            result.append((f"use-{i}", (x + 398, 483, 177, 46), "USE BEST TYRES"))
    return result


def setup(w, dst, mouse):
    pointer = False
    tip = ""
    missing = []
    for cmd, box, label, *side in w.buttons():
        r = pg.Rect(box)
        over = r.collidepoint(mouse)
        pointer |= over
        if cmd.startswith("store-"):
            if label == "NO SET":
                missing.append("0" + str(7 + int(cmd[-1])))
                pg.draw.rect(dst, RED, r)
                text(dst, label, *r.center, 16, "code", WHITE, "center")
            else:
                toggle(dst, r, label, over, bool(w.picks[int(cmd[-1])]))
            if over:
                tip = "Inspect the selected set or choose another from this driver's store."
            continue
        if cmd.startswith("psi-"):
            _, driver, wheel, _ = cmd.split("-")
            i, k = int(driver), int(wheel)
            focused = (i, k) == (w.trim_driver, w.trim_wheel)
            pressure_trim.draw(dst, r, label, over, focused, cold_psi(w.settings[i][1])[k])
            if over:
                tip = "Cold pressure at 20 C. Hot tyres build pressure as the air warms."
            continue
        if cmd.startswith("set-"):
            i, k, j = map(int, cmd.split("-")[1:])
            selected = w.settings[i][k] == j
            if over:
                tip = (
                    (
                        "Hard tyres last longest. Use them for longer runs.",
                        "Soft tyres balance grip and wear.",
                        "Supersofts give peak grip and wear quickly.",
                        HINTS["tyre-3"],
                    ),
                    tuple(HINTS[f"pressure-{p}"] for p in range(3)),
                    (
                        "Ease off and keep the tyres cool.",
                        "Hold a steady pace.",
                        "Attack, with extra tyre wear.",
                    ),
                )[k][j]
        elif cmd.startswith("release-"):
            _, driver, slot = cmd.split("-")
            selected = w.release[int(driver)] == int(slot)
            if over:
                tip = "The crew waits for a safe gap. Each driver still gets three attempts."
        elif cmd.startswith("session-"):
            selected = cmd == "session-" + w.weather
            if over:
                tip = "Session weather is independent of the Grand Prix forecast."
        elif cmd.startswith("laps-"):
            selected = w.laps == int(cmd.split("-")[1])
        elif cmd.startswith("drive-"):
            selected = cmd == ("drive-team" if w.human is None else f"drive-{w.human}")
        else:
            if over and cmd.startswith("use-"):
                tip = "Copy tyres and pressure from this car's fastest practice lap."
            button(dst, box, label, over, bool(side), *side)
            continue
        toggle(dst, r, label, over, selected)
    if w.is_q:
        advice = (
            "Leave before the rivals to find clear air.",
            "Join after the first pair of rivals.",
            "Wait about 1½ laps for the field to clear water."
            if w.weather == "rain"
            else "Wait about 1½ laps for more rubber. Traffic may build.",
        )
        for x, slot in zip(LEFT, w.release):
            text(dst, advice[slot], x, 621, 18, "strong", TEAL, max_w=570)
    elif w.human is not None:
        text(
            dst, "YOU DRIVE    /    MANUAL GEARS", LEFT[w.human] + 132, ROW_Y[2] + 17, 17, "code", TEAL, spacing=1
        )
    if w.weather == "rain":
        if any(plan[0] != 3 for plan in w.settings):
            tip = "Standing water. Slicks can aquaplane at speed."
        elif not tip:
            tip = "Steady rain. Wet tyres fitted for this session."
    if missing:
        tip = " / ".join(missing) + "   No eligible set. Change compound or release a reservation."
    if w.desk.waiting:
        tip = "Checking circuit. Cars will leave when the track opens."
    text(
        dst,
        tip or "7 / 8  Car    Left / Right  Wheel    - / +  Adjust by 0.5 PSI",
        250,
        685,
        16,
        "code",
        RED if missing else TEAL,
        max_w=603,
    )
    text(
        dst,
        "At 35°C or above, warm up at Normal or slower. 3 flying laps."
        if w.is_q
        else "First three valid practice laps improve target pace."
        if w.human is None
        else "WASD or arrows to drive. Shift with Q and E.",
        250,
        714,
        16,
        "code",
        DIM,
        max_w=603,
    )
    return pointer


def live_buttons(w):
    d, run = w.desk, w.run
    if d.menu:
        return [
            ("menu", (407, 410, 466, 63), "RESUME SESSION", "ESC"),
            ("garage", (407, 490, 466, 45), "SEASON DESK   G" if d.season else "LEAVE WEEKEND   G"),
        ]
    if d.wide_view:
        return d._view_buttons() + [
            ("freeze", (W - 126, H - 47, 112, 33), "RESUME" if d.paused else "PAUSE")
        ]
    items = d._view_buttons() + [
        ("freeze", (713, 13, 98, 37), "RESUME" if d.paused else "PAUSE"),
        ("map", (1094, 13, 82, 37), "FOLLOW" if d.overview else "MAP"),
        ("menu", (1185, 13, 81, 37), "MENU"),
    ]
    if not w.driving:
        for j, speed in enumerate((1, 2, 4, 8, 16)):
            items.append((f"rate-{speed}", (820 + j * 53, 13, 49, 37), f"{speed}x"))
        for pos, i in enumerate(run.order):
            if i in run.active:
                items.append((f"watch-{i}", (14, 112 + pos * 48, 326, 48), ""))
    for i in (0, 1):
        x = 14 + i * 632
        if i in run.active and not w.driving:
            items.append((f"watch-{i}", (x, 519, 620, 38), ""))
        if i != run.human and run.status[i] not in ("DONE", "STOP"):
            for j, name in enumerate(PACE):
                items.append((f"pace-{i}-{j}", (x + 282 + j * 111, 658, 104, 36), name.upper()))
    if not w.is_q:
        items.append(("end-practice", (1017, 717, 249, 42), "END PRACTICE   ENTER"))
    return items


def status(run, i):
    tag = run.status[i]
    if tag == "FLY":
        if run.timers[i].invalid:
            return "VOID"
        return f"{len(run.times[i]) + 1}/{run.laps}"
    return tag


def _timing(w, dst):
    d, r = w.desk, w.run
    pg.draw.rect(dst, DARK, (14, 76, 326, 434))
    for x, label in ((26, "P"), (51, "NO"), (93, "DRIVER"), (185, "LAP"), (265, "BEST")):
        text(dst, label, x, 94, 14, "code", SILVER, spacing=1)
    backdrop, letters = current().tower
    for rank, i in enumerate(r.order):
        y = 136 + rank * 48
        if i < 2:
            pg.draw.rect(dst, backdrop, (15, y - 24, 324, 48))
        rule(dst, 15, y - 24, 339, y - 24, HAIRLINE)
        if i == d.focus:
            pg.draw.rect(dst, GOLD, (14, y - 24, 5, 48))
        col = letters if i < 2 else WHITE
        text(dst, str(rank + 1) if r.best[i] is not None else "-", 31, y, 19, "title", col, "center")
        pg.draw.rect(dst, current().colour(i), (48, y - 13, 33, 26))
        text(dst, f"{i + 7:02}", 64, y, 16, "code", WHITE, "center")
        text(dst, "YOU" if r.human == i else current().field[i].short, 91, y, 17, "code", col, max_w=82)
        text(dst, status(r, i), 202, y, 15, "code", SILVER, "center", 43)
        text(
            dst,
            lap_time(r.best[i]),
            329,
            y,
            18,
            "code",
            GOLD if rank == 0 and r.best[i] else col,
            "right",
            97,
        )
    rule(dst, 15, 400, 339, 400, HAIRLINE)
    i = d.focus
    title = "OUT LAP" if r.status[i] == "OUT" else "INVALID" if r.timers[i].invalid else "FLYING LAP"
    text(dst, f"{7 + i:02}    {title}", 30, 423, 15, "code", GOLD, spacing=1)
    text(dst, lap_time(r.timers[i].elapsed), 28, 463, 37, "code", WHITE, cache=False)
    text(dst, f"{abs(r.cars[i].speed) * 3.6:.0f} KM/H", 327, 464, 17, "code", MINT, "right")
    text(
        dst,
        "Untimed warm-up"
        if r.status[i] == "OUT"
        else "LAST   " + (lap_time(r.times[i][-1]) if r.times[i] else "--:--.---"),
        30,
        493,
        15,
        "code",
        SILVER,
    )


def _driver(w, dst, i):
    r = w.run
    x = 14 + 632 * i
    st = r.stints[i]
    pg.draw.rect(dst, INK, (x, 519, 620, 188), 1)
    pg.draw.rect(dst, current().colours[0], (x, 519, 620, 38))
    pg.draw.rect(dst, DARK, (x, 519, 56, 38))
    text(dst, f"{i + 7:02}", x + 28, 538, 24, "title", WHITE, "center")
    text(
        dst,
        "YOU" if i == r.human else current().field[i].name.upper(),
        x + 71,
        538,
        22,
        "title",
        WHITE,
        max_w=188,
    )
    rank = f"P{r.order.index(i) + 1}" if r.best[i] is not None else "--"
    text(dst, rank, x + 278, 538, 21, "code", GOLD)
    clutch = r.cars[i].clutch
    oil = r.cars[i].lube
    if oil.warning:
        text(dst, f"OIL   {oil.pressure:.1f} BAR    F7", x + 604, 538, 18, "code", GOLD, "right")
    elif clutch and clutch.event_time:
        text(dst, clutch.event, x + 604, 538, 19, "code", GOLD, "right", max_w=246)
    else:
        text(dst, "BEST", x + 450, 538, 15, "code", MINT, "right")
        text(dst, lap_time(r.best[i]), x + 604, 538, 21, "code", WHITE, "right")
    badge(dst, (x + 32, 585), st.compound, 19)
    text(dst, TYRES[st.compound].upper(), x + 64, 576, 16, "code", INK)
    text(dst, setup_name(st.setup).upper() + " PRESSURE", x + 64, 598, 14, "code", DIM)
    text(dst, f"{1 - st.wear:.0%}   {st.temp:.0f} C", x + 218, 587, 16, "code", TEAL)
    text(dst, f"FUEL  {st.fuel:.1f}", x + 375, 587, 16, "code", INK)
    label = status(r, i)
    if label == "WAIT" and r.qualifying:
        wait = r.release_wait(i)
        label = f"WAIT ~{wait:.0f}s" if wait >= 1 else "WAIT"
    text(dst, label, x + 604, 587, 17, "code", TEAL, "right")
    rule(dst, x + 14, 612, x + 605, 612, LINE)
    for k, v in enumerate(r.sectors[i]):
        text(dst, f"S{k + 1}", x + 16 + k * 200, 633, 15, "code", DIM)
        text(dst, f"{v:.3f}" if v is not None else "--.---", x + 55 + k * 200, 633, 18, "code", INK)
    rule(dst, x + 14, 648, x + 605, 648, LINE)
    if i == r.human and i in r.active:
        c = r.cars[i]
        text(dst, f"{abs(c.speed) * 3.6:.0f} KM/H", x + 18, 677, 22, "code", INK)
        text(
            dst, "GEAR  " + ({0: "N", -1: "R"}.get(c.gear, str(c.gear))), x + 226, 677, 21, "code", INK
        )
        rpm, limit = dashboard_revs(c)
        shift = SHIFT_FRACTION_1989 * limit if is_1989(c.engine_spec) else 9500
        text(dst, f"{rpm:.0f} RPM", x + 591, 677, 21, "code", RED if rpm >= shift else TEAL, "right")
    else:
        last = (
            "NO LAP"
            if not r.times[i]
            else ("INVALID" if r.times[i][-1] is None else lap_time(r.times[i][-1]))
        )
        text(dst, "LAST  " + last, x + 16, 677, 16, "code", TEAL)
        if r.status[i] in ("DONE", "STOP"):
            text(dst, (r.reasons[i] or "RUN COMPLETE").upper(), x + 604, 677, 16, "code", DIM, "right")
        else:
            text(dst, "PACE", x + 228, 677, 15, "code", DIM)


def live(w, dst, mouse):
    d, r = w.desk, w.run
    if d.wide_view:
        if not d._view(dst, r, expanded=True):
            return live(w, dst, mouse)
        d._broadcast(dst, r)
        return _live_controls(w, dst, mouse)
    dst.blit(paper(), (0, 0))
    pg.draw.rect(dst, DARK, (0, 0, W, 63))
    if d._wheel_yellow(r):
        d._draw_wheel_yellow(dst, r)
    else:
        flag(dst, 17, 24, GOLD, 5)
        text(dst, "QUALIFYING" if w.is_q else "FREE PRACTICE", 54, 32, 29, "title", WHITE, max_w=188)
    text(dst, d.name, 263, 32, 18, "code", SILVER, max_w=149)
    label = f"WATER {r.weather.water:.0%}" if r.weather.enabled else f"{r.laps} FLYING"
    text(dst, label, 428, 32, 18, "code", GOLD)
    text(dst, lap_time(r.elapsed), 689, 32, 22, "code", WHITE, "right", cache=False)
    if w.driving:
        text(dst, "MANUAL    /    REAL TIME", 948, 32, 16, "code", MINT, "center")
    _timing(w, dst)
    d._view(dst, r)
    for i in (0, 1):
        _driver(w, dst, i)
    if d.menu:
        shade = pg.Surface((W, H), pg.SRCALPHA)
        shade.fill((8, 24, 24, 152))
        dst.blit(shade, (0, 0))
        pg.draw.rect(dst, PAPER, (376, 202, 528, 361))
        pg.draw.rect(dst, INK, (383, 209, 514, 347), 1)
        flag(dst, 407, 240)
        text(dst, "SESSION PAUSED", 455, 249, 18, "code", RED, spacing=2)
        text(dst, "QUALIFYING" if w.is_q else "FREE PRACTICE", 407, 302, 46, "title")
        text(
            dst,
            "Leaving restarts this run. Completed sessions are saved."
            if d.season
            else "Leaving the weekend clears your times and grid.",
            407,
            364,
            18,
            "strong",
            DIM,
            max_w=460,
        )
    return _live_controls(w, dst, mouse)


def _live_controls(w, dst, mouse):
    d, r = w.desk, w.run
    pointer = False
    for cmd, box, label, *side in w.buttons():
        rect = pg.Rect(box)
        over = rect.collidepoint(mouse)
        pointer |= over
        if cmd.startswith("tread-"):
            tread_desk.tab(dst, mouse, cmd, box, label, d.tread)
        elif d.menu or cmd == "end-practice":
            button(dst, rect, label, over, bool(side), *side)
        elif cmd.startswith("watch-"):
            if over:
                pg.draw.rect(dst, GOLD, rect, 2)
        elif cmd.startswith("pace-"):
            _, car, val = cmd.split("-")
            toggle(dst, rect, label, over, r.pace[int(car)] == int(val))
        else:
            toggle(
                dst, rect, label, over, cmd == f"rate-{d.rate}" or (cmd == "freeze" and d.paused), True
            )
    if not d.menu and not d.wide_view:
        if w.driving:
            line = "WASD / ARROWS   Drive      Q / E   Shift      TAB   Map      C   Rotate      SPACE   Pause"
        elif w.is_q:
            line = "Fastest valid lap sets the grid.     Q W E  /  A S D   Pace     1 - 6   Follow     TAB   Map     SPACE   Pause"
        else:
            line = "Q W E  /  A S D   Pace     1 - 6   Follow     TAB   Map     Completed laps count if you end early."
        c = r.climate
        text(dst, r.surface.summary().upper(), 17, 727, 15, "code", TEAL, max_w=213)
        text(dst, f"AIR {c.ambient:.0f}°C   TRACK {c.road:.0f}°C", 17, 749, 15, "code", INK, max_w=213)
        rule(dst, 244, 725, 244, 751, LINE)
        text(dst, line, 260, 738, 16, "code", DIM, max_w=996 if w.is_q else 738)
    return pointer
