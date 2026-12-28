"""The race entry form and finishers' sheet."""

import pygame as pg

from . import tv89
from .draw import (
    DARK,
    DIM,
    INK,
    LINE,
    PAPER,
    RED,
    TEAL,
    H,
    W,
    flag,
    lap_time,
    paper,
    rule,
    text,
)
from .garage import track_name
from .neural import PACES

LAPS = (1, 3, 5)
SETUP_ACTIONS = [
    ("pace-", (785, 270, 55, 48), "<"),
    ("pace+", (1165, 270, 55, 48), ">"),
    ("laps-", (785, 375, 55, 48), "<"),
    ("laps+", (1165, 375, 55, 48), ">"),
    ("garage", (785, 608, 110, 69), "BACK"),
    ("race", (908, 608, 312, 69), "TO GRID", "ENTER"),
]
RESULT_ACTIONS = [
    ("garage", (344, 528, 166, 59), "GARAGE   G"),
    ("setup", (522, 528, 158, 59), "SETUP"),
    ("reset", (692, 528, 244, 59), "REMATCH", "R"),
]


def entry(dst, practice, pace, distance, waiting):
    track = practice.road.track
    area = pg.Rect(754, 80, 500, 616)
    dst.blit(paper(), area, area)
    text(dst, "RACE SETUP", 785, 119, 16, "code", RED, spacing=2)
    text(dst, track_name(track.path).upper(), 785, 175, 50, "title", INK, max_w=427)
    rule(dst, 785, 215, 1220, 215, LINE)
    for y, label, value, hint in [
        (245, "RIVAL PACE", PACES[pace].upper(), "LEFT / RIGHT"),
        (350, "DISTANCE", "1 LAP" if distance == 1 else f"{distance} LAPS", "UP / DOWN"),
    ]:
        text(dst, label, 785, y, 16, "code", DIM, spacing=2)
        text(dst, hint, 1220, y, 15, "code", DIM, "right")
        text(dst, value, 1002, y + 49, 33, "title", INK, "center", 278, 1)
    rule(dst, 785, 447, 1220, 447, LINE)
    text(dst, "09   /   PRACTICE", 785, 477, 17, "code", RED, spacing=1)
    done = practice.done.is_set()
    if done and practice.best:
        state = "READY" if practice.best.clean else "RUNOFF"
        desc = "Best practice lap" if practice.best.clean else "Best valid lap"
        value = lap_time(practice.best.lap)
    elif done:
        state, desc, value = "UNPROVEN", "No valid practice lap", "CAUTION"
    else:
        state = "ON TRACK"
        desc = "Finding a safe pace"
        value = f"RUN  {min(3, len(practice.results) + 1):02}"
    text(dst, state, 1220, 477, 17, "code", TEAL, "right", spacing=1)
    text(dst, desc, 785, 519, 22, "strong", INK, max_w=249)
    text(dst, value, 1220, 519, 27, "code", INK, "right")
    hint = (
        "Going to grid after practice..." if waiting else "You start in first gear. Hold W to launch."
    )
    text(dst, hint, 785, 571, 18, "strong", DIM, max_w=435)


def classification(dst, session):
    race = session.race
    vintage = session.vintage
    write = tv89.text if vintage else text
    ink, dim, edge = (tv89.WHITE, tv89.GOLD, tv89.RULE) if vintage else (INK, DIM, LINE)
    shade = pg.Surface((W, H), pg.SRCALPHA)
    shade.fill((*tv89.NAVY, 142) if vintage else (*DARK, 160))
    dst.blit(shade, (0, 0))
    if vintage:
        tv89.plate(dst, (308, 134, 664, 490), (20, 126, 184))
        tv89.checks(dst, 344, 175, 30)
    else:
        pg.draw.rect(dst, PAPER, (308, 134, 664, 490))
        pg.draw.rect(dst, INK, (316, 142, 648, 474), 1)
        flag(dst, 344, 171)
    write(dst, "RACE RESULT", 390, 180, 18, "code", dim if vintage else RED, spacing=2)
    title = f"{session.name}   /   {race.laps} LAP" + ("S" if race.laps > 1 else "")
    write(dst, title, 936, 180, 18, "code", ink if vintage else dim, "right", 372)
    if session.pilot:
        names = ("07   ARDEN", "09   VALLI")
        headline = "VALLI WINS" if race.winner else "ARDEN WINS"
        detail = "DF-89   /   SPRINT"
    else:
        names = ("07   YOU", "09   NEURAL AI")
        headline = "VICTORY" if race.winner == 0 else "SECOND PLACE"
        detail = f"RIVAL   /   {PACES[session.pace].upper()}"
    write(dst, headline, 344, 242, 57, "title", dim if vintage else ink)
    rule(dst, 344, 289, 936, 289, edge if vintage else ink)
    for x, label, align in [
        (344, "POS", "left"),
        (416, "DRIVER", "left"),
        (739, "BEST LAP", "right"),
        (936, "TIME / GAP", "right"),
    ]:
        write(dst, label, x, 313, 16, "code", dim, align, spacing=1)
    for pos, i in enumerate((race.winner, 1 - race.winner)):
        y = 357 + 58 * pos
        col = tv89.MINT if vintage else (TEAL if i == 0 else RED)
        write(dst, f"0{pos + 1}", 344, y, 29, "title", col)
        write(dst, names[i], 416, y, 21, "code", ink if vintage else col)
        write(dst, lap_time(session.race_bests[i]), 739, y, 22, "code", ink, "right")
        if pos == 0:
            label = lap_time(race.finish[i])
        elif race.finish[i] is None:
            label = f"+{max(1, round(abs(race.gap)))} m"
        else:
            label = f"+{race.finish[i] - race.finish[race.winner]:.3f} s"
        write(dst, label, 936, y, 22, "code", ink, "right")
        rule(dst, 344, y + 29, 936, y + 29, edge)
    write(dst, detail, 344, 482, 16, "code", dim, spacing=1)
    write(dst, f"CAR CONTACTS   {session.contacts:02}", 936, 482, 16, "code", dim, "right", spacing=1)
