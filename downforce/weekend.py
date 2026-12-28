"""Manage sessions, the track surface and each driver's tyres across a weekend."""

from functools import cached_property

import pygame as pg

from . import (
    electrical,
    fuel_delivery,
    hydraulics,
    physiology,
    pressure_trim,
    psychology,
    session_board,
    steering,
    timed_checkpoint,
    timesheet,
    wheel_loss,
)
from .acoustics import Listener
from .allocation import Allocation
from .circuit_data import circuit_inputs
from .crowd_data import track_crowd
from .drive import controls
from .engine_specs import race_engines
from .evolution import Surface
from .garage import button
from .gear_setup import GearSetup
from .neural import DT
from .rain_art import RainArt
from .stint import WET
from .timed_runs import TimedRun
from .wheel_data import conditions, rain_at_listener

SESSION_PHASES = ("briefing", "timed", "times")
SPEEDS = timed_checkpoint.RATES


class Weekend:
    def __init__(self, desk):
        self.desk = desk
        self.learned = [0] * 6
        self.weather = "dry"
        self.bests = {mode: [None] * 6 for mode in ("dry", "rain")}
        self.best_setups = {mode: [None] * 6 for mode in ("dry", "rain")}
        self.best_suspensions = {mode: [None, None] for mode in ("dry", "rain")}
        self.best_brakes = {mode: [None, None] for mode in ("dry", "rain")}
        self.best_gears = {mode: [None, None] for mode in ("dry", "rain")}
        self.run = self.grid = None
        self.attempt = 0
        self.laps = 3
        self.human = None
        self.is_q = False
        self.release = [0, 0]
        self.trim_driver = self.trim_wheel = 0
        self.allocation = Allocation()
        self.plans = {
            ("dry", False): [[1, 1, 1], [2, 1, 1]],
            ("dry", True): [[2, 1, 2], [2, 1, 2]],
            ("rain", False): [[WET, 1, 1], [WET, 1, 1]],
            ("rain", True): [[WET, 1, 2], [WET, 1, 2]],
        }
        self.set_choices = {key: [None, None] for key in self.plans}

    @cached_property
    def surface(self):
        """The next session starts from the last classified track conditions."""
        return Surface(self.desk.track)

    @property
    def picks(self):
        return self.set_choices[self.weather, self.is_q]

    @property
    def best(self):
        return self.bests[self.weather]

    @property
    def best_setup(self):
        return self.best_setups[self.weather]

    @property
    def settings(self):
        return self.plans[self.weather, self.is_q]

    @property
    def driving(self):
        return self.run.human in self.run.active

    def briefing(self, qualifying):
        self.desk.waiting = False
        self.is_q = qualifying
        self.desk.phase = "briefing"
        self.desk.sheet = session_board.briefing(self)

    def start(self):
        d = self.desk
        if d.phase != "briefing" or self.grid:
            return
        self.run = self.run_from_booking(d.race_options())
        self.open_run()

    def run_from_booking(self, options):
        d = self.desk
        # Practice variability must not reshuffle the qualification or race seed.
        seed = d.seed if self.is_q else d.seed ^ (0x7000 + self.attempt)
        return TimedRun(
            d.practice,
            seed,
            self.is_q,
            self.laps,
            self.settings,
            self.learned,
            None if self.is_q else self.human,
            weather=self.weather,
            reliability=d.reliability,
            allocation=self.allocation,
            engines=d.engines,
            surface=self.surface,
            release=self.release if self.is_q else None,
            picks=self.picks,
            record=timed_checkpoint.enabled(d.season),
            **options,
        )

    def open_run(self):
        d = self.desk
        d.rain_art = RainArt(d.track) if self.run.weather.enabled else None
        d.focus = next(iter(self.run.active), 0)
        d.prepare_camera(self.driving)
        d.accum = 0
        d.rate = 1
        d.paused = d.menu = False
        d.expanded = False
        d.tread = None
        d.phase = "timed"

    def _classify(self):
        """Bank completed practice laps exactly once or lock in the qualifying order."""
        d, run = self.desk, self.run
        if d.phase != "timed":
            return
        run.finish_sets()
        self.allocation = run.allocation
        if run.engines:
            d.engines = run.engines.copy()
        d.fuel_setup = fuel_delivery.equipment(run)
        d.electrical_setup = electrical.equipment(run)
        d.hydraulic_setup = hydraulics.equipment(run)
        d.steering_setup = steering.equipment(run)
        d.fitness_setup = physiology.between(run)
        d.mind_setup = psychology.between(run)
        from .engineer_board import debrief

        d.notes = debrief(run)
        d.notes_wet = self.weather == "rain"
        self.surface = run.surface
        # Repeating a session defaults to automatic selection. Refit a specific
        # set explicitly after checking its wear and heat history in the store.
        self.picks[:] = [None, None]
        if run.qualifying:
            self.grid = run
        else:
            self.attempt += 1
            for i, best in enumerate(run.best):
                self.learned[i] += sum(t is not None for t in run.times[i])
                if best is not None and (self.best[i] is None or best < self.best[i]):
                    self.best[i] = best
                    st = run.stints[i]
                    self.best_setup[i] = (st.compound, st.setup)
                    if i < 2:
                        self.best_suspensions[self.weather][i] = run.suspension[i] if run.suspension else None
                        self.best_brakes[self.weather][i] = run.cars[i].brakes.setup
                        self.best_gears[self.weather][i] = (
                            run.best_gears[i] or run.cars[i].gear_setup or GearSetup()
                        )
        d.paused = d.menu = False
        self._report()

    def _report(self, page=0):
        d = self.desk
        d.tread = None
        d.phase = "times"
        d.page = page
        d.sheet = timesheet.sheet(self.run, d.name, page)

    def buttons(self):
        d = self.desk
        if d.phase == "times":
            return timesheet.buttons(self.run, d.page)
        if d.phase == "briefing":
            return session_board.brief_buttons(self)
        return session_board.live_buttons(self)

    def key(self, key):
        d = self.desk
        if d.phase == "briefing":
            if self.is_q and key in (pg.K_j, pg.K_k):
                i = int(key == pg.K_k)
                return f"release-{i}-{(self.release[i] + 1) % 3}"
            if key in (pg.K_7, pg.K_8):
                return f"psi-{key - pg.K_7}-{self.trim_wheel}-pick"
            return pressure_trim.key(key, self.trim_driver, self.trim_wheel) or {
                pg.K_RETURN: "launch", pg.K_ESCAPE: "back-entry"
            }.get(key)
        if d.phase == "times":
            if self.run.qualifying:
                return "to-grid" if key in (pg.K_ESCAPE, pg.K_RETURN) else None
            return {
                pg.K_ESCAPE: "back-entry",
                pg.K_RETURN: "qualify",
                pg.K_q: "qualify",
                pg.K_r: "another",
                pg.K_LEFT: "prev-times",
                pg.K_RIGHT: "next-times",
            }.get(key)
        if d.menu:
            return {pg.K_ESCAPE: "menu", pg.K_RETURN: "menu", pg.K_g: "garage"}.get(key)
        if key == pg.K_RETURN and not self.is_q:
            return "end-practice"
        if self.driving:
            if key in (pg.K_e, pg.K_q):
                return "upshift" if key == pg.K_e else "downshift"
        else:
            if pg.K_1 <= key <= pg.K_6:
                return f"watch-{key - pg.K_1}"
            if key in (pg.K_LEFT, pg.K_RIGHT):
                index = SPEEDS.index(d.rate) + (1 if key == pg.K_RIGHT else -1)
                return f"rate-{SPEEDS[max(0, min(index, len(SPEEDS) - 1))]}"
            for i, keys in enumerate(((pg.K_q, pg.K_w, pg.K_e), (pg.K_a, pg.K_s, pg.K_d))):
                if key in keys:
                    return f"pace-{i}-{keys.index(key)}"
        return {
            pg.K_SPACE: "freeze",
            pg.K_p: "freeze",
            pg.K_ESCAPE: "menu",
            pg.K_c: "rotate",
            pg.K_TAB: "map",
            pg.K_MINUS: "out",
            pg.K_EQUALS: "in",
            pg.K_PLUS: "in",
            pg.K_KP_PLUS: "in",
            pg.K_KP_MINUS: "out",
        }.get(key)

    def action(self, cmd):
        d = self.desk
        if cmd in ("back-entry", "to-grid"):
            d.waiting = False
            d.entry_sheet()
        elif cmd == "qual-times" and self.grid:
            self._report()
        elif cmd in ("practice", "another", "qualify") and not self.grid:
            self.briefing(cmd == "qualify")
        elif d.phase == "times":
            if any(b[0] == cmd for b in self.buttons()):
                self._report(d.page + (1 if cmd == "next-times" else -1))
        elif d.phase == "briefing":
            if cmd.startswith("session-"):
                self.weather = cmd.split("-")[1]
                d.sheet = session_board.briefing(self)
            elif cmd.startswith("laps-"):
                self.laps = int(cmd.split("-")[1])
            elif self.is_q and cmd.startswith("release-"):
                _, driver, slot = cmd.split("-")
                self.release[int(driver)] = int(slot)
            elif cmd.startswith("drive-"):
                self.human = None if cmd == "drive-team" else int(cmd[-1])
            elif cmd.startswith("use-"):
                i = int(cmd[-1])
                if self.best_setup[i]:
                    self.settings[i][:2] = self.best_setup[i]
                    self.picks[i] = None
                    self.trim_driver = i
            elif cmd.startswith("psi-"):
                _, driver, wheel, action = cmd.split("-")
                self.trim_driver, self.trim_wheel = int(driver), int(wheel)
                plan = self.settings[self.trim_driver]
                plan[1] = pressure_trim.adjust(plan[1], self.trim_wheel, action)
            elif cmd.startswith("set-"):
                i, field, choice = map(int, cmd.split("-")[1:])
                if field == 0:
                    self.picks[i] = None
                self.settings[i][field] = choice
                self.trim_driver = i
        elif d.phase == "timed":
            if cmd == "freeze":
                d.paused = not d.paused
            elif cmd == "menu":
                d.menu = not d.menu
            elif cmd == "end-practice" and not self.is_q:
                self.run.finish()
                self._classify()
            elif cmd.startswith("pace-"):
                _, car, val = cmd.split("-")
                self.run.order_driver("pace", int(car), int(val))
            elif cmd in ("upshift", "downshift") and self.driving and not d.paused:
                self.run.order_driver("shift", self.run.human, 1 if cmd == "upshift" else -1)
            elif cmd.startswith("rate-") and not self.driving:
                d.rate = int(cmd.split("-")[1])
            elif cmd.startswith("watch-") and not self.driving and int(cmd[-1]) in self.run.active:
                d.focus, d.overview = int(cmd[-1]), False
            elif cmd == "map":
                d.overview = not d.overview
            elif cmd == "rotate":
                d.cam.up = not d.cam.up
                d.overview = False
            elif cmd in ("in", "out"):
                d.overview = False
                d.cam.zoom = min(40, max(6, d.cam.zoom * (1.2 if cmd == "in" else 1 / 1.2)))

    def update(self, seconds, motor, muted, pressed):
        d, run = self.desk, self.run
        if d.paused or d.menu:
            return
        radio = getattr(d, "radio", None)
        if radio:
            radio.prepare(run)
        inputs = controls(pressed) if self.driving and pressed else (0, 0, 0)
        d.accum += seconds * d.rate
        era = getattr(run, "era", None)
        capture_trails = d.render3d or (d.cam and getattr(era, "year", None) == 1989)
        while d.accum + 1e-10 >= DT:
            d.accum -= DT
            run.step(inputs)
            if capture_trails and round(run.elapsed / DT) % 2 == 0:
                d.cam.trails.fleet(run, run.active, run.elapsed)
            if run.done:
                motor.silence()
                self._classify()
                return
        if d.focus not in run.active and run.active and not wheel_loss.just_lost(run.cars[d.focus], run.elapsed):
            d.focus = next(i for i in run.order if i in run.active)
        call = radio.update(run, seconds, muted) if radio else None
        if muted:
            d._crowd = None
            for car in run.cars:
                car.strikes = ()
        if d.focus not in run.active:
            motor.silence()
        elif not muted:
            i = d.focus
            c = run.cars[i]
            listener = Listener.from_view(d)
            samples = conditions(run, run.active)
            rain = rain_at_listener(run.weather, listener, samples[c].rain)
            motor.update(
                c,
                run.pack.drivers[i].gas,
                d.track.surface_at(c.x, c.y) != 1,
                departed=tuple(v for k, v in enumerate(run.cars) if k not in run.active and v.strikes),
                angle=0 if d.overview else d.cam.angle,
                rain=rain,
                crowd=track_crowd(d, run, listener, rain),
                water=samples[c].water,
                listener=listener,
                radio=call,
                conditions=samples,
                engines=race_engines(
                    run.cars,
                    run.active,
                    getattr(d, "team_engine", getattr(motor, "team_engine", None)),
                    era=getattr(run, "era", None),
                ),
                fast=d.rate > 4,
                traffic=tuple((run.cars[k], run.pack.drivers[k].gas) for k in run.active if k != i),
                propagate=d.rate == 1,
                **circuit_inputs(d, listener, c, samples),
            )

    def draw(self, dst, mouse):
        d = self.desk
        if d.phase == "timed":
            return session_board.live(self, dst, mouse)
        dst.blit(d.sheet, (0, 0))
        if d.phase == "briefing":
            return session_board.setup(self, dst, mouse)
        pointer = False
        for _, box, label, *side in self.buttons():
            over = pg.Rect(box).collidepoint(mouse)
            pointer |= over
            button(dst, box, label, over, bool(side), *side)
        return pointer
