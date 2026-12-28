"""Front and rear wheel rates, damper curves, roll stiffness and static ride."""

from dataclasses import replace
from functools import lru_cache
from math import cos, pi

import pygame as pg

from . import geometry_desk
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
    lap_time,
    rule,
    text,
    toggle,
)
from .garage import button
from .identity import identity
from .suspension import FIELDS, LIMITS, SuspensionState, factory, minimum_height

MINT = (134, 232, 190)
STEEL = (157, 190, 183)
GRID = (32, 57, 59)
AXLES = ("front", "rear")
NAMES = (
    "Spring rate",
    "Bump damping",
    "Rebound damping",
    "Anti-roll bar",
    "Ride height",
)
UNITS = ("N/mm", "N·s/m", "N·s/m", "N/mm", "mm")
HELP = (
    "Stiffer springs resist dive and squat. Softer springs let the wheels follow rough surfaces.",
    "Bump controls compression. Too much damping can unsettle the tyre over a kerb.",
    "Rebound slows the spring as it extends. Too much can hold the car down over repeated bumps.",
    "A stiffer bar reduces body roll and shifts more lateral load transfer to that axle.",
    "Lowering the car reduces weight transfer. Leave clearance for bumps and downforce.",
)
CENTRES = (899, 1116)


@lru_cache(maxsize=32)
def response(setup):
    """Trace the actual 120 Hz solver on a 600 kg reference car, with no aero."""
    rig = SuspensionState(setup)
    samples = []

    def bump(t):
        return 0.010 * (1 - cos(pi * t / 6)) if 0 < t < 12 else 0.0

    for tick in range(145):
        front, rear = bump(tick - 17), bump(tick - 35)
        rig.step(1 / 120, 600.0, 0.0, 0.0, 0.0, (front, 0.0, rear, 0.0))
        fl, _, rl, _ = rig.travel_mm
        samples.append((fl, rl, front * 1000, rear * 1000, rig.bottomed))
    return tuple(samples)


def _rig(dst, tune, row):
    """Draw the two left corners at the measured travel, magnified in section."""
    plate = pg.Surface((1012, 320), pg.SRCALPHA)
    for x, axle, travel, bump, colour in (
        (250, tune.front, row[0], row[2], MINT),
        (762, tune.rear, row[1], row[3], GOLD),
    ):
        # Static height sets spring perch position. Wheel and body move independently.
        bottom = round(271 - bump * 2.1)
        top = round(74 - (axle.height - 30) * 0.65 + (travel - bump) * 2.1)
        top = max(20, min(top, bottom - 94))
        mid = round((top + bottom) / 2)

        def line(col, p, q, w=4):
            pg.draw.line(plate, col, p, q, w)

        def disc(at, r, col):
            pg.draw.circle(plate, col, at, r)

        # Threaded damper tube and collars behind the coil.
        for i in range(-4, 6):
            line(STEEL, (x + i * 22 - 21, top - 17), (x + i * 22 - 37, top - 1), 2)
        line(WHITE, (x - 132, top), (x + 132, top), 5)
        line(WHITE, (x - 132, bottom + 13), (x + 132, bottom + 13), 5)
        for i in range(-5, 6):
            line(STEEL, (x + i * 21, bottom + 16), (x + i * 21 - 14, bottom + 29), 2)
        line(STEEL, (x, top), (x, bottom), 17)
        line(WHITE, (x - 4, top), (x - 4, bottom), 4)
        pg.draw.rect(
            plate,
            (68, 117, 113),
            (x - 24, mid - 6, 48, bottom - mid - 3),
            border_radius=6,
        )
        for dx in (-24, 24):
            line(STEEL, (x + dx, mid - 5), (x + dx, bottom - 10), 3)
        for y in (mid, bottom - 17):
            line(STEEL, (x - 27, y), (x + 27, y), 6)
        for y in (top + 20, bottom - 24):
            line(WHITE, (x - 66, y), (x + 66, y), 6)
        turns = max(4, 9 - axle.spring // 25)
        for k in range(turns):
            y1 = top + 26 + (bottom - top - 56) * k / turns
            y2 = top + 26 + (bottom - top - 56) * (k + 1) / turns
            line((36, 67, 67), (x - 50, y1), (x + 50, y2), 10)
            line(colour, (x - 49, y1), (x + 49, y2), 6)
            disc((x - 49, y1), 3, colour)
            disc((x + 49, y2), 3, colour)
        for y in (top + 7, bottom + 5):
            disc((x, y), 14, WHITE)
            disc((x, y), 8, DARK)
        for y in (top + 20, bottom - 24):
            line(STEEL, (x + 93, y), (x + 123, y), 3)
        line(colour, (x + 108, top + 20), (x + 108, bottom - 24), 3)
        for sign, y in ((1, top + 20), (-1, bottom - 24)):
            pg.draw.polygon(
                plate,
                colour,
                [(x + 108, y), (x + 99, y + sign * 15), (x + 117, y + sign * 15)],
            )
        # The small external reservoir and its return line.
        line(STEEL, (x - 108, mid + 39), (x - 108, bottom - 10), 5)
        line(STEEL, (x - 108, bottom - 10), (x - 26, bottom - 10), 5)
        pg.draw.rect(plate, (36, 69, 70), (x - 125, mid - 39, 34, 84), border_radius=7)
        pg.draw.rect(plate, STEEL, (x - 125, mid - 39, 34, 84), 3, border_radius=7)
        for j in (-26, -17, 27):
            line(colour, (x - 124, mid + j), (x - 92, mid + j), 3)
    dst.blit(pg.transform.smoothscale(plate, (506, 160)), (52, 222))


class SuspensionDesk:
    def __init__(self, origin, pair, ground, era=None, career=None):
        self.origin, self.ground, self.era, self.career = origin, ground, era, career
        self.specs = list(pair or (None, None))
        self.keep_rates = [spec is not None for spec in self.specs]
        self.geometry = False
        self.alignment = geometry_desk.AlignmentPanel()
        self.car = self.row = self.axle = 0
        self.drag = False
        self.time = 0.0
        self.hold = False
        self.best = self.recall = (None, None)

    @property
    def pair(self):
        return tuple(self.specs) if any(self.specs) else None

    @property
    def floor(self):
        return self.ground.floors[self.car]

    @property
    def current(self):
        return self.specs[self.car] or factory(self.floor)

    def bounds(self, row):
        lo, hi, step = LIMITS[FIELDS[row]]
        return (minimum_height(self.floor) if row == 4 else lo), hi, step

    def value(self, row, axle):
        return getattr(getattr(self.current, AXLES[axle]), FIELDS[row])

    def set_value(self, value):
        name, key = AXLES[self.axle], FIELDS[self.row]
        lo, hi, step = self.bounds(self.row)
        value = max(lo, min(hi, round((value - lo) / step) * step + lo))
        axle = replace(getattr(self.current, name), **{key: value})
        self.specs[self.car] = replace(self.current, **{name: axle})
        self.keep_rates[self.car] = True
        self.time = 0.0

    def update(self, seconds):
        if self.geometry:
            self.alignment.update(seconds)
        elif not self.hold:
            self.time += seconds

    def buttons(self):
        other = 1 - self.car
        items = [
            ("suspension-back", (52, 684, 171, 49), "ESC   CANCEL"),
            ("inspect", (236, 684, 187, 49), "J  INSPECT 3D"),
            ("mechanical", (488, 30, 200, 39), "S   RATES & RIDE"),
            ("geometry", (696, 30, 194, 39), "L   GEOMETRY"),
            ("stock", (435, 684, 192, 49), "R  CLEAR ANGLES" if self.geometry else "RESET CAR  R"),
            ("copy", (640, 684, 198, 49), f"C  ANGLES TO 0{7 + other}" if self.geometry else f"C   COPY TO 0{7 + other}"),
            ("suspension-fit", (851, 678, 370, 60), "APPLY SETUP", "ENTER"),
        ]
        if not self.geometry:
            items.append(("hold", (380, 512, 158, 31), "SPACE  PLAY" if self.hold else "SPACE  PAUSE"))
        if self.best[self.car] is not None:
            label = f"B   USE BEST   {lap_time(self.best[self.car])}"
            items.append(("best", (319, 101, 239, 46), label))
        for i in range(2):
            badge = "CUSTOM" if self.specs[i] else "STOCK"
            if self.geometry and not (self.specs[i] and self.specs[i].geometry):
                badge = "STOCK"
            items.append(
                (
                    f"pick-{i}",
                    (587 + i * 321, 100, 313, 49),
                    f"CAR 0{7 + i}    /    {badge}",
                )
            )
        if self.geometry:
            return items + self.alignment.buttons()
        for i, label in enumerate(("SOFT", "BALANCED", "FIRM")):
            items.append((f"preset-{i}", (587 + i * 214, 511, 206, 40), label))
        for k in range(5):
            for j, x in enumerate(CENTRES):
                for d, label in ((-1, "<"), (1, ">")):
                    items.append(
                        (
                            f"step-{k}-{j}-{'up' if d > 0 else 'down'}",
                            (x + 76 * d - 17, 219 + 57 * k, 34, 34),
                            label,
                        )
                    )
        return items

    def key(self, key):
        if key in (pg.K_s, pg.K_l):
            return "geometry" if key == pg.K_l else "mechanical"
        if self.geometry and key in geometry_desk.KEYS:
            return self.alignment.key(key)
        if key in (pg.K_UP, pg.K_DOWN):
            self.row = (self.row + (1 if key == pg.K_DOWN else -1)) % 5
        elif key == pg.K_TAB:
            self.axle ^= 1
        elif key in (pg.K_LEFT, pg.K_RIGHT):
            return (
                f"step-{self.row}-{self.axle}-{'up' if key == pg.K_RIGHT else 'down'}"
            )
        return {
            pg.K_7: "pick-0",
            pg.K_8: "pick-1",
            pg.K_c: "copy",
            pg.K_b: "best",
            pg.K_j: "inspect",
            pg.K_r: "stock",
            pg.K_1: "preset-0",
            pg.K_2: "preset-1",
            pg.K_3: "preset-2",
            pg.K_SPACE: "hold",
            pg.K_ESCAPE: "suspension-back",
            pg.K_RETURN: "suspension-fit",
            pg.K_KP_ENTER: "suspension-fit",
        }.get(key)

    def select(self, cmd):
        if cmd in ("geometry", "mechanical"):
            self.drag = self.alignment.drag = False
            self.geometry = cmd == "geometry"
            return
        if self.geometry and self.alignment.select(self, cmd):
            return
        if cmd == "hold":
            self.hold = not self.hold
            return
        if cmd == "stock":
            self.specs[self.car] = None
        elif cmd == "best" and self.best[self.car] is not None:
            self.specs[self.car] = self.recall[self.car]
        elif cmd == "copy":
            self.specs[1 - self.car] = self.specs[self.car]
            self.keep_rates[1 - self.car] = self.keep_rates[self.car]
        elif cmd in ("pick-0", "pick-1"):
            self.car = int(cmd[-1])
        elif cmd.startswith("step-"):
            _, row, axle, sign = cmd.split("-")
            self.row, self.axle = int(row), int(axle)
            self.set_value(
                self.value(self.row, self.axle)
                + self.bounds(self.row)[2] * (1 if sign == "up" else -1)
            )
        elif cmd.startswith("preset-"):
            spec = replace(factory(self.floor), geometry=self.current.geometry)
            i = int(cmd[-1])

            def preset(axle):
                return replace(
                    axle,
                    spring=axle.spring + (i - 1) * 20,
                    bar=axle.bar + (i - 1) * 10,
                    bump=axle.bump + (i - 1) * 500,
                    rebound=axle.rebound + (i - 1) * 600,
                    height=max(minimum_height(self.floor), axle.height + (1 - i) * 6),
                )

            self.specs[self.car] = replace(
                spec, front=preset(spec.front), rear=preset(spec.rear)
            )
        if cmd == "stock" or cmd.startswith("preset-") or (
            cmd == "best" and self.best[self.car] is not None
        ):
            self.keep_rates[self.car] = self.specs[self.car] is not None
        self.time = 0.0

    def adjust(self, event, logical):
        if self.geometry:
            return self.alignment.adjust(self, event, logical)
        if event.type in (pg.MOUSEBUTTONUP, pg.WINDOWFOCUSLOST):
            self.drag = False
        if event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
            x, y = logical(event.pos)
            for row in range(5):
                for j, cx in enumerate(CENTRES):
                    if abs(x - cx) <= 55 and 215 + 57 * row <= y <= 259 + 57 * row:
                        self.axle, self.row = j, row
                        self.drag = True
        elif event.type != pg.MOUSEMOTION:
            return False
        if self.drag:
            x, _ = logical(event.pos)
            lo, hi, _ = self.bounds(self.row)
            self.set_value(lo + (hi - lo) * ((x - CENTRES[self.axle] + 51) / 102))
            return True
        return False

    def _board(self, dst):
        pg.draw.rect(dst, DARK, (52, 169, 506, 388))
        for x in range(65, 554, 20):
            rule(dst, x, 170, x, 556, GRID)
        for y in range(184, 552, 20):
            rule(dst, 53, y, 557, y, GRID)
        inputs = response(self.current)
        tick = min(144, int((self.time % 4) * 40))
        sample = inputs[tick]
        for x, name, value, colour in (
            (78, "FRONT", sample[0], MINT),
            (331, "REAR", sample[1], GOLD),
        ):
            text(dst, name, x, 200, 16, "code", colour, spacing=2)
            text(
                dst,
                f"{value:+.1f} mm",
                x + 200,
                200,
                17,
                "code",
                WHITE,
                "right",
                cache=False,
            )
        rule(dst, 305, 185, 305, 370, DIM)
        _rig(dst, self.current, sample)
        rule(dst, 75, 380, 537, 380, DIM)
        text(dst, "LEFT WHEEL TRAVEL", 76, 400, 14, "code", STEEL, spacing=1)
        text(dst, "20 mm BUMP", 536, 400, 14, "code", STEEL, "right", spacing=1)
        scale = max(12, max(abs(x) for s in inputs for x in s[:2]))
        for y in (420, 458, 496):
            rule(dst, 76, y, 536, y, DIM)
        for i, colour in enumerate((MINT, GOLD)):
            trace = [
                (76 + 460 * n / 144, 458 - 37 * r[i] / scale)
                for n, r in enumerate(inputs)
            ]
            pg.draw.lines(dst, colour, False, trace, 2)
            pg.draw.aalines(dst, colour, False, trace)
            pg.draw.circle(dst, colour, trace[tick], 4)
        x = round(76 + 460 * tick / 144)
        rule(dst, x, 417, x, 500, WHITE)
        text(dst, f"{tick / 120:.2f} s", 76, 528, 16, "code", WHITE, cache=False)
        if any(row[4] for row in inputs):
            text(dst, "BOTTOMING", 180, 528, 16, "code", GOLD, spacing=1)
        else:
            text(dst, "1/3 SPEED", 180, 528, 15, "code", STEEL, spacing=1)

    def draw(self, dst, mouse):
        with identity(self.ground.year):
            drawing_board(dst, f"CAR 0{self.car + 7}   /   SETUP", "CHASSIS")
        if self.geometry:
            hover = self.alignment.draw(self, dst, mouse)
        else:
            hover = self._rates(dst, mouse)
        return self._controls(dst, mouse, hover)

    def _rates(self, dst, mouse):
        text(dst, "SUSPENSION", 52, 125, 51, "title", INK)
        if self.best[self.car] is None:
            text(dst, "BUMP TEST", 554, 128, 17, "code", TEAL, "right", spacing=2)
        self._board(dst)
        pg.draw.rect(dst, INK, (587, 169, 634, 36))
        text(dst, "ADJUSTMENT", 604, 187, 15, "code", WHITE, spacing=2)
        for j, x in enumerate(CENTRES):
            text(dst, AXLES[j].upper(), x, 187, 16, "code", WHITE, "center", spacing=2)
        hover = False
        for row, title in enumerate(NAMES):
            y = 236 + row * 57
            rule(dst, 587, y + 28, 1221, y + 28, LINE)
            text(dst, title, 589, y - 7, 18, "strong", TEAL if self.row == row else INK)
            label = UNITS[row]
            if row == 4 and minimum_height(self.floor) == 60:
                label = "mm   /   MIN 60"
            text(dst, label, 590, y + 13, 14, "code", DIM)
            for j, x in enumerate(CENTRES):
                value = self.value(row, j)
                low, high, _ = self.bounds(row)
                active = (row, j) == (self.row, self.axle)
                hot = abs(x - mouse[0]) <= 55 and abs(mouse[1] - y) <= 21
                hover |= hot
                text(dst, value, x, y - 6, 21, "code", RED if active else INK, "center")
                width = round((value - low) / (high - low) * 102)
                rule(dst, x - 51, y + 13, x + 51, y + 13, LINE, 3)
                col = RED if active or hot else TEAL
                rule(dst, x - 51, y + 13, x - 51 + width, y + 13, col, 4)
                pg.draw.circle(dst, col, (x - 51 + width, y + 13), 5)
        text(dst, NAMES[self.row].upper(), 53, 589, 17, "code", RED, spacing=2)
        text(dst, HELP[self.row], 53, 622, 19, "body", INK, max_w=837)
        text(
            dst, "TAB   Axle      ↑ ↓   Row      ← →   Adjust", 53, 651, 15, "code", DIM
        )
        status = "CUSTOM" if self.specs[self.car] else "STOCK  /  PREVIEW"
        text(dst, status, 1221, 590, 16, "code", TEAL, "right", spacing=1)
        spec = self.current

        def rate(a):
            return a.spring + 2 * a.bar

        balance = rate(spec.front) / (rate(spec.front) + rate(spec.rear))
        text(
            dst,
            f"FRONT ROLL STIFFNESS  {balance:.0%}",
            1221,
            620,
            16,
            "code",
            INK,
            "right",
        )
        text(
            dst,
            f"RAKE  {spec.rear.height - spec.front.height:+d} mm",
            1221,
            648,
            16,
            "code",
            INK,
            "right",
        )
        return hover

    def _controls(self, dst, mouse, hover):
        rule(dst, 23, 668, 1256, 668, INK)
        for cmd, box, label, *side in self.buttons():
            r = pg.Rect(box)
            hot = r.collidepoint(mouse)
            hover |= hot
            if cmd in ("geometry", "mechanical"):
                toggle(dst, r, label, hot, self.geometry == (cmd == "geometry"))
            elif cmd == "sweep":
                toggle(dst, r, label, hot, self.alignment.sweep, dark=True)
            elif cmd.startswith("pick-") or cmd == "hold":
                toggle(
                    dst,
                    r,
                    label,
                    hot,
                    cmd == f"pick-{self.car}" or (cmd == "hold" and self.hold),
                    dark=cmd == "hold",
                )
            else:
                button(dst, r, label, hot, bool(side), *side)
        return hover
