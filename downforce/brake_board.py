"""Frozen brake readings for the two team cars in physical wheel order."""

import pygame as pg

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
    lap_time,
    rule,
    text,
)
from .identity import current

COOL = (116, 196, 238)
MINT = (144, 232, 185)
HOT = (255, 126, 86)
SILVER = (186, 206, 195)
WIDTH = 578


def _condition(brakes, k, failures):
    if max(brakes.crack[k], brakes.disc_wear[k], brakes.pad_wear[k]) >= 1:
        return "FAILED", HOT
    if failures and brakes.temperature[k] > brakes.critical:
        return "CRITICAL", HOT
    if brakes.fade[k] > 0:
        return "FADING", GOLD
    if brakes.crack[k] > 0:
        return "CRACKED", HOT
    if brakes.temperature[k] < brakes.spec.cold:
        return "COLD", COOL
    if brakes.efficiency[k] < 1 and not brakes.failed:
        return "WORN", GOLD
    return "IN RANGE", MINT


def _disc(dst, x, y, corner, ink):
    """Ventilated rotor with the wheel code on the hub."""
    rotor = pg.Surface((204, 204), pg.SRCALPHA)
    centre = pg.Vector2(102, 102)
    pg.draw.circle(rotor, ink, centre, 99, 34)
    pg.draw.circle(rotor, DARK, centre, 93, 3)
    for i in range(18):
        axis = pg.Vector2(1, 0).rotate(20 * i)
        for radius, angle in ((74, 0), (85, 5)):
            pg.draw.circle(rotor, DARK, centre + axis.rotate(angle) * radius, 4)
    pg.draw.circle(rotor, ink, centre, 59, 2)
    dst.blit(pg.transform.smoothscale(rotor, (68, 68)), (x - 34, y - 34))
    text(dst, corner, x, y, 21, "code", WHITE, "center")


def _reading(dst, x, y, value, ink):
    # Reserve 100% for the actual wear limit, even just before a failure.
    label = f"{value:.0%}"
    if 0 < value < 0.01:
        label = "<1%"
    elif 0.99 < value < 1:
        label = ">99%"
    text(dst, label, x, y - 4, 19, "code", ink, "center")
    pg.draw.rect(dst, LINE, (x - 35, y + 11, 70, 4))
    pg.draw.rect(dst, ink, (x - 35, y + 11, round(70 * value), 4))


def _location(run, i):
    if not hasattr(run, "race"):
        return {"WAIT": "WAITING", "OUT": "OUT LAP", "FLY": "FLYING"}.get(
            run.status[i], run.status[i]
        )
    if i not in run.race.active:
        return "RETIRED" if i in run.race.retired else "FINISHED"
    if run.pits.visits[i]:
        return "IN PITS"
    return "ON GRID" if run.countdown else "ON TRACK"


def _car(dst, run, i, x):
    brakes = run.cars[i].brakes
    driver = "YOU" if getattr(run, "human", None) == i else run.field[i].name.upper()
    pg.draw.rect(dst, PAPER, (x, 151, WIDTH, 527))
    pg.draw.rect(dst, INK, (x, 151, WIDTH, 527), 1)
    pg.draw.rect(dst, current().colours[0], (x, 151, WIDTH, 45))
    pg.draw.rect(dst, DARK, (x, 151, 58, 45))
    text(dst, f"{i + 7:02}", x + 29, 173, 27, "title", WHITE, "center")
    text(dst, driver, x + 74, 173, 24, "title", WHITE, max_w=212)
    if brakes is None:
        text(dst, "NO BRAKE READINGS", x + WIDTH // 2, 408, 20, "code", DIM, "center")
        return
    text(
        dst,
        f"{brakes.material.upper()} DISCS",
        x + WIDTH - 18,
        173,
        17,
        "code",
        WHITE,
        "right",
    )
    if brakes.failed:
        pg.draw.rect(dst, RED, (x + 298, 158, 121, 31))
        text(dst, "FAILURE", x + 358, 173, 17, "code", WHITE, "center", spacing=1)
    else:
        text(dst, _location(run, i), x + 358, 173, 16, "code", GOLD, "center")

    pg.draw.rect(dst, DARK, (x, 196, WIDTH, 202))
    for y, label in ((243, "WHEEL"), (301, "DISC"), (332, "STATUS"), (373, "RIM")):
        text(dst, label, x + 19, y, 16, "code", SILVER, spacing=1)
    rule(dst, x + 15, 352, x + WIDTH - 16, 352, DIM)
    for j, label in enumerate(
        ("EFFICIENCY", "FADE", "PAD WEAR", "DISC WEAR", "CRACKS")
    ):
        y = 421 + 44 * j
        text(dst, label, x + 19, y, 16, "code", INK, spacing=1)
        rule(dst, x + 15, y + 22, x + WIDTH - 16, y + 22, LINE)
    for k, corner in enumerate(("FL", "FR", "RL", "RR")):
        cx = x + 185 + 109 * k
        status, ink = _condition(brakes, k, run.brake_failures)
        _disc(dst, cx, 243, corner, ink)
        text(
            dst, f"{brakes.temperature[k]:.0f}°C", cx, 301, 26, "code", WHITE, "center"
        )
        text(dst, status, cx, 332, 16, "code", ink, "center")
        text(dst, f"{brakes.rim[k]:.0f}°C", cx, 373, 19, "code", WHITE, "center")
        _reading(dst, cx, 421, brakes.efficiency[k], RED if brakes.failed else TEAL)
        _reading(dst, cx, 465, brakes.fade[k], RED if brakes.fade[k] else DIM)
        _reading(dst, cx, 509, brakes.pad_wear[k], INK)
        _reading(dst, cx, 553, brakes.disc_wear[k], INK)
        _reading(dst, cx, 597, brakes.crack[k], RED if brakes.crack[k] else DIM)
    window = f"DISC RANGE  {brakes.spec.cold}–{brakes.spec.hot}°C"
    text(dst, window, x + 19, 634, 16, "code", TEAL)
    risk = (
        f"CRACK RISK ABOVE {brakes.critical}°C"
        if run.brake_failures
        else "BRAKE FAILURES OFF"
    )
    text(
        dst,
        risk,
        x + WIDTH - 18,
        634,
        16,
        "code",
        RED if run.brake_failures else DIM,
        "right",
    )
    setup = brakes.setup
    pg.draw.rect(dst, INK, (x, 649, WIDTH, 29))
    text(dst, f"BIAS  {setup.bias}% FRONT", x + 19, 664, 16, "code", WHITE)
    text(dst, f"{setup.pressure} BAR", x + 289, 664, 16, "code", WHITE, "center")
    text(
        dst,
        f"DUCTS  F{setup.front}  R{setup.rear}",
        x + WIDTH - 18,
        664,
        16,
        "code",
        WHITE,
        "right",
    )


def report(run, name):
    """Render a snapshot without refreshing the model or advancing the clock."""
    dst = pg.Surface((W, H))
    drawing_board(dst, "PAUSED", "BRAKES    /    PIT WALL")
    text(dst, name, 48, 115, 38, "title", INK, max_w=404)
    if hasattr(run, "race"):
        session = f"LAP {run.lap:02} / {run.laps:02}"
        elapsed = run.race.elapsed
    else:
        session = "QUALIFYING" if run.qualifying else "FREE PRACTICE"
        elapsed = run.elapsed
    text(dst, session, 626, 116, 18, "code", DIM, "right")
    text(dst, f"AIR  {run.climate.ambient:.1f}°C", 654, 116, 18, "code", TEAL)
    text(dst, f"ELAPSED   {lap_time(elapsed)}", 1232, 116, 18, "code", DIM, "right")
    _car(dst, run, 0, 48)
    _car(dst, run, 1, 654)
    rule(dst, 23, 691, 1255, 691, INK)
    text(dst, "F2   Close report", 48, 721, 16, "code", DIM)
    return dst
