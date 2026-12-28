"""Printed season programme, standings ledgers and signed race reports."""

from functools import lru_cache

import pygame as pg

from . import __version__
from .car_art import draw_car
from .championship import CALENDAR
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
    drawing_board,
    flag,
    lap_time,
    rule,
    text,
    toggle,
)
from .garage import button
from .grand_prix import DISTANCES
from .honours import draw as prizegiving
from .honours import trophy
from .identity import current
from .technology import trim
from .weather import MODES

MINT = (140, 236, 188)
BRASS = (253, 207, 112)
TABS = [
    ("calendar", (51, 100, 193, 44), "CALENDAR  A"),
    ("drivers", (252, 100, 197, 44), "DRIVERS  D"),
    ("teams", (457, 100, 222, 44), "CONSTRUCTORS  C"),
]


def circuit(i):
    return CALENDAR[i].replace("_", " ").upper()


@lru_cache(maxsize=48)
def _silhouette(path, size, colour):
    """Use the actual strip of white asphalt on the painted circuit."""
    source = pg.image.load(str(path))
    mask = pg.mask.from_threshold(source, (255, 255, 255), (42, 42, 42, 255))
    road = mask.to_surface(setcolor=colour, unsetcolor=(0, 0, 0, 0))
    rect = road.get_bounding_rect()
    cropped = road.subsurface(rect)
    return pg.transform.smoothscale(cropped, rect.fit((0, 0, *size)).size)


def _course(dst, book, i, center, size, colour):
    s = book.season
    try:
        path = s.circuit_path(book.assets, i)
        if path.suffix == ".json" or (s.register and s.register.layouts.get(s.calendar[i])):
            from .draw import route_image
            frame = pg.Rect((0, 0), (size[0]+30, size[1]+30))
            diagram = route_image(s.circuit(book.assets, i), frame, TEAL, colour, GOLD, False, 3)[0]
        else:
            diagram = _silhouette(path, size, colour)
    except (ValueError, OSError, pg.error):
        text(dst, "NO MAP", *center, 14, "code", colour, "center")
        return
    dst.blit(diagram, diagram.get_rect(center=center), special_flags=pg.BLEND_PREMULTIPLIED)


def _tile(i):
    return pg.Rect(51 + i % 3 * 247, 170 + i // 3 * 124, 237, 114)


def _action(book):
    s = book.season
    if s.complete:
        return ("honours", "HONOURS")
    return ("enter-round", "RESUME ROUND" if s.checkpoint else "ENTER ROUND")


def buttons(book):
    p, s = book.page, book.season
    if p in ("reset", "replace"):
        return [
            ("cancel-new", (372, 451, 193, 54), "CANCEL   ESC"),
            (
                "confirm",
                (579, 451, 329, 54),
                "RESTART ROUND" if p == "reset" else "NEW SEASON",
                "ENTER",
            ),
        ]
    if p == "setup":
        return [
            ("calendar" if s else "garage", (51, 690, 166, 42), "ESC  BACK"),
            ("start-season", (845, 591, 376, 70), "START SEASON", "ENTER"),
            ("suspension", (845, 687, 135, 46), "SUSPENSION  S"),
            ("brake-setup", (987, 687, 117, 46), "BRAKES F2"),
            ("gear-setup", (1111, 687, 110, 46), "GEARS F3"),
            *((f"length-{n}", (250 + j * 78, 331, 72, 49), str(n)) for j, n in enumerate(DISTANCES)),
            *((f"climate-{m}", (250 + j * 137, 431, 131, 49), m.upper()) for j, m in enumerate(MODES)),
            ("damage-normal", (250, 531, 269, 49), "NORMAL"),
            ("damage-off", (524, 531, 268, 49), "OFF"),
        ]
    if p == "honours":
        return [
            ("calendar", (51, 687, 270, 46), "CALENDAR   ENTER"),
            ("drivers", (332, 687, 235, 46), "DRIVERS  D"),
            ("teams", (578, 687, 263, 46), "CONSTRUCTORS  C"),
            ("new-season", (991, 687, 230, 46), "NEW SEASON"),
        ]
    items = TABS.copy()
    if p == "record":
        items.append(("calendar", (51, 688, 220, 43), "ESC   CALENDAR"))
        if book.number:
            items.append((f"record-{book.number - 1}", (916, 687, 139, 45), "PREVIOUS"))
        if book.number + 1 < len(s.records):
            items.append((f"record-{book.number + 1}", (1065, 687, 156, 45), "NEXT RACE"))
        return items
    if p == "calendar":
        items += [
            ("garage", (51, 689, 155, 43), "ESC  GARAGE"),
            ("new-season", (1042, 689, 179, 43), "NEW SEASON  N"),
        ]
        if not book.dirty and not s.suspension_locked and getattr(book, "old", None) is None:
            items.append(("suspension", (458, 689, 136, 43), "SUSPENSION  S"))
            items.append(("brake-setup", (602, 689, 112, 43), "BRAKES F2"))
            items.append(("gear-setup", (722, 689, 110, 43), "GEARS F3"))
        if s.checkpoint and not s.ironman:
            items.append(("restart-round", (844, 689, 187, 43), "RESTART ROUND"))
        for i in range(len(s.records)):
            items.append((f"record-{i}", _tile(i), ""))
        if not s.complete:
            items.append(("enter-round", _tile(len(s.records)), ""))
        cmd, label = _action(book)
        items.append((cmd, (833, 580, 366, 64), label, "ENTER"))
    else:
        items.append(("calendar", (51, 689, 155, 43), "ESC  BACK"))
        for i in range(len(s.records)):
            items.append((f"record-{i}", (391 + 42 * i, 233, 42, 350), ""))
        items.append(
            (
                "honours" if s.complete else "calendar",
                (912, 682, 309, 56),
                "HONOURS" if s.complete else "CALENDAR",
                "ENTER",
            )
        )
    if book.dirty:
        items.append(("retry-save", (686, 689, 146, 43), "RETRY SAVE"))
    return items


def controls(book, dst, mouse):
    pointer = False
    hint = ""
    for cmd, box, label, *side in book.buttons():
        rect = pg.Rect(box)
        over = rect.collidepoint(mouse)
        pointer |= over
        if not label:
            if over:
                pg.draw.rect(dst, GOLD, rect, 3)
                if cmd.startswith("record-"):
                    i = int(cmd.split("-")[1])
                    hint = f"R{i + 1:02}   /   {book.season.calendar[i].replace('_', ' ').upper()}    View race result"
        elif cmd in ("calendar", "drivers", "teams") and rect.y == 100:
            toggle(dst, rect, label, over, book.page == cmd)
        elif cmd.startswith(("length-", "climate-", "damage-")):
            toggle(
                dst,
                rect,
                label,
                over,
                cmd in (f"length-{book.laps}", "climate-" + book.weather, "damage-" + book.reliability),
            )
        else:
            button(dst, rect, label, over, bool(side), *side)
    if book.page in ("calendar", "drivers", "teams"):
        if book.dirty:
            hint = "Save failed. Retry before quitting."
        else:
            hint = (
                book.notice
                or hint
                or (
                    "Select a race for results."
                    if book.page == "calendar"
                    else "Select a round to inspect its results."
                )
            )
        text(
            dst,
            hint,
            229,
            710,
            16,
            "code",
            RED if book.dirty else DIM,
            max_w=438 if book.dirty else 216 if book.page == "calendar" else 592,
        )
    return pointer


def render(book, dst):
    p, s = book.page, book.season
    if p == "honours":
        prizegiving(dst, s)
        return
    drawing_board(
        dst,
        f"GP1   /   v{__version__}" if p == "setup" else f"{len(s.records) if s else 0:02} OF 12   /   GP1",
        "CHAMPIONSHIP   /   "
        + {
            "setup": "NEW SEASON",
            "calendar": "SEASON DESK",
            "drivers": "STANDINGS",
            "teams": "STANDINGS",
            "record": "RACE ARCHIVE",
            "reset": "RESTART",
            "replace": "NEW SEASON",
        }[p],
    )
    if p in ("replace", "reset"):
        reset = p == "reset"
        pg.draw.rect(dst, DARK, (287, 215, 706, 332))
        pg.draw.rect(dst, BRASS, (298, 226, 684, 310), 1)
        text(
            dst,
            "RESTART THIS ROUND?" if reset else "START A NEW SEASON?",
            640,
            299,
            45,
            "title",
            WHITE,
            "center",
        )
        text(
            dst,
            "This clears practice, qualifying and the current race."
            if reset
            else "Your previous season will be archived on this computer.",
            640,
            368,
            20,
            "strong",
            WHITE,
            "center",
        )
        text(
            dst,
            "Earlier rounds will keep their points."
            if reset
            else "The new championship starts at Goldstone.",
            640,
            400,
            18,
            "code",
            MINT,
            "center",
        )
        return
    if p == "setup":
        _setup(dst, book)
        return
    completed = len(s.records)
    text(
        dst,
        f"{s.laps} LAP"
        + ("S" if s.laps > 1 else "")
        + "    /    "
        + s.weather.upper()
        + "    /    DAMAGE "
        + s.reliability.upper(),
        1220,
        122,
        16,
        "code",
        DIM,
        "right",
        500,
        1,
    )
    rule(dst, 51, 156, 1221, 156, INK)
    rule(dst, 23, 674, 1257, 674, INK)
    if p == "calendar":
        _calendar(dst, book, completed)
    elif p == "record":
        _race(dst, book)
    else:
        _standings(dst, s, p == "teams", completed)


def _setup(dst, book):
    pg.draw.rect(dst, TEAL, (51, 98, 1170, 188))
    for j in range(7):
        for k in range(j % 2, 14, 2):
            pg.draw.rect(dst, (25, 98, 84), (1194 - k * 27, 98 + j * 27, 27, 27))
    text(
        dst,
        f"{current().teams[0].upper()}    /    {current().year}",
        81,
        136,
        18,
        "code",
        BRASS,
        spacing=2,
    )
    if book.proposed:
        engine = book.proposed.engines[0]
        unit = f"{engine.litres:.1f} L {engine.code} " + ("TURBO" if engine.turbo else "N/A")
        text(dst, unit, 624, 136, 17, "code", WHITE, "right", spacing=1)
        if book.proposed_ground:
            floors = book.proposed_ground.floors
            label = (
                f"TUNNELS    07 / {floors[0].height_mm} mm    08 / {floors[1].height_mm} mm"
                if floors[0].active
                else "CONVENTIONAL FLOOR" if book.proposed.year < 1983 else "FLAT BOTTOM"
            )
            if not book.proposed_suspension:
                text(dst, label, 624, 256, 16, "code", BRASS, "right")
    if book.proposed_suspension:
        heights = "    ".join(
            f"0{7+i}  " + (f"{t.front.height}/{t.rear.height} mm" if t else "STOCK")
            for i, t in enumerate(book.proposed_suspension)
        )
        text(dst, heights, 624, 256, 16, "code", BRASS, "right")
    text(dst, "GP1 CHAMPIONSHIP", 80, 195, 66, "title", WHITE)
    text(
        dst,
        "12 ROUNDS" if book.proposed_ground or book.proposed_suspension else "12 ROUNDS     /     6 DRIVERS     /     3 CONSTRUCTORS",
        82,
        256,
        17,
        "code",
        WHITE,
        spacing=1,
    )
    draw_car(dst, (826, 192), 76, 0, number=7)
    trophy(dst, (1104, 191), 157)
    for i, (label, desc) in enumerate(
        (
            ("LAPS PER RACE", "The same distance applies to all twelve rounds."),
            ("WEATHER", "Random draws a forecast for each Grand Prix."),
            ("DAMAGE", "Normal includes wear, impact damage and mechanical failures."),
        )
    ):
        y = 355 + i * 100
        text(dst, label, 52, y, 18, "code", INK, spacing=1)
        text(dst, desc, 250, y + 45, 16, "code", DIM, max_w=540)
    rule(dst, 818, 311, 818, 658, LINE)
    text(dst, "TITLE RULES", 845, 334, 28, "title", INK)
    for j, (label, desc) in enumerate(
        (
            ("POINTS   /   P1 TO P6", "9   6   4   3   2   1"),
            ("DRIVERS", "Best ten scores count."),
            ("CONSTRUCTORS", "Both cars score in every round."),
        )
    ):
        text(dst, label, 845, 386 + j * 68, 16, "code", TEAL, spacing=1)
        text(dst, desc, 845, 415 + j * 68, 21, "strong", INK)
    rule(dst, 23, 674, 1257, 674, INK)
    text(
        dst,
        book.issue or "The season saves after each session and during races.",
        242,
        711,
        17,
        "code",
        RED if book.issue else DIM,
    )


def _calendar(dst, book, completed):
    s = book.season
    for i in range(len(CALENDAR)):
        box = _tile(i)
        x, y = box.topleft
        next_round = i == completed
        ink = WHITE if next_round else INK
        pg.draw.rect(dst, TEAL if next_round else PAPER, box)
        pg.draw.rect(dst, TEAL if next_round else LINE, box, 1)
        text(dst, f"{i + 1:02}", x + 13, y + 22, 20, "code", BRASS if next_round else RED)
        text(dst, s.calendar[i].replace("_", " ").upper(), x + 48, y + 22, 21, "title", ink, max_w=176, spacing=1)
        _course(dst, book, i, (x + 64, y + 72), (111, 62), ink)
        if i < completed:
            event = s.records[i]
            winner = event.winner
            name, colour = "-", INK
            if winner is not None:
                if s.register:
                    name = s.register.names[event.entry.people[winner]].split()[-1].upper()
                    colour = current().colours[event.entry.owners[winner]]
                else:
                    name, colour = current().field[winner].short, current().colour(winner)
            text(
                dst,
                "WINNER" if winner is not None else "NO FINISH",
                x + 131,
                y + 57,
                13,
                "code",
                DIM,
                spacing=1,
            )
            text(
                dst,
                name,
                x + 131,
                y + 85,
                18,
                "code",
                colour,
                max_w=97,
            )
        elif next_round:
            flag(dst, x + 142, y + 52, BRASS, 6)
            text(dst, "NEXT UP", x + 141, y + 90, 15, "code", WHITE)
        else:
            text(dst, "TO RUN", x + 140, y + 74, 14, "code", DIM, spacing=1)
    pg.draw.rect(dst, DARK, (805, 170, 417, 486))
    teams = s.standings(teams=True)
    title = "FINAL STANDINGS" if s.complete else f"ROUND {completed + 1:02}    /    12"
    text(dst, title, 833, 205, 17, "code", BRASS, spacing=1)
    text(
        dst,
        "SEASON COMPLETE" if s.complete else s.calendar[completed].replace("_", " ").upper(),
        832,
        250,
        40,
        "title",
        WHITE,
        max_w=366,
    )
    if s.complete:
        text(dst, f"The {current().year} titles have been decided.", 833, 293, 17, "code", MINT)
    else:
        cp = s.checkpoint or {}
        detail = (
            "Grand Prix paused"
            if "race" in cp
            else "Grid confirmed"
            if "grid" in cp
            else "Practice complete"
            if cp.get("attempt")
            else "Practice and qualifying"
        )
        text(dst, detail.upper(), 833, 293, 16, "code", MINT, spacing=1)
    rule(dst, 833, 316, 1194, 316, (86, 116, 107))
    text(dst, current().teams[0].upper(), 833, 347, 18, "code", WHITE, spacing=1)
    text(dst, "PTS", 1194, 347, 16, "code", MINT, "right")
    for j, (index, rows) in enumerate(((0, teams), (0, s.standings()), (1, s.standings()))):
        y = 389 + 43 * j
        pos, row = next((n, r) for n, r in enumerate(rows, 1) if r.index == index)
        text(dst, f"P{pos}" if completed else "--", 833, y, 19, "code", BRASS)
        text(
            dst,
            "Constructors" if j == 0 else s.register.names[index] if s.register else current().field[index].name,
            892,
            y,
            21,
            "strong",
            WHITE,
            max_w=238,
        )
        text(dst, row.points, 1195, y, 22, "code", WHITE, "right")
    rule(dst, 833, 503, 1194, 503, (86, 116, 107))
    if completed:
        diff = teams[0].points - next(r.points for r in teams if not r.index)
        msg = (
            f"{diff} PTS BEHIND {current().teams[teams[0].index].upper()}"
            if diff
            else (
                "LEVEL ON POINTS"
                if teams[0].points == teams[1].points
                else f"{current().teams[0].upper()} LEAD BY {teams[0].points - teams[1].points} PTS"
            )
        )
    else:
        msg = "TOP TEN DRIVER SCORES COUNT"
    text(dst, msg, 833, 539, 16, "code", MINT, max_w=366, spacing=1)


def _standings(dst, s, teams, n):
    rows = s.standings(teams)
    old = {row.index: k for k, row in enumerate(s.standings(teams, n - 1))} if n > 1 else {}
    text(dst, ("CONSTRUCTORS'" if teams else "DRIVERS'") + " CHAMPIONSHIP", 51, 198, 37, "title")
    label = "FINAL" if s.complete else f"AFTER ROUND {n:02}" if n else "BEFORE ROUND 01"
    text(dst, label, 1220, 199, 18, "code", TEAL, "right", spacing=2)
    pg.draw.rect(dst, INK, (51, 233, 1170, 38))
    for x, label in [
        (73, "POS"),
        (148, "TEAM" if teams else "DRIVER"),
        (349, "GAP"),
        (924, "W"),
        (974, "POD"),
        (1026, "POLE"),
        (1079, "FL"),
        (1126, "OUT"),
        (1188, "PTS"),
    ]:
        text(dst, label, x, 252, 14, "code", WHITE, "center")
    for j in range(12):
        text(
            dst,
            f"{j + 1:02}",
            412 + j * 42,
            252,
            15,
            "code",
            GOLD if j < n else (163, 181, 167),
            "center",
        )
    if s.register:
        return _registered(dst, s, teams, rows)
    height = 104 if teams else 52
    for k, r in enumerate(rows):
        i = r.index
        y = 271 + height * k
        cy = y + height // 2
        colour = current().colours[i if teams else i // 2]
        if i < (1 if teams else 2):
            pg.draw.rect(dst, current().tint, (51, y, 1170, height))
        if k:
            rule(dst, 51, y, 1221, y, LINE)
        text(dst, k + 1 if n else "-", 74, cy, 23, "title", INK, "center")
        move = old.get(i, k) - k
        if move:
            text(dst, f"{move:+}", 104, cy, 15, "code", TEAL if move > 0 else RED, "center")
        if teams:
            text(dst, current().teams[i].upper(), 124, cy - 20, 24, "title", colour, max_w=181)
            text(
                dst,
                f"{current().field[i * 2].short} / {current().field[i * 2 + 1].short}",
                124,
                cy + 20,
                15,
                "code",
                DIM,
                max_w=184,
            )
        else:
            pg.draw.rect(dst, colour, (121, cy - 14, 36, 28))
            text(dst, f"{i + 7:02}", 139, cy, 16, "code", WHITE, "center")
            text(dst, current().field[i].name, 169, cy - 9, 19, "strong", INK, max_w=149)
            text(
                dst,
                current().teams[i // 2].upper(),
                169,
                cy + 13,
                13,
                "code",
                colour,
                max_w=147,
                spacing=1,
            )
        text(
            dst, f"-{rows[0].points - r.points}" if n and k else "-", 350, cy, 16, "code", DIM, "center"
        )
        for j in range(12):
            xx = 412 + 42 * j
            if j >= n:
                text(dst, "-", xx, cy, 17, "code", LINE, "center")
                continue
            v = r.scores[j]
            won = s.records[j].winner
            win = won is not None and (won // 2 if teams else won) == i
            if win:
                pg.draw.rect(dst, GOLD, (xx - 15, cy - 15, 30, 30))
            text(dst, v, xx, cy, 18, "code", INK if v else RED, "center")
            if j in r.dropped:
                rule(dst, xx - 11, cy + 9, xx + 11, cy - 9, RED, 2)
        for x, value in zip(
            (924, 974, 1026, 1079, 1126), (r.wins, r.podiums, r.poles, r.fastest, r.retirements)
        ):
            text(dst, value, x, cy, 17, "code", DIM, "center")
        text(
            dst,
            r.points,
            1186,
            cy,
            25,
            "title",
            current().colours[0] if i < (1 if teams else 2) else INK,
            "center",
        )
    for x in (390, 895, 1151):
        rule(dst, x, 271, x, 583, LINE)
    rule(dst, 51, 583, 1221, 583, INK)
    pg.draw.rect(dst, GOLD, (51, 603, 17, 17))
    text(dst, "Race win", 79, 612, 16, "strong", INK)
    text(
        dst,
        "W  Wins      POD  Podiums      FL  Fastest laps      OUT  Retirements",
        230,
        612,
        16,
        "code",
        DIM,
    )
    text(
        dst,
        "Round scores include both cars. Driver discards do not reduce constructor points."
        if teams
        else "Only the best ten scores count. A red strike marks a dropped score.",
        51,
        646,
        17,
        "strong",
        TEAL,
    )
    text(dst, "9   6   4   3   2   1", 1220, 646, 18, "code", INK, "right")


def _registered(dst, s, teams, rows):
    reg = s.register
    height = min(68, 318 // len(rows))
    for rank, row in enumerate(rows):
        i = row.index
        owner = i if teams else reg.team_for(i, s.records)
        name = reg.teams[i] if teams else reg.names[i]
        colour = current().colours[owner]
        y = 271 + rank * height
        cy = y + height//2
        if owner == 0:
            pg.draw.rect(dst, current().tint, (51, y, 1170, height))
        rule(dst, 51, y, 1220, y)
        pg.draw.rect(dst, colour, (99, y+3, 6, height-6))
        text(dst, rank+1, 73, cy, 19, "title", INK, "center")
        text(dst, name, 117, cy if height < 41 else cy-10, 18, "strong", INK, max_w=193)
        if height >= 41:
            subtitle = f"{row.starts} race starts" if teams else reg.teams[owner]
            text(dst, subtitle.upper(), 117, cy+10, 14, "code", TEAL, max_w=193)
        gap = rows[0].points - row.points
        text(dst, "-" + str(gap) if gap else "–", 349, cy, 16, "code", DIM, "center")
        for j, score in enumerate(row.scores):
            x = 412 + j*42
            race = s.records[j]
            entered = race.entry.indices(i, teams)
            dropped = j in row.dropped
            status = str(score) if entered else "·"
            if entered and all(race.finish[t] is None for t in entered):
                status = "R"
            text(dst, status, x, cy, 16, "code", RED if dropped else INK, "center")
            if dropped:
                rule(dst, x-12, cy, x+12, cy, RED, 1)
        for x, value in zip((924, 974, 1026, 1079, 1126),
                            (row.wins, row.podiums, row.poles, row.fastest, row.retirements), strict=True):
            text(dst, value, x, cy, 16, "code", DIM, "center")
        text(dst, "DSQ" if teams and owner in reg.excluded else row.points, 1188, cy, 21, "title",
             RED if teams and owner in reg.excluded else TEAL if owner == 0 else INK, "center")
    rule(dst, 51, 593, 1220, 593, INK)
    desc = ("Only nominated cars score. Every round counts." if teams else
            f"Best {12-reg.drop} scores count. Crossed scores are dropped.")
    text(dst, desc, 51, 620, 18, "strong", TEAL, max_w=750)
    text(dst, "R   Retired     ·   No start      Select a round to open the race report.", 51, 649, 16, "code", DIM)
    text(dst, "P1 TO P6    /    " + "   ".join(map(str, reg.scale)), 1220, 620, 17, "code", INK, "right")


def _race(dst, book):
    s, i = book.season, book.number
    r = s.records[i]
    text(dst, f"{i + 1:02}", 51, 201, 43, "title", RED)
    text(dst, r.track.replace("_", " ").upper() + " GRAND PRIX", 132, 201, 40, "title", INK, max_w=638)
    label = r.weather
    c = getattr(book, "career", None)
    if s.register and c and c.world and c.world.tribunal.pending(current().year, i+1):
        label += "    /    PROVISIONAL"
    text(dst, label, 1218, 200, 18, "code", TEAL, "right", spacing=2)
    pg.draw.rect(dst, DARK, (51, 239, 1170, 38))
    if current().year >= 1968:
        text(dst, "WINGS", 1045, 258, 16, "code", WHITE)
    for x, label in (
        (64, "POS"),
        (136, "DRIVER"),
        (389, "GRID"),
        (499, "QUALIFYING"),
        (693, "LAPS"),
        (828, "TIME / GAP"),
        (1160, "PTS"),
    ):
        text(dst, label, x, 258, 16, "code", WHITE, spacing=1)
    for k, car in enumerate(r.order):
        y = 304 + k * 49
        if car < 2:
            pg.draw.rect(dst, current().tint, (51, y - 24, 1170, 48))
        rule(dst, 51, y - 24, 1220, y - 24)
        colour = current().colour(car)
        text(dst, str(k + 1) if r.finish[car] is not None else "OUT", 64, y, 21, "title", INK)
        pg.draw.rect(dst, colour, (136, y - 14, 41, 28))
        text(dst, f"{car + 7:02}", 156, y, 17, "code", WHITE, "center")
        text(dst, current().field[car].name, 193, y, 21, "strong", INK, max_w=185)
        text(dst, r.grid.index(car) + 1, 409, y, 20, "code", INK, "center")
        text(dst, lap_time(r.qualifying[car]), 499, y, 19, "code", TEAL if r.pole == car else INK)
        text(dst, r.laps[car], 712, y, 19, "code", INK, "center")
        if r.finish[car] is None:
            stamp = r.reasons[car] or "Retired"
        elif car == r.winner:
            stamp = lap_time(r.finish[car])
        elif r.laps[car] < s.laps:
            stamp = f"+{s.laps - r.laps[car]} LAP" + ("S" if s.laps - r.laps[car] > 1 else "")
        else:
            stamp = f"+{r.finish[car] - r.finish[r.winner]:.3f}s"
        text(dst, stamp, 828, y, 19, "code", RED if r.finish[car] is None else INK, max_w=196)
        if current().year >= 1968:
            text(dst, trim(current().wings[car]), 1045, y, 16, "code", TEAL)
        nominated = not r.entry or r.entry.nominated[car]
        pts = str(r.points[car]) + ("" if nominated else "*")
        text(dst, pts, 1178, y, 23, "title", INK if nominated else RED, "center")
    rule(dst, 51, 574, 1220, 574, INK)
    owners = sorted(set(r.entry.owners)) if r.entry else range(3)
    width = 1170 // len(owners)
    for pos, j in enumerate(owners):
        team = current().teams[j]
        x = 53 + width * pos
        score = r.entry.scoring(r, j) if r.entry else sum(r.points[2*j:2*j+2])
        text(dst, team.upper(), x, 611, 21, "title", current().colours[j], max_w=width-105)
        text(dst, f"{score} PTS", x + width - 23, 611, 19, "code", INK, "right")
    if r.entry and not all(r.entry.nominated):
        text(dst, "* DRIVER ONLY", 643, 649, 15, "code", RED, "center")
    if r.fastest:
        text(
            dst,
            f"FASTEST LAP    {current().field[r.fastest[0]].name.upper()}    {lap_time(r.fastest[1])}",
            53,
            649,
            16,
            "code",
            TEAL,
        )
    if r.pole is not None:
        text(
            dst, "POLE    " + current().field[r.pole].name.upper(), 1219, 649, 16, "code", TEAL, "right"
        )
    text(dst, "LEFT / RIGHT    Race results", 308, 710, 16, "code", DIM)
