"""The fitted monocoques on a virtual torsion and endurance rig."""

import pygame as pg

from .draw import DARK, DIM, INK, LINE, RED, TEAL, WHITE
from .materials import LIMIT
from .staff_pages import BRASS, MINT
from .structure import bench
from .torsion_art import draw_rig

PREFIX = "materials:rig-"
TORQUE_STEP = 500
TORQUE_LIMIT = 6000
CYCLES = (1000, 5000, 10000)
KEYS = {
    pg.K_ESCAPE: "back",
    pg.K_7: "car-0",
    pg.K_8: "car-1",
    pg.K_LEFT: "load-down",
    pg.K_RIGHT: "load-up",
    pg.K_UP: "cycles-up",
    pg.K_DOWN: "cycles-down",
}
RAIL = (67, 105, 99)


def _signed(value, spec):
    return format(value, ("+" if value else "") + spec)


class TorsionDesk:
    def __init__(self, c, seat):
        self.c, self.seat = c, seat
        self.torque, self.cycles = 3000, 5000

    def key(self, key):
        if key in KEYS:
            return PREFIX + KEYS[key]

    def action(self, cmd):
        if cmd in ("car-0", "car-1"):
            self.seat = int(cmd[-1])
        elif cmd in ("load-down", "load-up"):
            step = -TORQUE_STEP if cmd == "load-down" else TORQUE_STEP
            self.torque = max(-TORQUE_LIMIT, min(TORQUE_LIMIT, self.torque + step))
        elif cmd in ("cycles-up", "cycles-down"):
            step = 1 if cmd == "cycles-up" else -1
            self.cycles = CYCLES[(CYCLES.index(self.cycles) + step) % len(CYCLES)]
        elif cmd in ("cycles-1000", "cycles-5000", "cycles-10000"):
            self.cycles = int(cmd.split("-")[1])

    def render(self, s):
        reading = bench(self.c, self.seat, self.torque, self.cycles)
        s.t("TORSION RIG", 51, 119, 43, "title")
        s.t(f"{self.c.year}   /   {reading.name.upper()}", 52, 151, 16, "code", TEAL, width=710, spacing=1)
        s.t("FITTED TUBS", 865, 103, 14, "code", DIM, spacing=1)
        for seat in range(2):
            self._choice(s, f"car-{seat}", f"CAR  0{7 + seat}", (865 + 183 * seat, 118, 173, 40), seat == self.seat)
        self._rig(s, reading)
        self._response(s, reading)
        self._stress(s, reading.stress)
        self._inspection(s, reading)
        self._endurance(s, reading)
        s.hint("7 / 8  Car    ← →  Torque    ↑ ↓  Cycles")

    def _choice(self, s, cmd, label, box, selected):
        x, y, w, h = box
        s.box(x, y, w, h, TEAL if selected else WHITE)
        s.box(x, y, w, h, TEAL if selected else LINE, 1)
        s.t(label, x + w // 2, y + h // 2, 16, "code", WHITE if selected else INK, "center", w - 10)
        s.add(PREFIX + cmd, *box, "")

    def _rig(self, s, reading):
        s.box(51, 174, 574, 352, DARK)
        s.t("APPLIED TORQUE", 68, 194, 15, "code", MINT, spacing=1)
        s.t(_signed(self.torque, ",d") + " Nm", 607, 194, 21, "code", BRASS, "right")
        if s.dst is not None:
            draw_rig(s.dst, pg.Rect(68, 211, 540, 258), reading.material, reading.twist, reading.stress)
        for cmd, label, x, available in (
            ("load-down", "−500", 68, self.torque > -TORQUE_LIMIT),
            ("load-up", "+500", 534, self.torque < TORQUE_LIMIT),
        ):
            if available:
                s.add(PREFIX + cmd, x, 480, 74, 33, label)
            else:
                s.box(x, 480, 74, 33, RAIL, 1)
                s.t(label, x + 37, 496, 16, "code", (132, 160, 154), "center")
        s.line(496, 161, 515, RAIL)
        for i in range(-3, 4):
            x = 338 + 59 * i
            s.box(x, 491, 1, 10, MINT if not i else RAIL)
        thumb = 338 + round(self.torque * 177 / TORQUE_LIMIT)
        s.box(thumb - 2, 487, 5, 18, BRASS)
        for x, label in ((161, "−6"), (338, "0"), (515, "+6 kNm")):
            s.t(label, x, 515, 12, "code", MINT, "center")

    def _response(self, s, reading):
        s.box(637, 174, 584, 218, WHITE)
        s.t("TORSIONAL RESPONSE", 656, 195, 17, "code", TEAL, spacing=1)
        s.line(209, 656, 1202)
        s.t("TWIST °", 656, 225, 13, "code", DIM)
        self._plot(s, reading)

        for x in (1014, 1020, 1026):
            s.box(x, 230, 3, 2, DIM)
        s.box(1132, 230, 15, 2, TEAL)
        s.t("AS NEW", 1081, 230, 14, "code", DIM, "right")
        s.t("FITTED", 1201, 230, 14, "code", TEAL, "right")
        for y, label, original, current in (
            (259, "Stiffness", f"{reading.new:,}", f"{reading.stiffness:,}"),
            (316, "Twist", _signed(self.torque / reading.new, ".2f") + "°", _signed(reading.twist, ".2f") + "°"),
        ):
            s.t(label, 933, y, 17, "strong")
            s.t(original, 1081, y, 19, "code", DIM, "right")
            s.t(current, 1201, y, 21, "code", TEAL, "right")
        s.t("Nm / °", 933, 280, 13, "code", DIM)
        s.line(295, 933, 1202)
        s.t("At applied torque", 933, 339, 13, "code", DIM)

    def _plot(self, s, reading):
        x, y, w, h = 690, 243, 214, 104
        cx, cy = x + w // 2, y + h // 2
        limit = TORQUE_LIMIT / min(reading.stiffness, reading.new)
        s.t(f"+{limit:.2f}", x - 7, y, 13, "code", DIM, "right")
        s.t(f"−{limit:.2f}", x - 7, y + h, 13, "code", DIM, "right")
        s.box(x, y, w + 1, h + 1, (237, 237, 216))
        s.line(cy, x, x + w, LINE)
        s.box(cx, y, 1, h, LINE)
        s.box(x, y, w + 1, h + 1, LINE, 1)
        point_x = cx + round(self.torque / TORQUE_LIMIT * w / 2)
        if s.dst is not None:
            original = h * TORQUE_LIMIT / reading.new / limit / 2
            current = h * TORQUE_LIMIT / reading.stiffness / limit / 2
            pg.draw.line(s.dst, TEAL, (x, round(cy + current)), (x + w, round(cy - current)), 2)
            for i in range(0, w, 16):
                end = min(i + 7, w)
                pg.draw.aaline(s.dst, DIM,
                               (x + i, cy + original * (1 - 2 * i / w)),
                               (x + end, cy + original * (1 - 2 * end / w)))
            point_y = cy - round(reading.twist / limit * h / 2)
            pg.draw.circle(s.dst, WHITE, (point_x, point_y), 6)
            pg.draw.circle(s.dst, TEAL, (point_x, point_y), 6, 2)
        for offset, label in ((0, "−6"), (w // 2, "0"), (w, "+6")):
            s.t(label, x + offset, 363, 13, "code", DIM, "center")
        s.t("TORQUE kNm", cx, 380, 13, "code", DIM, "center")

    def _stress(self, s, stress):
        s.box(637, 403, 584, 123, WHITE)
        s.t("STRESS BY ZONE", 656, 424, 17, "code", TEAL, spacing=1)
        s.t("│  100% PROOF LOAD", 1202, 424, 14, "code", DIM, "right")
        s.line(440, 656, 1202)
        scale = max(1.25, *stress)
        w = 170
        for i, (zone, level) in enumerate(zip(("FRONT", "COCKPIT", "REAR"), stress)):
            x = 656 + i * 188
            col = RED if level >= 1 else TEAL
            s.t(zone, x, 464, 14, "code", DIM)
            s.t(f"{level:.0%}", x + w, 464, 18, "code", col, "right")
            s.box(x, 481, w, 11, (224, 225, 205))
            s.box(x, 481, round(w * level / scale), 11, col)
            s.box(x + round(w / scale), 478, 1, 17, INK)

    def _inspection(self, s, reading):
        s.box(51, 538, 574, 116, WHITE)
        s.t("INSPECTION", 68, 559, 17, "code", TEAL, spacing=1)
        peak = f"{abs(reading.peak):.2f}°" if reading.peak else "—"
        s.t(f"LAST GP PEAK  {peak}", 607, 559, 14, "code", DIM, "right")
        s.line(574, 68, 607)
        s.t(reading.finding, 68, 598, 22, "strong", width=539)
        s.t(reading.advice, 68, 628, 15, "code", DIM, width=539)

    def _endurance(self, s, reading):
        s.box(637, 538, 584, 116, DARK)
        s.t("VIRTUAL ENDURANCE", 656, 559, 17, "code", MINT, spacing=1)
        s.t("£0", 1202, 559, 15, "code", BRASS, "right")
        s.line(574, 656, 1202, RAIL)
        for i, n in enumerate(CYCLES):
            box = (656 + i * 97, 587, 90, 32)
            self._choice(s, f"cycles-{n}", f"{n:,}", box, self.cycles == n)
        s.t("LOAD CYCLES", 656, 636, 13, "code", MINT)
        delta = (reading.projected - reading.condition) / 10
        col = BRASS if reading.projected < LIMIT else WHITE
        condition = f"{reading.condition / 10:.1f}% → {reading.projected / 10:.1f}%"
        s.t(condition, 1201, 603, 24, "code", col, "right", width=247)
        detail = "Auto-serviced works tub" if reading.standard else f"Condition forecast  {_signed(delta, '.1f')} pp"
        s.t(detail, 1201, 636, 14, "code", MINT, "right", width=248)

