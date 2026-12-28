"""Programme and classification for championship and standalone Grands Prix."""

import math

import pygame as pg

from . import __version__
from .aerodynamics import Wing
from .car_art import draw_car
from .damage import COMPONENTS, WING_JOBS, fitted_wings
from .draw import (
    DIM,
    INK,
    LINE,
    PAPER,
    RED,
    TEAL,
    WHITE,
    drawing_board,
    flag,
    keys,
    lap_time,
    route_image,
    rule,
    text,
)
from .garage import track_name
from .grand_prix import starting_order
from .ground_effect import Floor
from .identity import current
from .paddock.motors import customer_engine
from .paddock.records import load
from .stint import TYRES
from .weather import MODES

GRID_BUTTONS = [
    ("garage", (47, 705, 129, 36), "ESC  BACK"),
    ("reliability-normal", (229, 163, 166, 38), "NORMAL"),
    ("reliability-trial", (403, 163, 166, 38), "FAULT TRIAL"),
    ("reliability-off", (577, 163, 166, 38), "OFF"),
    ("less", (807, 416, 49, 44), "<"),
    ("more", (1173, 416, 49, 44), ">"),
    *((f"sky-{mode}", (807 + j * 105, 320, 100, 37), mode.upper()) for j, mode in enumerate(MODES)),
    ("strategy", (807, 501, 215, 41), "RACE STRATEGY   B"),
    ("store", (1031, 501, 191, 41), "TYRE STORE   I"),
]
RACE_DRIVER_BUTTONS = [
    ("race-driver-team", (807, 552, 133, 34), "MANAGE   1"),
    ("race-driver-0", (947, 552, 133, 34), "DRIVE 07   2"),
    ("race-driver-1", (1087, 552, 135, 34), "DRIVE 08   3"),
]
RACE_DRIVERS = {"race-driver-team": None, "race-driver-0": 0, "race-driver-1": 1}
QUAL_TIMES = ("qual-times", (552, 105, 193, 45), "LAP TIMES   Q")
FINISH_BUTTONS = [
    ("report", (493, 118, 168, 50), "PIT REPORT  B"),
    ("review", (671, 118, 159, 50), "DAMAGE  H"),
    ("replan", (840, 118, 166, 50), "SAME GRID  R"),
    ("garage", (742, 595, 161, 65), "GARAGE   G"),
    ("gp", (916, 595, 302, 65), "NEW GRID", "ENTER"),
]


def standalone_buttons(qualified, human):
    base = GRID_BUTTONS + RACE_DRIVER_BUTTONS
    if qualified:
        return base + [QUAL_TIMES, ("lights", (807, 603, 415, 74), "START RACE", "ENTER")]
    base += [
        ("shuffle", (552, 105, 193, 45), "SHUFFLE GRID"),
        ("qualify", (807, 647, 201, 38), "QUALIFYING  Q"),
    ]
    if human is None:
        return base + [
            ("practice", (807, 596, 415, 43), "FREE PRACTICE", "ENTER"),
            ("lights", (1018, 647, 204, 38), "QUICK RACE  R"),
        ]
    return base + [
        ("lights", (807, 596, 415, 43), f"RACE AS {human + 7:02}", "R"),
        ("practice", (1018, 647, 204, 38), "PRACTICE  ENTER"),
    ]


def season_buttons(qualified):
    base = [
        ("garage", (47, 705, 168, 36), "ESC  SEASON"),
        ("strategy", (807, 501, 215, 41), "RACE STRATEGY   B"),
        ("store", (1031, 501, 191, 41), "TYRE STORE   I"),
    ]
    if qualified:
        return base + [QUAL_TIMES, ("lights", (807, 575, 415, 87), "START RACE", "ENTER")]
    return base + [
        ("practice", (807, 559, 415, 61), "FREE PRACTICE", "ENTER"),
        ("qualify", (807, 631, 201, 46), "QUALIFYING  Q"),
        ("fast-q", (1018, 631, 204, 46), "FAST QUALIFY  F"),
    ]


SEASON_FINISH = FINISH_BUTTONS[:2] + [
    ("calendar", (840, 118, 166, 50), "CALENDAR   A"),
    ("teams", (729, 595, 177, 65), "CONSTRUCTORS  C"),
    ("drivers", (918, 595, 300, 65), "STANDINGS", "ENTER"),
]


def programme(track, seed, qualifying=None, practice_best=None, season=None, era=None, ground=None, suspension=None):
    page = pg.Surface((1280, 768))
    meeting = f"ROUND   {len(season.records) + 1:02} / 12" if season else f"GP1   /   v{__version__}"
    drawing_board(
        page, meeting, "WEEKEND"
    )
    if qualifying:
        text(page, "SETUP LOCKED", 801, 49, 16, "code", DIM, "right", spacing=1)
    text(
        page,
        "STARTING GRID" if qualifying else "ENTRY LIST" if season else "PROVISIONAL GRID",
        52,
        132,
        46,
        "title",
        INK,
        max_w=478 if qualifying else 292,
    )
    if season:
        rows = season.standings(teams=True)
        pos = next(j for j, s in enumerate(rows, 1) if s.index == 0)
        if not qualifying and not current().wings[0].stage:
            text(page, "QUALIFY FOR THE GRID", 742, 131, 16, "code", RED, "right", max_w=185)
        label = (
            f"{current().teams[0].upper()}    /    P{pos}    /    {rows[pos - 1].points} PTS"
            if season.records
            else f"{current().teams[0].upper()}    /    SEASON OPENER"
        )
        text(page, label, 53, 184, 17, "code", current().colours[0], spacing=1)
        text(page, "DAMAGE   " + season.reliability.upper(), 742, 184, 16, "code", DIM, "right")
    else:
        text(page, "DAMAGE", 53, 184, 17, "code", DIM, spacing=1)
    rule(page, 51, 210, 745, 210, INK)
    rule(page, 398, 211, 398, 674, LINE)
    for row in range(3):
        rule(page, 52, 365 + row * 154, 745, 365 + row * 154, LINE)
    order = qualifying.order if qualifying else range(6) if season else starting_order(seed)
    setup = (season.grid_options.get("world_setup") or {}) if season else {}
    sources = setup.get("engine_sources")
    delivered = customer_engine(setup)
    for pos, i in enumerate(order):
        chassis = setup.get("works_chassis", i) if i == 5 else i
        package = delivered if i == 5 else None
        wing = load(Wing, setup["customer_wing"]) if package else current().wings[chassis]
        x = 55 + 358 * (pos % 2)
        y = 286 + 154 * (pos // 2)
        col = current().colour(i)
        pg.draw.rect(page, col, (x, y - 53, 42, 29))
        if season and not qualifying:
            text(page, f"{7 + i:02}", x + 21, y - 38, 19, "code", WHITE, "center")
        else:
            text(page, f"P{pos + 1}", x + 21, y - 38, 17, "code", WHITE, "center")
            text(page, f"{7 + i:02}", x + 54, y - 39, 24, "title", col)
        text(page, current().field[i].name.upper(), x, y + 4, 26, "title", INK, max_w=186)
        text(page, current().teams[current().owner(i)].upper(), x, y + 41, 15, "code", col, spacing=1)
        if qualifying or (practice_best and practice_best[i] is not None):
            lap = qualifying.best[i] if qualifying else practice_best[i]
            label = "NO TIME" if lap is None else ("Q  " if qualifying else "P  ") + lap_time(lap)
            text(page, label, x + 104, y - 39, 15, "code", col)
        elif current().year >= 1968:
            from .technology import trim

            text(page, trim(wing), x + 114, y - 39, 16, "code", TEAL)
        if era:
            source = sources[i] if sources else i // 2
            engine = package.engine(era) if package else era.engines[source]
            kind = "TURBO" if engine.turbo else "N/A"
            label = f"{engine.litres:.1f} L {engine.code}  {kind}"
            deal = era.contracts[source]
            name = deal.name if deal else ""
            if package:
                name = package.name
            elif source == 0:
                name = setup.get("manufacturer", name)
            if name and name != "Standard":
                label = f"{name.upper()} {engine.code}" + (" T" if engine.turbo else "")
            compact = ground or (chassis < 2 and suspension and suspension[chassis])
            text(page, label, x, y + 63, 14, "code", DIM, "left", 130 if compact else 191)
        tune = suspension[chassis] if chassis < 2 and suspension else None
        if tune:
            badge = f"{tune.front.height}/{tune.rear.height}" + ("" if era else " mm  F/R")
            text(page, badge, x + 202, y + 63, 14, "code", TEAL, "right", 66 if era else 193)
        elif ground:
            floor = load(Floor, setup["customer_floor"]) if package else ground.floors[chassis]
            badge = f"{floor.height_mm} mm" if floor.active else "FLAT" if floor.year >= 1983 else "PLAIN"
            text(page, badge, x + 196, y + 63, 14, "code", TEAL, "right", 54)
        panels = setup.get("sponsors", ()) if current().owner(i) == 0 else ()
        draw_car(page, (x + 253, y + 11), 31, -math.pi / 2, number=i + 7, wing=wing, sponsors=tuple(panels))
    rule(page, 777, 79, 777, 698, INK)
    text(page, track_name(track.path).upper(), 807, 169, 48, "title", INK, max_w=416)
    rule(page, 807, 210, 1221, 210, LINE)
    box = pg.Rect(805, 213, 211, 100)
    course, _, _ = route_image(track, box, PAPER, INK, RED, False, 7)
    page.blit(course, box)
    rule(page, 1022, 222, 1022, 302, LINE)
    rule(page, 807, 402, 1221, 402, LINE)
    rule(page, 24, 698, 1255, 698, INK)
    if season:
        text(page, f"CHAMPIONSHIP  /  {current().year}", 242, 722, 17, "code", TEAL, spacing=1)
        text(page, "RACE FORECAST", 1014, 340, 16, "code", DIM, "center", spacing=2)
        rule(page, 829, 438, 913, 438, LINE)
        rule(page, 1115, 438, 1199, 438, LINE)
    else:
        keys(page, 221, 722, "LEFT / RIGHT", "Distance")
        keys(page, 486, 722, "T", "Weather")
    return page


def show_distance(
    dst, practice, laps, waiting, plans, forecast, reliability, qualified=False, season=False, era=None
):
    hint = (
        "07 rack Home + F10 F12   /   08 pump F1 + leak F11"
        if reliability == "trial"
        else "Grid locked. Weather and distance reset both plans."
        if qualified
        else "Quick race skips both sessions and uses this grid."
    )
    if season:
        hint = (
            "Grid saved. Review both pit plans before the start."
            if qualified
            else "Fast qualify runs all three flying laps at 16x."
        )
    text(dst, hint, 1218, 722, 16, "code", TEAL if reliability == "trial" else DIM, "right", 550)
    text(dst, f"{laps} LAP" + ("S" if laps != 1 else ""), 1014, 438, 34, "title", INK, "center")
    total = practice.road.track.length * laps / 1000
    detail = f"{total:.2f} KM    /    {forecast.mode.upper()}"
    if era and not era.rules.refuelling:
        cap = era.rules.tank(era.turbo)
        detail = (f"{cap} L   /   " if cap else "") + "NO REFUELLING"
    text(dst, detail, 807, 136, 15, "code", DIM, max_w=415)
    text(dst, forecast.outlook().upper(), 1014, 380, 16, "code", TEAL, "center", 411)
    if not practice.done.is_set():
        status = "Waiting for circuit check..." if waiting else "Checking circuit..."
    elif practice.best is None:
        status = "No practice lap. Check the route."
    else:
        status = "     /     ".join(
            f"0{7 + i} {p[0].set_id or 'AUTO'}  {len(p) - 1} STOP" + ("S" if len(p) != 2 else "")
            for i, p in enumerate(plans)
        )
    text(dst, status, 1014, 481, 16, "code", TEAL if practice.best else RED, "center", 405)


def results(gp, round_no=None):
    page = pg.Surface((1280, 768))
    race = gp.race
    drawing_board(
        page,
        f"ROUND   {round_no:02} / 12" if round_no else "OFFICIAL RESULT",
        "RESULTS",
    )
    text(page, track_name(gp.track.path).upper() + " GRAND PRIX", 52, 142, 54, "title", INK, max_w=415)
    text(
        page,
        f"{gp.laps} LAP"
        + ("S" if gp.laps > 1 else "")
        + " / "
        + ("MIXED" if gp.weather.forecast.events else "RAIN" if gp.weather.wet else "DRY"),
        1216,
        145,
        19,
        "code",
        DIM,
        "right",
    )
    rule(page, 51, 198, 1221, 198, INK)
    for label, x in (
        ("POS", 53),
        ("NO", 130),
        ("DRIVER", 214),
        ("CONSTRUCTOR", 448),
        ("PITS", 631),
        ("LAPS", 705),
        ("TIME / GAP", 805),
        ("BEST LAP", 979),
        ("PTS", 1167),
    ):
        text(page, label, x, 222, 16, "code", DIM, spacing=1)
    for pos, i in enumerate(race.order):
        y = 265 + 51 * pos
        col = current().colour(i)
        t = race.timers[i]
        if i < 2:
            pg.draw.rect(page, current().tint, (51, y - 24, 1170, 49))
        rule(page, 51, y - 25, 1221, y - 25, LINE)
        pg.draw.rect(page, col, (128, y - 15, 49, 30))
        text(page, f"{i + 7:02}", 152, y, 18, "code", WHITE, "center")
        text(page, str(pos + 1) if i not in race.retired else "OUT", 55, y, 23, "title", INK)
        driver = "You" if i == gp.human else current().field[i].name
        text(page, driver, 214, y, 22, "strong", INK, max_w=215)
        text(page, current().teams[current().owner(i)], 448, y, 20, "strong", col, max_w=165)
        text(page, len(gp.pits.history[i]), 641, y, 21, "code", INK)
        text(page, t.laps, 705, y, 21, "code", INK)
        if getattr(gp, "launch", None) and gp.launch.rows[i].jump:
            text(page, "+10s", 748, y, 16, "code", RED)
        if i in race.retired:
            value = gp.reasons[i] or "Retired"
        elif i == race.winner:
            value = lap_time(race.finish[i])
        elif t.laps < gp.laps:
            value = f"+{gp.laps - t.laps} LAP" + ("S" if gp.laps - t.laps > 1 else "")
        else:
            value = f"+{race.finish[i] - race.finish[race.winner]:.3f}s"
        text(page, value, 805, y, 20, "code", INK, max_w=152)
        text(
            page,
            lap_time(t.best),
            979,
            y,
            20,
            "code",
            TEAL if gp.fastest and gp.fastest[0] == i else INK,
        )
        nominated = not gp.world_setup or gp.world_setup["nominated"][i]
        text(page, str(gp.points(i)) + ("" if nominated else "*"), 1183, y, 23, "title",
             INK if nominated else RED, "center")
    rule(page, 51, 546, 1221, 546, INK)
    text(page, "CONSTRUCTOR POINTS", 53, 584, 17, "code", RED, spacing=2)
    entrants = sorted(set(gp.world_setup["owners"])) if gp.world_setup else range(3)
    if gp.world_setup and not all(gp.world_setup["nominated"]):
        text(page, "* DRIVER POINTS ONLY", 392, 584, 16, "code", RED)
    width = 672 // len(entrants)
    for j, team in enumerate(sorted(entrants, key=gp.team_points, reverse=True)):
        x = 54 + width * j
        text(
            page, current().teams[team].upper(), x, 632, 20, "title", current().colours[team], max_w=width-63
        )
        text(page, gp.team_points(team), x + width-19, 632, 23, "code", INK, "right")
    rule(page, 23, 698, 1256, 698, INK)
    flag(page, 48, 714, RED, 5)
    if gp.fastest:
        i, seconds = gp.fastest
        text(
            page,
            "FASTEST LAP    " + current().field[i].name.upper() + "    " + lap_time(seconds),
            98,
            722,
            17,
            "code",
            INK,
        )
    text(
        page,
        f"{current().teams[0].upper()}    /    {gp.team_points(0)} PTS",
        1217,
        722,
        19,
        "code",
        current().colours[0],
        "right",
        spacing=1,
    )
    return page


PER_PAGE = 10


def damage_report(gp, page):
    dst = pg.Surface((1280, 768))
    log = gp.reliability.log
    pages = max(1, math.ceil(len(log) / 7))
    drawing_board(dst, f"PAGE {page + 1} / {pages}", "GRAND PRIX    /    DAMAGE REPORT")
    text(dst, "FINAL CONDITION", 52, 128, 42, "title", INK)
    text(
        dst,
        "NORMAL"
        if gp.reliability.mode == "normal"
        else "FAULT TRIAL"
        if gp.reliability.mode == "trial"
        else "DAMAGE OFF",
        442,
        129,
        16,
        "code",
        DIM,
        spacing=1,
    )
    rule(dst, 51, 173, 1221, 173, INK)
    for x, label in [(54, "NO"), (125, "DRIVER"), (868, "WORK"), (980, "RESULT")]:
        text(dst, label, x, 193, 15, "code", DIM, spacing=1)
    labels = (
        "ENG", "CLUT", "BRK", "F.SUS", "R.SUS", "BOX", "SHAFT", "DIFF",
        "RAD", "OIL", "PUMP", "F.WING", "R.WING",
    )
    for k, label in enumerate(labels):
        text(dst, label, 320 + k * 42, 193, 13, "code", DIM, "center", 40)
    for j, i in enumerate(gp.race.order):
        y = 231 + 35 * j
        if i < 2:
            pg.draw.rect(dst, current().tint, (51, y - 17, 1170, 34))
        rule(dst, 51, y - 17, 1221, y - 17, LINE)
        pg.draw.rect(dst, current().colour(i), (54, y - 13, 48, 26))
        text(dst, f"{i + 7:02}", 78, y, 16, "code", WHITE, "center")
        text(dst, current().field[i].name, 125, y, 19, "strong", INK, max_w=175)
        car = gp.cars[i]
        wings = fitted_wings(car.wing)
        for k, p in enumerate(COMPONENTS):
            d = gp.health[i].damage[p]
            if p == "Engine":
                d = max(d, car.internals.severity, car.lube.bearing_wear)
            condition = "—" if p in WING_JOBS and p not in wings else f"{1 - d:.0%}"
            text(
                dst, condition, 320 + k * 42, y, 17, "code", RED if d >= 0.30 else TEAL, "center"
            )
        total = sum(r.repair_seconds for r in gp.pits.history[i])
        text(dst, f"{total:g}s", 870, y, 17, "code", INK)
        text(
            dst,
            gp.reasons[i] or f"P{j + 1}",
            980,
            y,
            17,
            "strong",
            RED if gp.reasons[i] else INK,
            max_w=237,
        )
    rule(dst, 51, 424, 1221, 424, INK)
    text(dst, "MECHANIC'S LOG", 53, 454, 21, "title", INK)
    if not log:
        text(dst, "No mechanical incidents recorded.", 53, 509, 19, "strong", DIM)
    for k, (stamp, i, msg) in enumerate(log[page * 7 : (page + 1) * 7]):
        y = 488 + 28 * k
        text(dst, f"{int(stamp) // 60:02}:{int(stamp) % 60:02}", 54, y, 16, "code", DIM)
        text(
            dst,
            f"{i + 7:02}   {current().field[i].short}",
            146,
            y,
            17,
            "code",
            current().colour(i),
        )
        text(dst, msg, 340, y, 18, "strong", INK, max_w=853)
    rule(dst, 23, 698, 1256, 698, INK)
    text(dst, "100% is undamaged. Work includes repairs and wing swaps.", 52, 722, 17, "code", DIM)
    if pages > 1:
        text(dst, "LEFT / RIGHT   Pages", 1219, 722, 16, "code", INK, "right")
    return dst


def report_buttons(gp, page, review=False):
    buttons = [("close-report", (935, 102, 285, 55), "CLASSIFICATION   ESC")]
    if page:
        buttons.append(("prev-report", (598, 102, 145, 55), "PREVIOUS"))
    if (page + 1) * (7 if review else PER_PAGE) < (
        len(gp.reliability.log) if review else sum(map(len, gp.pits.history))
    ):
        buttons.append(("next-report", (755, 102, 145, 55), "NEXT"))
    return buttons


def pit_report(gp, page):
    dst = pg.Surface((1280, 768))
    stops = [(i, stop) for i in gp.race.order for stop in gp.pits.history[i]]
    stops.sort(key=lambda entry: entry[1].lap)
    pages = max(1, math.ceil(len(stops) / PER_PAGE))
    drawing_board(dst, f"PAGE {page + 1} / {pages}", "GRAND PRIX   /   PIT REPORT")
    text(dst, "PIT STOPS", 51, 129, 45, "title", INK)
    note = "NO REFUELLING" if gp.stints[0].allowance else "FUEL IN LAP UNITS"
    text(dst, note, 293, 130, 16, "code", DIM, spacing=1)
    rule(dst, 51, 175, 1221, 175, INK)
    for x, label in [
        (53, "LAP"),
        (131, "NO"),
        (211, "DRIVER"),
        (375, "WEAR"),
        (461, "TYRES OUT"),
        (598, "REPAIRS"),
        (779, "ADDED"),
        (872, "TANK OUT"),
        (1001, "QUEUE"),
        (1122, "PIT LOSS"),
    ]:
        text(dst, label, x, 195, 16, "code", DIM, spacing=1)
    if not stops:
        text(dst, "No cars made a pit stop.", 640, 389, 25, "strong", DIM, "center")
    for j, (i, stop) in enumerate(stops[page * PER_PAGE : (page + 1) * PER_PAGE]):
        y = 238 + j * 40
        if i < 2:
            pg.draw.rect(dst, current().tint, (51, y - 20, 1170, 40))
        rule(dst, 51, y - 20, 1221, y - 20, LINE)
        pg.draw.rect(dst, current().colour(i), (128, y - 14, 49, 28))
        text(dst, f"{7 + i:02}", 152, y, 17, "code", WHITE, "center")
        text(dst, stop.lap, 54, y, 19, "code", INK)
        text(dst, current().field[i].name, 211, y, 19, "strong", INK, max_w=156)
        text(dst, f"{stop.wear:.0%}", 421, y, 18, "code", INK, "right")
        tasks = ", ".join(stop.repairs) if stop.repairs else "-"
        text(dst, tasks, 598, y, 17, "strong", RED if stop.repairs else DIM, max_w=158)
        text(
            dst,
            "Kept set" if stop.compound is None else TYRES[stop.compound],
            461,
            y,
            19,
            "strong",
            INK,
        )
        text(dst, f"+{stop.added:.1f}", 830, y, 18, "code", INK, "right")
        allowance = gp.stints[i].allowance
        fuel = allowance.label(stop.fuel) if allowance else f"{stop.fuel:.1f}"
        text(dst, fuel, 938, y, 18, "code", INK, "right")
        text(dst, f"{stop.wait:.1f}s", 1060, y, 18, "code", RED if stop.wait else DIM, "right")
        text(dst, f"{stop.loss:.1f}s", 1216, y, 19, "code", INK, "right")
    rule(dst, 51, 618, 1221, 618, INK)
    for i in (0, 1):
        log = gp.pits.history[i]
        text(
            dst,
            f"0{7 + i}  {current().field[i].short}    TOTAL {sum(s.loss for s in log):.1f}s    QUEUED {sum(s.wait for s in log):.1f}s",
            53 + i * 601,
            659,
            19,
            "code",
            TEAL,
            max_w=570,
        )
    rule(dst, 23, 698, 1256, 698, INK)
    text(
        dst,
        "Pit loss includes entry, crew wait, service, exit and the wait for a safe gap.",
        51,
        722,
        17,
        "code",
        DIM,
    )
    if pages > 1:
        text(dst, "LEFT / RIGHT   Pages", 1219, 722, 16, "code", INK, "right")
    return dst
