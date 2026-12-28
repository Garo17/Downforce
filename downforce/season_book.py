"""A single championship office, separate from exhibition weekends."""

import random
from datetime import datetime

import pygame as pg

from . import season_pages as pages
from .championship import Season
from .draw import H, W
from .grand_prix import DISTANCES
from .identity import identity
from .season_weekend import checkpoint, open_round
from .weather import MODES


class SeasonBook:
    def __init__(self, home, assets):
        self.path = home / "season.json"
        self.assets = assets
        self.season = None
        self.page = "setup"
        self._clear_proposal()
        self.laps = 5
        self.weather = "random"
        self.reliability = "normal"
        self.number = 0
        self.notice = ""
        self.issue = ""
        self.dirty = False

    def _clear_proposal(self):
        self.proposed = self.proposed_ground = self.proposed_suspension = None
        self.proposed_brake_setup = self.proposed_gear_setup = None

    def open(self):
        self._clear_proposal()
        self.notice = ""
        if self.season is None:
            try:
                self.season = Season.load(self.path)
            except FileNotFoundError:
                pass
            except ValueError:
                self.issue = "The season save and recovery copy could not be read."
            if self.season and self.season.recovered:
                self.notice = "Recovered the last readable save."
        if self.season:
            self.show("honours" if self.season.complete else "calendar")
        else:
            self.show("setup")

    def context(self):
        if self.page in ("setup", "replace"):
            return identity(self.proposed.year if self.proposed else 1967)
        if self.season and self.season.formula:
            return identity(self.season.formula.year, wings=self.season.race_options()["wings"])
        return identity()

    def show(self, page):
        self.page = page
        self.sheet = pg.Surface((W, H))
        with self.context():
            pages.render(self, self.sheet)

    def _starters(self):
        if self.issue or self.season:
            self.show("replace")
        else:
            self._start()

    def _start(self):
        # Keep the prior edition even when the user starts a new campaign.
        if self.season or self.issue:
            archive = self.path.parent / "history"
            archive.mkdir(parents=True, exist_ok=True)
            year = self.season.formula.year if self.season and self.season.formula else 1967
            stem = datetime.now().strftime(f"{year}-%Y%m%d-%H%M%S-%f")
            if self.season:
                self.season.save(archive / (stem + ".json"))
            else:
                for old in (self.path, self.path.with_suffix(".bak")):
                    if old.exists():
                        (archive / (stem + old.suffix)).write_bytes(old.read_bytes())
        season = Season(random.randrange(2**32), self.laps, self.weather, self.reliability)
        if self.proposed:
            season.set_formula(self.proposed, self.proposed_ground)
        if self.proposed_suspension:
            season.set_suspension(self.proposed_suspension)
        if self.proposed_brake_setup is not None:
            season.set_brake_setup(self.proposed_brake_setup)
        if self.proposed_gear_setup is not None:
            season.set_gear_setup(self.proposed_gear_setup)
        season.save(self.path)
        self.season = season
        self.dirty = False
        self.notice = self.issue = ""
        self.show("calendar")

    def save(self):
        self.dirty = True
        self.season.save(self.path)
        self.dirty = False
        self.notice = ""

    def save_weekend(self, desk):
        if desk.phase == "result":
            if self.dirty:
                self.save()
            return
        self.season.checkpoint = checkpoint(desk)
        self.save()

    def sign_off(self, desk):
        if desk.round_no != len(self.season.records) + 1:
            return
        self.season.record(desk.gp, desk.weekend.grid)
        self.save()

    def enter(self, *, team_engine=None):
        return open_round(self.season, self.assets, team_engine=team_engine)

    def buttons(self):
        return pages.buttons(self)

    def draw(self, dst, mouse):
        dst.blit(self.sheet, (0, 0))
        return pages.controls(self, dst, mouse)

    def key(self, key):
        if key == pg.K_KP_ENTER:
            key = pg.K_RETURN
        back = "calendar" if self.season else "garage"
        if self.page in ("replace", "reset"):
            return {pg.K_ESCAPE: "cancel-new", pg.K_RETURN: "confirm"}.get(key)
        if self.page == "setup":
            if key in (pg.K_LEFT, pg.K_RIGHT):
                offset = 1 if key == pg.K_RIGHT else -1
                return f"length-{DISTANCES[(DISTANCES.index(self.laps) + offset) % len(DISTANCES)]}"
            return {pg.K_ESCAPE: back, pg.K_RETURN: "start-season"}.get(key)
        if self.page == "record":
            if key in (pg.K_LEFT, pg.K_RIGHT):
                i = self.number + (1 if key == pg.K_RIGHT else -1)
                return f"record-{i}" if 0 <= i < len(self.season.records) else None
            if key in (pg.K_ESCAPE, pg.K_RETURN):
                return "calendar"
        if self.page == "honours":
            return {
                pg.K_ESCAPE: "calendar",
                pg.K_RETURN: "calendar",
                pg.K_d: "drivers",
                pg.K_c: "teams",
            }.get(key)
        if key == pg.K_RETURN:
            if self.season.complete:
                return "honours"
            return "enter-round" if self.page == "calendar" else "calendar"
        if key in (pg.K_LEFT, pg.K_RIGHT):
            tabs = ("calendar", "drivers", "teams")
            return tabs[(tabs.index(self.page) + (1 if key == pg.K_RIGHT else -1)) % 3]
        return {
            pg.K_ESCAPE: "garage" if self.page == "calendar" else "calendar",
            pg.K_d: "drivers",
            pg.K_c: "teams",
            pg.K_a: "calendar",
            pg.K_n: "new-season",
        }.get(key)

    def action(self, cmd):
        if cmd in ("calendar", "drivers", "teams", "honours"):
            self.show(cmd)
        elif cmd.startswith("record-"):
            self.number = int(cmd.split("-")[1])
            self.show("record")
        elif cmd.startswith("length-"):
            self.laps = int(cmd.split("-")[1])
        elif cmd.startswith("climate-") and cmd[8:] in MODES:
            self.weather = cmd[8:]
        elif cmd.startswith("damage-"):
            self.reliability = cmd[7:]
        elif cmd == "start-season":
            self._starters()
        elif cmd == "new-season":
            self._clear_proposal()
            self.show("setup")
        elif cmd == "restart-round":
            self.show("reset")
        elif cmd == "cancel-new":
            self.show("setup" if self.page == "replace" else "calendar")
        elif cmd == "confirm":
            if self.page == "replace":
                self._start()
            elif self.page == "reset":
                self.season.checkpoint = None
                self.save()
                self.show("calendar")
        elif cmd == "retry-save":
            self.save()
            self.show(self.page)
