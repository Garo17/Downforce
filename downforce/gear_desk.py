"""Two-car gearbox and differential setup, with a draggable shift diagram."""

from dataclasses import replace
from functools import lru_cache
from math import ceil, floor

import pygame as pg

from .brake_board import MINT, SILVER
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
from .garage import button, track_name
from .gear_setup import (
    FINAL_MAX,
    FINAL_MIN,
    PADDLE_YEAR,
    SHIFT_MODES,
    GearSetup,
    factory,
    gear_counts,
    preset,
    preview,
    ratio_bounds,
    setup_at,
)
from .vehicle import Car

STANDARD = GearSetup()
FIELDS = ("final", "power", "coast", "preload")
NAMES = ("Final drive", "Power lock", "Coast lock", "Preload")
LIMITS = ((FINAL_MIN, FINAL_MAX, 1), (0, 100, 5), (0, 100, 5), (0, 200, 10))
HELP = (
    "A higher final drive shortens every gear and adds wheel torque.",
    "Add lock under power to limit inside wheelspin on exit.",
    "Add coast lock for stability or reduce it to help the car turn in.",
    "Preload keeps some lock as the driver comes off the throttle.",
)
LEFT, RIGHT = 842, 994
PLOT = pg.Rect(117, 224, 420, 132)
GRID = (44, 73, 73)
RPM = Car.REDLINE_RPM
REVS = tuple(range(Car.IDLE_RPM, RPM, 150)) + (RPM,)


def _rows(n):
    gears = tuple(246 + round((i + 0.5) * 234 / n) for i in range(n))
    return gears + (501, 565, 602, 639)


def _slider(y):
    return pg.Rect(LEFT - 8, y - 17, RIGHT - LEFT + 17, 34)


def _drop(speeds, i):
    return round(RPM * (1 - speeds[i] / speeds[i + 1]))


@lru_cache(maxsize=32)
def _curves(setup):
    """One full-throttle sweep per forward gear on the reference car."""
    return tuple(
        tuple(preview(setup, i, revs) for revs in REVS)
        for i in range(len(setup.ratios))
    )


def _performance(dst, setup, selected):
    curves = _curves(setup)
    for axis, x, label, step in (
        (0, 110, "WHEEL TORQUE  /  Nm", 500),
        (1, 352, "ACCELERATION  /  m/s²", 2),
    ):
        text(dst, label, x + 61, 418, 15, "code", WHITE, "center", spacing=1)
        values = [point[axis] for curve in curves for point in curve]
        low = min(0, step * floor(min(values) / step))
        high = max(step, step * ceil(max(values) / step))

        def y(value, low=low, high=high):
            return 522 - round(84 * (value - low) / (high - low))

        for value in (low, (low + high) // 2, high):
            rule(dst, x, y(value), x + 180, y(value), GRID)
            text(dst, value, x - 8, y(value), 14, "code", SILVER, "right")
        if low < 0:
            rule(dst, x, y(0), x + 180, y(0), SILVER)
        for j, revs in enumerate((Car.IDLE_RPM, "RPM", RPM)):
            at = x + 90 * j
            rule(dst, at, 438, at, 522, GRID)
            text(
                dst, revs, at - (6 if j == 2 else 0), 542, 14, "code", SILVER, "center"
            )
        for i in sorted(range(len(curves)), key=lambda k: k == selected):
            points = [
                (x + 180 * (rpm - Car.IDLE_RPM) / (RPM - Car.IDLE_RPM), y(p[axis]))
                for rpm, p in zip(REVS, curves[i])
            ]
            if i == selected:
                pg.draw.lines(dst, GOLD, False, points, 2)
            pg.draw.aalines(dst, GOLD if i == selected else MINT, False, points)


class GearDesk:
    def __init__(self, origin, pair, *, year=1967, track=None, recall=None):
        self.origin, self.year = origin, year
        self.specs = [setup_at(pair, i) for i in range(2)]
        self.recall = tuple(recall) if recall else (None, None)
        self.counts = gear_counts(year)
        self.track = track
        self.car = self.row = 0
        self.drag = False
        self.point = None

    @property
    def current(self):
        return self.specs[self.car]

    @property
    def count(self):
        return len(self.current.ratios)

    @property
    def pair(self):
        return None if self.specs == [STANDARD, STANDARD] else tuple(self.specs)

    def buttons(self):
        items = [
            ("bite-down", (450, 31, 38, 37), "-"),
            ("bite-up", (557, 31, 38, 37), "+"),
            ("shift-mode", (610, 31, 281, 37), f"D   SHIFT   /   {SHIFT_MODES[self.current.mode].upper()}"),
            ("gear-back", (52, 684, 171, 49), "ESC   CANCEL"),
            ("stock", (435, 684, 192, 49), "R   RESET CAR"),
            ("copy", (640, 684, 198, 49), f"C   COPY TO 0{8 - self.car}"),
            ("gear-fit", (851, 678, 370, 60), "APPLY SETUP", "ENTER"),
        ]
        if self.recall[self.car] is not None:
            items.append(("best", (236, 684, 187, 49), "B   USE BEST"))
        for i, spec in enumerate(self.specs):
            badge = "STANDARD" if spec == STANDARD else f"{len(spec.ratios)}-SPEED"
            items.append(
                (
                    f"pick-{i}",
                    (587 + i * 321, 100, 313, 49),
                    f"CAR 0{7 + i} / {badge} / {spec.speeds[-1] * 3.6:.0f} KM/H",
                )
            )
        for i, n in enumerate(self.counts):
            items.append((f"count-{n}", (683 + 44 * i, 169, 39, 38), str(n)))
        if self.year >= PADDLE_YEAR:
            label = "P   PADDLES" if self.current.paddles else "P   MANUAL"
            items.append(("paddles", (826, 169, 160, 38), label))
        if self.track is not None:
            items.append(("preset-0", (999, 169, 222, 38), "1   CIRCUIT PRESET"))
        for i, y in enumerate(_rows(self.count)):
            items.append((f"step-{i}-down", (794, y - 16, 32, 32), "<"))
            items.append((f"step-{i}-up", (1010, y - 16, 32, 32), ">"))
        return items

    def key(self, key):
        if key in (pg.K_UP, pg.K_DOWN):
            self.drag, self.point = False, None
            self.row = (self.row + (1 if key == pg.K_DOWN else -1)) % (
                self.count + len(FIELDS)
            )
        if key in (pg.K_LEFT, pg.K_RIGHT):
            return f"step-{self.row}-{'up' if key == pg.K_RIGHT else 'down'}"
        if key == pg.K_g:
            i = (self.counts.index(self.count) + 1) % len(self.counts)
            return f"count-{self.counts[i]}"
        return {
            pg.K_MINUS: "bite-down",
            pg.K_EQUALS: "bite-up",
            pg.K_d: "shift-mode",
            pg.K_7: "pick-0",
            pg.K_8: "pick-1",
            pg.K_TAB: f"pick-{1 - self.car}",
            pg.K_c: "copy",
            pg.K_b: "best" if self.recall[self.car] is not None else None,
            pg.K_r: "stock",
            pg.K_p: "paddles" if self.year >= PADDLE_YEAR else None,
            pg.K_1: "preset-0" if self.track is not None else None,
            pg.K_ESCAPE: "gear-back",
            pg.K_RETURN: "gear-fit",
            pg.K_KP_ENTER: "gear-fit",
        }.get(key)

    def _scale(self, row):
        if row < self.count:
            return self.current.ratios[row], *ratio_bounds(self.current, row), 1
        i = row - self.count
        return getattr(self.current, FIELDS[i]), *LIMITS[i]

    def _set(self, value):
        _, low, high, step = self._scale(self.row)
        value = max(low, min(high, low + step * round((value - low) / step)))
        if self.row < self.count:
            ratios = list(self.current.ratios)
            ratios[self.row] = value
            setup = replace(self.current, ratios=tuple(ratios))
        else:
            setup = replace(self.current, **{FIELDS[self.row - self.count]: value})
        self.specs[self.car] = setup

    def select(self, cmd):
        self.drag, self.point = False, None
        n = self.count
        if cmd in ("pick-0", "pick-1"):
            self.car = int(cmd[-1])
        elif cmd in ("bite-down", "bite-up"):
            value = self.current.bite + (5 if cmd == "bite-up" else -5)
            self.specs[self.car] = replace(self.current, bite=max(30, min(70, value)))
        elif cmd == "shift-mode":
            self.specs[self.car] = replace(self.current, mode=(self.current.mode + 1) % 3)
        elif cmd == "stock":
            self.specs[self.car] = STANDARD
        elif cmd == "best" and self.recall[self.car] is not None:
            self.specs[self.car] = self.recall[self.car]
        elif cmd == "copy":
            self.specs[1 - self.car] = self.current
        elif cmd == "preset-0" and self.track is not None:
            self.specs[self.car] = replace(
                preset(self.track, n), paddles=self.current.paddles,
                mode=self.current.mode, bite=self.current.bite,
            )
        elif cmd == "paddles" and self.year >= PADDLE_YEAR:
            self.specs[self.car] = replace(
                self.current, paddles=not self.current.paddles
            )
        elif cmd.startswith("count-"):
            count = int(cmd.split("-")[1])
            if count in self.counts and count != n:
                self.specs[self.car] = replace(
                    self.current, ratios=factory(count).ratios
                )
        elif cmd.startswith("step-"):
            _, row, direction = cmd.split("-")
            self.row = int(row)
            value, _, _, step = self._scale(self.row)
            self._set(value + (step if direction == "up" else -step))
        # Keep the same differential control selected across gearbox changes.
        if self.count != n:
            self.row = (
                self.row - n + self.count
                if self.row >= n
                else min(self.row, self.count - 1)
            )

    def _span(self):
        # Freeze the speed axis throughout a drag, even beyond the last tick.
        return (
            self.point[0]
            if self.point
            else 60 * ceil(self.current.speeds[-1] * 3.6 / 60)
        )

    def _points(self):
        scale = 3.6 * PLOT.width / self._span()
        return [PLOT.left + speed * scale for speed in self.current.speeds]

    def _hit(self, pos):
        x, y = pos
        if abs(y - PLOT.top) <= 11:
            points = self._points()
            i = min(range(self.count), key=lambda j: abs(points[j] - x))
            if abs(points[i] - x) <= 11:
                return i

    def adjust(self, event, to_logical):
        if event.type in (pg.MOUSEBUTTONUP, pg.WINDOWFOCUSLOST):
            self.drag, self.point = False, None
        if event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
            pos = to_logical(event.pos)
            gear = self._hit(pos)
            if gear is not None:
                self.row = gear
                distance = self._points()[gear] - PLOT.left
                self.point = (self._span(), pos[0], distance, self.current.ratios[gear])
                self.drag = True
                return True
            for i, y in enumerate(_rows(self.count)):
                if _slider(y).collidepoint(pos):
                    self.row, self.drag, self.point = i, True, None
                    break
            else:
                return False
        elif event.type != pg.MOUSEMOTION or not self.drag:
            return False
        x, _ = to_logical(event.pos)
        if self.point:
            _, start, distance, ratio = self.point
            self._set(ratio * distance / max(1, distance + x - start))
        else:
            _, low, high, _ = self._scale(self.row)
            self._set(low + (high - low) * (x - LEFT) / (RIGHT - LEFT))
        return True

    def _diagram(self, dst, mouse):
        pg.draw.rect(dst, DARK, (52, 169, 506, 393))
        hot = self._hit(mouse)
        selected = self.row if hot is None or self.drag else hot
        text(dst, "ENGINE RPM", 70, 193, 16, "code", WHITE, spacing=2)
        note = "DRAG A REDLINE POINT"
        if selected < self.count:
            note = f"GEAR {selected + 1}   /   {self.current.speeds[selected] * 3.6:.1f} km/h"
        text(dst, note, 537, 193, 16, "code", GOLD, "right", spacing=1)
        for j in range(7):
            x = PLOT.left + j * PLOT.width // 6
            rule(dst, x, PLOT.top, x, PLOT.bottom, GRID)
            text(dst, j * self._span() // 6, x, 376, 14, "code", SILVER, "center")
        text(dst, "km/h", 102, 376, 14, "code", WHITE, "right")
        for j in range(4):
            y = PLOT.bottom - j * PLOT.height // 3
            rule(dst, PLOT.left, y, PLOT.right, y, GRID if j < 3 else SILVER)
            text(dst, j * RPM // 3, 104, y, 14, "code", SILVER, "right")
        points = [PLOT.left, *self._points()]
        for i, x in enumerate(points[1:]):
            start = points[i]
            y = PLOT.bottom - (start - PLOT.left) * PLOT.height / (x - PLOT.left)
            colour = GOLD if i == selected else MINT
            pg.draw.aaline(dst, DIM, PLOT.bottomleft, (start, y))
            if i:
                rule(
                    dst,
                    start,
                    PLOT.top,
                    start,
                    y,
                    GOLD if i - 1 == selected else SILVER,
                )
                pg.draw.circle(dst, colour, (start, y), 3)
            end = min(x, PLOT.right)
            top = PLOT.bottom - (end - PLOT.left) * PLOT.height / (x - PLOT.left)
            rule(dst, start, y, end, top, colour, 3)
            pg.draw.aaline(dst, colour, (start, y), (end, top))
        for i in sorted(range(self.count), key=lambda k: k == selected):
            x = round(points[i + 1])
            if x > PLOT.right:
                continue
            # A tightly stacked cluster can be narrower than a number plate.
            if i != selected and any(
                abs(x - other) < 20 for j, other in enumerate(points[1:]) if j != i
            ):
                pg.draw.circle(dst, MINT, (x, PLOT.top), 4)
                continue
            pg.draw.circle(dst, DARK, (x, PLOT.top), 10)
            pg.draw.circle(dst, GOLD if i == selected else MINT, (x, PLOT.top), 9)
            text(dst, i + 1, x, PLOT.top, 14, "code", DARK, "center")
        rule(dst, 68, 395, 542, 395, DIM)
        rule(dst, 306, 409, 306, 545, DIM)
        _performance(dst, self.current, selected)
        return hot is not None

    def _settings(self, dst, mouse):
        text(dst, "G  GEARS", 591, 188, 16, "code", INK, spacing=1)
        pg.draw.rect(dst, INK, (587, 218, 634, 28))
        for x, label in (
            (640, "GEAR"),
            (747, "RATIO"),
            (918, "LONGER      SHORTER"),
            (1091, "KM/H"),
            (1173, "RPM DROP"),
        ):
            text(dst, label, x, 232, 15, "code", WHITE, "center", spacing=1)
        pg.draw.rect(dst, INK, (587, 522, 634, 24))
        text(dst, "DIFFERENTIAL", 601, 534, 15, "code", WHITE, spacing=2)
        text(dst, "LESS LOCK       MORE LOCK", 918, 534, 15, "code", WHITE, "center")
        text(dst, "ENGAGEMENT", 1133, 534, 15, "code", WHITE, "center", spacing=1)
        hover = False
        speeds = self.current.speeds
        for row, y in enumerate(_rows(self.count)):
            value, low, high, _ = self._scale(row)
            active = row == self.row
            hot = _slider(y).collidepoint(mouse)
            hover |= hot
            colour = RED if active or hot else TEAL
            if active:
                pg.draw.rect(dst, RED, (587, y - 14, 4, 28))
            i = row - self.count
            if i < 0:
                text(dst, f"0{row + 1}", 640, y, 20, "code", INK, "center")
                text(
                    dst, f"{speeds[row] * 3.6:.1f}", 1091, y, 17, "code", INK, "center"
                )
                drop = f"{_drop(speeds, row):,}" if i < -1 else "—"
                text(dst, drop, 1173, y, 17, "code", DIM, "center")
                bottom = 246 + round((row + 1) * 234 / self.count)
            else:
                text(dst, NAMES[i], 601, y, 17, "strong", INK)
                note = ("ALL GEARS", "ON THROTTLE", "OFF THROTTLE", "BOTH")[i]
                text(dst, note, 1133, y, 15, "code", DIM, "center", spacing=1)
                bottom = y + (21 if i == 0 else 18)
            rule(dst, 587, bottom, 1221, bottom, INK if i in (-1, 0) else LINE)
            label = (
                f"{value / 100:.2f}"
                if i <= 0
                else f"{value}%"
                if i < 3
                else f"{value} Nm"
            )
            text(dst, label, 747, y, 19, "code", colour, "center")
            end = LEFT + round((RIGHT - LEFT) * (value - low) / max(1, high - low))
            for j in range(11):
                x = LEFT + round(j * (RIGHT - LEFT) / 10)
                rule(dst, x, y - (9 if j % 5 == 0 else 6), x, y - 3, LINE)
            rule(dst, LEFT, y, RIGHT, y, LINE, 3)
            rule(dst, LEFT, y, end, y, colour, 4)
            pg.draw.circle(dst, colour, (end, y), 6)
        return hover

    def _help(self, cmd):
        if cmd.startswith("bite-"):
            return "CLUTCH BITE    /    -   +", "A firmer bite cuts slip but can bog the engine on launch."
        if cmd == "shift-mode":
            return "SHIFT STYLE    /    D", "Attack cuts shift time. Gentle protects a worn transmission."
        if cmd.startswith("count-"):
            return (
                "GEAR COUNT",
                "Changing the gear count loads the standard ratios for that box.",
            )
        if cmd == "paddles":
            return (
                "SHIFT SYSTEM",
                "Switch between the manual lever and faster paddle shifts.",
            )
        if cmd == "preset-0":
            name = "CIRCUIT PRESET"
            if getattr(self.track, "path", None):
                name += f"   /   {track_name(self.track.path).upper()}"
            return (
                name,
                "Load ratios, final drive and differential settings for this circuit.",
            )
        if self.row >= self.count:
            i = self.row - self.count
            return NAMES[i].upper(), HELP[i]
        heading = f"GEAR {self.row + 1}   /   REDLINE"
        if self.row + 1 < self.count:
            revs = RPM - _drop(self.current.speeds, self.row)
            heading += f"   /   {revs:,} RPM AFTER SHIFT"
        else:
            heading += f"   /   {self.current.speeds[-1] * 3.6:.1f} KM/H"
        return (
            heading,
            "Drag a redline point left to shorten the gear or right to lengthen it.",
        )

    def draw(self, dst, mouse):
        drawing_board(dst, f"CAR 0{7 + self.car}   /   SETUP", "CLUTCH BITE")
        text(dst, f"{self.current.bite}%", 522, 50, 18, "code", TEAL, "center")
        text(dst, "GEARBOX", 52, 125, 51, "title", INK)
        text(
            dst,
            "ESTIMATES  /  440 HP  /  600 KG",
            558,
            127,
            16,
            "code",
            TEAL,
            "right",
        )
        hover = self._diagram(dst, mouse)
        hover |= self._settings(dst, mouse)
        text(
            dst,
            "7 / 8   Car    ↑ ↓   Row    ← →   Adjust    Drag a scale",
            53,
            645,
            15,
            "code",
            DIM,
        )
        rule(dst, 23, 668, 1256, 668, INK)
        if self.year < PADDLE_YEAR:
            toggle(dst, pg.Rect(826, 169, 160, 38), "MANUAL ONLY", False, inactive=True)
        if self.track is None:
            toggle(dst, pg.Rect(999, 169, 222, 38), "NO CIRCUIT", False, inactive=True)
        if self.recall[self.car] is None:
            toggle(dst, pg.Rect(236, 684, 187, 49), "NO BEST LAP", False, inactive=True)
        focus = ""
        for cmd, box, label, *side in self.buttons():
            rect = pg.Rect(box)
            hot = rect.collidepoint(mouse)
            hover |= hot
            if hot and not self.drag:
                focus = cmd
            if cmd.startswith(("pick-", "count-", "preset-", "paddles")):
                selected = cmd in (f"pick-{self.car}", f"count-{self.count}") or (
                    cmd == "paddles" and self.current.paddles
                )
                toggle(dst, rect, label, hot, selected)
            else:
                button(dst, rect, label, hot, bool(side), *side)
        heading, hint = self._help(focus)
        text(dst, heading, 53, 588, 16, "code", RED, spacing=1, max_w=506)
        text(dst, hint, 53, 615, 17, "body", INK, max_w=506)
        return hover
