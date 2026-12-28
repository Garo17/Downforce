"""Wheel alignment page within the two-car suspension workshop."""

from dataclasses import replace
from math import pi, radians, sin

import pygame as pg

from .draw import DIM, INK, LINE, RED, TEAL, WHITE, rule, text
from .geometry import FIELDS, LIMITS, Geometry
from .stint import alignment_scrub
from .suspension import factory

PRESETS = (
    ("ENDURANCE", Geometry(-100, -80, 450, 0, 5)),
    ("BALANCED", Geometry(-200, -130, 600, -10, 15)),
    ("ATTACK", Geometry(-300, -180, 800, -25, 20)),
)
LABELS = ("Front camber", "Rear camber", "Caster", "Front toe", "Rear toe")
HINTS = (
    "Negative camber leans the top inward. Too much loads the inner shoulder on the straights.",
    "More negative rear camber can help in bends at the cost of straight-line traction.",
    "Positive caster leans the outside front tyre into the bend and helps the steering return to centre.",
    "Toe-out points the fronts apart. Try a little for a sharper turn-in and watch the extra scrub.",
    "A little rear toe-in can steady the car. Larger angles scrub the tyres on every straight.",
)
KEYS = {
    pg.K_UP: "previous-angle",
    pg.K_DOWN: "next-angle",
    pg.K_TAB: "next-angle",
    pg.K_1: "alignment-0",
    pg.K_2: "alignment-1",
    pg.K_3: "alignment-2",
    pg.K_LEFT: "less",
    pg.K_RIGHT: "more",
    pg.K_SPACE: "sweep",
    pg.K_a: "steer-left",
    pg.K_d: "steer-right",
    pg.K_z: "centre",
}
X0, X1 = 820, 1067


def signed(angle):
    return f"{angle:+.2f}°" if abs(angle) >= 0.005 else "0.00°"


def _set_angles(page, index, angles):
    base = factory(page.ground.floors[index])
    tune = replace(page.specs[index] or base, geometry=angles)
    # Clearing the last edit in a stock preview must leave it stock.
    page.specs[index] = None if tune == base and not page.keep_rates[index] else tune


class AlignmentPanel:
    def __init__(self):
        self.row = 0
        self.drag = False
        self.steer = 0.0
        self.sweep = False
        self.time = 0.0

    def update(self, seconds):
        if self.sweep:
            self.time = (self.time + seconds) % 6
            self.steer = 25 * sin(self.time * pi / 3)

    def buttons(self):
        controls = [
            ("steer-left", (72, 510, 49, 35), "<"),
            ("centre", (129, 510, 174, 35), f"{self.steer:+.1f}°   Z  ZERO"),
            ("steer-right", (311, 510, 49, 35), ">"),
            (
                "sweep",
                (368, 510, 169, 35),
                "SPACE   PAUSE" if self.sweep else "SPACE   SWEEP",
            ),
        ]
        for i, (label, _) in enumerate(PRESETS):
            controls.append((f"alignment-{i}", (587 + i * 214, 511, 206, 40), label))
        for i in range(5):
            y = 219 + i * 57
            controls.append((f"angle-{i}-less", (769, y, 35, 34), "<"))
            controls.append((f"angle-{i}-more", (1186, y, 35, 34), ">"))
        return controls

    def key(self, key):
        cmd = KEYS[key]
        if cmd in ("more", "less"):
            return f"angle-{self.row}-{cmd}"
        return cmd

    @property
    def field(self):
        return FIELDS[self.row]

    def set_value(self, page, value):
        low, high, step = LIMITS[self.field]
        n = max(low, min(high, round((value - low) / step) * step + low))
        spec = page.current.geometry or Geometry()
        _set_angles(page, page.car, replace(spec, **{self.field: n}))

    def select(self, page, cmd):
        if cmd == "stock":
            _set_angles(page, page.car, None)
        elif cmd == "copy":
            _set_angles(page, 1 - page.car, page.current.geometry)
        elif cmd in ("previous-angle", "next-angle"):
            self.row = (self.row + (1 if cmd == "next-angle" else -1)) % 5
        elif cmd.startswith("alignment-"):
            _set_angles(page, page.car, PRESETS[int(cmd[-1])][1])
        elif cmd.startswith("angle-"):
            _, row, direction = cmd.split("-")
            self.row = int(row)
            step = LIMITS[self.field][2]
            value = getattr(page.current.geometry or Geometry(), self.field)
            self.set_value(page, value + (step if direction == "more" else -step))
        elif cmd == "sweep":
            self.sweep = not self.sweep
        elif cmd in ("steer-left", "steer-right", "centre"):
            self.sweep = False
            self.time = 0.0
            value = round(self.steer / 5) * 5 + (5 if cmd == "steer-right" else -5)
            self.steer = 0 if cmd == "centre" else min(25, max(-25, value))
        else:
            return False
        return True

    def adjust(self, page, event, logical):
        if event.type in (pg.MOUSEBUTTONUP, pg.WINDOWFOCUSLOST):
            self.drag = False
        if event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
            x, y = logical(event.pos)
            for i in range(5):
                if abs(y - 236 - 57 * i) <= 24:
                    if X0 - 6 <= x <= X1 + 6:
                        self.row, self.drag = i, True
                    elif 585 <= x < 769 or 1074 <= x < 1186:
                        self.row = i
                        return True
        elif event.type != pg.MOUSEMOTION:
            return False
        if self.drag:
            x, _ = logical(event.pos)
            low, high, _ = LIMITS[self.field]
            self.set_value(page, low + (high - low) * (x - X0) / (X1 - X0))
            return True
        return False

    def draw(self, page, dst, mouse):
        from .geometry_views import drawing

        angles = page.current.geometry or Geometry()
        dynamic = angles.sample(radians(self.steer))
        text(dst, "GEOMETRY", 52, 125, 51, "title", INK)
        if page.best[page.car] is None:
            text(dst, "STEERING TEST", 554, 128, 16, "code", TEAL, "right", spacing=1)
        drawing(dst, angles, dynamic, self.row, page.car)
        pg.draw.rect(dst, INK, (587, 169, 634, 36))
        text(dst, "ALIGNMENT", 604, 187, 15, "code", WHITE, spacing=2)
        text(
            dst,
            "DEGREES   /   PER WHEEL",
            1204,
            187,
            15,
            "code",
            WHITE,
            "right",
            spacing=1,
        )
        hover = False
        for i, name in enumerate(FIELDS):
            value = getattr(angles, name)
            y = 236 + 57 * i
            rule(dst, 587, y + 28, 1221, y + 28, LINE)
            hot = abs(mouse[1] - y) <= 24 and 586 <= mouse[0] < 1185
            hover |= hot
            colour = RED if i == self.row else TEAL
            text(
                dst,
                LABELS[i],
                589,
                y - 7,
                19,
                "strong",
                colour if hot or i == self.row else INK,
            )
            if i < 2:
                label = "TOP IN" if value < 0 else "TOP OUT" if value > 0 else "UPRIGHT"
            elif i == 2:
                label = "FRONT ONLY"
            else:
                label = (
                    "TOE IN" if value > 0 else "TOE OUT" if value < 0 else "PARALLEL"
                )
            text(dst, label, 590, y + 13, 13, "code", DIM, spacing=1)
            low, high, _ = LIMITS[name]
            zero = X0 + round((X1 - X0) * (-low) / (high - low))
            at = X0 + round((X1 - X0) * (value - low) / (high - low))
            rule(dst, X0, y, X1, y, LINE, 3)
            for j in range(11):
                t = X0 + round(j * (X1 - X0) / 10)
                rule(dst, t, y - 4, t, y + 4, LINE)
            rule(dst, zero, y - 9, zero, y + 9, DIM, 2)
            rule(dst, zero, y, at, y, colour, 5)
            pg.draw.circle(dst, colour, (at, y), 7)
            pg.draw.circle(dst, WHITE, (at, y), 3)
            text(dst, signed(value / 100), 1171, y, 20, "code", colour, "right")
        text(dst, LABELS[self.row].upper(), 53, 589, 17, "code", RED, spacing=2)
        text(dst, HINTS[self.row], 53, 622, 19, "body", INK, max_w=840)
        text(
            dst,
            "↑ ↓   Row     ← →   Adjust      A / D   Steer      Z   Centre",
            53,
            651,
            15,
            "code",
            DIM,
        )
        text(dst, "DRY TYRE SCRUB", 1220, 589, 16, "code", TEAL, "right", spacing=1)
        text(
            dst,
            f"STRAIGHT   +{alignment_scrub(angles.sample(0)):.1%}",
            1220,
            619,
            16,
            "code",
            INK,
            "right",
        )
        text(
            dst,
            f"STEERING   +{alignment_scrub(dynamic):.1%}",
            1220,
            647,
            16,
            "code",
            INK,
            "right",
            cache=False,
        )
        return hover
