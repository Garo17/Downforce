"""Career office and annual registration. Championship pages share the existing pit wall."""

import random
import re
from datetime import datetime

import pygame as pg

from . import career_pages as pages
from . import season_pages
from .career import FIRST, LAST, Career
from .commentary import Commentary
from .delegation import Delegation
from .development_pages import DevelopmentDesk
from .factory_pages import FactoryDesk
from .grand_prix import FIELD, Entry
from .identity import identity
from .materials_pages import MaterialsDesk
from .mechanics_pages import MechanicsDesk
from .paddock import briefs, headquarters, retrospective, storage
from .paddock import desk as paddock
from .production_pages import PartsDesk
from .research_pages import ResearchDesk
from .season_book import SeasonBook
from .staff_pages import StaffDesk
from .strategist_pages import StrategistDesk
from .supply_pages import SupplyDesk
from .technical import METHODS
from .technical_pages import TechnicalDesk

SEASON_PAGES = {"calendar", "drivers", "teams", "honours", "record", "reset"}


class CareerBook(SeasonBook):
    def __init__(self, home, assets):
        super().__init__(home, assets)
        self.path = home / "career.json"
        self.career = None
        self.old = None
        self.seat = 0
        self.log_page = self.archive_page = 0
        self.laps = 3
        self.paint = 0
        self.name = "Meridian"
        self.origin = 0
        self.editing = False
        self.page = "found"
        paddock.setup(self)

    def context(self):
        c = self.career
        if self.page in ("found", "charter", "replace-career") or not c:
            return identity(paint=self.paint)
        if c.world and c.world.founded:
            return self.grid_identity()
        if self.old is not None:
            past = c.history[self.old]
            field = tuple(Entry(n, 1, 0, 0) for n in past.names)
            return identity(
                FIRST + self.old,
                c.teams,
                field,
                c.paint,
                past.fitments[self.number if self.page == "record" else -1],
            )
        wings = c.aero.rounds[self.number] if self.page == "record" else c.aero.wings
        return identity(c.year, c.teams, c.market.entries if not c.winter else FIELD, c.paint, wings)

    def grid_identity(self, event=None, wings=None):
        c = self.career
        past = c.history[self.old] if self.old is not None else None
        year = FIRST + self.old if past else c.year
        s = past.season if past else c.season
        reg = s.register
        if self.page == "record" and event is None:
            event = self.number
        if wings is None:
            log = past.fitments if past else c.aero.rounds
            wings = log[event] if event is not None else log[-1] if past else c.aero.wings
        sheet = s.records[event].entry if event is not None else reg.filed
        if sheet:
            field = tuple(c.market.drivers[reg.drivers[i]].entry for i in sheet.people)
        else:
            field = FIELD
        return identity(year, reg.teams, field, c.paint, wings, paints=reg.colours,
                        owners=sheet.owners if sheet else ())

    def open(self):
        self.notice = ""
        if self.career is None:
            try:
                self.career = Career.load(self.path)
            except FileNotFoundError:
                pass
            except ValueError:
                self.issue = "The career save and backup could not be read."
            if self.career and self.career.recovered:
                self.notice = "Recovered your career from its backup."
        if self.career and self.career.world:
            self.career.world.locate(self.career, self.path.parent)
            saved = self.career.world.interruption
            if saved and saved["kind"] != "heat":
                self.suspended, self.discarding, self.multi = True, False, saved["multiple"]
                self.show("simulation")
                return
            after = saved["after"] if saved else "office"
            if after in ("one", "all"):
                self.multi = after == "all"
                after = "simulation"
            if self.prepare_support(after, history_only=not saved):
                return
        self.show("office" if self.career else "found")

    def prepare_support(self, after, history_only=False):
        c = self.career
        if not c or not c.world or (history_only and c.world.founded):
            return False
        if not c.world.due(c):
            return False
        self.after_wire = after
        self.wire_error = ""
        self.show("wire")
        return True

    def stop_support(self, *, save=False):
        if save and self.support:
            self.after_wire = "office"
            self.save()
        if self.support:
            self.support.cancel.set()
            self.support = None

    def run_support(self):
        if self.wire_error:
            return
        c = self.career
        try:
            if self.dirty:
                self.save()
            if self.support is None and c.world.due(c):
                self.support = c.world.support_race(c, self.assets)
                self.support.start()
            if self.support is not None:
                if not self.support.done.is_set():
                    self._autosave(self.support)
                    return
                job, self.support = self.support, None
                c.world.classify(c, job)
                self.save()
            if not c.world.due(c):
                if self.after_wire == "enter-round":
                    self.show("calendar")
                    self.pending_enter = True
                else:
                    self.show(self.after_wire)
        except (OSError, ValueError, pg.error) as exc:
            self.stop_support()
            self.wire_error = str(exc) or "Race interrupted. Please retry."

    def show(self, page):
        if page == "office" and self.career and self.career.retired:
            page = "retrospective"
        if page == "retrospective":
            retrospective.open_report(self)
        if self.page == "paddock" and page != "paddock":
            briefs.stop(self)
        if page == "mechanics" and self.page != page:
            self.mechanics = MechanicsDesk(self.career, self.page)
        if page == "staff" and self.page != page:
            self.staff = StaffDesk(self.career)
        if page == "materials" and self.page != page:
            self.materials = MaterialsDesk(self.career, self.page)
        if page == "parts" and self.page not in (page, "materials"):
            self.parts = PartsDesk(self.career, self.page)
        if page == "research" and self.page not in (page, "materials"):
            self.research = ResearchDesk(self.career, self.page)
        if page == "factory" and self.page != page:
            self.factory = FactoryDesk(self.career)
        if page == "technical" and self.page != page:
            self.technical = TechnicalDesk(self.career)
        if page == "strategists" and self.page != page:
            self.strategists = StrategistDesk(self.career)
        if page == "lab" and self.page != page:
            self.lab = DevelopmentDesk(self.career, self.page)
        if page == "supply" and self.page != page:
            if self.page != "lab":
                self.supply = SupplyDesk(self.career, self.page)
            elif self.lab.origin != "supply":
                self.supply = SupplyDesk(self.career, "office")
        self.editing = False
        self.page = page
        if page not in SEASON_PAGES and page != "annual":
            self.old = None
            if self.career:
                self.season = self.career.season
        if page in SEASON_PAGES:
            with self.context():
                super().show(page)
        elif page == "market" and self.career.winter:
            seats = self.career.market.seats[:2]
            if None in seats:
                self.seat = seats.index(None)

    def _start(self):
        c = Career(
            random.randrange(2**32),
            self.name,
            self.paint,
            self.origin,
            self.laps,
            self.weather,
            self.reliability,
        )
        if self.full:
            c.start_campaign(self.path.parent, base=self.base, ambition=self.goal,
                             ironman=self.ironman, config=self.charter)
        if self.career or self.issue:
            directory = self.path.parent / "history"
            directory.mkdir(parents=True, exist_ok=True)
            archive = directory / datetime.now().strftime("career-%Y%m%d-%H%M%S-%f.json")
            if self.career:
                self.career.save(archive, fresh=True)
            else:
                for p in (self.path, self.path.with_suffix(".bak")):
                    if p.exists():
                        archive.with_suffix(p.suffix).write_bytes(p.read_bytes())
        c.save(self.path, fresh=True)
        self.career = c
        self.seat = 0
        self.issue = self.notice = ""
        self.dirty = False
        paddock.setup(self)
        if not self.prepare_support("office"):
            self.show("office")

    def _autosave(self, job):
        if self.career.world and job.marker is not None and job.marker != self.save_marker:
            self.save()

    def _capture(self):
        """Suspend an unattended round without banking a partial classification."""
        c = self.career
        if not c.world:
            return
        if self.job:
            c.world.interruption = self.job.checkpoint(self.multi)
            self.save_marker = self.job.marker
        elif self.support:
            job = self.support
            self.save_marker = job.marker
            state = job.checkpoint()
            if job.done.is_set() and job.entry:
                c.world.classify(c, job)
                self.support = None
            elif state:
                after = self.after_wire
                if after == "simulation":
                    after = "all" if self.multi else "one"
                c.world.interruption = dict(state, after=after)
        else:
            self.save_marker = None

    def save(self):
        self.dirty = True
        self._capture()
        self.career.save(self.path)
        self.dirty = False
        self.notice = ""

    def _commit(self, page, notice=""):
        # The in-memory screen must match an accepted deal even on a failed disk write.
        try:
            self.save()
            self.notice = notice
        finally:
            self.show(page)

    def manual_save(self, desk=None, *, copy=False):
        if desk is not None:
            self.save_weekend(desk)
        else:
            self.save()
        if copy:
            storage.duplicate(self)
            if self.page == "files":
                storage.refresh(self)
            return "Copy saved. Open Career Files with F12 in your office."
        return "Career saved."

    def sign_off(self, desk):
        if desk.round_no == len(self.season.records) + 1:
            self.career.record(desk.gp, desk.weekend.grid)
            self.save()

    def enter(self, *, team_engine=None):
        if self.old is not None or self.career.winter:
            raise ValueError("Register both cars before entering a race.")
        if self.career.world and self.career.world.due(self.career):
            raise ValueError("The junior heat must finish first.")
        if self.career.world and self.career.world.interruption:
            raise ValueError("Resume the delegated weekend first.")
        desk = super().enter(team_engine=team_engine)
        desk.commentary = Commentary(self.season, self.career)
        return desk

    @property
    def headquarters(self):
        return self.page == "office" and self.career and self.career.world and self.career.world.founded

    def buttons(self):
        if self.headquarters:
            return headquarters.render(self).items
        if self.page in paddock.PAGES:
            return paddock.render(self).items
        if self.page not in SEASON_PAGES:
            return pages.layout(self)
        items = []
        for item in season_pages.buttons(self):
            cmd, rect, *_rest = item
            finale = self.page == "honours" and self.old is None and self.career.world and self.career.year >= LAST
            if cmd == "calendar" and finale:
                item = ("calendar", rect, "CALENDAR   ESC")
            if cmd == "garage":
                item = (
                    "archive" if self.old is not None else "office",
                    rect,
                    "ESC  HISTORY" if self.old is not None else "ESC  OFFICE",
                )
            if cmd == "new-season":
                if self.page == "honours":
                    items.append(("annual", (852, 687, 129, 46), "YEAR FILE"))
                    if finale:
                        items.append(("retrospective", rect, "REVIEW   ENTER"))
                        continue
                    item = (
                        "archive" if self.old is not None else "office",
                        rect,
                        "HISTORY" if self.old is not None else "TEAM OFFICE",
                    )
                elif self.old is None:
                    item = ("works", rect, "DEVELOPMENT")
                    if self.career.year >= 1968 and not self.season.checkpoint:
                        items.append(("aero", (844, 689, 187, 43), "WINGS   W"))
                else:
                    continue
            items.append(item)
        return items

    def draw(self, dst, mouse):
        with self.context():
            if self.headquarters:
                return headquarters.render(self, dst, mouse).pointer
            if self.page in paddock.PAGES:
                return paddock.render(self, dst, mouse).pointer
            if self.page in SEASON_PAGES:
                return super().draw(dst, mouse)
            if self.page == "lab":
                self.lab.mouse = mouse
            return pages.controls(self, dst, mouse, pages.layout(self, dst))

    def type_name(self, e):
        if e.key in (pg.K_ESCAPE, pg.K_RETURN, pg.K_KP_ENTER, pg.K_TAB):
            self.editing = False
        elif e.key == pg.K_BACKSPACE:
            self.name = "" if self.select_all else self.name[:-1]
            self.select_all = False
        elif e.key == pg.K_a and getattr(e, "mod", 0) & pg.KMOD_CTRL:
            self.select_all = True
        elif re.fullmatch(r"[A-Za-z0-9 &'.,-]", getattr(e, "unicode", "")):
            self.name = (("" if self.select_all else self.name) + e.unicode)[:14]
            self.select_all = False

    def key(self, key):
        if key == pg.K_KP_ENTER:
            key = pg.K_RETURN
        if self.page == "simulation" and self.suspended:
            if self.discarding:
                return {pg.K_ESCAPE: "keep-session", pg.K_RETURN: "discard-session"}.get(key)
            if key == pg.K_F12 and not self.dirty:
                return "files"
        if self.headquarters:
            action = headquarters.render(self).keys.get(key)
            if action:
                return action
        if self.page in paddock.PAGES:
            return paddock.render(self).keys.get(key)
        if key == pg.K_F12 and self.old is None and self.page in ("found", "office", "calendar", "market", "works", "accounts"):
            return "files"
        if key == pg.K_F4 and not self.editing:
            if self.page == "found":
                return "full-career"
            if self.page in ("office", "calendar", "market", "works", "accounts") and self.old is None and self.career.world:
                return "paddock"
        if self.page == "lab":
            return self.lab.key(key)
        if self.page == "staff":
            return self.staff.key(key)
        if self.page == "materials":
            return self.materials.key(key)
        if self.page in ("office", "works") and key == pg.K_F6:
            return "materials"
        if self.page == "parts":
            return self.parts.key(key)
        if self.page in ("office", "works") and key == pg.K_F7:
            return "parts"
        if self.page == "research":
            return self.research.key(key)
        if self.page in ("office", "works") and key == pg.K_r:
            return "research"
        if self.page == "factory":
            return self.factory.key(key)
        if self.page in ("office", "works") and key in (pg.K_f, pg.K_v):
            if key == pg.K_f and self.page == "office" and 1977 <= self.career.year <= 1983:
                return "ground"
            return "factory"
        if self.page == "technical":
            return self.technical.key(key)
        if self.page == "strategists":
            return self.strategists.key(key)
        if self.page == "proposal":
            if pg.K_1 <= key <= pg.K_3:
                return "method-" + tuple(METHODS)[key - pg.K_1]
            if key in (pg.K_LEFT, pg.K_RIGHT):
                step = 1 if key == pg.K_RIGHT else -1
                return "method-" + tuple(METHODS)[(tuple(METHODS).index(self.method) + step) % 3]
        if self.page == "works" and pg.K_1 <= key <= pg.K_3:
            return "develop-" + ("engine", "chassis", "reliability")[key - pg.K_1]
        if self.page in ("office", "works") and key == pg.K_g:
            return "technical"
        if self.page == "mechanics":
            return self.mechanics.key(key)
        if (
            key == pg.K_F9 and self.old is None
            and self.page in ("office", "calendar", "register", "market", "works", "accounts", "archive", "supply")
            and (self.page != "supply" or not self.supply.pending)
        ):
            return "lab"
        if key == pg.K_F8 and self.old is None and self.page in (
            "office", "calendar", "register", "market", "works", "accounts", "archive"
        ):
            return "supply"
        if self.page == "supply":
            return self.supply.key(key)
        if self.page in SEASON_PAGES:
            if (self.page == "honours" and self.old is None and self.career.world
                    and self.career.year >= LAST and key == pg.K_RETURN):
                return "retrospective"
            if key == pg.K_f and self.page == "calendar" and self.old is None:
                return "ground"
            if key == pg.K_y and self.page == "calendar" and self.old is None:
                return "era"
            if key == pg.K_w and self.page == "calendar" and self.old is None:
                return "aero"
            if key == pg.K_n:
                return None
            if key == pg.K_ESCAPE and self.page == "calendar":
                return "archive" if self.old is not None else "office"
            return super().key(key)
        if self.editing:
            return None
        if key == pg.K_ESCAPE:
            return self.buttons()[0][0]
        if key == pg.K_RETURN:
            return next(
                (item[0] for item in self.buttons() if len(item) > 3 and item[3] == "ENTER"), None
            )
        if self.page == "office":
            if key == pg.K_u:
                return "mechanics"
            if key == pg.K_i:
                return "strategists"
        if self.page in ("office", "market", "works", "archive", "accounts"):
            return {
                pg.K_w: "aero",
                pg.K_y: "era",
                pg.K_f: "ground",
                pg.K_o: "office",
                pg.K_t: "market",
                pg.K_p: "staff",
                pg.K_d: "works",
                pg.K_h: "archive",
                pg.K_b: "accounts",
            }.get(key)
        return None

    def _offer(self, driver_id):
        m = self.career.market
        driver = self.career.roster()[driver_id]
        source = m.seat(driver_id)
        self.candidate = driver
        if source in (0, 1):
            self.seat = source
        if not m.locked and self.career.world:
            self.desk_return = "market"
            self.group = next(i for i, (_, mod) in enumerate(paddock.GROUPS) if mod is paddock.personnel)
            self.tab = paddock.personnel.TABS.index("Contract offer")
            paddock.personnel.select(self, self.seat, driver)
            self.show("paddock")
            return
        if not m.locked:
            if source == self.seat:
                deal = m.seats[source]
                self.salary, self.bonus, self.years = deal.salary, deal.bonus, deal.years
            else:
                self.salary, self.bonus, self.years = driver.ask, 0, 1
        self.show("offer")

    @property
    def terms(self):
        return (self.seat, self.candidate.id, self.salary, self.bonus, self.years)

    def action(self, cmd):
        c = self.career
        self.notice = ""
        self.editing = False
        if cmd in ("restart-round", "confirm") and c and c.world and c.world.ironman:
            raise ValueError("Ironman preserves the current session.")
        if (c and c.retired and self.page in ("paddock", "retrospective", "files")
                and not cmd.startswith("world:") and cmd not in ("office", "retrospective", "files", "found")):
            raise ValueError("This career is archived.")
        if cmd == "retrospective":
            self.show("retrospective")
        elif cmd == "files":
            storage.open_files(self)
        elif cmd.startswith("world:") and self.page in paddock.PAGES:
            paddock.action(self, cmd[6:])
        elif cmd == "full-career" and self.page == "found":
            paddock.open_charter(self)
        elif cmd == "paddock" and c and c.world and c.world.founded:
            self.desk_return = self.page
            self.show(cmd)
        elif cmd.startswith("lab:") and self.page == "lab":
            self.lab.action(self, cmd.split(":", 1)[1])
        elif cmd.startswith("supply:") and self.page == "supply":
            self.supply.action(self, cmd.split(":", 1)[1])
        elif cmd.startswith("staff:") and self.page == "staff":
            self.staff.action(self, cmd.split(":", 1)[1])
        elif cmd.startswith("materials:") and self.page == "materials":
            self.materials.action(self, cmd.split(":", 1)[1])
        elif cmd.startswith("parts:") and self.page == "parts":
            self.parts.action(self, cmd.split(":", 1)[1])
        elif cmd.startswith("research:") and self.page == "research":
            self.research.action(self, cmd.split(":", 1)[1])
        elif cmd.startswith("factory:") and self.page == "factory":
            self.factory.action(self, cmd.split(":", 1)[1])
        elif cmd.startswith("technical:") and self.page == "technical":
            self.technical.action(self, cmd.split(":", 1)[1])
        elif cmd.startswith("strategists:") and self.page == "strategists":
            self.strategists.action(self, cmd.split(":", 1)[1])
        elif cmd.startswith("mechanics:") and self.page == "mechanics":
            self.mechanics.action(self, cmd.split(":", 1)[1])
        elif cmd in (
            "office", "market", "works", "accounts", "archive", "found", "delegate",
            "supply", "lab", "staff", "mechanics", "strategists", "technical", "factory", "research", "parts", "materials",
        ):
            self.log_page = self.archive_page = 0
            self.show(cmd)
        elif cmd == "name":
            self.editing = self.select_all = True
        elif cmd.startswith("paint-"):
            self.paint = int(cmd[-1])
        elif cmd.startswith("origin-"):
            self.origin = int(cmd[-1])
        elif cmd in ("create", "sign-charter"):
            self.full = cmd == "sign-charter"
            if c or self.issue:
                self.show("replace-career")
            else:
                self._start()
        elif cmd == "confirm-career":
            self._start()
        elif cmd.startswith("seat-"):
            self.seat = int(cmd[-1])
        elif cmd.startswith("recruit-"):
            self.show("market")
            self.seat = int(cmd[-1])
        elif cmd.startswith("market-page-"):
            self.market_page = int(cmd.rsplit("-", 1)[1])
        elif cmd.startswith("candidate-"):
            self._offer(int(cmd.split("-")[1]))
        elif cmd.startswith(("salary:", "years:", "bonus:")):
            var, amount = cmd.split(":")
            lo, hi = {"salary": (12, 84), "years": (1, 3), "bonus": (0, 3)}[var]
            setattr(self, var, min(hi, max(lo, getattr(self, var) + int(amount))))
        elif cmd == "match":
            self.salary = min(84, c.driver_quote(*self.terms).counter)
        elif cmd == "sign":
            c.sign(*self.terms)
            self._commit("office", f"{self.candidate.name} signed for car 0{7 + self.seat}.")
        elif cmd.startswith("develop-"):
            self.part = cmd.split("-")[1]
            self.method = "standard"
            self.show("proposal")
        elif cmd.startswith("method-") and self.page == "proposal":
            if cmd[7:] in METHODS:
                self.method = cmd[7:]
        elif cmd == "approve" and self.page == "proposal":
            c.develop(self.part, self.method)
            self._commit(
                "works",
                "Fitted to both cars."
                if c.winter
                else f"Both cars due an upgrade for round {c.due_round(self.part)}.",
            )
        elif cmd == "register":
            self.show("register")
        elif cmd.startswith("status:") and self.page == "register":
            c.market.leader = int(cmd.split(":")[1])
            self._commit("register")
        elif cmd == "lock":
            c.register()
            self._commit("calendar")
        elif cmd == "close-year":
            self.show("retrospective" if c.world and c.year >= LAST else "close")
        elif cmd == "annual":
            self.log_page = 0
            self.show("annual")
        elif cmd == "advance":
            c.advance()
            self._commit("office", f"The {c.year} market is open. Review transfers in the ledger.")
        elif cmd.startswith("past-"):
            i = int(cmd.split("-")[1])
            if i < len(c.history):
                self.old = i
                self.season = c.history[i].season
            self.show("honours")
        elif cmd in ("earlier", "later"):
            key = "archive_page" if self.page == "archive" else "log_page"
            setattr(self, key, getattr(self, key) + (1 if cmd == "earlier" else -1))
        elif cmd in ("one", "all"):
            if not c.can_simulate:
                raise ValueError("Only unstarted races can be delegated.")
            self.multi = cmd == "all"
            self.job = None
            self.suspended = self.discarding = False
            self.show("simulation")
        elif cmd == "stop" and self.page == "simulation":
            if c.world and (c.world.interruption or self.job and self.job.qualifying):
                self.suspended = True
                self.save()
            else:
                if self.job:
                    self.job.practice.cancel.set()
                self.job = None
                self.show("office")
        elif cmd == "resume-session" and self.suspended:
            self.suspended = self.discarding = False
        elif cmd == "end-after-round" and self.suspended:
            self.multi = False
            c.world.interruption["multiple"] = False
            self.save()
        elif cmd in ("reset-session", "keep-session", "discard-session") and self.suspended:
            if c.world.ironman:
                raise ValueError("Ironman preserves the current session.")
            if cmd == "discard-session" and self.discarding:
                if self.job:
                    self.job.practice.cancel.set()
                self.job = c.world.interruption = None
                self.suspended = self.discarding = False
                self._commit("office", "The unfinished round was cancelled.")
            else:
                self.discarding = cmd == "reset-session"
        else:
            super().action(cmd)

    def update(self, *, team_engine=None):
        if self.page == "paddock":
            briefs.update(self)
            return
        if self.page == "wire":
            self.run_support()
            return
        if self.page == "research":
            self.research.update(self)
        if self.page != "simulation" or self.suspended:
            return
        try:
            if self.job is None:
                if self.prepare_support("simulation"):
                    return
                self.job = Delegation(self.career, self.assets, team_engine=team_engine)
            if self.job.run_slice():
                self.career.record(self.job.gp, self.job.qualifying)
                self.job = None
                self.save()
                if self.season.complete:
                    self.show("honours")
                elif not self.multi:
                    self.number = len(self.season.records) - 1
                    self.show("record")
            else:
                self._autosave(self.job)
        except (OSError, ValueError, pg.error) as exc:
            if self.career.world and self.career.world.interruption:
                self.suspended = True
                if not isinstance(exc, OSError):
                    self.job = None
            else:
                self.job = None
                self.show("office")
            raise
