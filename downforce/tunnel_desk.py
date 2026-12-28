"""Two model setups, a timed sweep and optional circuit validation."""

from dataclasses import replace

import pygame as pg

from . import tunnel_pages
from .tunnel import SPEEDS, Run, floor_setting
from .wing_trials import Trial

DURATION = 4.5


def alternative(wing):
    if not wing.stage:
        return wing
    return replace(wing, rear=wing.rear - 1 if wing.rear >= 2 else wing.rear + 1)


class TunnelDesk:
    def __init__(self, aero, direct=False):
        self.a = aero
        self.origin = aero.page
        self.direct = direct
        self.c = aero.career
        self.log = self.c.tunnel if self.c else aero.demo_log
        self.view = "bench"
        self.models = [alternative(w) for w in aero.pair]
        self.car = aero.car
        self.elapsed = 0.0
        self.speed = aero.speed
        self.timer = 0.0
        self.result = None
        self.row = 0
        self.load_plot = True
        self.failed_save = False
        self.from_log = False

    @property
    def setup(self):
        c = self.c
        return Run(self.a.year, len(c.season.records) + 1 if c else 1,
                   self.a.track, self.car, self.a.pair[self.car], self.models[self.car],
                   c.factory.levels[4] if c else None, floor_setting(c, self.car))

    @property
    def issue(self):
        if self.a.origin == "gp":
            return "Book the tunnel between race weekends."
        return self.log.issue(self.c, self.setup)

    @property
    def usable(self):
        if not self.a.editable or self.a.origin == "gp":
            return False
        if self.c:
            return self.log.current(self.c, self.result)
        return self.result.reference.stage == self.a.phase

    @property
    def station(self):
        return min(len(SPEEDS) - 1, int(self.timer / DURATION * len(SPEEDS)))

    def buttons(self):
        return tunnel_pages.buttons(self)

    def key(self, key):
        controls = self.buttons()
        if key == pg.K_ESCAPE:
            return controls[0][0]
        choices = {
            pg.K_l: "log", pg.K_1: "model-0", pg.K_2: "model-1",
            pg.K_t: "validate", pg.K_SPACE: "skip", pg.K_TAB: "plot",
            pg.K_UP: "newer", pg.K_DOWN: "older",
            pg.K_LEFT: "slower", pg.K_RIGHT: "faster",
        }
        if self.view == "bench" and key in (pg.K_UP, pg.K_DOWN):
            side = "front" if key == pg.K_UP else "rear"
            value = (getattr(self.models[self.car], side) + 1) % 4
            choices[key] = f"{side}-{value}"
        for cmd, _, _, *primary in controls:
            if (key == pg.K_RETURN and primary) or cmd == choices.get(key):
                return cmd
        return None

    def _save(self):
        if self.c:
            self.failed_save = True
            self.a.book.save()
            self.failed_save = False

    def action(self, cmd):
        if cmd not in {row[0] for row in self.buttons()}:
            return
        if cmd == "exit":
            self.a.page = self.origin
        elif cmd == "bench":
            self.view = "bench"
        elif cmd == "log":
            if self.view != "results" or not self.from_log:
                self.row = 0
            self.view = "log"
        elif cmd in ("older", "newer"):
            self.row += 1 if cmd == "older" else -1
        elif cmd == "open" or cmd.startswith("entry-"):
            if cmd != "open":
                self.row = int(cmd.split("-")[1])
            self.result = self.log.runs[-1 - self.row]
            self.view, self.from_log = "results", True
        elif cmd == "plot":
            self.load_plot = not self.load_plot
        elif cmd.startswith("model-"):
            self.car = int(cmd[-1])
        elif cmd.startswith(("front-", "rear-")):
            part, value = cmd.split("-")
            self.models[self.car] = replace(self.models[self.car], **{part: int(value)})
        elif cmd == "start":
            self.timer = 0.0
            self.view = "sweep"
        elif cmd == "skip":
            self.update(DURATION)
        elif cmd == "recall":
            self.result = self.log.find(self.setup)
            self.view, self.from_log = "results", False
        elif cmd == "retry":
            self._save()
        elif cmd in ("slower", "faster"):
            self.speed = SPEEDS[(SPEEDS.index(self.speed) + (1 if cmd == "faster" else -1)) % len(SPEEDS)]
        elif cmd == "use":
            r = self.result
            self.a.car = r.car
            self.a.pair[r.car] = r.candidate
            self.a.page = "setup"
            self.a.message = f"Model B on car 0{7 + r.car}. " + ("Apply both to save." if self.c else "Ready to race.")
        elif cmd == "validate":
            a, r = self.a, self.result
            a.car, a.track = r.car, r.track
            a.trial = Trial(a.assets, r.track, a.design, a.driver, r.candidate,
                            selected=a.test_circuit(), reference=r.reference, floor=r.floor)
            a.page = "running"

    def update(self, seconds):
        self.elapsed += seconds
        if self.view != "sweep":
            return
        self.timer += seconds
        if self.timer >= DURATION:
            run = self.setup
            self.view = "bench"
            self.log.record(self.c, run)
            self.view, self.from_log, self.result = "results", False, run
            self._save()

    def validated(self, trial):
        self.result = self.log.validate(self.result, trial.bare.lap, trial.fitted.lap)
        self._save()

    def draw(self, dst, mouse):
        return tunnel_pages.draw(self, dst, mouse)
