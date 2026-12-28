"""Desktop application and session transitions for the DOWNFORCE test build."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import sys
import tempfile
import time
from pathlib import Path

import pygame as pg

from . import __version__, graphics, tv89
from .acoustics import Listener
from .adelaide_driver import supports as supports_v10
from .adelaide_gp import AdelaideGP
from .aero_desk import AeroDesk
from .brake_setup import BrakeSetup
from .career_book import CareerBook
from .championship import CALENDAR
from .circuit_data import circuit_inputs
from .crowd_data import driving_crowd
from .draw import (
    DARK,
    INK,
    PAPER,
    RED,
    TEAL,
    WHITE,
    H,
    W,
    flag,
    icon,
    rule,
    text,
)
from .drive import AdelaideSession, AdelaideSprint, RaceSession, TestSession, controls
from .engine_specs import for_number
from .garage import GARAGE_ACTIONS, Editor, button, crew_button, make_garage, track_name
from .gear_setup import GearSetup
from .identity import identity
from .meeting import LAPS, RESULT_ACTIONS, SETUP_ACTIONS, classification, entry
from .pit_data import PitState
from .pit_wall import PitWall
from .practice import Practice
from .season_book import SeasonBook
from .sound import Motor
from .track import Track
from .vehicle import Car
from .wheel_data import driving_conditions

ASSETS = Path(__file__).resolve().parent.parent / "circuits"
GRAPHICS_CONTENT = pg.Rect(202, 120, 876, 528)


def data_dir():
    override = os.getenv("DOWNFORCE_HOME")
    if override:
        return Path(override)
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Downforce"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "downforce"


def circuit_id(track):
    """Personal bests must not transfer across layouts, surfaces or directions."""
    digest = hashlib.blake2b(digest_size=16)
    digest.update(str(track.cells.shape).encode())
    digest.update(track.cells)
    for name, layer in sorted(track.layers.items()):
        digest.update(name.encode())
        digest.update(layer.tobytes(order="C"))
    if track.decks:
        digest.update(track.route_elevations.tobytes())
    for g in track.gates:
        digest.update(f"{g.center[0]:.4f} {g.center[1]:.4f}".encode())
    return digest.hexdigest()


class BestTimes:
    def __init__(self, folder):
        self.path = folder / "records.json"
        try:
            raw = json.loads(self.path.read_text("utf8"))
            self.times = {k: v for k, v in raw.items() if isinstance(v, (float, int)) and 0 < v < 1e9}
        except (OSError, ValueError, AttributeError):
            self.times = {}

    def save(self, ident, value):
        old = self.times.get(ident)
        if old is not None and old <= value:
            return True
        self.times[ident] = value
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp = self.path.with_suffix(f".{os.getpid()}.tmp")
            temp.write_text(json.dumps(self.times, indent=2), "utf8")
            temp.replace(self.path)
            return True
        except OSError:
            return False


def select_file():
    # Use the native picker when Tcl/Tk is installed. Drop and CLI work without it.
    try:
        import tkinter as tk
        from tkinter import filedialog
    except ImportError as e:
        raise ValueError("File picker unavailable. Drop a track file onto the garage.") from e
    ui = None
    try:
        ui = tk.Tk()
        ui.withdraw()
        ui.attributes("-topmost", True)
        return filedialog.askopenfilename(
            parent=ui,
            title="Open a DOWNFORCE circuit",
            filetypes=[("Circuit files", ("*.png", "*.json")), ("All files", "*")],
        )
    except tk.TclError as e:
        raise ValueError("File picker unavailable. Drop a track file onto the garage.") from e
    finally:
        if ui:
            ui.destroy()


def list_circuits():
    paths = [ASSETS / "Goldstone.png", ASSETS / "Mizuki.png"]
    paths.extend(ASSETS / (name + ".png") for name in CALENDAR if name not in ("Goldstone", "Mizuki"))
    hill = ASSETS / "High_Tor.png"
    if hill.is_file():
        paths.append(hill)
    paths.extend(sorted(ASSETS.glob("*.json")))
    external = (
        Path(sys.executable).parent if getattr(sys, "frozen", False) else ASSETS.parent
    ) / "circuits"
    if external.is_dir():
        for p in sorted(external.iterdir()):
            if not p.is_file() or p.suffix.lower() not in (".png", ".json") or p.stem.lower().endswith(
                (".height", ".bumps", ".drainage", ".surface")
            ):
                continue
            if p not in paths:
                paths.append(p)
    return paths


class App:
    def __init__(self, window, home):
        self.window = window
        self.canvas = pg.Surface((W, H))
        self.mouse = (-1, -1)
        self.full = False
        self.windowed = window.get_size()
        self.last_point = None
        self.running = True
        self.quit_warning = False
        self.muted = False
        # A display preference only. It never belongs in the saved race.
        self.want_3d = True
        self.graphics_path = home / "graphics.txt"
        self.photo_folder = home / "Photos"
        self.gallery = None
        graphics.load(self.graphics_path)
        self.motor = Motor()
        self._garage_car = Car(0, 0, 0)
        self._test_car = Car(0, 0, 0)
        self._test_live = False
        self._garage_live = False
        self._window_active = True
        self.notice = ""
        self.ttl = 0.0
        self.best = BestTimes(home)
        self.championship = self.book = SeasonBook(home, ASSETS)
        self.career = CareerBook(home, ASSETS)
        self.aero = None
        self.inspection = None
        self.editor = self.session = None
        self.practice = None
        self.desk = None
        self.era_desk = None
        self.exhibition_year = 1977
        self.suspension = self.suspension_desk = None
        self.brake_setup = self.brake_desk = None
        self.gear_setup = self.gear_desk = None
        self.gp_laps = 10
        self.gp_weather = "showers"
        self.gp_reliability = "normal"
        self.pace, self.distance = 1, 1
        self.waiting = False
        self.tracks = list_circuits()
        self.atlas = None
        self.index = 0
        self.changes = {}
        self.current = Track(self.tracks[0])
        self.state = "garage"
        self.dirty_clock = True
        self.failed_save = False
        self._garage()

    def _garage(self):
        self._garage_live = False
        self.dyno = None
        self.atlas = None
        if self.session:
            self.session.close()
        if self.desk:
            self.desk.disable_3d()
        self.state = "garage"
        self.aero = None
        self.desk = None
        self.session = self.editor = None
        self.motor.silence()
        if self.practice and (
            not self.practice.done.is_set() or self.practice.road.track is not self.current
        ):
            self.practice.cancel.set()
            self.practice = None
        self.waiting = False
        self.ident = circuit_id(self.current)
        # A boosted lap must not overwrite the naturally aspirated record.
        if self.motor.team_engine and self.motor.team_engine.turbo:
            self.ident += "-turbo"
        if self.suspension and self.suspension[0]:
            self.ident += "-suspension"
        if self.brake_setup and self.brake_setup[0] != BrakeSetup():
            self.ident += "-brakes"
        if self.gear_setup and self.gear_setup[0] != GearSetup():
            self.ident += "-gears"
        self.board = make_garage(
            self.current, self.best.times.get(self.ident), team_engine=self.motor.team_engine,
            gear_setup=self.gear_setup,
        )
        if self.suspension:
            for i, tune in enumerate(self.suspension):
                if tune:
                    label = f"F {tune.front.height}   R {tune.rear.height} mm"
                    text(self.board, label, 60, 427 + 154 * i, 15, "code", TEAL)
        if self.brake_setup:
            for i, tune in enumerate(self.brake_setup):
                spec = f"BRAKES   {tune.bias}% F    {tune.pressure} BAR    DUCTS {tune.front}/{tune.rear}"
                text(self.board, spec, 716, 427 + 154 * i, 15, "code", TEAL, "right")
        self.dirty_clock = True
        if self.failed_save:
            self.report("Personal best is in memory only. Could not write records.json.")

    def store_best(self, value):
        self.failed_save = not self.best.save(self.ident, value)

    def _edit(self, track, manual_points=None):
        self.editor = Editor(track)
        if manual_points:
            self.editor.points = list(manual_points)
        self.state = "edit"
        self.dirty_clock = True

    def import_png(self, name):
        path = Path(name).expanduser().resolve()
        if path.suffix.lower() != ".png":
            raise ValueError("Choose a PNG with white road, black barriers and coloured runoff.")
        if path.stem.lower().endswith((".height", ".surface", ".bumps", ".drainage")):
            raise ValueError("Open the base circuit PNG. Its matching layers load automatically.")
        self._edit(Track(path))

    def import_circuit(self, name):
        path = Path(name).expanduser().resolve()
        if path.suffix.lower() == ".json":
            self._edit(Track(path))
        else:
            self.import_png(path)

    def _read_track(self, path):
        track = Track(path)
        if path in self.changes:
            manual, start, reverse = self.changes[path]
            if manual:
                track.set_route(manual)
            track.set_start(*start, reverse)
        return track

    def _load(self, path):
        track = self._read_track(path)
        if track.route:
            self.current = track
            self.index = self.tracks.index(path)
            self._garage()
        else:
            self._edit(track)

    def _confirm(self):
        t = self.editor.track
        if not t.route:
            raise ValueError("Trace the route first.")
        if t.path not in self.tracks:
            self.tracks.append(t.path)
        self.index = self.tracks.index(t.path)
        points = self.editor.points or None
        self.changes[t.path] = (points, t.route[0], t.reverse)
        self.current = t
        self._garage()

    def _setup(self, manager=False):
        if self.session:
            self.session.close()
        if self.desk:
            self.desk.disable_3d()
        if self.practice is None:
            self.practice = Practice(self.current)
            self.practice.start()
        if manager:
            self.desk = PitWall(
                self.practice, self.gp_laps, mode=self.gp_weather, reliability=self.gp_reliability,
                suspension=self.suspension,
                brake_setup=self.brake_setup, gear_setup=self.gear_setup,
                team_engine=self.motor.team_engine,
            )
        else:
            self.board = make_garage(
                self.current, self.best.times.get(self.ident), duel=True,
                gear_setup=self.gear_setup,
                team_engine=self.motor.team_engine,
            )
        self.session = None
        self.waiting = False
        self.state = "gp" if manager else "setup"
        self.dirty_clock = True

    def _season_page(self, page):
        if self.state == "gp" and self.desk and self.desk.season:
            try:
                self.book.save_weekend(self.desk)
            except OSError:
                # The updated checkpoint is in memory. Keep Retry Save accessible.
                page = "calendar"
        self.motor.silence()
        if self.desk:
            self.desk.disable_3d()
        self.desk = None
        self.state = "season"
        self.dirty_clock = True
        self.book.show(page)

    def _season_command(self, cmd):
        if cmd == "world:stop-wire" and self.book is self.career:
            self.career.stop_support(save=True)
            if self.career.career.world.founded:
                self.career.show("office")
            else:
                self._garage()
        elif cmd == "enter-round":
            if self.book is self.career and self.career.prepare_support(cmd):
                return
            self.present_loading("PREPARING ROUND")
            with self._programme():
                self.desk = self.book.enter(team_engine=self.motor.team_engine)
            self.state = "gp"
            self.dirty_clock = True
            if self.book is self.career and self.book.career.world and not self.book.season.checkpoint:
                self.book.save_weekend(self.desk)
        else:
            self.book.action(cmd)

    def _programme(self):
        if self.desk and self.desk.exhibition:
            year, wings = self.desk.exhibition
            return identity(year, wings=wings)
        if self.desk and self.desk.season and self.desk.phase == "result" and self.book is self.career:
            c = self.career.career
            if c.world:
                return self.career.grid_identity(self.desk.round_no - 1, self.desk.gp.wings)
            return identity(c.year, c.teams, c.market.entries, c.paint, self.desk.gp.wings)
        if self.book is self.career and (self.state == "season" or (self.desk and self.desk.season)):
            return self.career.context()
        if self.book is self.championship and (
            self.state == "season" or (self.desk and self.desk.season)
        ):
            return self.championship.context()
        return identity()

    def _aero_open(self):
        career = self.state != "garage"
        self.aero = AeroDesk(
            ASSETS,
            self.career if career else None,
            self.state,
            self.current.path.stem,
            selected=None if career else self.current,
        )
        self.state = "aero"

    def _era_open(self, floor=False):
        from .era_desk import EraDesk

        career = self.career.career if self.state == "season" else None
        self.era_desk = EraDesk(
            career, self.exhibition_year, floor=floor, suspension=self.suspension, brake_setup=self.brake_setup,
            gear_setup=self.gear_setup,
        )
        self.state = "era"

    def _era_command(self, cmd):
        from .technology import standard

        panel = self.era_desk
        if cmd not in {item[0] for item in panel.buttons()}:
            return
        if cmd == "era-back":
            if panel.career:
                self.state = "season"
            else:
                self._garage()
        elif cmd == "era-season":
            self.book = self.championship
            self.book.open()
            self.book.proposed = panel.grid
            self.book.proposed_ground = panel.entry
            self.book.proposed_suspension = panel.suspension
            self.book.proposed_brake_setup = panel.brake_setup
            self.book.proposed_gear_setup = panel.gear_setup
            self.book.show("setup")
            self.state = "season"
        elif cmd == "era-fit":
            panel.career.set_turbo(panel.grid.turbo)
            panel.career.set_ground(panel.ground.tunnels, panel.ground.ride)
            panel.career.set_suspension(panel.suspension)
            panel.career.set_brake_setup(panel.brake_setup)
            panel.career.set_gear_setup(panel.gear_setup)
            self.state = "season"
            self.career._commit("office", "Both cars entered with the selected specification.")
        elif cmd in ("era-weekend", "era-quick"):
            quick = cmd == "era-quick"
            if self.practice is None:
                self.practice = Practice(self.current)
                self.practice.start()
            event = panel.grid.year, (standard(3),) * 6
            self._exhibition(
                event, preview=quick, era=panel.grid, ground=panel.entry, suspension=panel.suspension,
                brake_setup=panel.brake_setup, gear_setup=panel.gear_setup,
            )
            if quick:
                with self._programme():
                    self._pit_command("lights")
        else:
            panel.select(cmd)
            if not panel.career:
                self.exhibition_year = panel.grid.year
            return
        self.era_desk = None

    def _exhibition(
        self, exhibition, preview=False, weather="dry", era=None, ground=None, suspension=None, brake_setup=None,
        gear_setup=None, rivalry=False, crew_test=False, strategy_test=False,
    ):
        year, wings = exhibition
        first_grid = self.desk is None
        if self.desk:
            self.desk.disable_3d()
        with identity(year, wings=wings):
            self.desk = PitWall(
                self.practice,
                6 if strategy_test else 3 if preview or crew_test else self.gp_laps,
                seed=1996 if strategy_test else 2013 if crew_test else 1994 if rivalry else 1968 if preview and first_grid else None,
                mode=weather if preview or rivalry else self.gp_weather,
                reliability="off" if rivalry else "normal" if preview else self.gp_reliability,
                exhibition=exhibition,
                era=era,
                ground=ground,
                suspension=suspension if era else self.suspension,
                brake_setup=brake_setup, gear_setup=gear_setup,
                team_engine=self.motor.team_engine,
            )
            self.desk.preview = preview
        self.state = "gp"
        self.dirty_clock = True

    def _race_track(self):
        if self.aero is None or self.aero.uses_selected:
            return self.current
        return self._read_track(ASSETS / (self.aero.track + ".png"))

    def _race_3d(self, weather="dry"):
        # Keep edited start lines, manual routes and the exact imported layers.
        a = self.aero or AeroDesk(ASSETS)
        track = self._race_track()
        self.present_loading(track_name(track.path).upper() + "    /    3D GRAND PRIX")
        practice = Practice(track)
        if self.practice and not self.practice.done.is_set():
            self.practice.cancel.set()
        self.practice = practice
        practice.start()
        self._exhibition((a.year, a.grid), preview=True, weather=weather, brake_setup=self.brake_setup, gear_setup=self.gear_setup)
        self.want_3d = True
        self.aero = None
        with self._programme():
            self._pit_command("lights")

    def _aero_command(self, cmd):
        a = self.aero
        if cmd == "aero-race" and not a.career:
            self.present_loading("OPENING THE CIRCUIT")
            if self.practice and not self.practice.done.is_set():
                self.practice.cancel.set()
            self.practice = Practice(self._race_track())
            self.practice.start()
            self._exhibition((a.year, a.grid), brake_setup=self.brake_setup, gear_setup=self.gear_setup)
            self.aero = None
        elif cmd in ("leave-aero", "fit"):
            if cmd == "fit":
                a.apply()
            self.state = a.origin
            if self.state == "gp":
                with self._programme():
                    self.desk.entry_sheet()
            elif self.state == "season":
                self.book.show(self.book.page)
            self.aero = None
        else:
            a.action(cmd)

    def _pit_command(self, cmd):
        desk = self.desk
        if desk.season:
            if desk.season.ironman and (cmd == "restart" or (cmd == "lights" and desk.gp)):
                raise ValueError("Ironman preserves the current session.")
            if cmd == "nominations" and self.book is self.career and desk.phase == "entry":
                self._season_page("calendar")
                self.book.action("paddock")
                self.book.group, self.book.tab = 0, 1
                return
            if cmd == "save-now":
                self.report(self.career.manual_save(desk))
                return
            if cmd == "official-leave" and desk.menu == "officials":
                self._season_page("calendar")
                return
            if cmd in ("calendar", "teams", "drivers", "garage", "honours"):
                self._season_page("calendar" if cmd == "garage" else cmd)
                return
            if cmd in ("shuffle", "weather", "less", "more", "replan", "gp") or cmd.startswith(
                ("sky-", "reliability-")
            ):
                return
            if cmd == "fast-q" and desk.phase == "entry" and not desk.weekend.grid:
                self.present_loading("OPENING QUALIFYING")
                desk.weekend.briefing(True)
                desk.weekend.start()
                desk.rate = 16
                self.dirty_clock = True
                return
            if cmd in ("restart", "lights") and (not desk.weekend.grid or desk.phase == "result"):
                return
        if cmd in ("lights", "restart", "launch"):
            if not desk.practice.done.is_set():
                desk.waiting = cmd
                return
            desk.waiting = False
            if cmd == "launch":
                self.present_loading("OPENING THE CIRCUIT")
                desk.weekend.start()
            else:
                self.present_loading("FORMING THE GRID")
                desk.start()
            self.dirty_clock = True
        else:
            desk.action(cmd)
            if desk.season and cmd.startswith("official-"):
                if desk.phase == "result":
                    self.book.sign_off(desk)
                elif cmd not in ("official-withdraw", "official-keep"):
                    self.book.save_weekend(desk)
            if cmd in ("classic", "angle", "expand") and desk.supports_3d:
                self.want_3d = not desk.classic
                self.dirty_clock = True
            if not desk.season and not desk.preview and not desk.rivalry_test and not desk.politics_test and not desk.engineer_test and not desk.crew_test and not desk.strategy_test:
                self.gp_laps = desk.laps
                self.gp_weather = desk.forecast.mode
                self.gp_reliability = desk.reliability
        if desk.phase not in ("live", "timed") or desk.paused or desk.menu or cmd == "restart":
            self.motor.silence()
        stock_changed = desk.editor is None and cmd in (
            "hold-race", "hold-qualifying", "hold-free", "fit-set", "store-auto",
        )
        if desk.season and (
            stock_changed or cmd in ("commit", "end-practice", "lights", "restart", "freeze", "menu")
            or cmd in ("stock-confirm", "stock-close") or (cmd.startswith(("stock-mode-", "internal-mode-", "politics-", "engineers-use-", "crew-mode-", "strategy-live-")) and cmd != "politics-close")
        ):
            self.book.save_weekend(desk)

    def _race(self):
        if not self.practice.done.is_set():
            self.waiting = True
            return
        self.waiting = False
        if self.practice.error:
            raise ValueError(self.practice.error)
        self.present_loading("FORMING THE GRID")
        self.session = RaceSession(
            self.practice, self.pace, self.distance, self.best.times.get(self.ident), self.store_best,
            suspension=self.suspension[0] if self.suspension else None,
            brake_setup=self.brake_setup, gear_setup=self.gear_setup,
            team_engine=self.motor.team_engine,
        )
        self.session.classic = not self.want_3d
        self.state = "drive"
        self.dirty_clock = True

    def _drive(self):
        if not Car(*self.current.spawn).clear_of_barriers(self.current):
            self.report("The car overlaps a barrier. Use Set Start to choose a wider straight.")
            return
        # Draw the status before constructing the high-resolution landscape.
        self.present_loading("PREPARING CIRCUIT")
        self.session = TestSession(
            self.current, self.best.times.get(self.ident), self.store_best,
            suspension=self.suspension[0] if self.suspension else None,
            brake_setup=self.brake_setup, gear_setup=self.gear_setup,
            team_engine=self.motor.team_engine,
        )
        self.session.classic = not self.want_3d
        self.state = "drive"
        self.dirty_clock = True

    def _inspect(self):
        from .inspection import Inspection

        career = None
        if self.state == "season" and self.book is self.career and self.book.page == "office":
            career = self.career.career
        elif self.state == "aero" and self.aero.page == "setup":
            career = self.aero.career
        elif self.state in ("era", "suspension"):
            panel = self.era_desk if self.state == "era" else self.suspension_desk
            career = panel.career
        elif self.state != "garage":
            return
        self.present_loading("OPENING THE WORKSHOP")
        if self.state == "era":
            self.inspection = Inspection(
                career=career, ground=panel.ground, era=panel.grid, speed=panel.speed,
                suspension=panel.suspension,
            )
        elif self.state == "suspension":
            self.inspection = Inspection(
                career=career, ground=panel.ground if panel.era else None, era=panel.era,
                suspension=panel.pair, steer=panel.alignment.steer if panel.geometry else 0,
            )
            self.inspection.selection = panel.car
            if panel.geometry and panel.current.geometry:
                self.inspection.key(pg.K_l)
        elif self.state == "season":
            self.inspection = Inspection(career=career)
        else:
            pair = career.suspension if career else self.suspension
            self.inspection = Inspection(career=career, aero=self.aero, suspension=pair)
        self.inspection_origin, self.state = self.state, "inspect"
        self.dirty_clock = True

    def _leave_inspection(self):
        self.inspection.close()
        self.inspection = None
        self.state = self.inspection_origin
        self._check_garage_sound()
        self.dirty_clock = True

    def _check_garage_sound(self):
        """The audio worker refills independently, so stop it on the way out."""
        if self._test_live and not (
            self.state == "season" and self.book is self.career and self.book.page == "lab"
            and self.book.lab.running and self._window_active and not self.muted and self.running
        ):
            self.motor.silence()
            self._test_live = False
        audible = (
            self.running and self._window_active and not self.muted
            and self.state in ("garage", "inspect")
        )
        if self._garage_live and not audible:
            self.motor.silence()
            self._garage_live = False
        return audible

    def present_loading(self, title):
        self.canvas.fill(DARK)
        flag(self.canvas, 574, 322, RED, 7)
        text(self.canvas, "GP1", 626, 333, 23, "code", PAPER, spacing=2)
        text(
            self.canvas,
            title,
            W // 2,
            H // 2 + 16,
            36,
            "title",
            PAPER,
            "center",
            max_w=W - 100,
            spacing=2,
        )
        self.present()
        pg.event.pump()

    def report(self, msg):
        self.notice = msg
        self.ttl = 5

    def buttons(self):
        if self.gallery:
            return []
        if self.state == "gear-setup":
            return self.gear_desk.buttons()
        if self.state == "brake-setup":
            return self.brake_desk.buttons()
        if self.state == "suspension":
            return self.suspension_desk.buttons()
        if self.state == "era":
            return self.era_desk.buttons()
        if self.state == "atlas":
            return self.atlas.buttons()
        if self.state == "aero":
            return self.aero.buttons()
        if self.state == "season":
            return self.book.buttons()
        if self.state == "gp":
            with self._programme():
                return self.desk.buttons()
        if self.state == "graphics":
            left, right = GRAPHICS_CONTENT.left, GRAPHICS_CONTENT.right
            quality = [
                (q.name, (left, 218 + i * 58, 172, 46), f"{i + 1}   {q.name.upper()}")
                for i, q in enumerate(graphics.PRESETS)
            ]
            pitch = (GRAPHICS_CONTENT.width + 12) // len(graphics.PIT_CREWS)
            crews = [
                (f"crew-{crew}", (left + i * pitch, 482, pitch - 12, 94), crew.upper())
                for i, crew in enumerate(graphics.PIT_CREWS)
            ]
            return quality + crews + [("graphics-back", (right - 173, 606, 173, 42), "BACK   ESC")]
        if self.state == "garage":
            actions = GARAGE_ACTIONS + [
                ("graphics", (47, 706, 206, 33), f"GRAPHICS  {graphics.selected.name.upper()}  F10"),
                ("mute", (1032, 706, 102, 33), "M  MUTED" if self.muted else "M  SOUND"),
                ("quit", (1146, 706, 74, 33), "QUIT"),
            ]
            if supports_v10(self.current):
                actions.extend(
                    [
                        ("adelaide-v10", (785, 181, 87, 29), "V10  5"),
                        ("adelaide-1989", (878, 181, 107, 29), "1989  6"),
                        ("adelaide-sprint", (991, 181, 115, 29), "'89 SPRINT 7"),
                        ("adelaide-grid", (1112, 181, 108, 29), "'89 GRID 8"),
                    ]
                )
            return actions
        if self.state == "setup":
            return SETUP_ACTIONS
        if self.state == "result":
            if isinstance(self.session, AdelaideGP):
                if self.session.cam.media:
                    return []
                if self.session.can_interview:
                    return [
                        ("garage", (144, 629, 287, 59), "GARAGE   G"),
                        ("conference", (448, 629, 384, 59), "PRESS CONFERENCE", "F10"),
                        ("reset", (849, 629, 287, 59), "RACE AGAIN", "R"),
                    ]
                return [
                    ("garage", (344, 629, 287, 59), "GARAGE   G"),
                    ("reset", (649, 629, 287, 59), "RACE AGAIN", "R"),
                ]
            if isinstance(self.session, AdelaideSprint):
                return [
                    ("garage", (344, 528, 287, 59), "GARAGE   G"),
                    ("reset", (649, 528, 287, 59), "RACE AGAIN", "R"),
                ]
            return RESULT_ACTIONS
        if self.state == "pause":
            return [
                ("resume", (392, 478, 496, 63), "RESUME", "ESC"),
                ("reset", (392, 555, 241, 48), "RESTART   R"),
                ("garage", (647, 555, 241, 48), "GARAGE   G"),
            ]
        if self.state == "edit":
            return self.editor.buttons()
        return []

    def action(self, cmd):
        confirmed = cmd == "quit" and self.quit_warning and self.ttl > 0
        self.quit_warning = False
        self.ttl = 0.0
        try:
            if cmd == "quit":
                if self.aero:
                    self.aero.cancel()
                try:
                    if self.desk and self.desk.season:
                        self.book.save_weekend(self.desk)
                    if self.career.support or self.career.job and self.career.career.world:
                        self.career.save()
                    for book in (self.book, self.career, self.championship):
                        if book.dirty:
                            book.save()
                except (OSError, ValueError):
                    if not confirmed:
                        self.quit_warning = True
                        self.report(
                            "Season save failed. Close again within five seconds to quit without saving."
                        )
                        return
                if self.desk:
                    self.desk.disable_3d()
                if self.session:
                    self.session.close()
                if self.inspection:
                    self._leave_inspection()
                if self.dyno:
                    self.motor.silence()
                self.career.stop_support()
                self.running = False
            elif cmd == "graphics" and self.state == "garage":
                self.state = "graphics"
            elif self.state == "graphics" and cmd == "graphics-back":
                self.state = "garage"
            elif self.state == "graphics" and cmd in graphics.BY_NAME:
                try:
                    graphics.select(self.graphics_path, graphics.BY_NAME[cmd])
                except OSError:
                    self.report("Could not save graphics.txt. Quality changed for this session only.")
            elif self.state == "graphics" and cmd.startswith("crew-"):
                try:
                    graphics.select_crew(self.graphics_path, cmd.removeprefix("crew-"))
                except OSError:
                    self.report("Could not save pit_crew.txt. Pit crew changed for this session only.")
            elif cmd == "inspect":
                self._inspect()
            elif cmd == "gear-setup":
                from .gear_link import open_desk

                open_desk(self)
            elif self.state == "gear-setup":
                if cmd in ("gear-fit", "gear-back"):
                    from .gear_link import finish

                    finish(self, cmd == "gear-fit")
                else:
                    self.gear_desk.select(cmd)
            elif cmd == "brake-setup":
                from .brake_link import open_desk

                open_desk(self)
            elif self.state == "brake-setup":
                if cmd in ("brake-fit", "brake-back"):
                    from .brake_link import finish

                    finish(self, cmd == "brake-fit")
                else:
                    self.brake_desk.select(cmd)
            elif cmd in ("suspension", "geometry") and self.state != "suspension":
                from .suspension_link import open_desk

                open_desk(self)
                if self.state == "suspension" and cmd == "geometry":
                    self.suspension_desk.select("geometry")
            elif self.state == "suspension":
                if cmd in ("suspension-fit", "suspension-back"):
                    from .suspension_link import finish

                    finish(self, cmd == "suspension-fit")
                else:
                    self.suspension_desk.select(cmd)
            elif cmd == "dyno" and self.state == "garage":
                from .dyno import Dyno

                self.dyno = Dyno(self.motor)
                self.state = "dyno"
                self.dirty_clock = True
            elif cmd == "mute":
                self.muted = not self.muted
                self.motor.silence()
            elif cmd == "conference" and self.state == "result" and isinstance(self.session, AdelaideGP):
                if self.session.cam.media or self.session.can_interview:
                    self.motor.silence()
                    self.session.key(pg.K_F10)
                else:
                    self.report("Press conference requires 3D and a classified winner.")
            elif (
                cmd in ("race-3d", "wet-3d")
                and self.state in ("garage", "aero")
                and any(b[0] == cmd for b in self.buttons())
            ):
                self._race_3d("rain" if cmd == "wet-3d" else "dry")
            elif cmd in ("steering-weekend", "fitness-weekend", "mind-weekend", "relations-weekend", "politics-weekend", "engineers-weekend", "crew-weekend", "strategy-live-weekend") and self.state == "garage":
                from .gear_setup import for_year as gears_for_year
                from .ground_effect import FloorGrid
                from .suspension_link import for_year
                from .technology import standard
                from .turbo_era import EraGrid

                # Side-by-side comparison, independent of the career and the turbo-era picker.
                fitness = cmd == "fitness-weekend"
                mind = cmd == "mind-weekend"
                rivalry = cmd == "relations-weekend"
                dispute = cmd == "politics-weekend"
                staff = cmd == "engineers-weekend"
                trial = cmd == "crew-weekend"
                strategy_test = cmd == "strategy-live-weekend"
                year = 1996 if strategy_test else 1995 if trial else 1993 if staff else 1991 if dispute else 1989 if rivalry else 1988 if mind else 1986 if fitness else 1994
                if self.practice is None:
                    self.practice = Practice(self.current)
                    self.practice.start()
                self._exhibition(
                    (year, (standard(3),) * 6), era=EraGrid(year, fitness or mind),
                    rivalry=rivalry or dispute or staff or trial or strategy_test,
                    crew_test=trial, strategy_test=strategy_test,
                    suspension=for_year(self.suspension, FloorGrid(year, False)),
                    brake_setup=self.brake_setup, gear_setup=gears_for_year(self.gear_setup, year),
                )
                if strategy_test:
                    from .strategy import Stop

                    self.desk.strategy_test = True
                    self.desk.plans = [[Stop(0, 1, 6), Stop(2, 2, 6)] for _ in range(2)]
                elif trial:
                    from . import mechanics
                    from .strategy import Stop

                    d = self.desk
                    d.crew_test = True
                    d.crew = mechanics.trial()
                    d.plans = [[Stop(0, 1, 6), Stop(1, 2, 0)] for _ in range(2)]
                elif staff:
                    from . import personnel

                    self.desk.engineer_test = True
                    self.desk.personnel = personnel.demonstration()
                    self.desk.plans[0][0].setup = 2
                    self.desk.plans[1][0].setup = 0
                elif dispute:
                    from . import politics

                    self.desk.politics_test = True
                    self.desk.politics = politics.exhibition()
                elif rivalry:
                    from .relationships import exhibition

                    self.desk.rivalry_test = True
                    self.desk.relationship_setup = exhibition()
                elif mind:
                    from .psychology import PRESSURE_TEST

                    self.desk.mind_setup = PRESSURE_TEST
                elif fitness:
                    from .physiology import STINT_TEST

                    self.desk.fitness_setup = STINT_TEST
                    self.desk.stint_test = True
                else:
                    self.desk.steering_setup = ((1, 2, 0, 0, 0), (1, 0, 0, 0, 0))
                with self._programme():
                    self.desk.action(cmd.removesuffix("-weekend"))
            elif cmd == "atlas" and self.state == "garage":
                from .circuit_book import CircuitBook

                self.present_loading("OPENING CIRCUIT GUIDE")
                self.atlas = CircuitBook(self.tracks, self.index, self._read_track)
                self.state = "atlas"
            elif self.state == "atlas" and cmd.startswith("venue-"):
                self._load(self.tracks[int(cmd[6:])])
            elif self.state == "atlas" and cmd in ("other-next", "other-prev"):
                self.atlas.change(1 if cmd == "other-next" else -1)
            elif self.state == "era":
                self._era_command(cmd)
            elif cmd in ("era", "ground") and (
                self.state == "garage" or (self.state == "season" and self.book is self.career)
            ):
                self._era_open(floor=cmd == "ground")
            elif self.state == "aero":
                self._aero_command(cmd)
            elif cmd == "open-tunnel" and self.state == "season" and self.book is self.career:
                self._aero_open()
                self.aero.open_tunnel(direct=True)
            elif cmd == "aero":
                self._aero_open()
            elif self.state == "gp" and self.desk.season:
                with self._programme():
                    self._pit_command(cmd)
            elif cmd in ("career", "season"):
                if cmd == "career":
                    self.book = self.career
                elif self.book is self.career:
                    self.book = self.championship
                self.book.open()
                if self.book is self.championship and self.book.page == "setup":
                    self.book.proposed_suspension = self.suspension
                    self.book.proposed_brake_setup = self.brake_setup
                    self.book.proposed_gear_setup = self.gear_setup
                self.state = "season"
            elif cmd == "gp":
                if self.desk and self.desk.exhibition:
                    self._exhibition(
                        self.desk.exhibition,
                        self.desk.preview,
                        self.desk.forecast.mode,
                        self.desk.era,
                        self.desk.ground,
                        self.desk.suspension,
                        self.desk.brake_setup,
                        self.desk.gear_setup,
                    )
                else:
                    self._setup(manager=True)
            elif cmd in ("cancel", "garage"):
                self._garage()
            elif self.state == "season":
                self._season_command(cmd)
            elif self.state == "gp":
                with self._programme():
                    self._pit_command(cmd)
            elif cmd in ("next", "previous"):
                self._load(self.tracks[(self.index + (1 if cmd == "next" else -1)) % len(self.tracks)])
            elif cmd == "drive":
                self._drive()
            elif cmd in (
                "adelaide-v10", "adelaide-1989", "adelaide-sprint", "adelaide-grid"
            ) and supports_v10(self.current):
                if cmd in ("adelaide-sprint", "adelaide-grid"):
                    self.present_loading("FORMING THE DF-89 GRID")
                    session = AdelaideGP if cmd == "adelaide-grid" else AdelaideSprint
                    self.session = session(self.current)
                else:
                    vintage = cmd == "adelaide-1989"
                    self.present_loading("PREPARING 1989 V10" if vintage else "PREPARING ADELAIDE V10")
                    self.session = AdelaideSession(self.current, vintage=vintage)
                self.state = "drive"
                self.dirty_clock = True
            elif cmd == "setup":
                self._setup()
            elif cmd == "race":
                self._race()
            elif cmd in ("pace+", "pace-"):
                self.pace = (self.pace + (1 if cmd == "pace+" else -1)) % 3
            elif cmd in ("laps+", "laps-"):
                index = LAPS.index(self.distance) + (1 if cmd == "laps+" else -1)
                self.distance = LAPS[index % len(LAPS)]
            elif cmd == "import":
                was_full = self.full
                if was_full:
                    self.toggle_full()
                try:
                    path = select_file()
                    if path:
                        self.import_circuit(path)
                finally:
                    if was_full:
                        self.toggle_full()
            elif cmd == "edit":
                prior = self.changes.get(self.current.path)
                self._edit(copy.copy(self.current), prior[0] if prior else None)
            elif cmd == "confirm":
                self._confirm()
            elif cmd == "pause":
                self.motor.silence()
                self.state = "pause"
            elif cmd in ("resume", "reset"):
                if cmd == "reset":
                    self.session.reset()
                self.state = "drive"
                self.dirty_clock = True
            elif self.state == "edit":
                self.editor.action(cmd)
        except (ValueError, OSError, pg.error) as exc:
            self.report(str(exc))
        finally:
            self._check_garage_sound()

    def toggle_full(self):
        if self.full:
            self.window = pg.display.set_mode(self.windowed, pg.RESIZABLE)
        else:
            self.windowed = self.window.get_size()
            self.window = pg.display.set_mode((0, 0), pg.FULLSCREEN)
        self.full = not self.full
        self.dirty_clock = True

    def key(self, key):
        if key == pg.K_F11 and (self.state != "gp" or pg.key.get_mods() & pg.KMOD_SHIFT):
            self.toggle_full()
        elif self.gallery:
            if self.gallery.key(key):
                self.gallery = None
                self.dirty_clock = True
        elif key == pg.K_F8 and (
            self.state in ("drive", "pause", "result")
            or (self.state == "gp" and self.desk.track.adelaide
                and (not hasattr(self.desk, "engines") or pg.key.get_mods() & pg.KMOD_SHIFT))
        ):
            from .press_gallery import PressGallery

            source = self.desk if self.state == "gp" else self.session
            if source.track.adelaide:
                if source.render3d:
                    self.motor.silence()
                    self.gallery = PressGallery(source.render3d, source.track, self.photo_folder)
                else:
                    self.report("Press photos are available in Adelaide's 3D view.")
        elif key == pg.K_m:
            self.action("mute")
        elif self.state == "dyno":
            if key == pg.K_ESCAPE:
                self.action("garage")
            else:
                self.dyno.key(key)
        elif self.state == "inspect":
            if self.inspection.key(key):
                self._leave_inspection()
        elif self.state == "gear-setup":
            cmd = self.gear_desk.key(key)
            if cmd:
                self.action(cmd)
        elif key == pg.K_F3 and self.state in ("garage", "season", "era", "gp") and any(
            row[0] == "gear-setup" for row in self.buttons()
        ):
            self.action("gear-setup")
        elif self.state == "brake-setup":
            cmd = self.brake_desk.key(key)
            if cmd:
                self.action(cmd)
        elif key == pg.K_F2 and self.state in ("garage", "season", "era", "gp") and any(
            row[0] == "brake-setup" for row in self.buttons()
        ):
            self.action("brake-setup")
        elif key in (pg.K_s, pg.K_l) and self.state in ("garage", "season", "era", "gp") and any(
            row[0] == "suspension" for row in self.buttons()
        ):
            self.action("geometry" if key == pg.K_l else "suspension")
        elif self.state == "suspension":
            cmd = self.suspension_desk.key(key)
            if cmd:
                self.action(cmd)
        elif key == pg.K_j and self.state in ("garage", "season", "aero", "era"):
            self.action("inspect")
        elif self.state == "era":
            cmd = self.era_desk.key(key)
            if cmd:
                self.action(cmd)
        elif self.state == "aero":
            cmd = self.aero.key(key)
            if cmd:
                self.action(cmd)
        elif self.state == "season":
            cmd = self.book.key(key)
            if cmd:
                self.action(cmd)
        elif self.state == "gp":
            cmd = self.desk.key(key)
            if cmd:
                self.action(cmd)
        elif self.state == "drive":
            if key in (pg.K_ESCAPE, pg.K_p):
                self.action("pause")
            else:
                self.session.key(key)
                if key in (pg.K_v, pg.K_x):
                    self.want_3d = not self.session.classic
        else:
            if self.state == "garage":
                cmds = {
                    pg.K_ESCAPE: "quit",
                    pg.K_F10: "graphics",
                    pg.K_RETURN: "gp",
                    pg.K_g: "gp",
                    pg.K_c: "season",
                    pg.K_k: "career",
                    pg.K_w: "aero",
                    pg.K_PAGEUP: "relations-weekend",
                    pg.K_PAGEDOWN: "politics-weekend",
                    pg.K_9: "engineers-weekend",
                    pg.K_u: "crew-weekend",
                    pg.K_p: "strategy-live-weekend",
                    pg.K_INSERT: "mind-weekend",
                    pg.K_END: "fitness-weekend",
                    pg.K_HOME: "steering-weekend",
                    pg.K_y: "era",
                    pg.K_f: "ground",
                    pg.K_3: "race-3d",
                    pg.K_4: "wet-3d",
                    pg.K_5: "adelaide-v10",
                    pg.K_6: "adelaide-1989",
                    pg.K_7: "adelaide-sprint",
                    pg.K_8: "adelaide-grid",
                    pg.K_a: "atlas",
                    pg.K_b: "dyno",
                    pg.K_h: "setup",
                    pg.K_SPACE: "drive",
                    pg.K_RIGHT: "next",
                    pg.K_LEFT: "previous",
                    pg.K_i: "import",
                    pg.K_t: "edit",
                }
            elif self.state == "graphics":
                cmds = {
                    pg.K_ESCAPE: "graphics-back", pg.K_F10: "graphics-back",
                    pg.K_RETURN: "graphics-back",
                    **{pg.K_1 + i: q.name for i, q in enumerate(graphics.PRESETS)},
                    **{pg.K_4 + i: f"crew-{crew}" for i, crew in enumerate(graphics.PIT_CREWS)},
                }
            elif self.state == "atlas":
                cmd = self.atlas.key(key)
                if cmd:
                    self.action(cmd)
                    if key == pg.K_3 and self.state == "garage":
                        self.action("race-3d")
                return
            elif self.state == "setup":
                cmds = {
                    pg.K_ESCAPE: "garage",
                    pg.K_RETURN: "race",
                    pg.K_LEFT: "pace-",
                    pg.K_RIGHT: "pace+",
                    pg.K_UP: "laps+",
                    pg.K_DOWN: "laps-",
                }
            elif self.state == "result":
                if isinstance(self.session, AdelaideGP):
                    if key == pg.K_F10 or (self.session.cam.media and key == pg.K_ESCAPE):
                        self.action("conference")
                        return
                    if self.session.cam.media:
                        if key == pg.K_SPACE:
                            self.session.key(key)
                            return
                        if key in (pg.K_g, pg.K_r, pg.K_RETURN, pg.K_KP_ENTER):
                            self.motor.silence()
                cmds = {
                    pg.K_ESCAPE: "garage",
                    pg.K_g: "garage",
                    pg.K_RETURN: "reset",
                    pg.K_r: "reset",
                }
            elif self.state == "edit":
                cmds = {
                    pg.K_ESCAPE: "cancel",
                    pg.K_RETURN: "trace" if self.editor.manual else "confirm",
                    pg.K_BACKSPACE: "undo",
                    pg.K_d: "reverse",
                }
            else:
                cmds = {
                    pg.K_ESCAPE: "resume",
                    pg.K_p: "resume",
                    pg.K_RETURN: "resume",
                    pg.K_g: "garage",
                    pg.K_r: "reset",
                }
            cmd = cmds.get(pg.K_RETURN if key == pg.K_KP_ENTER else key)
            if cmd:
                self.action(cmd)

    def viewport(self):
        return self.canvas.get_rect().fit(self.window.get_rect())

    def to_logical(self, pos):
        vp = self.viewport()
        return ((pos[0] - vp.left) * W / max(1, vp.w), (pos[1] - vp.top) * H / max(1, vp.h))

    def event(self, e):
        if e.type in (pg.WINDOWFOCUSGAINED, pg.WINDOWFOCUSLOST):
            self._window_active = e.type == pg.WINDOWFOCUSGAINED
            self._check_garage_sound()
        if e.type == pg.QUIT:
            self.gallery = None
            self.action("quit")
        elif e.type == pg.KEYDOWN and not getattr(e, "repeat", False):
            if self.state == "season" and self.book is self.career and self.book.editing:
                self.book.type_name(e)
            elif (e.key == pg.K_s and getattr(e, "mod", 0) & pg.KMOD_CTRL
                  and self.book is self.career and self.career.career
                  and (self.state == "season" or self.state == "gp" and self.desk.season)):
                try:
                    desk = self.desk if self.state == "gp" else None
                    self.report(self.career.manual_save(desk, copy=bool(e.mod & pg.KMOD_SHIFT)))
                except (ValueError, OSError) as exc:
                    self.report(str(exc))
            else:
                self.key(e.key)
        elif self.gallery:
            if e.type == pg.MOUSEWHEEL and e.y:
                self.key(pg.K_LEFT if e.y > 0 else pg.K_RIGHT)
            elif e.type == pg.MOUSEBUTTONDOWN and e.button == 1:
                self.key(self.gallery.key_at(self.to_logical(e.pos)))
        elif (
            self.state == "brake-setup" and self.brake_desk.adjust(e, self.to_logical)
            or self.state == "gear-setup" and self.gear_desk.adjust(e, self.to_logical)
            or self.state == "suspension" and self.suspension_desk.adjust(e, self.to_logical)
        ):
            pass
        elif self.state in ("inspect", "dyno"):
            if hasattr(e, "pos"):
                e = pg.event.Event(e.type, {**e.dict, "pos": self.to_logical(e.pos)})
            if self.dyno:
                cmd = self.dyno.event(e)
                if cmd:
                    self.action(cmd)
            elif self.inspection.event(e):
                self._leave_inspection()
        elif e.type == pg.WINDOWFOCUSLOST and self.state == "drive":
            self.action("pause")
        elif (
            e.type == pg.WINDOWFOCUSLOST and self.state == "gp" and self.desk.phase in ("live", "timed")
        ):
            if not self.desk.menu and not self.desk.paused:
                self.action("freeze")
        elif e.type == pg.MOUSEBUTTONDOWN and e.button == 1:
            pos = self.to_logical(e.pos)
            for cmd, rect, *other in self.buttons():
                if pg.Rect(rect).collidepoint(pos):
                    self.action(cmd)
                    break
            else:
                if self.state == "edit":
                    try:
                        self.editor.click(pos)
                    except ValueError as exc:
                        self.report(str(exc))
        elif e.type == pg.MOUSEWHEEL and self.state == "drive":
            self.session.change_zoom(1 if e.y > 0 else -1)
        elif e.type == pg.MOUSEWHEEL and self.state == "gp" and self.desk.phase in ("live", "timed"):
            if not self.desk.menu:
                self.action("in" if e.y > 0 else "out")
        elif e.type == pg.DROPFILE and self.state in ("garage", "edit", "atlas"):
            self.ttl = 0
            try:
                self.import_circuit(e.file)
            except (ValueError, OSError, pg.error) as exc:
                self.report(str(exc))

    def _test_sweep(self, seconds):
        lab = self.book.lab
        lab.tick(seconds)
        point = lab.point
        if point is not None and not self.muted and self._window_active and self.running:
            car = self._test_car
            spec = self.career.career.era.engines[0]
            car.IDLE_RPM, car.REDLINE_RPM = spec.idle, spec.redline
            car.gear, car.rpm = 0, point.rpm
            self.motor.update(car, 1.0, False, listener=Listener("chase"),
                              bench=True, engines={car: spec})
            self._test_live = True
        elif self._test_live:
            self.motor.silence()
            self._test_live = False

    def update(self, seconds, pressed):
        self.ttl = max(0, self.ttl - seconds)
        if self.gallery:
            return
        if self.state == "result" and isinstance(self.session, AdelaideGP) and self.session.cam.media:
            # Keep the results and the race clock frozen during the interviews.
            se = self.session
            if not se.cam.media.advance(seconds, se.race, se.focus):
                self.action("conference")
            return
        if self._check_garage_sound():
            self.motor.update(self._garage_car, 0.0, False, pits=(PitState(),))
            self._garage_live = True
            return
        if self.state == "suspension":
            self.suspension_desk.update(seconds)
            return
        if self.state == "dyno":
            self.dyno.update(seconds, pressed, self.muted)
            return
        if self.state == "aero":
            try:
                self.aero.update(seconds)
            except (ValueError, OSError, pg.error) as exc:
                self.report(str(exc))
            return
        if self.state == "season" and self.book is self.career:
            try:
                if self.book.page == "lab":
                    self._test_sweep(seconds)
                    return
                self.career.update(team_engine=self.motor.team_engine)
                if self.career.pending_enter:
                    self.career.pending_enter = False
                    self._season_command("enter-round")
            except (OSError, ValueError, pg.error) as exc:
                self.report(str(exc))
            return
        if self.state == "gp":
            desk = self.desk
            if desk.waiting and desk.practice.done.is_set():
                self.action(desk.waiting)
            else:
                old = desk.phase
                lap = desk.gp.lap if old == "live" else 0
                with self._programme():
                    desk.saved_notice = desk.menu == "officials"
                    desk.update(seconds, self.motor, self.muted, pressed)
                if desk.season:
                    try:
                        if old == "live" and desk.phase == "result":
                            self.book.sign_off(desk)
                        elif (old == "timed" and desk.phase == "times") or (
                            old == "live" and (desk.gp.lap != lap or desk.menu == "officials"
                            and not getattr(desk, "saved_notice", False))
                        ) or (desk.season.ironman and old == desk.phase and old in ("timed", "live")
                              and pg.time.get_ticks() - getattr(desk, "last_backup", 0) >= 30000
                              and not (desk.paused or desk.menu)):
                            desk.last_backup = pg.time.get_ticks()
                            self.book.save_weekend(desk)
                    except (ValueError, OSError) as exc:
                        self.report(f"Season save failed. {exc}")
            return
        if self.state == "setup" and self.waiting and self.practice.done.is_set():
            self.action("race")
            return
        if self.state == "drive":
            se = self.session
            se.tick(seconds, *controls(pressed))
            if se.finished:
                self.motor.silence()
                self.state = "result"
            elif self.muted:
                se._crowd = None
                cars = se.cars if isinstance(se, AdelaideGP) else (car for _, car in se.field())
                for car in cars:
                    car.strikes = ()
            else:
                listener = Listener.from_view(se)
                ignitions = se.engine_switches()
                traffic = se.nearby(listener) if isinstance(se, AdelaideGP) else ()
                departed = ()
                if isinstance(se, AdelaideGP):
                    if not se.countdown:
                        traffic.extend((car, 0.0) for car in ignitions if car is not se.car)
                    departed = tuple(se.cars[i] for i in se.race.retired if se.cars[i].strikes)
                engines = {se.car: for_number(7, se.team_engine)}
                engines.update((car, car.engine_spec) for car, _ in traffic)
                if se.rival:
                    engines[se.rival] = se.rival.engine_spec if se.vintage else for_number(9)
                self.motor.update(
                    se.car,
                    se.gas,
                    self.current.surface_at(se.car.x, se.car.y) == 0,
                    se.rival,
                    se.driver.gas if se.rival else 0.0,
                    angle=0 if se.cam.overview else se.cam.angle,
                    listener=listener,
                    traffic=traffic,
                    departed=departed,
                    engines=engines,
                    conditions=driving_conditions(engines),
                    ignitions=ignitions,
                    crowd=driving_crowd(se, listener),
                    **circuit_inputs(se, listener, se.car, engines),
                )

    def draw_graphics(self):
        s = self.canvas
        shade = pg.Surface((W, H), pg.SRCALPHA)
        shade.fill((8, 24, 24, 170))
        s.blit(shade, (0, 0))
        left, right = GRAPHICS_CONTENT.left, GRAPHICS_CONTENT.right
        pg.draw.rect(s, PAPER, GRAPHICS_CONTENT.inflate(70, 64))
        pg.draw.rect(s, INK, GRAPHICS_CONTENT.inflate(54, 48), 1)
        text(s, "3D GRAPHICS", left, 141, 48, "title")
        text(s, "TEAM GARAGE   /   F10", right, 141, 17, "code", RED, "right", spacing=1)
        rule(s, left, 174, right, 174)
        columns = (("SCALE", 476), ("FULL VIEW", 650), ("MSAA", 818), ("FILTERING", 992))
        for label, x in (("QUALITY", left + 86), *columns):
            text(s, label, x, 196, 15, "code", TEAL, "center", spacing=1)
        for i, q in enumerate(graphics.PRESETS):
            y = 241 + i * 58
            active = q == graphics.selected
            if active:
                pg.draw.rect(s, TEAL, (left - 8, y - 27, GRAPHICS_CONTENT.width + 8, 54))
            w, h = q.size((W, H))
            values = (f"{q.scale:.0%}", f"{w} x {h}", f"{q.samples}x", f"{q.anisotropy}x")
            for value, (_, x) in zip(values, columns):
                text(s, value, x, y, 18, "code", WHITE if active else INK, "center")
        text(s, "MSAA and filtering depend on GPU support.", left, 404, 16, "code", TEAL)
        rule(s, left, 424, right, 424)
        text(s, "PIT CREW", left, 454, 30, "title")
        text(s, "YOUR TEAM   /   ALL ERAS", right, 454, 16, "code", RED, "right", spacing=1)
        rule(s, left, 592, right, 592)
        text(s, "Click a choice or press 1–7.", left, 627, 18, "strong")

    def draw_pause(self):
        s = self.canvas
        shade = pg.Surface((W, H), pg.SRCALPHA)
        shade.fill((8, 24, 24, 145))
        s.blit(shade, (0, 0))
        pg.draw.rect(s, PAPER, (363, 108, 554, 527))
        pg.draw.rect(s, INK, (371, 116, 538, 511), 1)
        flag(s, 394, 140)
        label = "HEAD TO HEAD" if self.session.race else "PRIVATE TEST"
        if self.session.pilot:
            car = "1989 V10" if self.session.vintage else "ADELAIDE V10"
            if self.session.race:
                car = "DF-89 GRID" if isinstance(self.session, AdelaideGP) else "DF-89 SPRINT"
            label = car + "   /   AI DRIVING"
        text(s, label + "   /   PAUSED", 445, 149, 17, "code", RED, spacing=1)
        text(s, "PIT BOARD", 394, 207, 50, "title")
        rule(s, 394, 246, 886, 246)
        rows = [
            ("W / S", "Throttle / brake"),
            ("A / D", "Steer   (arrows also work)"),
            ("Q / E", "Shift down / up   (1 > N > R)"),
            ("V / X", "Change camera / toggle 3D"),
            ("F3", "TV helicopter / live feed"),
            ("C / TAB", "North or car up / whole track"),
            ("+ / -", "Zoom   (or mouse wheel)"),
            ("M / F11", "Toggle sound / fullscreen"),
        ]
        if isinstance(self.session, AdelaideGP):
            rows = [("[ / ]", "Follow car ahead / behind")] + rows[3:] + [
                ("R", "Restart race"), ("G", "Return to garage")
            ]
        elif self.session.pilot:
            reset = "Restart sprint" if self.session.race else "Restart AI laps"
            rows = rows[3:] + [("R", reset), ("G", "Return to garage")]
        elif not self.session.race:
            rows.append(("I", "Ignition when stopped"))
        if self.session.track.adelaide and self.session.render3d:
            rows.append(("F8", "Press photos"))
        spacing = min(29, 182 // (len(rows) - 1))
        for i, (a, b) in enumerate(rows):
            text(s, a, 394, 268 + i * spacing, 17, "code", TEAL)
            text(s, b, 528, 268 + i * spacing, 18, "strong", INK, max_w=354)

    def draw(self):
        dst = self.canvas
        pointer = False
        if self.gallery:
            pointer = self.gallery.draw(dst, self.mouse)
        elif self.state == "inspect":
            pointer = self.inspection.draw(dst, self.mouse)
        elif self.state == "dyno":
            pointer = self.dyno.draw(dst, self.mouse, self.muted)
        elif self.state == "era":
            pointer = self.era_desk.draw(dst, self.mouse)
        elif self.state == "suspension":
            pointer = self.suspension_desk.draw(dst, self.mouse)
        elif self.state == "gear-setup":
            from .brake_link import context

            with context(self, self.gear_desk.origin):
                pointer = self.gear_desk.draw(dst, self.mouse)
        elif self.state == "brake-setup":
            from .brake_link import context

            with context(self, self.brake_desk.origin):
                pointer = self.brake_desk.draw(dst, self.mouse)
        elif self.state == "aero":
            pointer = self.aero.draw(dst, self.mouse)
        elif self.state == "atlas":
            pointer = self.atlas.draw(dst, self.mouse)
        elif self.state == "season":
            pointer = self.book.draw(dst, self.mouse)
        elif self.state == "gp":
            with self._programme():
                # Never open a graphics context for saved-state validation, automated
                # race delegation, or a session skipped without drawing any frames.
                desk = self.desk
                if (
                    self.want_3d
                    and desk.supports_3d
                    and not desk.overview
                    and not desk.menu
                    and not desk.render3d
                    and not desk.classic
                    and not desk.view_error
                ):
                    if os.getenv("DOWNFORCE_SOFTWARE") != "1":
                        self.present_loading("OPENING THE 3D CIRCUIT")
                    desk.enable_3d()
                    self.dirty_clock = True
                pointer = self.desk.draw(dst, self.mouse, self.muted)
        elif self.state in ("garage", "setup", "graphics"):
            dst.blit(self.board, (0, 0))
            if self.state == "setup":
                entry(dst, self.practice, self.pace, self.distance, self.waiting)
            elif self.state == "graphics":
                self.draw_graphics()
        elif self.state == "edit":
            self.editor.draw(dst, self.mouse)
        else:
            se = self.session
            if not (se.classic or se.view_error or se.render3d or se.cam.overview):
                self.dirty_clock = True
            self.session.draw(dst, self.muted)
            if self.state == "pause":
                self.draw_pause()
            elif self.state == "result":
                if isinstance(se, AdelaideGP):
                    if not se.cam.media:
                        se.classification(dst)
                else:
                    classification(dst, se)
        for cmd, r, label, *right in (
            self.buttons()
            if self.state not in ("gp", "season", "aero", "atlas", "era", "suspension", "brake-setup", "gear-setup")
            else ()
        ):
            hover = pg.Rect(r).collidepoint(self.mouse)
            pointer = pointer or hover
            if self.state == "graphics" and cmd.startswith("crew-"):
                crew_button(dst, pg.Rect(r), cmd.removeprefix("crew-"), hover)
            elif self.state == "result" and isinstance(self.session, (AdelaideGP, AdelaideSprint)):
                tv89.result_button(dst, r, label, hover, *right)
            else:
                button(dst, r, label, hover, bool(right), *right)
        if self.ttl > 0 and not self.gallery:
            pg.draw.rect(dst, RED, (28, 690, W - 56, 52))
            text(dst, self.notice, 45, 716, 18, "strong", WHITE, max_w=W - 90)
        if pointer != self.last_point:
            try:
                pg.mouse.set_cursor(pg.SYSTEM_CURSOR_HAND if pointer else pg.SYSTEM_CURSOR_ARROW)
            except pg.error:
                pass
            self.last_point = pointer

    def present(self):
        if self.window.get_size() == (W, H):
            self.window.blit(self.canvas, (0, 0))
        else:
            vp = self.viewport()
            self.window.fill(DARK)
            if vp.w and vp.h:
                pg.transform.smoothscale(self.canvas, vp.size, self.window.subsurface(vp))
        pg.display.flip()


def _open_campaign(app):
    app.key(pg.K_k)
    if app.book.page == "found" and not app.book.issue:
        app.key(pg.K_F4)


def _check_campaign(app, home, capture):
    """Verify that the bundled charter can run, suspend and resume a real heat."""
    app.career = CareerBook(home, ASSETS)
    _open_campaign(app)
    if app.book.page != "charter":
        raise RuntimeError(app.notice or "Missing GP1 charter")
    capture("GP1 founding charter")
    app.key(pg.K_RETURN)
    started = time.perf_counter()
    for resumed in (False, True):
        if resumed:
            app.career = CareerBook(home, ASSETS)
            app.key(pg.K_k)
            if not app.book.career.world.interruption or app.book.career.recovered:
                raise RuntimeError("Historical race save missing")
        while True:
            app.update(0, {})
            book = app.book
            if book.wire_error or time.perf_counter() - started > 600:
                raise RuntimeError(book.wire_error or "Historical race timed out")
            if resumed and book.career.world.past.races:
                capture("GP1 first winner")
                break
            if not resumed and book.support and book.support.progress >= 15:
                capture("GP1 history")
                break
            if book.support:
                book.support.done.wait(.02)
        app.key(pg.K_ESCAPE)
        if app.state != "garage":
            raise RuntimeError("Could not leave the GP1 race wire")


def self_test(app, output):
    """Noninteractive check for packaged builds. Never touches the player's records."""
    output.mkdir(parents=True, exist_ok=True)

    def capture(name):
        app.draw()
        app.present()
        pg.image.save(app.canvas, output / (name + ".png"))

    def capture_audio(name):
        # A full SDL queue can defer the first block. The local mixer only
        # gets another chance on update, even after a worker fallback.
        start = time.perf_counter()
        retry = start + 0.1
        while app.motor.output:
            block = app.motor.last_block
            if block is not None and block.any():
                break
            now = time.perf_counter()
            if now - start >= 12:
                raise RuntimeError(f"No audio on {name}")
            if now >= retry:
                # Resubmit the selected test point without advancing the rig.
                app.update(0.0, pg.key.get_pressed())
                retry = now + 0.1
            pg.time.wait(5)
        capture(name)

    app.update(0.04, {})
    capture_audio("Garage")
    app.key(pg.K_F10)
    capture("Graphics")
    app.key(pg.K_ESCAPE)
    app.key(pg.K_b)
    app.key(pg.K_SPACE)
    for _ in range(48):
        app.update(0.05, pg.key.get_pressed())
    capture_audio("Engine test")
    app.motor.silence()
    app.key(pg.K_c)
    app.update(13.7, pg.key.get_pressed())
    capture_audio("Engines test")
    app.key(pg.K_8)
    app.key(pg.K_t)
    app.key(pg.K_h)
    app.key(pg.K_f)
    app.motor.silence()
    app.update(0.04, pg.key.get_pressed())
    capture_audio("Engine tuning")
    app.key(pg.K_ESCAPE)
    capture("Team audio")
    app.key(pg.K_b)
    if app.dyno.spec.code != "H16":
        raise RuntimeError("Sound Lab lost the fitted engine")
    app.key(pg.K_f)
    app.key(pg.K_6)
    app.key(pg.K_u)
    app.key(pg.K_SPACE)
    # The pressure gauge is fed by the mixer. Give the real worker time
    # to accelerate the rotor even on an accelerated smoke run.
    app.update(2.9, pg.key.get_pressed())
    for _ in range(100):
        app.update(0.04, pg.key.get_pressed())
        if app.motor.output:
            pg.time.wait(25)
    if app.motor.output and app.motor.turbo.gate < 0.1:
        raise RuntimeError("Turbo pressure did not reach the wastegate")
    capture_audio("Turbo test")
    app.key(pg.K_i)
    app.key(pg.K_t)
    app.key(pg.K_f)
    capture("Turbo tuning")
    app.key(pg.K_ESCAPE)
    capture("Team turbo")
    app.key(pg.K_SPACE)
    if not app.ident.endswith("-turbo") or not app.session.car.turbo:
        raise RuntimeError("Boosted test drive missing or using the stock lap record")
    for _ in range(480):
        app.session.tick(1 / 120, 1, 0, 0)
        if app.session.car.turbo.boost > 1.15:
            break
    if app.session.car.boost_factor <= 1.1:
        raise RuntimeError("Turbo did not add drive torque")
    capture("Boost driving")
    app.action("garage")
    app.key(pg.K_3)
    if not app.practice.done.wait(60):
        raise RuntimeError("Turbo Grand Prix practice timed out")
    app.update(0, {})
    cars = app.desk.gp.cars
    if [bool(c.turbo) for c in cars] != [True, True, False, False, False, False]:
        raise RuntimeError("Wrong cars fitted with turbochargers")
    app.draw()
    app.key(pg.K_v)
    app.update(4.5, {})
    for _ in range(160):
        app.update(0.05, {})
        if cars[app.desk.focus].turbo.boost >= 0.95:
            break
    capture("Boost race")
    app.action("garage")

    app.key(pg.K_HOME)
    if app.desk.menu != "steering" or app.desk.era.year != 1994:
        raise RuntimeError("Steering exhibition missing")
    capture("Power steering")
    app.key(pg.K_ESCAPE)
    app.key(pg.K_r)
    if not app.practice.done.wait(60):
        raise RuntimeError("Steering exhibition practice timed out")
    app.update(0, {})
    if [c.rack.mode for c in app.desk.gp.cars[:2]] != [2, 0]:
        raise RuntimeError("Steering comparison did not reach the grid")
    app.action("garage")

    app.key(pg.K_END)
    if app.desk.menu != "fitness" or app.desk.era.year != 1986:
        raise RuntimeError("Driver stamina exhibition missing")
    capture("Stint test")
    app.action("fitness-large-0")
    app.action("fitness-small-1")
    app.key(pg.K_ESCAPE)
    app.key(pg.K_r)
    if not app.practice.done.wait(60):
        raise RuntimeError("Stint test practice timed out")
    app.update(0, {})
    app.key(pg.K_END)
    app.action("fitness-save-0")
    app.action("fitness-drink-0")
    a, b = (c.physio for c in app.desk.gp.cars[:2])
    if not a.impairment or b.impairment or a.pace or a.swallowed != 0.1 or b.capacity != 0.4:
        raise RuntimeError("Stint load or drinks order missing")
    app.key(pg.K_ESCAPE)
    app.action("garage")

    app.key(pg.K_INSERT)
    if app.desk.menu != "mind" or app.desk.era.year != 1988:
        raise RuntimeError("Driver pressure test missing")
    capture("Pressure test")
    app.key(pg.K_ESCAPE)
    app.key(pg.K_r)
    if not app.practice.done.wait(60):
        raise RuntimeError("Pressure test practice timed out")
    app.update(0, {})
    app.key(pg.K_INSERT)
    app.action("mind-calm-0")
    app.action("mind-focus-1")
    if [c.mind.order for c in app.desk.gp.cars[:2]] != ["calm", "focus"]:
        raise RuntimeError("Coaching instructions missing")
    capture("Driver psychology")
    app.key(pg.K_ESCAPE)
    app.action("garage")

    app.key(pg.K_PAGEUP)
    if app.desk.menu != "relations" or app.desk.era.year != 1989:
        raise RuntimeError("Rivalry test missing")
    capture("Rivalry test")
    app.key(pg.K_ESCAPE)
    app.key(pg.K_r)
    if not app.practice.done.wait(60):
        raise RuntimeError("Rivalry test practice timed out")
    app.update(0, {})
    app.key(pg.K_PAGEUP)
    app.action("relations-yield-0")
    if app.desk.gp.relationships.signal[0] != "refuse_yield":
        raise RuntimeError("Expected a disputed team order")
    capture("Order refused")
    app.action("relations-talk-0")
    app.action("relations-loan-0")
    if app.desk.gp.relationships.loan != 0:
        raise RuntimeError("Place agreement missing")
    capture("Team relations")
    app.key(pg.K_ESCAPE)
    app.action("garage")

    app.key(pg.K_PAGEDOWN)
    if app.desk.menu != "politics" or app.desk.era.year != 1991:
        raise RuntimeError("Team politics test missing")
    capture("Team politics")
    app.action("politics-equal-0")
    app.action("politics-title-0")
    app.action("politics-reassure-1")
    capture("Driver meetings")
    app.key(pg.K_ESCAPE)
    app.key(pg.K_r)
    if not app.practice.done.wait(60):
        raise RuntimeError("Team politics practice timed out")
    app.update(0, {})
    app.key(pg.K_PAGEDOWN)
    if app.desk.gp.politics.priority != 0 or app.desk.gp.politics.leader != -1:
        raise RuntimeError("Title backing lost on the grid")
    capture("Title challenge")
    app.action("relations")
    app.action("relations-hold-0")
    app.action("politics")
    if app.desk.gp.politics.verdict[0] != "broken":
        raise RuntimeError("Contradictory team order went unnoticed")
    capture("Broken agreement")
    app.key(pg.K_ESCAPE)
    app.action("garage")

    app.key(pg.K_9)
    if app.desk.menu != "engineers" or app.desk.era.year != 1993:
        raise RuntimeError("Race engineers missing")
    capture("Race engineers")
    app.action("engineers-swap")
    app.action("engineers-use-0")
    capture("New pairing")
    app.key(pg.K_ESCAPE)
    app.key(pg.K_r)
    if not app.practice.done.wait(60):
        raise RuntimeError("Engineer practice timed out")
    app.update(0, {})
    gp = app.desk.gp
    if gp.personnel.engineers[0].uid != 1 or gp.stints[0].setup != app.desk.plans[0][0].setup:
        raise RuntimeError("Lost engineer or recommended pressures on the grid")
    app.key(pg.K_9)
    capture("Pace advice")
    app.key(pg.K_ESCAPE)
    app.action("garage")

    app.key(pg.K_u)
    if app.desk.menu != "crew" or app.desk.era.year != 1995:
        raise RuntimeError("Pit crew missing")
    capture("Pit crew")
    app.action("crew-mode-careful")
    if app.desk.crew.mode != "careful":
        raise RuntimeError("Crew order failed")
    app.action("crew-mode-normal")
    app.key(pg.K_ESCAPE)
    app.key(pg.K_r)
    if not app.practice.done.wait(60):
        raise RuntimeError("Crew practice timed out")
    app.update(0, {})
    gp = app.desk.gp
    for _ in range(18000):
        gp.step()
        log = gp.crews[0].history
        if len(log) == 2 and log[0].revealed and not log[0].done and log[1].wait > 0:
            break
    else:
        raise RuntimeError("Expected a correction and a queued team-mate")
    app.desk.focus = log[0].car
    capture("Wheel correction")
    app.key(pg.K_8)
    if app.desk.menu != "crew":
        raise RuntimeError("Live pit crew missing")
    capture("Crew delay")
    app.key(pg.K_ESCAPE)
    app.action("garage")

    app.key(pg.K_p)
    if app.desk.menu != "strategy-live" or app.desk.era.year != 1996:
        raise RuntimeError("Missing race strategist")
    capture("Strategy grid")
    app.key(pg.K_ESCAPE)
    app.key(pg.K_r)
    if not app.practice.done.wait(60):
        raise RuntimeError("Strategy practice timed out")
    app.update(0, {})
    gp = app.desk.gp
    for _ in range(1320):
        gp.step()
    app.key(pg.K_7)
    capture("Strategy live")
    from .intelligence import read as strategy_call

    extend = next(i for i in (0, 1) if strategy_call(app.desk, i).call == "EXTEND")
    app.action(f"strategy-live-{extend}")
    if gp.pits.target(extend) != 3 or gp.pits.target(1 - extend) != 2:
        raise RuntimeError("Strategy order affected the wrong car")
    capture("Split stops")
    app.key(pg.K_ESCAPE)
    app.action("garage")

    # The workshop turbo must not overrule a historical entry.
    app.key(pg.K_y)
    capture("Era 1977")
    app.action("year-1986")
    app.key(pg.K_n)
    if not all(e.turbo for e in app.era_desk.grid.engines):
        raise RuntimeError("Atmospheric entry accepted for 1986")
    capture("Era 1986")
    app.action("year-1989")
    app.key(pg.K_t)
    if any(e.turbo for e in app.era_desk.grid.engines):
        raise RuntimeError("Turbo entry accepted after the ban")
    capture("Era 1989")
    app.key(pg.K_LEFT)
    capture("Era 1988")
    app.key(pg.K_RETURN)
    capture("Era entries")
    app.key(pg.K_b)
    capture("Era strategy")
    app.key(pg.K_ESCAPE)
    app.action("garage")
    app.key(pg.K_y)
    app.key(pg.K_3)
    if not app.practice.done.wait(60):
        raise RuntimeError("Historical race preparation timed out")
    app.update(0, {})
    gp = app.desk.gp
    if gp.era.year != 1988 or gp.stints[0].allowance.litres != 150:
        raise RuntimeError("Last turbo season missing its fuel limit")
    app.draw()
    app.key(pg.K_v)
    app.update(6.1, {})
    capture("Era race")
    app.action("garage")

    app.key(pg.K_f)
    for y in (1977, 1981, 1983):
        app.action(f"year-{y}")
        capture(f"Floor {y}")
    if any(f.active for f in app.era_desk.ground.floors):
        raise RuntimeError("Tunnel accepted after the flat-bottom rule")
    app.action("year-1982")
    app.action("ride-1-2")
    app.key(pg.K_F3)
    app.key(pg.K_g)
    app.key(pg.K_1)
    app.key(pg.K_8)
    app.key(pg.K_RIGHT)
    app.key(pg.K_7)
    capture("Gear setup")
    gear_pair = app.gear_desk.pair
    if not gear_pair or len(gear_pair[0].ratios) != 6 or gear_pair[0] == gear_pair[1]:
        raise RuntimeError("Gear controls did not separate the two cars")
    app.key(pg.K_RETURN)
    app.key(pg.K_F2)
    app.key(pg.K_2)
    app.key(pg.K_8)
    app.key(pg.K_3)
    capture("Brake setup")
    brake_pair = app.brake_desk.pair
    if not brake_pair or brake_pair[0] == brake_pair[1]:
        raise RuntimeError("Brake controls did not separate the two cars")
    app.key(pg.K_RETURN)
    app.key(pg.K_s)
    app.key(pg.K_3)
    app.key(pg.K_c)
    app.key(pg.K_8)
    app.key(pg.K_1)
    app.key(pg.K_DOWN)
    app.key(pg.K_RIGHT)
    app.update(0.60, {})
    capture("Suspension")
    app.key(pg.K_j)
    app.key(pg.K_t)
    app.key(pg.K_3)
    capture("Suspension comparison")
    app.key(pg.K_ESCAPE)
    app.key(pg.K_l)
    app.key(pg.K_3)
    app.key(pg.K_7)
    app.key(pg.K_2)
    for _ in range(3):
        app.key(pg.K_d)
    app.key(pg.K_DOWN)
    app.key(pg.K_DOWN)
    capture("Geometry")
    app.key(pg.K_j)
    app.key(pg.K_3)
    capture("Geometry comparison")
    app.key(pg.K_t)
    app.key(pg.K_t)
    capture("Caster")
    app.key(pg.K_z)
    app.key(pg.K_t)
    app.key(pg.K_t)
    capture("Toe")
    app.key(pg.K_ESCAPE)
    app.key(pg.K_RETURN)
    capture("Floor 1982")
    app.key(pg.K_j)
    capture("Wing car")
    app.key(pg.K_u)
    capture("Underfloor")
    app.key(pg.K_ESCAPE)
    app.key(pg.K_3)
    if not app.practice.done.wait(60):
        raise RuntimeError("Ground effect race preparation timed out")
    app.update(0, {})
    app.draw()
    app.key(pg.K_v)
    app.update(8, {})
    if not any(c.floor_reading.load > 0 for c in app.desk.gp.cars):
        raise RuntimeError("No tunnel load at speed")
    if not all(c.suspension for c in app.desk.gp.cars[:2]) or any(
        c.suspension for c in app.desk.gp.cars[2:]
    ):
        raise RuntimeError("The setup was fitted to the wrong car")
    a, b = app.desk.gp.cars[:2]
    if (a.gear_setup, b.gear_setup) != gear_pair:
        raise RuntimeError("The starting grid lost the gearbox settings")
    if (a.brakes.setup, b.brakes.setup) != brake_pair:
        raise RuntimeError("The starting grid lost the brake settings")
    if not a.alignment or not b.alignment or a.alignment[2].toe == b.alignment[2].toe:
        raise RuntimeError("Wheel alignment was lost between setup and race")
    capture("Ground race")
    app.key(pg.K_F4)
    if app.desk.menu != "clutch":
        raise RuntimeError("Cannot open clutch report")
    app.action("shift-0-0")
    app.action("bite-1-up")
    if a.clutch.mode != 0 or b.clutch.bite != 55:
        raise RuntimeError("Transmission instructions were lost")
    capture("Clutch report")
    app.key(pg.K_ESCAPE)
    app.update(28, {})
    app.key(pg.K_y)
    app.key(pg.K_7)
    capture("Tyre temperatures")
    if app.desk.tread != 0 or any(
        len(set(st.tread.temps)) < 3 or len(set(st.tread.wear)) < 3 for st in app.desk.gp.stints
    ):
        raise RuntimeError("Missing tyre temperatures or wear")
    app.key(pg.K_9)
    capture("Tyre comparison")
    app.key(pg.K_u)
    capture("Condition comparison")
    app.key(pg.K_7)
    capture("Tyre condition")
    if not app.desk.condition or app.desk.tread != 0:
        raise RuntimeError("Condition inspection unavailable")
    app.key(pg.K_o)
    capture("Tyre pressures")
    app.key(pg.K_9)
    capture("Pressure comparison")
    if not app.desk.pressure or app.desk.tread != 2 or any(
        not all(p > cold for p, cold in zip(st.pressure.psi, st.pressure.cold))
        for st in app.desk.gp.stints
    ):
        raise RuntimeError("Missing live tyre pressure rise")
    app.key(pg.K_ESCAPE)
    app.action("garage")
    app.key(pg.K_b)
    if not app.dyno.spec.turbo:
        raise RuntimeError("Fitted turbo missing on returning to the lab")
    app.key(pg.K_f)
    if app.motor.team_engine is not None:
        raise RuntimeError("Could not refit standard engine")
    app.key(pg.K_TAB)
    app.key(pg.K_2)
    app.update(1.6, pg.key.get_pressed())
    capture_audio("Chassis test")
    app.key(pg.K_TAB)
    app.key(pg.K_5)
    app.update(1.5, pg.key.get_pressed())
    capture_audio("Drivetrain test")
    app.key(pg.K_TAB)
    app.key(pg.K_4)
    app.update(1.5, pg.key.get_pressed())
    capture_audio("Airflow test")
    app.key(pg.K_TAB)
    app.key(pg.K_6)
    app.update(0.48, pg.key.get_pressed())
    capture_audio("Crash test")
    app.key(pg.K_TAB)
    app.key(pg.K_5)
    app.update(0.75, pg.key.get_pressed())
    capture_audio("Weather test")
    app.key(pg.K_TAB)
    app.key(pg.K_3)
    app.update(0.75, pg.key.get_pressed())
    capture_audio("Pits test")
    app.key(pg.K_TAB)
    app.key(pg.K_5)
    app.update(1.55, pg.key.get_pressed())
    capture_audio("Crowd test")
    app.key(pg.K_TAB)
    app.key(pg.K_6)
    app.update(0.60, pg.key.get_pressed())
    capture_audio("Radio test")
    app.key(pg.K_TAB)
    app.key(pg.K_6)
    app.update(1.5, pg.key.get_pressed())
    capture_audio("Acoustics test")
    app.key(pg.K_TAB)
    app.key(pg.K_6)
    app.update(1.55, pg.key.get_pressed())
    capture_audio("Ignition test")
    app.key(pg.K_TAB)
    app.key(pg.K_8)
    app.update(2.8, pg.key.get_pressed())
    capture_audio("Failures test")
    app.key(pg.K_TAB)
    app.key(pg.K_8)
    app.update(3.16, pg.key.get_pressed())
    capture_audio("Tyres test")
    mode = "Worker" if getattr(app.motor, "worker", None) and not app.motor.local else "Local"
    (output / "audio.txt").write_text(mode if app.motor.output else "No device", encoding="utf8")
    app.key(pg.K_ESCAPE)
    app.key(pg.K_j)
    capture("Workshop")
    app.key(pg.K_w)
    app.key(pg.K_w)
    capture("Compare")
    checks = {
        "Inspection": app.inspection.render.device if app.inspection.render else app.inspection.error
    }
    app.key(pg.K_ESCAPE)
    app.action("edit")
    capture("Setup")
    app.action("confirm")
    app.action("drive")
    capture("Start")
    for _ in range(145):
        app.session.tick(1 / 120, 1.0, 0.0, 0.0)
    if not app.session.timer.active:
        raise RuntimeError("Timing failed to arm")
    capture("Lap")
    app.key(pg.K_v)
    capture("Solo cockpit")
    checks["Solo"] = app.session.render3d.device if app.session.render3d else app.session.view_error
    app.key(pg.K_v)
    capture("Solo trackside")
    app.key(pg.K_c)
    capture("North")
    app.key(pg.K_TAB)
    capture("Map")
    app.key(pg.K_ESCAPE)
    capture("Pause")
    app.key(pg.K_g)
    app.key(pg.K_h)
    if app.state != "setup" or not app.practice.done.wait(45):
        raise RuntimeError("Rival practice failed")
    capture("Race setup")
    app.key(pg.K_RETURN)
    se = app.session
    if app.state != "drive" or not se.rival or not app.practice.best:
        raise RuntimeError("Rival missing from grid")
    se.tick(2.4, 1, 0, 0)
    capture("Grid")
    se.tick(2.6, 1, 0, 0)
    if not all(t.active for t in se.race.timers):
        raise RuntimeError("Both cars must clear the line")
    capture("Race")
    app.key(pg.K_v)
    capture("Duel cockpit")
    checks["Duel"] = app.session.render3d.device if app.session.render3d else app.session.view_error
    app.key(pg.K_v)
    capture("Duel trackside")
    (output / "driving.txt").write_text(
        "".join(f"{k}    {v}\n" for k, v in checks.items()), encoding="utf8"
    )
    app.key(pg.K_TAB)
    capture("Race map")
    app.key(pg.K_ESCAPE)
    app.key(pg.K_g)
    app.key(pg.K_RETURN)
    app.action("reliability-trial")
    capture("Entry list")
    app.key(pg.K_END)
    capture("Driver setup")
    app.key(pg.K_HOME)
    app.action("rack-quick-0")
    app.action("rack-slow-1")
    if app.desk.menu != "steering" or [row[0] for row in app.desk.steering_setup] != [0, 2]:
        raise RuntimeError("Steering setup missing")
    capture("Steering setup")
    app.action("rack-standard-0")
    app.action("rack-standard-1")
    app.key(pg.K_F11)
    app.action("hyd-conserve-1")
    if app.desk.menu != "hydraulic" or app.desk.hydraulic_setup[1][0] != 1:
        raise RuntimeError("Hydraulic setup missing")
    capture("Hydraulic setup")
    app.action("hyd-normal-1")
    app.key(pg.K_F10)
    app.action("power-endurance-0")
    app.action("power-light-1")
    if app.desk.menu != "electrical" or [row[0] for row in app.desk.electrical_setup] != [2, 0]:
        raise RuntimeError("Battery selection missing")
    capture("Battery setup")
    app.action("power-standard-0")
    app.action("power-standard-1")
    app.key(pg.K_F1)
    app.action("delivery-collector-0")
    app.action("delivery-auto-0")
    if app.desk.menu != "delivery" or app.desk.fuel_setup[0][:2] != (2, 1):
        raise RuntimeError("Fuel equipment setup missing")
    capture("Fuel setup")
    app.action("delivery-plain-0")
    app.action("delivery-main-0")
    app.key(pg.K_F12)
    app.action("spark-cold-1")
    if app.desk.menu != "ignition" or app.desk.engines.current(1).ignition.grade != 0:
        raise RuntimeError("Ignition setup missing")
    capture("Ignition setup")
    app.key(pg.K_F9)
    app.action("comb-mixture-0-up")
    app.action("comb-ignition-0-up")
    app.action("comb-map-1-0")
    if app.desk.menu != "combustion" or app.desk.engines.trims[0] != (1, 1) or app.desk.mixes[1] != 0:
        raise RuntimeError("Missing combustion setup")
    capture("Combustion setup")
    app.action("comb-map-1-1")
    app.action("comb-mixture-0-down")
    app.action("comb-ignition-0-down")
    app.key(pg.K_F6)
    app.action("cool-radiator-0-2")
    app.action("cool-opening-0-up")
    app.action("cool-oil-1-2")
    if app.desk.menu != "thermal" or app.desk.cooling_setup[0].opening != 80:
        raise RuntimeError("Cooling setup missing")
    capture("Cooling setup")
    app.key(pg.K_F7)
    for cmd in ("oil-capacity-0-down", "oil-grade-0-0", "oil-scavenge-1-2",
                "oil-capacity-1-up", "oil-pump-1-2"):
        app.action(cmd)
    if app.desk.menu != "lubrication" or app.desk.oil_setup[1].capacity != 11:
        raise RuntimeError("Missing lubrication setup")
    capture("Oil setup")
    app.key(pg.K_ESCAPE)
    app.key(pg.K_k)
    if app.desk.start_hour != 17:
        raise RuntimeError("Race time selection missing")
    capture("Afternoon start")
    app.key(pg.K_RETURN)
    app.action("laps-1")
    app.action("session-rain")
    app.key(pg.K_i)
    app.action("driver-0")
    app.action("rack-SS01")
    app.action("hold-race")
    capture("Tyre reservations")
    app.action("rack-W01")
    app.action("fit-set")
    if app.desk.weekend.picks[0] != "W01":
        raise RuntimeError("Could not choose a physical practice set")
    app.action("psi-0-0-down")
    app.action("psi-0-3-up")
    capture("Cold pressures")
    app.action("set-0-1-1")
    capture("Practice plan")
    app.key(pg.K_RETURN)
    app.update(48, {})
    capture("Wet practice")
    app.key(pg.K_y)
    capture("Wet tyres")
    app.key(pg.K_ESCAPE)
    app.update(120, {})
    weekend = app.desk.weekend
    if app.desk.phase != "times" or weekend.learned != [1] * 6:
        raise RuntimeError("Practice laps missing")
    capture("Practice times")
    app.key(pg.K_F6)
    if app.desk.menu != "thermal" or app.desk.tyre_run.cars[0].thermal.setup.opening != 80:
        raise RuntimeError("Practice cooling review missing")
    capture("Practice cooling")
    app.key(pg.K_F7)
    if app.desk.tyre_run.cars[0].lube.setup.capacity != 9:
        raise RuntimeError("Practice oil setup lost")
    capture("Practice oil")
    app.key(pg.K_F8)
    if app.desk.menu != "internals":
        raise RuntimeError("Practice engine inspection missing")
    capture("Practice engine")
    app.key(pg.K_e)
    if app.desk.engines.current(0).km <= 0 or not app.desk.store:
        raise RuntimeError("Practice engine mileage missing")
    capture("Engine inventory")
    app.action("stock-unit-1")
    app.action("stock-fit")
    capture("Engine swap")
    app.action("stock-confirm")
    app.action("stock-mode-3")
    app.action("stock-close")
    app.key(pg.K_y)
    capture("Tyre report")
    app.key(pg.K_o)
    app.key(pg.K_9)
    capture("Pressure report")
    app.key(pg.K_u)
    capture("Condition report")
    app.key(pg.K_ESCAPE)
    app.key(pg.K_RETURN)
    app.action("session-dry")
    app.key(pg.K_k)
    app.key(pg.K_k)
    if weekend.release != [0, 2]:
        raise RuntimeError("Qualifying release selection lost")
    capture("Qualifying plan")
    app.key(pg.K_RETURN)
    app.update(97, {})
    capture("Qualifying")
    app.update(170, {})
    if not weekend.grid or any(len(t) != 3 for t in weekend.grid.times):
        raise RuntimeError("Qualifying attempts missing")
    capture("Pole position")
    app.key(pg.K_RETURN)
    capture("Earned grid")
    app.key(pg.K_F8)
    if not app.desk.store or app.desk.engines.current(0).serial != "07-2":
        raise RuntimeError("Qualifying engine lost")
    app.action("stock-part-4")
    capture("Qualifying engine")
    app.action("stock-unit-2")
    app.action("stock-fit")
    app.action("stock-confirm")
    app.action("stock-mode-1")
    app.action("stock-close")
    app.key(pg.K_F5)
    if app.desk.menu != "starts":
        raise RuntimeError("Missing starting orders")
    for cmd in ("grid-style-0-0", "grid-rpm-0-down", "grid-bite-0-down",
                "grid-style-1-2", "grid-rpm-1-up", "grid-bite-1-up", "grid-formation"):
        app.action(cmd)
    capture("Start orders")
    app.key(pg.K_ESCAPE)
    app.key(pg.K_i)
    app.action("driver-0")
    app.action("rack-W01")
    capture("Tyre store")
    used = weekend.allocation.sets[0]["W01"]
    if used.history != ["practice"] or not used.km or weekend.grid.stints[0].set_id == "SS01":
        raise RuntimeError("Lost practice mileage or used reserved tyres")
    app.action("rack-SS02")
    capture("Qualifying set")
    app.action("close-store")
    app.key(pg.K_b)
    capture("Strategy")
    app.key(pg.K_RETURN)
    app.key(pg.K_RETURN)
    if app.state != "gp" or app.desk.phase != "live":
        raise RuntimeError("Missing Grand Prix")
    start = app.desk.gp
    if start.engines.current(0).serial != "07-3" or start.engines.current(1).km <= 0:
        raise RuntimeError("Grid lost engine selection or mileage")
    if not start.formation or [row.plan.style for row in start.launch.rows[:2]] != [0, 2]:
        raise RuntimeError("Starting orders lost on the way to the grid")
    app.update(9, {})
    capture("Formation lap")
    app.action("rate-16")
    app.update(start.formation.end / 120, {})
    if start.formation.active or start.race.elapsed or start.countdown != 360:
        raise RuntimeError("The formation lap advanced the race clock")
    capture("Grand Prix")
    app.key(pg.K_e)
    app.action("order-1-1")
    app.update(8, {})
    gp = app.desk.gp
    if gp.start != weekend.grid.order:
        raise RuntimeError("Qualifying order lost")
    if gp.pace[:2] != [2, 1] or gp.tactics[1] != "defend" or not all(t.active for t in gp.race.timers):
        raise RuntimeError("Grand Prix drivers or orders missing")
    capture("Pit wall")
    app.key(pg.K_END)
    if app.desk.menu != "fitness" or not all(c.physio.tick for c in gp.cars):
        raise RuntimeError("Missing race physiology")
    capture("Driver fitness")
    app.key(pg.K_HOME)
    rack = gp.cars[0].rack
    if app.desk.menu != "steering" or not rack.tick or rack.wear < 0.78 or not rack.bent:
        raise RuntimeError("Steering fault missing")
    capture("Steering")
    app.action("rack-rack-0")
    if not app.desk.editor or "Steering rack" not in app.desk.editor.selected.repairs:
        raise RuntimeError("Steering service missing")
    capture("Steering service")
    app.action("discard")
    app.key(pg.K_F11)
    lines = gp.cars[1].hydraulics
    if app.desk.menu != "hydraulic" or not lines.rate or not lines.minutes:
        raise RuntimeError("Hydraulic leak missing")
    capture("Hydraulics")
    app.action("hyd-conserve-1")
    if lines.mode != 1 or gp.cars[0].hydraulics.mode:
        raise RuntimeError("Hydraulic order lost")
    app.action("hyd-lines-1")
    if not app.desk.editor or "Hydraulic lines" not in app.desk.editor.selected.repairs:
        raise RuntimeError("Hydraulic service missing")
    capture("Hydraulic service")
    app.action("discard")
    app.key(pg.K_F11)
    app.action("hyd-normal-1")
    app.key(pg.K_F10)
    bus = gp.cars[0].electrical
    if app.desk.menu != "electrical" or bus.belt != 1 or bus.output or not bus.minutes:
        raise RuntimeError("Missing charging fault")
    capture("Electrical")
    app.action("power-save-0")
    if bus.mode != 1 or gp.cars[1].electrical.mode:
        raise RuntimeError("Electrical order lost")
    app.action("power-alternator-0")
    if not app.desk.editor or "Alternator" not in app.desk.editor.selected.repairs:
        raise RuntimeError("Charging service missing")
    app.action("repair-22")
    if not {"Battery", "Alternator"} <= set(app.desk.editor.selected.repairs):
        raise RuntimeError("Combined electrical repair missing")
    capture("Charging service")
    app.action("discard")
    app.key(pg.K_F10)
    app.action("power-normal-0")
    app.key(pg.K_F1)
    if app.desk.menu != "delivery" or gp.cars[1].delivery.wear < 0.85:
        raise RuntimeError("Missing fuel pump fault")
    capture("Fuel delivery")
    app.action("delivery-reserve-1")
    if not gp.cars[1].delivery.backup or gp.cars[0].delivery.backup:
        raise RuntimeError("Fuel pump switched on wrong car")
    app.action("delivery-pump-1")
    if not app.desk.editor or "Fuel pump" not in app.desk.editor.selected.repairs:
        raise RuntimeError("Fuel pump service missing")
    capture("Fuel pump service")
    app.action("discard")
    app.key(pg.K_F12)
    app.action("spark-cylinder-0-4")
    if app.desk.menu != "ignition" or not gp.cars[0].ignition.plugs[3].misses:
        raise RuntimeError("Missing intermittent cylinder fault")
    capture("Ignition")
    app.action("spark-plugs-0")
    if not app.desk.editor or "Plugs" not in app.desk.editor.selected.repairs:
        raise RuntimeError("Plug service missing")
    capture("Plug service")
    app.action("discard")
    app.key(pg.K_F9)
    app.action("comb-mixture-0-up")
    app.action("comb-ignition-0-up")
    app.action("comb-mixture-1-down")
    app.action("comb-ignition-1-down")
    if gp.engines.trims[:2] != [(1, 1), (-1, -1)] or gp.stints[1].spec_fuel != 0.97:
        raise RuntimeError("Independent mixture or spark orders lost")
    capture("Combustion")
    app.action("comb-mixture-0-down")
    app.action("comb-ignition-0-down")
    app.action("comb-mixture-1-up")
    app.action("comb-ignition-1-up")
    app.key(pg.K_F6)
    if app.desk.menu != "thermal" or gp.cars[1].thermal.setup.oil != 2:
        raise RuntimeError("Missing engine cooling telemetry")
    capture("Engine cooling")
    app.key(pg.K_F7)
    app.action("oil-save-0-1")
    if not gp.cars[0].lube.save or gp.cars[1].lube.setup.pump != 2:
        raise RuntimeError("Missing oil pressure controls")
    capture("Oil pressure")
    app.key(pg.K_F8)
    app.action("internal-part-0-4")
    app.action("internal-mode-0-2")
    if gp.cars[0].engine_mode != 2:
        raise RuntimeError("No engine map order received")
    capture("Engine inspection")
    app.action("internal-mode-0-1")
    app.action("engine-work-0")
    app.action("repair-16")
    if app.desk.editor.selected.repairs != ("Valves",):
        raise RuntimeError("Incorrect valve service order")
    capture("Valve service")
    app.action("discard")
    app.key(pg.K_F7)
    app.action("oil-save-0-0")
    app.action("health-0")
    app.action("repair-10")
    app.action("repair-11")
    if app.desk.editor.selected.repairs != ("Oil", "Pump"):
        raise RuntimeError("Incorrect oil service order")
    capture("Oil service")
    app.action("repair-10")
    app.action("repair-11")
    app.action("repair-9")
    capture("Radiator order")
    app.action("discard")
    app.key(pg.K_F5)
    if app.desk.menu != "starts" or not any(r.time100 for r in gp.launch.rows):
        raise RuntimeError("Missing start telemetry")
    capture("Start analysis")
    app.key(pg.K_ESCAPE)
    app.key(pg.K_g)
    if app.desk.menu != "surface" or not gp.surface.pixels() or not weekend.surface.pixels():
        raise RuntimeError("Missing qualifying rubber or circuit report")
    capture("Track evolution")
    app.key(pg.K_k)
    if app.desk.menu != "climate" or gp.climate.start_hour != 17:
        raise RuntimeError("Sunlight and temperature report missing")
    capture("Solar report")
    app.key(pg.K_ESCAPE)
    app.key(pg.K_TAB)
    capture("GP map")
    app.key(pg.K_ESCAPE)
    capture("GP menu")
    app.key(pg.K_ESCAPE)
    app.key(pg.K_1)
    app.key(pg.K_b)
    app.action("now")
    app.action("tyre-3")
    app.action("psi-0-1-up")
    app.action("store")
    app.action("rack-W01")
    capture("Refit tyres")
    app.action("fit-set")
    capture("Pit call")
    app.key(pg.K_h)
    app.action("repair-0")
    capture("Engine work order")
    app.key(pg.K_RETURN)
    service_seen = False
    for _ in range(480):
        app.update(0.25, {})
        visit = gp.pits.visits[0]
        if visit and visit.phase == "service" and 0.3 < visit.progress < 0.5 and not service_seen:
            capture("Pit stop")
            service_seen = True
        if gp.pits.history[0]:
            break
    if not service_seen or not gp.pits.history[0] or gp.stints[0].compound != 3:
        raise RuntimeError("Pit call, service or rejoin failed")
    if gp.stints[0].set_id != "W01" or gp.stints[0].km < used.km:
        raise RuntimeError("Pit stop did not preserve the requested set")
    if gp.pits.history[0][0].repairs != ("Engine",) or gp.health[0].fault is not None:
        raise RuntimeError("Mechanical service failed")
    capture("Rejoined")
    app.key(pg.K_F2)
    if app.desk.menu != "brakes" or not any(gp.cars[1].brakes.pad_wear):
        raise RuntimeError("Brake telemetry missing")
    capture("Brake report")
    app.key(pg.K_ESCAPE)
    app.update(12, {})
    if gp.weather.rain < 0.1 or gp.weather.water <= 0:
        raise RuntimeError("Rain front did not cross Goldstone")
    capture("Showers")
    app.key(pg.K_t)
    capture("Circuit weather")
    app.key(pg.K_g)
    capture("Rain washout")
    app.key(pg.K_k)
    capture("Rain cooling")
    app.key(pg.K_ESCAPE)
    app.update(31, {})
    if not gp.weather.wet:
        raise RuntimeError("Track failed to get wet")
    capture("Wet race")
    app.action("garage")
    with tempfile.TemporaryDirectory() as home:
        app.book = SeasonBook(Path(home), ASSETS)
        app.key(pg.K_c)
        capture("Championship")
        for cmd in ("length-1", "climate-dry", "damage-off", "start-season"):
            app.action(cmd)
        capture("Calendar")
        app.key(pg.K_RETURN)
        app.key(pg.K_f)
        app.update(20, {})
        if app.desk.phase != "times" or not app.desk.weekend.grid:
            raise RuntimeError("Championship qualifying failed")
        app.key(pg.K_RETURN)
        app.key(pg.K_RETURN)
        app.update(12, {})
        steps = app.desk.gp.steps
        for cmd in ("menu", "garage", "garage"):
            app.action(cmd)
        app.book = SeasonBook(Path(home), ASSETS)
        app.key(pg.K_c)
        app.key(pg.K_RETURN)
        if not app.desk.paused or not steps or app.desk.gp.steps != steps:
            raise RuntimeError("Championship race was not restored")
        capture("Resume")
        app.action("freeze")
        app.action("rate-16")
        app.update(8, {})
        if app.desk.phase != "result" or len(app.book.season.records) != 1:
            raise RuntimeError("Championship result missing")
        app.key(pg.K_RETURN)
        capture("Drivers")
        app.key(pg.K_c)
        capture("Constructors")
        if app.book.page != "teams" or sum(r.points for r in app.book.season.standings(True)) != 25:
            raise RuntimeError("Incorrect constructors' table")
        app.action("garage")
        _check_campaign(app, Path(home) / "gp1", capture)
        app.career = CareerBook(Path(home), ASSETS)
        app.key(pg.K_k)
        capture("Found a team")
        for cmd in ("paint-1", "origin-1", "length-1", "climate-dry", "create", "recruit-0"):
            app.action(cmd)
        capture("Market")
        app.action("candidate-0")
        capture("Contract")
        for cmd in ("sign", "recruit-1", "candidate-1", "sign", "works", "develop-engine", "approve"):
            app.action(cmd)
        capture("Development")
        # Exercise funding and testing in a separate book so the supplier and
        # dyno smoke checks below keep their original reference car and budget.
        original = app.book
        app.career = app.book = CareerBook(Path(home) / "research", ASSETS)
        app.book.career = type(original.career).load(original.path)
        app.book.show("works")
        app.key(pg.K_r)
        capture("Research")
        app.key(pg.K_3)
        app.key(pg.K_RIGHT)
        app.key(pg.K_RETURN)
        capture("Research proposal")
        app.key(pg.K_RETURN)
        capture("Experimental design")
        app.key(pg.K_t)
        capture("Track test")
        while app.book.research.trial:
            app.update(0.03, {})
        app.key(pg.K_7)
        study = app.book.career.research.studies[2]
        if not study.test or app.book.career.research.fitted != [2, None]:
            raise RuntimeError("Prototype validation or fit failed")
        capture("Prototype result")
        app.key(pg.K_ESCAPE)
        app.action("office")
        capture("Experimental cars")
        app.key(pg.K_F7)
        capture("Parts store")
        app.key(pg.K_n)
        app.key(pg.K_RIGHT)
        capture("Precision order")
        app.key(pg.K_RETURN)
        capture("Machining")
        app.key(pg.K_i)
        capture("Quality control")
        app.key(pg.K_7)
        app.key(pg.K_2)
        app.key(pg.K_RIGHTBRACKET)
        capture("Packed spare")
        app.key(pg.K_3)
        capture("Brake stock")
        if app.book.career.parts.find(0, "07").number != 4 or not app.book.career.parts.box(1):
            raise RuntimeError("Stores or inspection failed")
        app.key(pg.K_F6)
        capture("Materials lab")
        app.key(pg.K_4)
        capture("Carbon panel")
        app.key(pg.K_2)
        app.key(pg.K_LEFT)
        app.key(pg.K_RETURN)
        app.key(pg.K_t)
        capture("Bend test")
        app.key(pg.K_RETURN)
        capture("Tub order")
        app.key(pg.K_RETURN)
        app.key(pg.K_8)
        app.key(pg.K_LEFT)
        for _ in range(3):
            app.key(pg.K_RETURN)
        capture("Two chassis")
        lab = app.book.career.materials
        if not all(lab.fitted) or [t.recipe for t in lab.fitted] != [3, 5]:
            raise RuntimeError("Monocoque production failed")
        app.key(pg.K_v)
        capture("Torsion rig")
        app.key(pg.K_7)
        capture("Light chassis")
        for _ in range(4):
            app.key(pg.K_RIGHT)
        app.key(pg.K_UP)
        capture("Endurance test")
        for _ in range(18):
            app.key(pg.K_LEFT)
        capture("Reverse load")
        rig = app.book.materials.rig
        if not rig or (rig.torque, rig.seat, rig.cycles) != (-4000, 0, 10000):
            raise RuntimeError("Torsion rig controls failed")
        app.key(pg.K_ESCAPE)
        capture("Materials and torsion")
        app.book = app.career = original
        app.key(pg.K_f)
        if app.book.page != "factory":
            raise RuntimeError("Missing factory")
        capture("Departments")
        app.key(pg.K_TAB)
        capture("Facilities")
        app.key(pg.K_RETURN)
        if not app.book.factory.pending:
            raise RuntimeError("Missing expansion review")
        capture("Review expansion")
        app.key(pg.K_ESCAPE)
        app.key(pg.K_TAB)
        app.key(pg.K_3)
        app.key(pg.K_LEFT)
        app.key(pg.K_RETURN)
        capture("Recruit engineer")
        app.key(pg.K_ESCAPE)
        app.key(pg.K_ESCAPE)
        capture("Factory office")
        app.key(pg.K_g)
        capture("Technical Office")
        app.key(pg.K_2)
        app.key(pg.K_DOWN)
        app.key(pg.K_DOWN)
        capture("Chief designer")
        app.key(pg.K_RETURN)
        if not app.book.technical.review:
            raise RuntimeError("Missing technical hire review")
        capture("Technical review")
        app.key(pg.K_ESCAPE)
        app.key(pg.K_d)
        app.key(pg.K_2)
        app.key(pg.K_3)
        if app.book.method != "twin":
            raise RuntimeError("Missing twin-step proposal")
        capture("Twin step")
        app.key(pg.K_ESCAPE)
        app.action("office")
        c = app.book.career
        app.key(pg.K_F8)
        capture("Engine suppliers")
        app.key(pg.K_RIGHT)
        app.key(pg.K_DOWN)
        capture("Works engines")
        app.key(pg.K_RETURN)
        capture("Supply agreement")
        app.key(pg.K_RETURN)
        if not c.supplier or not c.supplier.works:
            raise RuntimeError("Supplier agreement lost")
        app.key(pg.K_ESCAPE)
        app.key(pg.K_F9)
        app.key(pg.K_RIGHT)
        app.key(pg.K_DOWN)
        app.key(pg.K_RIGHT)
        capture("Prototype")
        app.key(pg.K_c)
        app.key(pg.K_RIGHT)
        app.key(pg.K_DOWN)
        app.key(pg.K_RIGHT)
        capture("Calibration")
        app.key(pg.K_RETURN)
        app.key(pg.K_RETURN)
        app.motor.silence()
        app.update(3, {})
        capture_audio("Dyno sweep")
        app.key(pg.K_SPACE)
        app.update(0, {})
        capture("Dyno result")
        app.key(pg.K_RETURN)
        capture("Production order")
        app.key(pg.K_RETURN)
        app.key(pg.K_DOWN)
        app.key(pg.K_DOWN)
        app.key(pg.K_RETURN)
        app.key(pg.K_RETURN)
        capture("Engine specifications")
        app.key(pg.K_TAB)
        app.key(pg.K_TAB)
        capture("Test log")
        app.key(pg.K_ESCAPE)
        app.action("office")
        app.key(pg.K_p)
        app.key(pg.K_8)
        app.key(pg.K_DOWN)
        app.key(pg.K_RIGHT)
        if app.book.page != "staff" or app.book.staff.seat != 1:
            raise RuntimeError("Career recruitment missing")
        capture("Personnel")
        app.key(pg.K_ESCAPE)
        for cmd in ("office", "register", "lock", "office", "garage"):
            app.action(cmd)
        app.career = CareerBook(Path(home), ASSETS)
        app.key(pg.K_k)
        c = app.book.career
        if c.winter or c.designs[0].hp != 448 or c.market.seats[0].salary != 20:
            raise RuntimeError("Career roster or engine lost")
        if len(c.lab.specs) != 2 or c.stock.pool.units[0][2].revision != 1:
            raise RuntimeError("Prototype or fitment lost")
        if (c.lab.specs[1].mixture, c.lab.specs[1].ignition) != (1, 1):
            raise RuntimeError("Calibration lost")
        capture("Office")
        app.key(pg.K_d)
        app.key(pg.K_2)
        app.key(pg.K_2)
        capture("Fast track")
        app.key(pg.K_ESCAPE)
        app.action("office")
        app.key(pg.K_i)
        if app.book.page != "strategists":
            raise RuntimeError("Career strategist missing")
        capture("Race strategist")
        app.key(pg.K_ESCAPE)
        app.key(pg.K_u)
        if app.book.page != "mechanics":
            raise RuntimeError("Career pit crew missing")
        capture("Mechanics")
        app.key(pg.K_ESCAPE)
        app.key(pg.K_F8)
        capture("Factory inventory")
        app.key(pg.K_n)
        app.key(pg.K_RETURN)
        capture("Engine delivery")
        if len(c.stock.jobs) != 1 or c.stock.jobs[0].kind != "Replace":
            raise RuntimeError("Missing factory order")
        app.key(pg.K_ESCAPE)
        app.action("delegate")
        app.action("one")
        started = time.perf_counter()
        seen = False
        while app.book.page == "simulation":
            app.update(0, {})
            job = app.book.job
            if job and not job.practice.done.is_set():
                job.practice.done.wait(5)
            if job and job.gp and not seen:
                if job.gp.cars[0].engine_tune != c.lab.specs[1]:
                    raise RuntimeError("Delegation lost the race specification")
                capture("Delegation")
                seen = True
            if time.perf_counter() - started > 120:
                raise RuntimeError("Delegated race timed out")
        if app.book.page != "record" or len(c.season.records) != 1:
            raise RuntimeError("Career race failed")
        capture("Career result")
        app.action("office")
        app.key(pg.K_F8)
        capture("Season engines")
        if not c.stock.retired or not c.stock.pool.current(0).km:
            raise RuntimeError("Round one engine stock missing")
        app.key(pg.K_l)
        capture("Factory log")
        app.key(pg.K_ESCAPE)
        app.action("office")
        app.action("garage")
        app.key(pg.K_w)
        capture("Wing setup")
        app.key(pg.K_n)
        capture("Wind tunnel")
        app.key(pg.K_RETURN)
        app.update(2.4, {})
        capture("Speed sweep")
        app.key(pg.K_SPACE)
        if app.aero.tunnel.view != "results":
            raise RuntimeError("Wind tunnel sweep failed")
        capture("Downforce")
        app.key(pg.K_TAB)
        capture("Drag")
        app.key(pg.K_t)
        app.aero.trial.run_slice(90)
        app.update(0, {})
        if app.aero.page != "report" or not app.aero.tunnel.result.laps:
            raise RuntimeError("No tunnel validation laps")
        capture("Track validation")
        app.key(pg.K_ESCAPE)
        app.key(pg.K_l)
        capture("Run log")
        app.key(pg.K_ESCAPE)
        app.key(pg.K_ESCAPE)
        app.action("circuit-6")
        app.key(pg.K_t)
        app.aero.trial.run_slice(90)
        app.update(0, {})
        if app.aero.page != "report":
            raise RuntimeError("No wing comparison")
        capture("Wing comparison")
        app.key(pg.K_RETURN)
        app.key(pg.K_RETURN)
        if not app.practice.done.wait(45):
            raise RuntimeError("Aero weekend failed to load")
        capture("Aero grid")
        app.key(pg.K_r)
        app.update(7, {})
        if app.desk.gp.wings[0].stage != 2 or app.desk.gp.wings[1].fitted:
            raise RuntimeError("Exhibition setup lost")
        capture("Wing race")
        app.action("garage")
        app.key(pg.K_a)
        capture("Circuit guide")
        app.key(pg.K_ESCAPE)
        check_circuit(app, output)
    (output / "result.txt").write_text("PASS\n", encoding="utf8")


def check_circuit(app, output, wet=False):
    """Exercise the shipped renderer and record the actual driver or fallback."""
    output.mkdir(parents=True, exist_ok=True)
    app.key(pg.K_4 if wet else pg.K_3)
    if app.state != "gp" or not app.desk.preview:
        raise RuntimeError(app.notice or "Circuit preview did not start")
    if not app.practice.done.wait(60):
        raise RuntimeError("Circuit practice timed out")
    app.update(0, {})
    desk = app.desk
    try:
        if desk.phase != "live" or len(desk.gp.cars) != 6 or desk.laps != 3:
            raise RuntimeError("Circuit preview did not start")
        for name, key in (
            ("Starting grid", None),
            ("Chase", pg.K_v),
            ("Expanded", pg.K_z),
            ("Grand Prix", pg.K_z),
            ("Overhead", pg.K_v),
            ("Trackside", pg.K_v),
            ("Cockpit", pg.K_v),
            ("Cockpit full", pg.K_z),
            ("Return to desk", pg.K_z),
            ("Helicopter", pg.K_v),
            ("Map view", pg.K_TAB),
        ):
            if key is not None:
                app.key(key)
            app.draw()
            app.present()
            pg.image.save(app.canvas, output / ("3D " + name + ".png"))
        renderer = desk.render3d
        mode = f"{renderer.device} / {renderer.version}" if renderer else desk.view_error
        (output / "renderer.txt").write_text(mode + "\n", encoding="utf8")
        app.key(pg.K_TAB)
        app.key(pg.K_2)
        app.update(8, {})
        if desk.focus != 1 or not desk.gp.steps:
            raise RuntimeError("Cars failed to leave the grid")
        app.draw()
    finally:
        desk.disable_3d()


def check_adelaide_grid(app, output):
    session = app.session
    if not isinstance(session, AdelaideGP):
        raise TypeError(app.notice)
    race = session.race
    if session.cam.grid_time is not None:
        app.draw()
        pg.image.save(app.canvas, output / "Adelaide grid walk.png")
        session.key(pg.K_SPACE)
    for _ in range(100):
        session.tick(0.1, 0, 0, 0)
    app.draw()
    pg.image.save(app.canvas, output / "Adelaide grid.png")
    for _ in range(4500):
        session.tick(0.1, 0, 0, 0)
        if session.finished:
            break
    failures = [
        f"#{i + 7:02} laps={t.laps} gate={t.next_gate} invalid={t.invalid} "
        f"distance={race.progress[i]:.1f}m speed={race.cars[i].speed:.1f}m/s"
        for i, t in enumerate(race.timers)
        if race.finish[i] is None or t.invalid or t.laps != race.laps
    ]
    finished = sum(t is not None for t in race.finish)
    print(
        f"{finished}/26 finished after {race.elapsed:.2f}s, {len(race.passes)} passes, "
        f"{race.contacts} contacts, {race.invalid} invalid laps"
    )
    if not session.finished or finished != 26 or failures:
        raise RuntimeError("Adelaide grid did not complete cleanly\n" + "\n".join(failures))
    app.state = "result"
    app.draw()
    pg.image.save(app.canvas, output / "Adelaide grid results.png")


def main(argv=None):
    parser = argparse.ArgumentParser(description="DOWNFORCE / GP1 pit wall")
    parser.add_argument(
        "circuit", nargs="?", help="Open a track PNG or JSON, or name a circuit for --race-3d"
    )
    parser.add_argument("--smoke-test", metavar="DIR", type=Path, help=argparse.SUPPRESS)
    onboard = parser.add_mutually_exclusive_group()
    onboard.add_argument(
        "--campaign", action="store_true", help="Resume Career or open the GP1 founding charter"
    )
    for mode, help_text in (
        ("adelaide-v10", "Watch the trained V10 lap Adelaide 1995"),
        ("adelaide-1989", "Watch the six-speed 1989 V10 at Adelaide"),
        ("adelaide-sprint", "Watch two DF-89s race for two laps at Adelaide"),
        ("adelaide-grid", "Watch 26 DF-89s race for three laps at Adelaide"),
    ):
        onboard.add_argument("--" + mode, dest="onboard", action="store_const", const=mode, help=help_text)
    parser.add_argument(
        "--software", action="store_true", help="Disable OpenGL and use software graphics"
    )
    parser.add_argument(
        "--wet-3d", action="store_true", help="Start a three-lap 1968 Grand Prix in steady rain"
    )
    parser.add_argument(
        "--race-3d",
        "--goldstone-3d",
        action="store_true",
        help="Start a dry three-lap 3D race (default Goldstone)",
    )
    args = parser.parse_args(argv)
    args.race_3d |= args.wet_3d
    if args.campaign and (args.race_3d or args.circuit):
        parser.error("Use --campaign without a standalone race or circuit.")
    if args.software:
        os.environ["DOWNFORCE_SOFTWARE"] = "1"
    if args.smoke_test:
        os.environ.update(SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    pg.mixer.pre_init(44100, -16, 2, 512)
    pg.init()
    stream = None
    try:
        pg.display.set_caption(f"DOWNFORCE    /    GP1    /    1967 - 1999    ·    v{__version__}")
        pg.display.set_icon(icon())
        sw, sh = pg.display.get_desktop_sizes()[0]
        scale = min(1.0, (sw - 40) / W, (sh - 105) / H)
        size = (W, H) if args.smoke_test else (int(W * scale), int(H * scale))
        app = App(pg.display.set_mode(size, pg.RESIZABLE), args.smoke_test or data_dir())
        if app.motor.output:
            from .audio_stream import LiveAudio

            app.motor = stream = LiveAudio(app.motor)
        if args.campaign and args.smoke_test:
            output = args.smoke_test
            output.mkdir(exist_ok=True, parents=True)

            def capture(name):
                app.draw()
                pg.image.save(app.canvas, output / (name + ".png"))

            with tempfile.TemporaryDirectory() as home:
                _check_campaign(app, Path(home), capture)
            (output / "result.txt").write_text("PASS\n", encoding="utf8")
            return
        if args.campaign:
            _open_campaign(app)
        elif args.onboard:
            app._load(ASSETS / "Adelaide_1995.json")
            app.action(args.onboard)
        elif args.circuit:
            try:
                if args.race_3d and not args.circuit.lower().endswith((".png", ".json")):
                    name = args.circuit.replace(" ", "_").lower()
                    path = next((p for p in app.tracks if p.stem.lower() == name), None)
                    if path is None:
                        raise ValueError("Unknown circuit. Press A to choose from the circuit guide.")
                    app._load(path)
                else:
                    app.import_circuit(args.circuit)
                    if args.race_3d and not app.editor.manual:
                        app._confirm()
            except (OSError, pg.error, ValueError) as exc:
                if args.smoke_test:
                    raise
                app.report(str(exc))
        if args.smoke_test:
            if args.onboard:
                args.smoke_test.mkdir(parents=True, exist_ok=True)
                if args.onboard == "adelaide-grid":
                    check_adelaide_grid(app, args.smoke_test)
                    return
                sprint = args.onboard == "adelaide-sprint"
                if not isinstance(app.session, AdelaideSprint if sprint else AdelaideSession):
                    raise RuntimeError(app.notice)
                for _ in range(2400):
                    app.session.tick(0.1, 0, 0, 0)
                    if app.session.finished or (not sprint and app.session.timer.laps == 2):
                        break
                if app.session.timer.laps != 2 or app.session.timer.invalid:
                    raise RuntimeError("V10 failed to finish two laps")
                if sprint:
                    if not app.session.finished or app.session.race.timers[1].invalid:
                        raise RuntimeError("Both DF-89s must finish the sprint")
                    app.state = "result"
                app.draw()
                image = {
                    "adelaide-v10": "Adelaide V10.png",
                    "adelaide-1989": "Adelaide 1989 V10.png",
                    "adelaide-sprint": "Adelaide sprint.png",
                }[args.onboard]
                pg.image.save(app.canvas, args.smoke_test / image)
            elif args.race_3d:
                check_circuit(app, args.smoke_test, args.wet_3d)
            else:
                self_test(app, args.smoke_test)
            return
        if args.race_3d and app.state == "garage" and not app.ttl:
            app.action("wet-3d" if args.wet_3d else "race-3d")
        clock = pg.time.Clock()
        previous = time.perf_counter()
        while app.running:
            for e in pg.event.get():
                app.event(e)
            if not app.running:
                break
            now = time.perf_counter()
            dt = 0.0 if app.dirty_clock else min(0.20, now - previous)
            previous = now
            app.dirty_clock = False
            app.mouse = app.to_logical(pg.mouse.get_pos())
            app.update(dt, pg.key.get_pressed())
            app.draw()
            app.present()
            live = app.state == "gp" and app.desk.phase in ("live", "timed") and not app.desk.paused
            clock.tick(60 if app.state in ("drive", "dyno") or live else 30)
    finally:
        if stream is not None:
            stream.close()
        pg.quit()
