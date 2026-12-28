"""The garage sound lab. No race or save files are involved."""

from bisect import bisect_right
from dataclasses import replace

import numpy as np
import pygame as pg

from . import (
    acousticbench,
    airbench,
    crashbench,
    crowdbench,
    enginebench,
    failurebench,
    gearbench,
    ignitionbench,
    pitbench,
    radiobench,
    roadbench,
    turbobench,
    tyrebench,
    wetbench,
)
from .acoustics import Listener
from .circuit_audio import LAYERS as CIRCUIT_LAYERS
from .draw import (
    DARK,
    DIM,
    GOLD,
    INK,
    LINE,
    RED,
    TEAL,
    WHITE,
    H,
    W,
    drawing_board,
    keys,
    paper,
    rule,
    text,
    toggle,
)
from .engine_specs import ENGINES, SPECS, V12, rpm_for
from .failure_audio import LAYERS as FAILURE_LAYERS
from .garage import button
from .ignition_audio import LAYERS as IGNITION_LAYERS
from .tyre_audio import LAYERS as TYRE_LAYERS
from .vehicle import Car

# Scripted test points on the rollers. Seconds, gear, crank rpm and pedal.
# Replaying the same pull makes the listening positions and mix comparable.
_PULL = (
    (0.00, 1, 1800, 0),
    (0.72, 1, 1800, 0),
    (1.05, 1, 3300, 1),
    (3.10, 2, 10350, 1),
    (3.21, 2, 7320, 1),
    (4.95, 3, 10400, 1),
    (5.06, 3, 7900, 1),
    (7.04, 3, 10480, 1),
    (7.16, 3, 10420, 0),
    (8.22, 2, 6860, 0),
    (8.33, 2, 9040, 0.44),
    (8.45, 2, 8760, 0),
    (9.43, 1, 6070, 0),
    (9.54, 1, 8580, 0.4),
    (9.66, 1, 8210, 0),
    (11.42, 1, 1800, 0),
    (12.00, 1, 1800, 0),
)
_TIMES = tuple(point[0] for point in _PULL)
DEMO_DURATION = _TIMES[-1]


def demo(car, elapsed, spec=V12):
    """Set this test car's instantaneous drivetrain state and return throttle."""
    t = min(DEMO_DURATION, max(0, elapsed))
    i = min(bisect_right(_TIMES, t) - 1, len(_PULL) - 2)
    start, car.gear, rpm, gas = _PULL[i]
    end, _, rpm2, gas2 = _PULL[i + 1]
    part = (t - start) / (end - start)
    car.rpm = rpm_for(spec, rpm + (rpm2 - rpm) * part)
    # Rollers coast at the old road speed until the next gear engages.
    old_gear = _PULL[max(0, i - 1)][1]
    car._shift_time = max(0.0, 0.105 - (t - start)) if old_gear != car.gear else 0.0
    speed = car.REDLINE_SPEED[old_gear] * rpm / Car.REDLINE_RPM
    speed2 = car.REDLINE_SPEED[car.gear] * rpm2 / Car.REDLINE_RPM
    car.vx = speed + (speed2 - speed) * part
    return gas + (gas2 - gas) * part


_FADERS = {
    "throttle": pg.Rect(63, 606, 655, 46),
    "exhaust": pg.Rect(793, 362, 419, 42),
    "intake": pg.Rect(793, 442, 419, 42),
    "mechanics": pg.Rect(793, 522, 419, 42),
}
_TUNING = dict(
    zip(
        ("throttle", "displacement", "rev limit", "header length"),
        _FADERS.values(),
        strict=True,
    )
)
_CHASSIS_FADERS = {
    "tyres": _FADERS["exhaust"],
    "brakes": _FADERS["intake"],
    "suspension": _FADERS["mechanics"],
}
_FOUR_FADERS = tuple(pg.Rect(793, 340 + 62 * i, 419, 42) for i in range(4))
_RIGS = {
    "chassis": (roadbench, _CHASSIS_FADERS),
    "drivetrain": (
        gearbench,
        dict(
            zip(
                ("gearbox", "clutch", "differential", "mechanics"),
                _FOUR_FADERS,
                strict=True,
            )
        ),
    ),
    "airflow": (
        airbench,
        dict(zip(("wind", "aero", "buffeting", "cockpit"), _FOUR_FADERS, strict=True)),
    ),
    "crash": (
        crashbench,
        dict(zip(("impact", "crumple", "scrape", "debris"), _FOUR_FADERS, strict=True)),
    ),
    "weather": (
        wetbench,
        dict(zip(("rain", "visor", "spray", "splash"), _FOUR_FADERS, strict=True)),
    ),
    "pits": (
        pitbench,
        dict(zip(("lane", "wheels", "service", "garage"), _FOUR_FADERS, strict=True)),
    ),
    "crowd": (
        crowdbench,
        dict(zip(("crowd", "cheers", "claps", "trackside"), _FOUR_FADERS, strict=True)),
    ),
    "radio": (
        radiobench,
        dict(zip(("engineer", "driver", "crew", "static"), _FOUR_FADERS, strict=True)),
    ),
    "acoustics": (acousticbench, dict(zip(CIRCUIT_LAYERS, _FOUR_FADERS, strict=True))),
    "ignition": (ignitionbench, dict(zip(IGNITION_LAYERS, _FOUR_FADERS, strict=True))),
    "failures": (failurebench, dict(zip(FAILURE_LAYERS, _FOUR_FADERS, strict=True))),
    "tyres": (tyrebench, dict(zip(TYRE_LAYERS, _FOUR_FADERS, strict=True))),
}
_TABS = ("engine", *_RIGS)
_PRESETS = tuple(
    pg.Rect(54 + 170 * (i % 4), 563 + 61 * (i // 4), 163, 53) for i in range(len(roadbench.PRESETS))
)


def _tabs():
    """Share the header strip in proportion to each label's width."""
    left = 305.0
    widths = [max(58, 10 * len(tab) + 14) for tab in _TABS]
    scale = (1250 - left - 4 * len(_TABS)) / sum(widths)
    for name, width in zip(_TABS, widths):
        right = left + width * scale
        yield (
            name,
            (pg.Rect(round(left), 30, round(right) - round(left), 38), name.upper()),
        )
        left = right + 4


_CONTROLS = {
    **dict(_tabs()),
    "chase": (pg.Rect(785, 217, 211, 43), "CHASE"),
    "cockpit": (pg.Rect(1006, 217, 214, 43), "COCKPIT"),
    "reset": (pg.Rect(1082, 284, 138, 33), "RESET  R"),
    "mute": (pg.Rect(1080, 706, 140, 34), "M  SOUND"),
    "garage": (pg.Rect(54, 706, 152, 34), "ESC  GARAGE"),
    "sweep": (pg.Rect(785, 618, 435, 59), "RUN SWEEP"),
}
_MINT = (144, 248, 192)
_TRACE = pg.Rect(458, 220, 237, 140)


def _instrument_panel(dst, rig, workshop):
    """Static dial face, phosphor grid and mounting plate."""
    frame = pg.Rect(54, 111, 673, 435)
    pg.draw.rect(dst, DARK, frame, border_radius=7)
    pg.draw.rect(dst, (70, 91, 87), frame.inflate(-8, -8), 2, border_radius=4)
    for x in (75, 705):
        for y in (132, 525):
            pg.draw.circle(dst, LINE, (x, y), 5)
            rule(dst, x - 3, y + 3, x + 3, y - 3, INK, 2)
    (rig or workshop).panel(dst)
    trace = _TRACE if rig else workshop.TRACE
    for r, c in ((14, DIM), (10, INK), (5, (6, 37, 34))):
        pg.draw.rect(dst, c, trace.inflate(r, r), border_radius=5)
    for x in range(trace.left + 8, trace.right, 22):
        rule(dst, x, trace.top, x, trace.bottom, (34, 69, 58))
    for y in range(trace.top + 4, trace.bottom, 22):
        rule(dst, trace.left, y, trace.right, y, (34, 69, 58))
    rule(dst, trace.left, trace.centery, trace.right, trace.centery, (62, 110, 94))


def _trace(dst, block, trace):
    """Display the actual PCM block, triggering on a rising zero crossing."""
    if block is None or len(block) < 2:
        return
    samples = block.mean(axis=1) if block.ndim == 2 else block.astype(float)
    edge = np.flatnonzero((samples[1:] >= 0) & (samples[:-1] < 0))
    k = int(edge[0]) if len(edge) and edge[0] < len(samples) // 2 else 0
    y = samples[k : k + len(samples) // 2]
    y = np.interp(np.linspace(0, len(y) - 1, trace.w), np.arange(len(y)), y)
    points = [
        (x, trace.centery - v)
        for x, v in enumerate(np.clip(y / 310, 3 - trace.h // 2, trace.h // 2 - 3), trace.left)
    ]
    pg.draw.lines(dst, (36, 126, 90), False, points, 3)
    pg.draw.aalines(dst, _MINT, False, points)


class Dyno:
    def __init__(self, motor):
        self.motor = motor
        self.position = "chase"
        self.focus = True
        self.spec = motor.team_engine or V12
        self.engines = [self.spec if s.code == self.spec.code else s for s in SPECS]
        self.tested_turbos = set()
        self._open("engine")

    def _open(self, tab):
        self.tab = tab
        self.failure_reference = False
        self.turbo_view = self.turbo_only = False
        self.history = turbobench.History()
        self.car = Car(0, 0, 0)
        self.car.gear = 0
        self.elapsed = self.drag = self.condition = self.preset = None
        self.restart_call = False
        self.comparing = self.hold = self.tuning = False
        self.phase = 0.0
        self.trim = self.gas = 0.0
        self.rig, self.faders = _RIGS.get(tab, (None, _FADERS))
        if not self.rig:
            self._mount(self.spec)
            self.car.rpm = float(self.spec.idle)
        if self.rig in (airbench, wetbench):
            self.position = "cockpit"
        elif self.rig in (
            pitbench, crowdbench, radiobench, acousticbench, ignitionbench, failurebench, tyrebench
        ):
            self.position = "chase"
        if self.rig is radiobench:
            self.meter = radiobench.Meter()
        self._board()

    @property
    def workshop(self):
        return turbobench if self.turbo_view else enginebench

    def _board(self):
        tab = self.tab
        self.board = dst = pg.Surface((W, H))
        drawing_board(dst, "", "")
        # Keep the flag, then give the rest of the header to the instruments.
        area = pg.Rect(80, 21, W - 104, 57)
        dst.blit(paper(), area, area)
        text(dst, "SOUND LAB", 90, 49, 19, "code", RED, spacing=3)
        keys(dst, 244, 49, "TAB", "", width=49)
        rule(dst, 752, 78, 752, 698, INK)
        rule(dst, 22, 698, W - 23, 698, INK)
        _instrument_panel(dst, self.rig, self.workshop)
        if not self.turbo_view:
            text(dst, "LISTEN FROM", 785, 193, 16, "code", RED, spacing=2)
        if self.rig:
            title = {"pits": "PIT", "failures": "FAILURE", "tyres": "TYRE"}.get(tab, tab.upper()) + " TEST"
            text(dst, title, 785, 136, 66, "title", max_w=435)
            text(dst, "SOUND MIX", 785, 301, 16, "code", RED, spacing=2)
            text(
                dst,
                {
                    "chassis": "24 s   /   Eight tests with engine off",
                    "drivetrain": "24 s   /   Eight tests without exhaust",
                    "airflow": "24 s   /   Wind tunnel and cockpit",
                    "crash": "24 s   /   Contact, damage and debris",
                    "weather": "24 s   /   Rain, spray and standing water",
                    "pits": "24 s   /   Pit lane, service and garage",
                    "crowd": "24 s   /   Grandstand and trackside",
                    "radio": "24 s   /   Team radio and pit wall",
                    "acoustics": "24 s   /   One V12 in eight environments",
                    "ignition": "48 s   /   Eight starts and shutdowns",
                    "failures": "40 s   /   Wear, repair and seizure",
                    "tyres": "40 s   /   Punctures and blowouts",
                }[tab],
                785,
                588,
                17,
                "code",
                DIM,
            )
        hints = (
            (
                (240, "1-8", "Loop test"),
                (437, "← / →", "Change test"),
            )
            if self.rig
            else (
                (226, "1-8", "Engine"),
                (368, "W", "Full"),
                (467, "← / →", "Set throttle"),
            )
        )
        for x, cap, label in (
            *hints,
            (681, "V", "Position"),
            (829, "SPACE", "Sweep")
            if self.rig
            else (
                (829, "H", "Hold 6,000 RPM") if self.turbo_view else (829, "C", "Compare all eight")
            ),
        ):
            keys(dst, x, 723, cap, label)

    def _play(self, preset=None):
        """An individual test loops. The full sweep plays once."""
        self.motor.silence()
        if self.elapsed is not None and (preset is None or self.preset == preset):
            self.elapsed = self.preset = self.condition = None
            self.car.vx = 0.0
        else:
            self.preset = preset
            self.loops = 0
            self.elapsed = (preset or 0) * self.rig.SPAN
            if self.rig is crashbench:
                crashbench.seek(self.car, self.elapsed)
            self._sample()

    def _sample(self):
        if self.rig is roadbench:
            self.condition = roadbench.demo(self.car, self.elapsed)
        elif self.rig is radiobench:
            self.gas, self.condition = radiobench.demo(self.car, self.elapsed, self.loops)
        elif self.rig is ignitionbench:
            self.gas, self.condition = ignitionbench.demo(self.car, self.elapsed, self.engines)
        else:
            self.gas, self.condition = self.rig.demo(self.car, self.elapsed)
            if self.rig is pitbench and self.motor.team_engine:
                self.condition = replace(self.condition, team_engine=self.motor.team_engine)

    def _mount(self, spec):
        """Only the stand's car gets these limits. The race car keeps its own."""
        self.spec = spec
        self.car.IDLE_RPM = spec.idle
        self.car.REDLINE_RPM = spec.redline

    def _compare(self):
        self.gas, spec = enginebench.demo(self.car, self.elapsed, self.engines)
        self._mount(spec)
        self.phase = (self.elapsed % enginebench.SPAN) / enginebench.SPAN

    def _manual(self):
        self.elapsed = None
        self.comparing = self.hold = False

    def _panel(self, tune=False):
        self.drag = None
        self.tuning = tune and (not self.turbo_view or self.spec.turbo is not None)
        if self.turbo_view:
            self.faders = turbobench.faders(_FADERS["throttle"], self.tuning)
        else:
            self.faders = _TUNING if self.tuning else _FADERS

    def _turbo(self, part):
        # Switching layouts and returning to the workshop preserves an
        # explicit OFF choice. On first visit fit a race unit to the stand.
        self.tested_turbos.add(self.spec.code)
        self._replace(replace(self.spec, turbo=part))
        self.history = turbobench.History()
        if not part:
            self.turbo_only = False
            self._panel()

    def _preview(self):
        self.history = turbobench.History()
        if self.spec.code not in self.tested_turbos:
            self._turbo(self.spec.turbo or turbobench.RACE)
        elif not self.spec.turbo:
            self.turbo_only = False
            self._panel()

    def _engine_action(self, cmd):
        if isinstance(cmd, int):
            if not self.hold:
                self._manual()
            self._mount(self.engines[cmd])
            if self.turbo_view:
                self._preview()
            self.car.rpm = float(enginebench.HOLD if self.hold else self.spec.idle)
            self.phase = 0.0
        elif cmd == "turbo":
            self._manual()
            self.turbo_view = not self.turbo_view
            self.turbo_only = False
            if self.turbo_view:
                self._preview()
            self._panel()
            self._board()
        elif self.turbo_view and cmd in turbobench.PARTS:
            self._turbo(turbobench.PARTS[cmd])
        elif self.turbo_view and cmd == "isolate" and self.spec.turbo:
            self.turbo_only = not self.turbo_only
        elif cmd == "compare" and not self.turbo_view:
            stop = self.comparing
            self._manual()
            self.trim = 0.0
            if not stop:
                self.comparing = True
                self.elapsed = 0.0
                self._compare()
        elif cmd == "hold":
            enable = not self.hold
            self._manual()
            self.hold = enable
        elif cmd == "fit":
            fitted = self.motor.team_engine
            self.motor.team_engine = None if self.spec in (fitted, V12) else self.spec
        elif cmd in ("mix", "tune"):
            self._panel(cmd == "tune")
        elif cmd == "reset":
            if self.turbo_view:
                self._turbo(turbobench.PARTS.get(self.spec.turbo.name.lower(), turbobench.RACE))
            else:
                self._replace(replace(ENGINES[self.spec.code], turbo=self.spec.turbo))

    def _replace(self, spec):
        if self.comparing:
            self._manual()
        self.engines[enginebench.PRESETS.index(spec.name)] = spec
        self._mount(spec)
        self.car.rpm = min(self.car.rpm, spec.redline)

    def action(self, cmd):
        if cmd in _TABS:
            if self.tab != cmd:
                self.motor.silence()
                self._open(cmd)
            elif self.turbo_view:
                self._engine_action("turbo")
        elif cmd == "reference" and self.rig is failurebench:
            self.failure_reference = not self.failure_reference
        elif cmd == "sweep" and self.rig:
            self._play()
        elif cmd == "sweep":
            stop = self.elapsed is not None and not self.comparing
            self._manual()
            self.elapsed = None if stop else 0.0
            self.trim = 0.0
            if self.turbo_view and not stop:
                self.motor.silence()
                self.history = turbobench.History()
        elif cmd == "reset" and not self.tuning:
            for key in self.faders.keys() - {"throttle"}:
                self.motor.levels[key] = 1.0
        elif cmd in ("cockpit", "chase"):
            self.position = cmd
        elif not self.rig:
            self._engine_action(cmd)

    def key(self, key):
        if key == pg.K_TAB:
            self.action(_TABS[(_TABS.index(self.tab) + 1) % len(_TABS)])
        elif key == pg.K_SPACE:
            self.action("sweep")
        elif key == pg.K_v:
            self.action("cockpit" if self.position == "chase" else "chase")
        elif key == pg.K_r:
            self.action("reset")
        elif key == pg.K_i and self.rig is failurebench:
            self.action("reference")
        elif self.rig:
            if pg.K_1 <= key <= pg.K_8:
                self._play(key - pg.K_1)
            elif key in (pg.K_LEFT, pg.K_RIGHT):
                current = int(self.elapsed / self.rig.SPAN) if self.elapsed is not None else -1
                index = current + 1 if key == pg.K_RIGHT else max(0, current) - 1
                self._play(index % len(_PRESETS))
        elif pg.K_1 <= key <= pg.K_8:
            self.action(key - pg.K_1)
        elif key == pg.K_u:
            self.action("turbo")
        elif self.turbo_view and key in turbobench.KEYS:
            self.action(turbobench.KEYS[key])
        elif key in (pg.K_c, pg.K_f, pg.K_h, pg.K_t):
            self.action(
                {
                    pg.K_c: "compare",
                    pg.K_h: "hold",
                    pg.K_f: "fit",
                    pg.K_t: "mix" if self.tuning else "tune",
                }[key]
            )
        elif key in (pg.K_LEFT, pg.K_RIGHT):
            self._manual()
            self.trim = min(1.0, max(0.0, self.trim + (0.05 if key == pg.K_RIGHT else -0.05)))

    def _controls(self):
        if self.rig is failurebench:
            label = "I   V12 ON" if self.failure_reference else "I   V12 OFF"
            yield "reference", (pg.Rect(922, 284, 147, 33), label)
        for cmd, control in _CONTROLS.items():
            if cmd in ("reset", "sweep") and not self.rig:
                continue
            if self.turbo_view and cmd in ("chase", "cockpit"):
                continue
            yield cmd, control

    def event(self, e):
        if e.type == pg.WINDOWFOCUSLOST:
            self.focus = False
            self.drag = None
            self.restart_call = self.rig is radiobench
            self.motor.silence()
        elif e.type == pg.WINDOWFOCUSGAINED:
            self.focus = True
        elif e.type == pg.MOUSEBUTTONUP and e.button == 1:
            self.drag = None
        elif e.type == pg.MOUSEBUTTONDOWN and e.button == 1:
            if not self.rig:
                cmd = enginebench.control(e.pos, layouts_only=self.turbo_view)
                if self.turbo_view and cmd is None:
                    cmd = turbobench.control(e.pos)
                if cmd is not None:
                    self.action(cmd)
                    return
            for cmd, (box, _) in self._controls():
                if box.collidepoint(e.pos):
                    if cmd in ("garage", "mute"):
                        return cmd
                    self.action(cmd)
                    return
            if self.rig:
                for index, box in enumerate(_PRESETS):
                    if box.collidepoint(e.pos):
                        self._play(index)
                        return
            self.drag = next(
                (key for key, box in self.faders.items() if box.collidepoint(e.pos)),
                None,
            )
        elif e.type != pg.MOUSEMOTION:
            return
        if self.drag:
            box = self.faders[self.drag]
            value = min(1, max(0, (e.pos[0] - box.left) / (box.width - 1)))
            if self.drag == "throttle":
                self.trim = value
                self._manual()
            elif self.tuning:
                self._replace(self.workshop.adjusted(self.spec, self.drag, value))
            else:
                self.motor.levels[self.drag] = round(1.5 * value, 2)

    def update(self, dt, pressed, muted):
        if not self.focus:
            return
        if self.rig:
            if self.elapsed is None:
                return
            if self.rig is radiobench:
                # Silence stops the transmitter. Give the next spoken line
                # its full slot instead of cutting it off at the next chapter.
                if muted:
                    self.restart_call = True
                    return
                if self.restart_call:
                    self.elapsed -= self.elapsed % self.rig.SPAN
                    self.restart_call = False
            self.elapsed += dt
            if self.preset is not None:
                start = self.preset * self.rig.SPAN
                wraps, phase = divmod(self.elapsed - start, self.rig.SPAN)
                if phase > self.rig.SPAN - 1e-9:
                    wraps, phase = wraps + 1, 0
                self.loops += int(wraps)
                self.elapsed = start + phase
            elif self.elapsed >= self.rig.DURATION - 1e-9:
                self._play()
                return
            self._sample()
            if muted and self.rig is crashbench:
                self.car.strikes = ()
            if not muted:
                self.motor.update(
                    self.car,
                    self.gas,
                    False,
                    listener=Listener(self.position),
                    bench=True,
                    chassis=self.rig in (roadbench, tyrebench),
                    drivetrain=self.rig is gearbench,
                    airflow=self.rig is airbench,
                    crash=self.rig is crashbench,
                    weather=self.rig is wetbench,
                    rain=self.condition.rain if self.rig is wetbench else 0.0,
                    pits=(self.condition,) if self.rig is pitbench else (),
                    crowd=self.condition if self.rig is crowdbench else None,
                    radio=self.condition if self.rig is radiobench else None,
                    space=self.condition if self.rig is acousticbench else None,
                    engines={self.car: self.condition.spec} if self.rig is ignitionbench else None,
                    ignitions={self.car: self.condition.switch} if self.rig is ignitionbench else None,
                    failure_test=self.condition if self.rig is failurebench else None,
                    failure_reference=self.failure_reference,
                    conditions=None
                    if self.rig in (pitbench, crowdbench, radiobench, acousticbench, ignitionbench, failurebench)
                    else {self.car: self.condition},
                )
            return
        full = pressed[pg.K_w] or pressed[pg.K_UP]
        if full:
            self._manual()
        self.phase = (self.phase + dt / enginebench.SPAN) % 1
        if self.comparing:
            self.elapsed += dt
            self._compare()
            if self.elapsed >= enginebench.DURATION - 1e-9:
                self._manual()
        elif self.elapsed is not None:
            self.elapsed += dt
            pull = turbobench.demo if self.turbo_view else demo
            duration = turbobench.DURATION if self.turbo_view else DEMO_DURATION
            self.gas = pull(self.car, self.elapsed, self.spec)
            if self.elapsed >= duration - 1e-9:
                self._manual()
        else:
            self.car.gear = 0
            self.car.vx = self.car._shift_time = 0.0
            if self.hold:
                self.gas, self.car.rpm = enginebench.LOAD, enginebench.HOLD
            else:
                self.gas = 1.0 if full else self.trim
                self.car._drive(dt, 0.0, self.gas)
        if not muted:
            self.motor.update(
                self.car,
                self.gas,
                False,
                listener=Listener(self.position),
                bench=True,
                engines={self.car: self.spec},
                turbo_only=self.turbo_only,
            )
            if self.turbo_view and self.motor.output:
                self.history.record(dt, self.gas, self.motor.turbo.boost)

    def draw(self, dst, mouse, muted):
        dst.blit(self.board, (0, 0))
        hover = False
        block = None
        status = "LIVE OUTPUT"
        if self.motor.output is None:
            status = "NO AUDIO DEVICE"
        elif muted:
            status = "MUTED"
        elif not self.focus:
            status = "PAUSED"
        elif self.rig and self.elapsed is None:
            status = "READY"
        else:
            block = self.motor.last_block
        if self.rig:
            if self.rig is radiobench:
                radiobench.draw(
                    dst,
                    self.condition,
                    self.elapsed,
                    self.preset is not None,
                    block,
                    self.position == "cockpit",
                    self.meter,
                )
            else:
                self.rig.draw(dst, self.car, self.condition, self.elapsed, self.preset is not None)
            current = int(self.elapsed / self.rig.SPAN) if self.elapsed is not None else None
            for i, box in enumerate(_PRESETS):
                hot = box.collidepoint(mouse)
                hover |= hot
                toggle(dst, box, f"{i + 1}  {self.rig.PRESETS[i]}", hot, current == i)
        elif self.turbo_view:
            hover |= enginebench.layouts(dst, self, mouse)
            hover |= turbobench.draw(dst, self, mouse)
        else:
            hover |= enginebench.draw(dst, self, mouse)
        trace = _TRACE if self.rig else self.workshop.TRACE
        if not self.turbo_view:
            _trace(dst, block, trace)
        lamp = _MINT if status == "LIVE OUTPUT" else GOLD
        x, y = trace.left + 7, trace.top - (44 if self.rig else 34)
        pg.draw.circle(dst, lamp, (x, y), 5)
        text(dst, status, x + 19, y, 17, "code", lamp, spacing=2)
        for name, box in self.faders.items():
            x, y, w = box.left, box.centery, box.w - 1
            pedal = name == "throttle"
            if self.tuning and not pedal:
                ratio, readout = self.workshop.scale(self.spec, name)
            else:
                value = self.gas if pedal else self.motor.levels[name]
                ratio = value / (1 if pedal else 1.5)
                readout = f"{value:.0%}"
            mark = x + round(w * ratio)
            colour = RED if pedal else TEAL
            hot = self.drag == name or box.collidepoint(mouse)
            hover |= hot
            compact = box in _FOUR_FADERS or (self.turbo_view and not self.tuning)
            label_y = y + 34 if pedal else y - (31 if compact else 38)
            label = name.upper()
            if name in ("cockpit", "visor") and self.position == "chase":
                label += "  /  OFF IN CHASE"
            text(dst, label, x, label_y, 18, "code", INK, spacing=1)
            text(dst, readout, x + w, label_y, 20, "code", colour, "right")
            for n in range(11 if pedal else 16):
                dx = round(n * w / (10 if pedal else 15))
                rule(dst, x + dx, y - (13 if n % 5 == 0 else 8), x + dx, y, DIM)
            rule(dst, x, y, x + w, y, LINE, 5)
            rule(dst, x, y, mark, y, colour, 5)
            pg.draw.rect(dst, INK if hot else colour, (mark - 8, y - 15, 17, 31), border_radius=2)
            rule(dst, mark, y - 10, mark, y + 10, WHITE, 2)
        for cmd, (box, label) in self._controls():
            hot = box.collidepoint(mouse)
            hover |= hot
            if cmd == "sweep":
                if self.preset is not None:
                    label = "STOP LOOP"
                elif self.elapsed is not None:
                    label = f"STOP SWEEP   {self.elapsed:.1f} s"
                button(dst, box, label, hot, True, "SPACE")
            elif cmd in ("chase", "cockpit", *_TABS):
                if self.rig in (pitbench, radiobench):
                    label = {"chase": "PIT WALL", "cockpit": "DRIVER"}.get(cmd, label)
                if self.rig is crowdbench:
                    label = {"chase": "GRANDSTAND", "cockpit": "DRIVER"}.get(cmd, label)
                toggle(dst, box, label, hot, cmd in (self.position, self.tab))
            else:
                button(dst, box, "M  MUTED" if cmd == "mute" and muted else label, hot)
        return hover
