"""Wings can be studied in an exhibition or built and fitted in a career."""

from dataclasses import replace

import pygame as pg

from . import wing_pages
from .championship import CALENDAR
from .engineering import Design
from .grand_prix import FIELD
from .identity import identity
from .technology import BARE, standard
from .tunnel import TunnelLog
from .tunnel_desk import TunnelDesk
from .wing_trials import Trial


class AeroDesk:
    def __init__(self, assets, book=None, origin="garage", track="Goldstone", *, selected=None):
        self.assets = assets
        self.origin = origin
        self.book = book
        self.career = c = book.career if book else None
        self.car = 0
        self.speed = 200
        self.project = "aero"
        self.trial = None
        self.tunnel = None
        self.demo_log = TunnelLog()
        self.message = ""
        self.phase = 2
        self.selected = selected
        self.circuits = CALENDAR
        if c:
            self.pair = list(c.aero.wings[:2])
            self.circuits = c.season.calendar
            self.track = self.circuits[min(len(self.circuits) - 1, len(c.season.records))]
            self.page = "setup" if c.aero.stage else "research"
        else:
            self.pair = [standard(2), replace(standard(2), front=0, rear=0)]
            if selected and track not in CALENDAR:
                self.circuits = (*CALENDAR, track)
            self.track = track if track in self.circuits else CALENDAR[0]
            self.page = "setup"

    @property
    def uses_selected(self):
        return self.selected is not None and self.track == self.selected.path.stem

    def test_circuit(self):
        if self.career and self.career.season.register:
            return self.career.season.circuit(self.assets, self.circuits.index(self.track))
        return self.selected if self.uses_selected else None

    @property
    def year(self):
        return self.career.year if self.career else (1969 if self.phase == 3 else 1968)

    @property
    def grid(self):
        if self.career:
            return tuple(self.pair) + self.career.aero.wings[2:]
        # An experimental grid. One Wren runs the control setup by default.
        rival = standard(self.phase, 94)
        return (*self.pair, rival, replace(rival, rear=1), *BARE[:2])

    @property
    def wing(self):
        return self.pair[self.car]

    @property
    def design(self):
        return self.career.design_for(self.car) if self.career else Design()

    @property
    def driver(self):
        if self.career:
            m = self.career.market
            if m.seats[self.car]:
                return m.drivers[m.seats[self.car].driver].entry
            return replace(FIELD[0], name="Works tester")
        return FIELD[self.car]

    @property
    def editable(self):
        if self.career is None:
            return True
        cp = self.career.season.checkpoint or {}
        return bool(
            self.career.aero.stage
            and not self.career.season.complete
            and "grid" not in cp
            and "race" not in cp
        )

    @property
    def blocked(self):
        if self.origin == "gp":
            return "Commission new hardware between weekends."
        return self.career.aero.blocker(self.career)

    def open_tunnel(self, direct=False):
        self.tunnel = TunnelDesk(self, direct)
        self.page = "tunnel"

    def buttons(self):
        if self.page == "tunnel":
            return self.tunnel.buttons()
        return wing_pages.buttons(self)

    def key(self, key):
        if key == pg.K_KP_ENTER:
            key = pg.K_RETURN
        if self.page == "tunnel":
            return self.tunnel.key(key)
        cmd = {
            pg.K_n: "tunnel",
            pg.K_ESCAPE: self.buttons()[0][0],
            pg.K_1: "car-0",
            pg.K_2: "car-1",
            pg.K_3: "race-3d",
            pg.K_t: "test",
            pg.K_r: "research",
            pg.K_LEFT: "previous-track",
            pg.K_RIGHT: "next-track",
        }.get(key)
        for item in self.buttons():
            if item[0] == cmd or (key == pg.K_RETURN and len(item) > 3 and item[3] == "ENTER"):
                return item[0]
        return None

    def cancel(self):
        if self.trial and not self.trial.done:
            self.trial.cancel()

    def apply(self):
        if not self.editable or not self.career:
            raise ValueError("This grid is locked.")
        self.career.aero.apply(self.career, self.pair)
        self.book.save()
        self.book.notice = "Wing settings saved for both cars."

    def action(self, cmd):
        self.message = ""
        if cmd not in {row[0] for row in self.buttons()}:
            return
        c = self.career
        if self.page == "tunnel":
            self.tunnel.action(cmd)
        elif cmd == "tunnel":
            self.open_tunnel()
        elif cmd == "back-tunnel":
            self.cancel()
            self.page = "tunnel"
        elif cmd == "research":
            self.page = "research"
        elif cmd in ("back-setup", "cancel-trial"):
            self.cancel()
            self.page = "setup"
        elif cmd in ("basic", "rig"):
            self.project = "aero-rig" if cmd == "rig" else "aero"
        elif cmd == "fund":
            c.aero.commission(c, self.project)
            self.pair = list(c.aero.wings[:2])
            due = c.due_round("aero")
            self.page = "setup" if c.aero.stage and due is None else "research"
            self.message = (
                "New wings installed on both cars."
                if due is None
                else f"Build underway. Ready for round {due}."
            )
            self.book.save()
        elif cmd.startswith("car-"):
            self.car = int(cmd[-1])
        elif cmd.startswith("spec-"):
            self.phase = int(cmd[-1])
            self.pair = [standard(self.phase), replace(standard(self.phase), front=0, rear=0)]
            self.car = 0
        elif cmd.startswith("speed-"):
            self.speed = int(cmd.split("-")[1])
        elif cmd.startswith(("front-", "rear-")):
            part, angle = cmd.split("-")
            self.pair[self.car] = replace(self.wing, **{part: int(angle)})
        elif cmd == "copy":
            self.pair[1 - self.car] = self.wing
            self.message = f"Setup copied to car 0{8 - self.car}."
        elif cmd == "bare":
            self.pair[self.car] = replace(self.wing, front=0, rear=0)
        elif cmd.startswith("circuit-"):
            self.track = self.circuits[int(cmd.split("-")[1])]
        elif cmd in ("previous-track", "next-track"):
            self.track = self.circuits[
                (self.circuits.index(self.track) + (1 if cmd == "next-track" else -1))
                % len(self.circuits)
            ]
        elif cmd == "test":
            self.trial = Trial(
                self.assets,
                self.track,
                self.design,
                self.driver,
                self.wing,
                selected=self.test_circuit(),
            )
            self.page = "running"

    def update(self, seconds=0.0):
        if self.page == "tunnel":
            self.tunnel.update(seconds)
        elif self.page == "running":
            try:
                if self.trial.run_slice():
                    self.page = "report"
            except (ValueError, OSError, pg.error):
                self.cancel()
                self.page = "tunnel" if self.trial.reference is not None else "setup"
                raise
            if self.page == "report" and self.trial.reference is not None:
                self.tunnel.validated(self.trial)

    def draw(self, dst, mouse):
        with self.book.context() if self.book else identity(self.year, wings=self.grid):
            if self.page == "tunnel":
                return self.tunnel.draw(dst, mouse)
            return wing_pages.draw(self, dst, mouse)
