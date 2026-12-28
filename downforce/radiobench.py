"""Eight radio calls through the same transmitter and headsets as the race."""

from math import exp

import numpy as np
import pygame as pg

from .draw import DARK, DIM, GOLD, RED, WHITE, rule, text
from .identity import current
from .radio_data import RadioCall

_CALLS = (
    ("CHECK", "engineer", 0, "RADIO CHECK."),
    ("CAR 07", "driver", 7, "SEVEN. LOUD AND CLEAR."),
    ("CAR 08", "driver", 8, "EIGHT. COPY."),
    ("PUSH", "engineer", 8, "EIGHT, PUSH NOW."),
    ("RAIN", "driver", 7, "RAIN ON TRACK."),
    ("BOX", "engineer", 7, "SEVEN, BOX THIS LAP."),
    ("CREW", "crew", 7, "TYRES READY."),
    ("RELEASE", "crew", 7, "GO, GO, GO."),
)
PRESETS = tuple(name for name, *_ in _CALLS)
SPAN = 3.0
DURATION = len(PRESETS) * SPAN
_MINT = (144, 248, 192)
_FACE = pg.Rect(95, 220, 319, 140)
_PIVOT = pg.Vector2(_FACE.centerx, 355)


def demo(car, elapsed, loops=0):
    """A call keeps one serial until the chapter changes or its loop wraps."""
    index = min(len(PRESETS) - 1, max(0, int(elapsed / SPAN)))
    _, speaker, number, words = _CALLS[index]
    return 0.0, RadioCall(
        speaker, number, words, serial=index + 1 + loops * len(PRESETS)
    )


def _unit(ratio):
    return pg.Vector2(0, -1).rotate(128 * ratio - 64)


def panel(dst):
    """A backlit moving-coil meter. The right-hand scope is shared by every rig."""
    text(dst, "TEAM RADIO", 89, 176, 17, "code", WHITE, spacing=2)
    for size, colour in ((14, DIM), (10, (6, 22, 22)), (5, (118, 109, 78))):
        pg.draw.rect(dst, colour, _FACE.inflate(size, size), border_radius=5)
    for i in range(_FACE.h):
        light = 1 - ((i - 60) / 84) ** 2
        tint = (
            226 + round(28 * light),
            185 + round(44 * light),
            102 + round(55 * light),
        )
        rule(dst, _FACE.left, _FACE.y + i, _FACE.right - 1, _FACE.y + i, tint)
    # The sweep is linear in voltage, with decibel marks on a compressed scale.
    arc = [_PIVOT + _unit(i / 100) * 113 for i in range(101)]
    pg.draw.lines(dst, DARK, False, arc[:72], 3)
    pg.draw.lines(dst, RED, False, arc[71:], 4)
    for db in range(-20, 4):
        u = _unit(10 ** ((db - 3) / 20))
        colour = RED if db >= 0 else DARK
        if db not in (-20, -10, -7, -5, -3, -1, 0, 1, 2, 3):
            pg.draw.aaline(dst, colour, _PIVOT + u * 106, _PIVOT + u * 113)
            continue
        rule(dst, *(_PIVOT + u * 100), *(_PIVOT + u * 115), colour, 2)
        xy = _PIVOT + u * 127
        text(dst, f"{db:+d}" if db > 0 else db, *xy, 15, "code", colour, "center")
    text(dst, "VU", _PIVOT.x, 296, 26, "title", DARK, "center", spacing=2)
    for x in (114, 395):
        pg.draw.circle(dst, (156, 128, 74), (x, 339), 6)
        pg.draw.circle(dst, (99, 82, 47), (x, 339), 6, 1)
        rule(dst, x - 3, 342, x + 3, 336, (87, 76, 51), 2)
    rule(dst, 89, 383, 692, 383, (63, 95, 91))


class Meter:
    """Drive the lamp directly, but let the moving coil settle over a syllable."""

    def __init__(self):
        self.level = 0.0
        self.elapsed = None

    def read(self, block, elapsed):
        if block is None or not len(block):
            self.level, self.elapsed = 0.0, None
            return False
        target = np.sqrt(np.mean(block.astype("f") ** 2))
        dt = elapsed - self.elapsed if self.elapsed is not None else 0.04
        if dt < 0:
            self.level, dt = 0.0, 0.04
        tau = 0.07 if target > self.level else 0.14
        self.level += (target - self.level) * (1 - exp(-dt / tau))
        self.elapsed = elapsed
        return target > 30


def _needle(dst, level):
    # Reference 0 VU to -18 dBFS, leaving headroom for switch transients.
    ratio = min(1.0, level / (32768 * 10 ** (-15 / 20)))
    tip = _PIVOT + _unit(ratio) * 116
    rule(dst, *(_PIVOT + (3, 0)), *(tip + (3, 0)), (183, 145, 80), 1)
    pg.draw.aaline(dst, DARK, _PIVOT, tip)
    pg.draw.aaline(dst, DARK, _PIVOT + (1, 0), tip + (1, 0))
    pg.draw.circle(dst, DARK, _PIVOT, 12)
    pg.draw.circle(dst, (77, 75, 54), _PIVOT, 6)
    pg.draw.circle(dst, (161, 147, 103), _PIVOT, 3)


def _lamp(dst, x, label, colour, live):
    pg.draw.circle(dst, (60, 84, 80), (x, 176), 12)
    pg.draw.circle(dst, (6, 22, 22), (x, 176), 10)
    pg.draw.circle(dst, colour if live else (53, 68, 62), (x, 176), 7)
    if live:
        pg.draw.circle(dst, WHITE, (x - 2, 174), 2)
    text(
        dst,
        label,
        x + 19,
        176,
        18,
        "code",
        colour if live else (152, 177, 164),
        spacing=1,
    )


def draw(dst, call, elapsed, looping, block, driver, meter):
    """TX and RX indicate the active side of the selected headset."""
    active = meter.read(block, elapsed)
    _needle(dst, meter.level)
    sending = call and call.speaker == ("driver" if driver else "engineer")
    _lamp(dst, 295, "TX", GOLD, active and sending)
    _lamp(dst, 375, "RX", _MINT, active and not sending)
    title = "SELECT A CALL"
    channel = "TEAM"
    status = "STANDBY"
    route = "BOTH CARS"
    clock = "24.0 s"
    colour = _MINT
    if call:
        index = int(elapsed / SPAN)
        if call.number:
            number = f"{call.number:02}"
            channel = "CH " + number
            car = current().field[call.number - 7].name.upper()
        else:
            car = "BOTH CARS"
        source, target = {
            "engineer": ("ENGINEER", car),
            "driver": (car, "PIT WALL"),
            "crew": ("PIT CREW", car),
        }[call.speaker]
        route = source + "  →  " + target
        title = call.text
        colour = GOLD if sending else _MINT
        status = f"{index + 1:02}   /   {PRESETS[index]}   /   {'LOOP' if looping else 'SWEEP'}"
        t = elapsed - index * SPAN
        clock = f"{t:.1f} s" if looping else f"{elapsed:.1f} s"
    pg.draw.rect(dst, colour, (89, 397, 83, 27), border_radius=2)
    text(dst, channel, 130, 410, 17, "code", DARK, "center", spacing=1)
    text(dst, route, 189, 410, 18, "code", WHITE, max_w=503, spacing=1)
    text(dst, title, 89, 452, 39, "title", WHITE, max_w=602, spacing=1)
    rule(dst, 89, 484, 691, 484, (54, 88, 80), 3)
    if call:
        rule(dst, 89, 484, 89 + round(602 * t / SPAN), 484, colour, 3)
    text(dst, status, 89, 506, 16, "code", WHITE, spacing=1)
    text(dst, clock, 691, 506, 17, "code", colour, "right", cache=False)
