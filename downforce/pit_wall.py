"""Grand Prix race director UI and its wall clock. All artwork is local."""

import math
import os
import random
from contextlib import suppress

import pygame as pg

from . import (
    allocation_desk,
    clutch_board,
    combustion_board,
    cooling_board,
    crew_board,
    electrical_board,
    engineer_board,
    fitness_board,
    fuel_board,
    hydraulic_board,
    ignition_board,
    internals_board,
    launch_board,
    lubrication_board,
    mechanics,
    mind_board,
    period_timing_board,
    personnel,
    politics,
    politics_board,
    psychology,
    relations_board,
    steering_board,
    strategists,
    strategy_board,
    structure_board,
    tread_desk,
    tyre_staging,
    wheel_jam,
    wheel_loss,
)
from .acoustics import Listener
from .brake_board import report as brake_report
from .brake_setup import check_pair as check_brakes
from .car_art import classic_disc_glow, draw_car, draw_loose_wheels, draw_wheel_pickups
from .circuit_data import circuit_inputs
from .commentary import Commentary
from .crowd_data import track_crowd
from .damage import WING_JOBS
from .damage_art import draw_damage, draw_hazards
from .draw import (
    DARK,
    DIM,
    GOLD,
    INK,
    LINE,
    PAPER,
    RED,
    TEAL,
    WHITE,
    H,
    W,
    boost_meter,
    flag,
    font,
    lap_time,
    paper,
    route_image,
    rule,
    text,
)
from .draw import toggle as _control
from .drive import controls
from .engine_pool import EnginePool
from .engine_specs import SHIFT_FRACTION_1989, dashboard_revs, is_1989, race_engines
from .engine_store import EngineStore
from .evolution_board import surface_report
from .failure_audio import retirements
from .garage import button, track_name
from .gear_setup import check_pair as check_gears
from .gp_sheets import (
    FINISH_BUTTONS,
    RACE_DRIVERS,
    SEASON_FINISH,
    damage_report,
    pit_report,
    programme,
    report_buttons,
    results,
    season_buttons,
    show_distance,
    standalone_buttons,
)
from .grand_prix import DISTANCES, ORDERS, PACE, TACTICS, GrandPrix
from .identity import current
from .ignition_audio import crash_stops, grid_starts
from .neural import DT
from .pack import grid
from .pit_art import draw_pit
from .pit_data import pit_states
from .radio_data import TeamRadio
from .rain_art import RainArt
from .scene3d import VIEWS, Pose
from .scenery import Camera, change_view
from .stint import MIX, TYRES, WET
from .strategy import suggestions
from .strategy_sheet import StrategySheet, badge
from .sun_board import report as sun_report
from .sunlight import HOURS, RACE_HOUR, Climate
from .terrain import profile
from .weather import MODES, Weather, make_forecast, tyre_water
from .weather_board import road_overlay, station, strip
from .weekend import SESSION_PHASES, Weekend
from .wheel_data import conditions, rain_at_listener

VIEW = pg.Rect(352, 76, 914, 434)
CAMERAS = {**dict(enumerate(VIEWS)), 4: "TRACKSIDE", 3: "COCKPIT", 5: "HELICOPTER"}
SPEEDS = (1, 2, 4, 8, 16)
REPORTS = {"forecast": station, "surface": surface_report, "climate": sun_report, "brakes": brake_report,
           "clutch": clutch_board.report}
ENGINE_PANELS = {"flex": structure_board, "strategy-live": strategy_board, "crew": crew_board, "engineers": engineer_board, "politics": politics_board, "relations": relations_board, "mind": mind_board, "fitness": fitness_board, "steering": steering_board, "hydraulic": hydraulic_board, "electrical": electrical_board, "delivery": fuel_board, "thermal": cooling_board, "lubrication": lubrication_board,
                 "internals": internals_board, "combustion": combustion_board, "ignition": ignition_board}
MINT = (130, 234, 184)
MUTED = (186, 202, 183)
DARK_LINE = (65, 86, 83)
WHEEL_WARNING = "YELLOW  /  LOOSE WHEEL"
MARSHAL_WARNING = "YELLOW  /  MARSHALS"
MEDICAL_WARNING = "YELLOW  /  MEDICS"
MENU_BUTTONS = [
    ("menu", (394, 458, 492, 62), "BACK TO PIT WALL", "ESC"),
    ("restart", (394, 537, 240, 48), "RESTART   R"),
    ("garage", (646, 537, 240, 48), "GARAGE   G"),
]
HELP = {
    "strategy-live": "7   Race strategist, windows and rejoin estimates.",
    "crew": "8   Pit crew, service pace and mistakes.",
    "engineers": "9   Race engineers, setup advice and live pace calls.",
    "politics": "Page Down   Set the hierarchy and speak privately to either driver.",
    "relations": "Page Up   Check team trust, rivalries and agreements to return a place.",
    "mind": "Insert   Read both drivers and give individual coaching instructions.",
    "fitness": "End   Check both drivers, adjust pace and manage drinks.",
    "steering": "Home   Select steering ratios and assistance or review rack and servo service.",
    "hydraulic": "F11   Compare circuit pressures, locate leaks and book hydraulic service.",
    "electrical": "F10   Monitor battery charge and generation. Conserve power or book repairs.",
    "delivery": "F1   Check fuel pressure and pickup, switch pumps or book fuel pump service.",
    "ignition": "F12   Inspect cylinders, replace spark plugs or repair ignition faults.",
    "combustion": "F9   Adjust fuel and ignition for each car. Compare combustion efficiency and knock.",
    "internals": "F8   Inspect engine parts, switch power modes and order individual repairs.",
    "stock": "Choose an engine, check remaining life or book workshop time.",
    "lubrication": "F7   Check oil pressure, reduce revs or arrange oil, pump and bearing service.",
    "thermal": "F6   Compare coolant, oil, airflow and engine power for both cars.",
    "clutch": "F4   Compare clutch temperatures and wear, then set bite and shift style for each driver.",
    "brakes": "F2   Pause to compare brake temperatures, fade and wear at all four wheels on both cars.",
    "climate": "K   Check sunlight, shade, local temperatures and the road beneath each tyre.",
    "surface": "G   Inspect rubber, marbles, grip changes and pickup on each tyre.",
    "forecast": "T   Inspect the rain forecast, standing water and tyre advice.",
    "angle": "V   Change the 3D camera. C rotates the view. Mouse wheel adjusts zoom.",
    "expand": "Z   Show the race on the whole screen. Press again for the pit wall.",
    "classic": "X   Switch between 3D and the original software view.",
    "Save": "Back off to cool the engine faster.",
    "Normal": "Run at a sustainable pace.",
    "Push": "Attack while the engine stays below 110 C. Above that, the driver must cool it.",
    "Race": "Race freely, including against your teammate.",
    "Defend": "Protect the inside on the approach to corners when a rival closes.",
    "Hold": "Keep racing rivals, but avoid passing your teammate.",
    "Let by": "Ease off for a nearby teammate. Hold station once the swap is complete.",
    "alerts": "Pause on weather changes, car warnings, contact, invalid laps or retirement.",
    "radio": "R   Listen to both team cars, 07 only, 08 only or switch the radio off.",
    "commentary": "J   Show or hide race commentary captions.",
    "position": "I   Ask the engineer for the tuned car's position. On TEAM, follow 07 or 08.",
    "tower": "Follow this car. Tab switches to the circuit map.",
    "map": "Switch between the full circuit and following the selected car.",
    "events": "Pause to read recent team instructions, position changes, fastest laps and incidents.",
    "Lean": "Save fuel and cool the engine. Limits turbo boost to 65% of target.",
    "Standard": "Use the standard mixture for the current pace.",
    "Rich": "Extra power costs more fuel and raises engine temperature.",
}
Vec = pg.Vector2
# Keep the spacing of candidate positions roughly constant as a group of
# markers spreads around a corner or a caption. Search near the car first.
_MARKER_OFFSETS = (Vec(),) + tuple(
    Vec(0, -radius).rotate(360 * i / count)
    for radius in (29, 43, 57, 74, 94, 116, 142, 170, 200)
    for count in (8 * max(1, round(radius / 28)),)
    for i in range(count)
)


def _marker_position(origin, width, height, blocked, occupied):
    centre = Vec(max(17, min(width - 17, origin.x)), max(17, min(height - 17, origin.y)))
    for offset in _MARKER_OFFSETS:
        p = centre + offset
        if not (17 <= p.x <= width - 17 and 17 <= p.y <= height - 17):
            continue
        if any(rect.collidepoint(p) for rect in blocked):
            continue
        if all(p.distance_squared_to(q) >= 28**2 for q in occupied):
            return p
    return centre


class PitWall:
    def __init__(
        self,
        practice,
        laps=10,
        seed=None,
        mode="showers",
        reliability="normal",
        *,
        season=None,
        exhibition=None,
        team_engine=None,
        era=None,
        ground=None,
        suspension=None,
        brake_setup=None,
        gear_setup=None,
    ):
        if season is not None:
            options = season.race_options()
            era = options.get("era", era)
            ground = options.get("ground", ground)
            suspension = options.get("suspension", suspension)
            brake_setup = options.get("brake_setup")
            gear_setup = options.get("gear_setup")
        check_gears(gear_setup, era.year if era else 1967)
        self.gear_setup = gear_setup
        check_brakes(brake_setup)
        self.brake_setup = brake_setup
        self.suspension = suspension
        self.ground = ground
        self.era = era
        self.team_engine = era.engines[0] if era else team_engine
        self.season = season
        self.exhibition = exhibition
        self.preview = self.expanded = self.classic = False
        self.view_error = ""
        # Following a GP1 entry keeps the overhead perspective of the map.
        self.view_mode = 2 if season is not None and options.get("world_setup") is not None else 0
        self.render3d = None
        self.round_no = len(season.records) + 1 if season else None
        self.reliability = reliability
        self.practice = practice
        self.track = practice.road.track
        grid(self.track)
        self.name = track_name(self.track.path).upper()
        self.phase = "entry"
        self.waiting = False
        self.laps = laps
        self.editor = None
        self.store = None
        self.gp = None
        self.race_driver = None
        self.cooling_setup = None
        self.oil_setup = None
        self.fuel_setup = None
        self.electrical_setup = None
        self.hydraulic_setup = None
        self.steering_setup = None
        self.fitness_setup = None
        self.rivalry_test = self.politics_test = False
        self.politics = politics.for_round(season)
        self.engineer_test = self.crew_test = self.strategy_test = False
        self.crew = mechanics.Crew.read(season.mechanics.record()) if season else mechanics.build(1967)
        self.crew_tyre_feedback = ""
        self.notes = [None, None]
        self.notes_wet = False
        self.personnel = (season.staff if season else personnel.Staff(1967)).crew()
        self.relationship_setup = season.relationship_setup if season else None
        self.mind_setup = psychology.for_round(season) if season and not season.checkpoint else None
        self.stint_test = False
        self.launch_plans = None
        self.formation = False
        self.seed = random.randrange(2**32) if seed is None else seed
        self.strategist = season.strategist if season else strategists.build(self.seed)
        self.start_hour = RACE_HOUR
        self._forecast(mode)
        self.engines = season.engine_allocation() if season else EnginePool()
        self.weekend = Weekend(self)
        self.entry_sheet()
        self.cam = None
        self.menu = self.paused = False
        self.rate = 1
        self.focus = 0
        self.tyre_page = "heat"
        self.tread = None
        self.help = ""
        self.overview = False
        self.alerts = False
        self.radio = TeamRadio()
        self.final_reply = None
        year = era.year if era else exhibition[0] if exhibition else 1967
        self.commentary = Commentary(season, year=year)

    def entry_sheet(self):
        self.phase = "entry"
        self.sheet = programme(
            self.track, self.seed, self.weekend.grid, self.weekend.best, self.season, self.era, self.ground, self.suspension
        )
        self._entry_climate()

    def _entry_climate(self):
        reading = Climate(Weather(self.track, self.forecast), self.start_hour)
        pg.draw.rect(self.sheet, PAPER, (1032, 263, 197, 49))
        for y, label, value in ((275, "AIR", reading.ambient), (297, "TRACK", reading.road)):
            text(self.sheet, label, 1041, y, 15, "code", DIM, spacing=1)
            text(self.sheet, f"{value:.1f}°C", 1216, y, 17, "code", TEAL, "right")

    def climate_preview(self, qualifying, weather):
        seed = self.seed if qualifying else self.seed ^ (0x7000 + self.weekend.attempt)
        laps = 3 if qualifying else self.weekend.laps
        forecast = make_forecast(weather, seed, laps + 1, self.practice)
        return Climate(Weather(self.track, forecast), 13 if qualifying else 9)

    def _forecast(self, mode):
        self.forecast = make_forecast(mode, self.seed, self.laps, self.practice)
        self.plans = suggestions(
            self.laps, self.forecast, getattr(self.team_engine, "turbo", None), getattr(self, "era", None)
        )
        self.mixes = [1, 1]

    def race_options(self):
        options = self.season.race_options() if self.season else {}
        if "training" in options:
            from .race_learning import results

            last = self.weekend.run
            if last is not None and last.training is not None:
                options["training"] = results(last)
            elif self.season.checkpoint and "training" in self.season.checkpoint:
                options["training"] = self.season.checkpoint["training"]
        options["personnel_setup"] = self.personnel.record()
        if self.suspension is not None:
            options["suspension"] = self.suspension
        if self.mind_setup is not None:
            options["mind_setup"] = self.mind_setup
        if self.fitness_setup is not None:
            options["fitness_setup"] = self.fitness_setup
        if self.steering_setup is not None:
            options["steering_setup"] = self.steering_setup
        if self.hydraulic_setup is not None:
            options["hydraulic_setup"] = self.hydraulic_setup
        if self.electrical_setup is not None:
            options["electrical_setup"] = self.electrical_setup
        if self.fuel_setup is not None:
            options["fuel_setup"] = self.fuel_setup
        if self.oil_setup is not None:
            options["oil_setup"] = self.oil_setup
        if self.cooling_setup is not None:
            options["cooling_setup"] = self.cooling_setup
        if self.gear_setup is not None:
            options["gear_setup"] = self.gear_setup
        if self.brake_setup is not None:
            options["brake_setup"] = self.brake_setup
        if self.exhibition:
            options["wings"] = self.exhibition[1]
        if self.ground is not None:
            options["ground"] = self.ground
        if self.era:
            options["era"] = self.era
        elif self.team_engine is not None:
            options["team_engine"] = self.team_engine
        return options

    def start(self):
        self._pending_breakdowns = ()
        self.waiting = False
        if self.practice.error:
            raise ValueError(self.practice.error)
        self.gp = GrandPrix(
            self.practice,
            self.laps,
            self.seed,
            self.plans,
            self.mixes,
            self.forecast,
            self.reliability,
            order=self.weekend.grid.order if self.weekend.grid else None,
            relationship_setup=self.relationship_setup,
            politics_setup=self.politics.to_dict(),
            mechanics_setup=self.crew.record(),
            strategist_setup=self.strategist.record(),
            learned=self.weekend.learned,
            allocation=self.weekend.allocation,
            surface=self.weekend.surface,
            start_hour=self.start_hour,
            launch_plans=self.launch_plans,
            formation=self.formation,
            engines=self.engines,
            human=self.race_driver if self.season is None else None,
            **self.race_options(),
        )
        self.rain_art = RainArt(self.track) if self.gp.weather.enabled else None
        self.focus = self.gp.human if self.gp.driving else next(i for i in self.gp.start if i in (0, 1))
        self.gp.auto_pause = self.alerts
        self.paused = self.menu = False
        self.accum = 0.0
        self.rate = 1
        self.prepare_camera(self.gp.driving)
        if self.gp.period_timing:
            self.overview = True
        self.phase = "live"
        self.tread = None
        self.commentary.clear()
        self.expanded = False

    @property
    def supports_3d(self):
        return self.phase in ("timed", "live")

    @property
    def timing_equipment(self):
        timing = getattr(self.gp, "period_timing", None) if self.phase == "live" else None
        return timing.equipment if timing else None

    @property
    def team_radio_available(self):
        equipment = self.timing_equipment
        return self.supports_3d and (equipment is None or equipment.radio)

    @property
    def live_telemetry(self):
        equipment = self.timing_equipment
        return equipment is None or equipment.telemetry

    def _race_order(self):
        gp = self.gp
        equipment = self.timing_equipment
        return gp.period_timing.order(gp.race) if equipment and equipment.paper else gp.race.order

    @property
    def pedal_camera_available(self):
        if (
            not self.supports_3d
            or not self.render3d
            or self.view_mode != 3
            or self.classic
            or self.view_error
            or self.overview
            or self.menu
            or self.tread is not None
        ):
            return False
        run, focus = self.tyre_run, self.focus
        car = run.cars[focus]
        if not (is_1989(car.engine_spec) or getattr(car.wing, "year", None) == 1989):
            return False
        if self.phase == "timed":
            return focus in run.active
        return focus in run.race.active and not run.pits.crew_view(focus)

    def enable_3d(self):
        if not self.supports_3d:
            return False
        if os.getenv("DOWNFORCE_SOFTWARE") == "1":
            self.view_error = "Software mode selected"
            return False
        if self.render3d is None:
            try:
                from .renderer3d import CircuitRenderer

                self.render3d = CircuitRenderer(self.track)
            except Exception as exc:  # noqa: BLE001 - context errors vary by platform
                self._fallback(exc)
                return False
        self.view_error = ""
        self.classic = False
        if self.cam:
            self.cam.up = True
        return True

    def disable_3d(self):
        self.expanded = False
        if self.render3d:
            renderer, self.render3d = self.render3d, None
            with suppress(Exception):
                renderer.close()

    def _fallback(self, exc):
        self.disable_3d()
        detail = str(exc).split("\n")[0][:48] or "Renderer stopped"
        self.view_error = "3D unavailable. Software view   /   " + detail

    @property
    def wide_view(self):
        return (
            self.expanded
            and not self.menu
            and not self.overview
            and self.supports_3d
            and not self._pit_camera()
        )

    def _watch_tyre_staging(self, stages):
        gp = self.gp
        return (any(stage.car == self.focus and stage.phase != "ready" for stage in stages)
                and gp.pits.visits[self.focus] is None and not (gp.driving and self.focus == gp.human))

    def _pit_camera(self):
        if self.phase != "live" or self.overview:
            return False
        gp = self.gp
        return (gp.pits.crew_view(self.focus) is not None
                or self._watch_tyre_staging(tyre_staging.readings(gp.pits, self.focus // 2, gp.race.elapsed)))

    def _view_buttons(self):
        if self.tread is not None:
            return tread_desk.tabs(VIEW, self.condition, self.pressure)
        if not self.supports_3d:
            return []
        if self._pit_camera():
            # Keep the crew and the service strip visible. Systems remain on their hotkeys.
            return [("crew", (VIEW.right - 161, VIEW.y + 12, 145, 33), "PIT CREW  8")]
        # Leave the start lights and the minimap clear in either camera size.
        x, top = (941, 58) if self.wide_view else (VIEW.x + 576, VIEW.y + 12)
        if self.overview and self.timing_equipment is not None:
            x = VIEW.right - 155
        panels = [("brakes", "BRAKES   F2"), ("clutch", "CLUTCH   F4")]
        if self.phase == "live":
            panels.append(("starts", "START   F5"))
        panels.extend((
            ("thermal", "COOLING   F6"), ("lubrication", "OIL   F7"),
            ("internals", "ENGINE   F8"), ("combustion", "SPARK   F9"),
            ("ignition", "IGNITION F12"), ("delivery", "FUEL   F1"),
            ("electrical", "POWER  F10"), ("hydraulic", "HYD.   F11"),
            ("steering", "STEER HOME"),
            ("fitness", "DRIVER   END"),
            ("mind", "MIND   INS"),
            ("relations", "TEAM   PGUP"),
            ("engineers", "ENGINEERS 9"),
            ("crew", "PIT CREW  8"),
            ("strategy-live", "STRATEGY  7"),
        ))
        items = [(cmd, (x, top + (41 * n) // 2, 145, 20), label) for n, (cmd, label) in enumerate(panels)]
        if self.overview:
            return items
        x, y = (14, H - 47) if self.wide_view else (VIEW.x + 11, VIEW.bottom - 44)
        if not self.render3d or self.classic:
            if self.view_error:
                return items
            return items + [("classic", (x, y, 160, 33), "3D VIEW   X")]
        return items + [
            ("angle", (x, y, 175, 33), CAMERAS[self.view_mode] + "   V"),
            ("expand", (x + 180, y, 119, 33), "PIT WALL  Z" if self.wide_view else "EXPAND  Z"),
            ("classic", (x + 304, y, 74, 33), "2D  X"),
        ]

    def _radio_buttons(self):
        if not self.supports_3d or self.menu or self.tread is not None:
            return []
        x, y = (0, 0) if self.wide_view else VIEW.topleft
        y += 58
        items = []
        if self.team_radio_available:
            items.append(("radio", (x + 11, y, 177, 32), f"RADIO  {self.radio.label}   R"))
            if self.radio.channel != -1:
                items.append(("position", (x + 194, y, 113, 32), "POSITION  I"))
        if self.live_telemetry and structure_board.available(self):
            flex = self.tyre_run.cars[self.focus].flex if not self.overview else None
            label = f"FLEX {flex.twist:+.2f}°  BACKSPACE" if flex else "CHASSIS   BACKSPACE"
            items.append(("flex", (x + 313, y, 225, 32), label))
        if self.phase == "live":
            box = (x + 745, y, 190, 32) if self.wide_view else (x + 194, y - 46, 161, 32)
            items.insert(0, ("commentary", box, f"COMMENTARY {self.commentary.mode} J"))
        return items

    def _radio_strip(self, dst, mouse, muted):
        items = self._radio_buttons()
        if not items:
            return False
        call = self.radio.active if self.team_radio_available and not muted and not self.paused else None
        hovering = False
        for cmd, bounds, label in items:
            rect = pg.Rect(bounds)
            over = rect.collidepoint(mouse)
            hovering |= over
            pg.draw.rect(dst, TEAL if over else DARK, rect)
            pg.draw.rect(dst, GOLD if over else DARK_LINE, rect, 1)
            if cmd == "radio":
                colour = RED if muted or self.radio.channel == -1 else MINT if call else GOLD
                pg.draw.circle(dst, colour, (rect.x + 14, rect.centery), 4)
                text(dst, label, rect.x + 26, rect.centery, 15, "code", WHITE)
            else:
                text(dst, label, *rect.center, 15, "code", WHITE, "center")
        if self.phase == "live" and self.commentary.active and not self.paused:
            self._caption(dst)
        if call:
            # Keep the transmission buttons and launch timer clear in both views.
            box = pg.Rect(11 if self.wide_view else VIEW.x + 11, rect.bottom + 6, 422, rect.h)
            pg.draw.rect(dst, DARK, box)
            colour = GOLD if call.priority >= 4 else MINT
            number = f"{call.number:02}" if call.number else "ALL"
            speaker = call.engineer.name.split()[-1] if call.engineer else call.speaker
            tag = f"{number} {speaker.upper()}"
            text(dst, tag, box.x + 10, box.centery, 15, "code", colour, max_w=114)
            rule(dst, box.x + 126, box.y + 6, box.x + 126, box.y + 25, DARK_LINE)
            text(dst, call.text, box.x + 136, box.centery, 16, "code", WHITE, max_w=276)
            played = 1 - self.radio.remaining / self.radio.length
            pg.draw.rect(dst, colour, (box.x, box.bottom - 2, round(played * box.w), 2))
        return hovering

    def _caption_box(self):
        if self.wide_view:
            return pg.Rect((W - 884) // 2, H - 112, 884, 40)
        # Keep the crew, engineer and strategy controls clear. The reports
        # move to the right edge when the campaign map replaces the mini-map.
        room = VIEW.w - 177 if self.overview and self.timing_equipment else 554
        return pg.Rect(VIEW.left + 11, VIEW.bottom - 94, room, 43)

    def _caption(self, dst):
        line = self.commentary.active
        box = self._caption_box()
        colour = GOLD if line.presenter == self.commentary.lead else MINT
        pg.draw.rect(dst, DARK, box)
        pg.draw.rect(dst, colour, (box.x, box.y, 4, box.h))
        text(dst, line.presenter.name.upper(), box.x + 13, box.centery, 16, "code", colour, max_w=103)
        rule(dst, box.x + 125, box.y + 8, box.x + 125, box.bottom - 8, DARK_LINE)
        x, width = box.x + 137, box.w - 148
        words = line.text
        if font("strong", 18).size(words)[0] > width and " " in words:
            split = min((i for i, char in enumerate(words) if char == " "),
                        key=lambda i: abs(2 * i - len(words)))
            text(dst, words[:split], x, box.centery - 9, 17, "strong", WHITE, max_w=width)
            text(dst, words[split+1:], x, box.centery + 9, 17, "strong", WHITE, max_w=width)
        else:
            text(dst, words, x, box.centery, 18, "strong", WHITE, max_w=width)

    def prepare_camera(self, manual=False):
        if self.cam is None:
            self.cam = Camera(self.track, VIEW.size, grid(self.track))
            self.screen = pg.Surface(VIEW.size)
            self.mini, self.origin, self.scale = route_image(
                self.track, (0, 0, 160, 98), DARK, WHITE, GOLD, False, 3
            )
            self.relief = profile(self.track)
            if self.relief is not None:
                scale = 23 / max(1, float(self.relief.max() - self.relief.min()))
                self.relief = ((self.relief.max() - self.relief) * scale).round().astype(int).tolist()
        self.overview = False
        self.cam.map_cache = None
        self.cam.trails.restart()
        self.cam.up = manual or (self.render3d is not None and not self.classic)
        self.cam.zoom = 11 if manual else 19
        if manual:
            self.view_mode = 1

    @property
    def condition(self):
        return self.tyre_page == "condition"

    @property
    def pressure(self):
        return self.tyre_page == "pressure"

    @property
    def tyre_run(self):
        if self.phase in ("live", "result"):
            return self.gp
        if self.phase in ("times", "timed"):
            return self.weekend.run
        return None

    @property
    def tyre_report(self):
        if self.phase == "result":
            return self.gp is not None
        # Restored qualifying grids from older saves can contain times only.
        return self.phase == "times" and any(s.age for s in self.weekend.run.stints[:2])

    def buttons(self):
        if self.menu == "officials":
            from .paddock.officials import panel

            return panel(self).items
        if self.store:
            return self.store.buttons()
        if not self.menu and not self.editor and self.tyre_report:
            if self.tread is not None:
                return tread_desk.tabs(tread_desk.REPORT, self.condition, self.pressure)
            controls = self._buttons() + [("tread-open", (783, 30, 107, 38), "TYRES Y")]
            x = 418 if self.phase == "result" else 488
            controls.append(("internals", (x, 30, 98, 38), "ENGINE F8"))
            controls.append(("lubrication", (x + 104, 30, 70, 38), "OIL F7"))
            controls.append(("thermal", (x + 180, 30, 98, 38), "COOLING F6"))
            if self.phase == "result":
                controls.append(("starts", (702, 30, 75, 38), "START F5"))
                controls.append(("store", (52, 658, 201, 32), "TYRE STORE   I"))
                controls.append(("stock", (261, 658, 201, 32), "ENGINES   E"))
            return controls
        items = self._buttons()
        if self.supports_3d and not self.menu and not self.editor and not self.wide_view:
            if self.tread is None:
                y = VIEW.y + 12 if self._pit_camera() else VIEW.bottom - 44
                items.extend((
                    ("tread-open", (VIEW.x + 396, y, 99, 33), "TYRES   Y"),
                    ("tread-condition", (VIEW.x + 500, y, 135, 33), "CONDITION  U"),
                    ("tread-pressure", (VIEW.x + 640, y, 79, 33), "PSI  O"),
                ))
            for i in range(2):
                if self.phase == "live" and i not in self.gp.race.active:
                    continue
                x = 22 + i * 632
                area = (x, 582, 149, 44) if self.phase == "live" else (x, 561, 333, 48)
                items.append((f"rubber-{i}", area, ""))
        return items

    def _buttons(self):
        if self.menu in ENGINE_PANELS:
            items = ENGINE_PANELS[self.menu].buttons(self)
            if self.menu == "flex":
                return items
            if self.menu == "mind":
                items.append(("relations", (767, 701, 214, 37), "TEAM   PGUP"))
            if self.menu == "relations":
                items.append(("politics", (656, 701, 178, 37), "POLITICS  PGDN"))
            if self.menu in ("mind", "fitness", "relations", "politics", "engineers", "crew", "strategy-live"):
                return items
            items.append((self.menu + "-close", (990, 701, 233, 37), "BACK   ESC"))
            if self.menu in ("delivery", "electrical", "hydraulic", "steering"):
                other, label = ("delivery", "FUEL   F1") if self.menu == "electrical" else ("combustion", "FUEL & TIMING   F9")
                if self.menu == "hydraulic":
                    other, label = "electrical", "POWER   F10"
                elif self.menu == "steering":
                    other, label = "hydraulic", "HYDRAULICS   F11"
                items.extend([
                    (other, (51, 701, 231, 37), label),
                    ("ignition", (295, 701, 217, 37), "IGNITION   F12"),
                ])
                if self.phase == "live":
                    for i in range(2):
                        if i in self.gp.race.active and not self.gp.pits.visits[i]:
                            items.append((f"health-{i}", (533 + 229 * i, 701, 217, 37), f"0{7+i} WORKSHOP"))
                return items
            if self.menu == "thermal":
                items.append(("lubrication", (51, 701, 186, 37), "OIL   F7"))
            else:
                items.append(("thermal", (51, 701, 186, 37), "COOLING   F6"))
            if self.tyre_run:
                if self.menu == "internals":
                    items.append(("lubrication", (249, 701, 186, 37), "OIL   F7"))
                else:
                    items.append(("internals", (249, 701, 186, 37), "ENGINE   F8"))
            if self.menu != "combustion":
                items.append(("combustion", (447, 701, 135, 37), "SPARK   F9"))
            else:
                items.append(("ignition", (447, 701, 135, 37), "IGNITION F12"))
            if self.phase in ("times", "result"):
                items.append(("stock", (592, 701, 387, 37), "ENGINE INVENTORY   E"))
            if self.phase == "live":
                task = "engine-work" if self.menu == "internals" else "health"
                for i in range(2):
                    if i in self.gp.race.active and not self.gp.pits.visits[i]:
                        items.append((f"{task}-{i}", (592 + 199 * i, 701, 188, 37), f"0{7 + i} WORKSHOP"))
            return items
        if self.menu == "starts":
            label = "BACK TO GRID" if self.phase == "entry" else "RESULT" if self.phase == "result" else "PIT WALL"
            return launch_board.buttons(self) + [("start-close", (956, 701, 270, 37), label + "   ESC")]
        if self.menu in REPORTS:
            buttons = [("menu", (993, 701, 232, 37), "PIT WALL   ESC")]
            if self.menu == "clutch":
                buttons += clutch_board.buttons(self.tyre_run)
                buttons.append(("brakes", (510, 701, 158, 37), "BRAKES   F2"))
            if self.phase == "timed":
                return buttons
            if self.menu == "forecast":
                buttons.append(("climate", (329, 701, 167, 37), "HEAT   K"))
            other = ("surface", "TRACK   G") if self.menu == "forecast" else ("forecast", "WEATHER   T")
            if self.menu != "clutch":
                buttons.append((other[0], (510, 701, 158, 37), other[1]))
            for i, key in enumerate(("B", "N")):
                if i in self.gp.race.active and not self.gp.pits.visits[i]:
                    buttons.append(
                        (f"box-{i}", (681 + i * 156, 701, 145, 37), f"0{7 + i} PLAN   {key}")
                    )
            return buttons
        if self.phase in SESSION_PHASES:
            return self.weekend.buttons() + self._radio_buttons()
        if self.editor:
            return self.editor.buttons()
        if self.menu in ("report", "review"):
            return report_buttons(self.gp, self.page, self.menu == "review")
        if self.phase == "entry":
            setup = [
                ("electrical", (757, 31, 76, 37), "POWER F10"),
                ("steering", (837, 31, 86, 37), "STEER HOME"),
                ("fitness", (927, 31, 85, 37), "DRIVER END"),
                ("mind", (791, 87, 71, 34), "MIND INS"),
                ("delivery", (866, 87, 63, 34), "FUEL F1"),
                ("stock", (933, 87, 67, 34), "ENG. F8"),
                ("combustion", (1004, 87, 73, 34), "SPARK F9"),
                ("hydraulic", (1081, 87, 73, 34), "HYD. F11"),
                ("ignition", (1158, 87, 73, 34), "IGN. F12"),
                ("start-hour", (1036, 222, 186, 36), f"RACE {self.start_hour:02}:00   K"),
                ("lubrication", (407, 31, 60, 37), "OIL F7"),
                ("thermal", (471, 31, 65, 37), "COOL F6"),
                ("starts", (540, 31, 69, 37), "START F5"),
            ]
            if not self.weekend.grid and not (self.season and self.season.suspension_locked):
                setup.append(("suspension", (355, 105, 185, 45), "SUSPENSION  S"))
                setup.append(("brake-setup", (613, 31, 71, 37), "BRAKE F2"))
                setup.append(("gear-setup", (688, 31, 65, 37), "GEAR F3"))
            if self.season:
                items = season_buttons(bool(self.weekend.grid)) + setup
                if (not self.weekend.grid and self.season.register and
                        self.season.register.filed.kind == "Guest"):
                    items.append(("nominations", (469, 705, 275, 36), "NOMINATE TWO CARS    N"))
                if (
                    not self.weekend.grid
                    and self.season.grid_options.get("wings")
                    and self.season.grid_options["wings"][0].stage
                ):
                    items.append(("aero", (552, 105, 193, 45), "WING SETUP  W"))
                return items
            return standalone_buttons(bool(self.weekend.grid), self.race_driver) + setup
        if self.phase == "result":
            if self.season and self.season.complete:
                return SEASON_FINISH[:-1] + [("honours", SEASON_FINISH[-1][1], "HONOURS", "ENTER")]
            return SEASON_FINISH if self.season else FINISH_BUTTONS
        if self.menu == "log":
            buttons = [("menu", (686, 598, 290, 51), "CLOSE LOG", "ESC")]
            if self.page > 0:
                buttons.append(("newer", (305, 598, 153, 51), "NEWER"))
            if len(self.gp.board) > (self.page + 1) * 12:
                buttons.append(("older", (469, 598, 153, 51), "OLDER"))
            return buttons
        if self.menu:
            if self.season:
                save_exit = ("garage", (646, 537, 240, 48), "SAVE & EXIT   G")
                if getattr(self.season, "ironman", False):
                    save = ("save-now", (394, 537, 240, 48), "SAVE   CTRL S")
                    return [MENU_BUTTONS[0], save, save_exit]
                return [*MENU_BUTTONS[:2], save_exit]
            return MENU_BUTTONS
        gp = self.gp
        if self.wide_view:
            return self._view_buttons() + self._radio_buttons() + [
                ("freeze", (W - 126, H - 47, 112, 33), "RESUME" if self.paused else "PAUSE")
            ]
        buttons = [
            ("freeze", (713, 13, 98, 37), "RESUME" if self.paused else "PAUSE"),
            ("map", (1094, 13, 82, 37), "FOLLOW" if self.overview else "MAP"),
            ("menu", (1185, 13, 81, 37), "MENU"),
            ("forecast", (875, 719, 72, 39), "SKY T"),
            ("surface", (952, 719, 81, 39), "GRIP G"),
            ("climate", (1038, 719, 81, 39), "HEAT K"),
            ("events", (207, 351, 122, 32), "LOG   L"),
            (
                "alerts",
                (1126, 719, 140, 39),
                "AUTO PAUSE " + ("ON" if self.alerts else "OFF"),
            ),
        ]
        if getattr(gp, "control", None):
            label = self._wheel_warning(gp) if self._wheel_yellow(gp) else f"{gp.control.flag(gp)}  /  CTRL  DEL"
            buttons.append(("officials", (14, 12, 199, 38), label))
        if not gp.driving:
            for j, speed in enumerate(SPEEDS):
                buttons.append((f"rate-{speed}", (820 + j * 53, 13, 49, 37), f"{speed}x"))
        buttons.extend(self._view_buttons())
        buttons.extend(self._radio_buttons())
        for pos, i in enumerate(self._race_order()):
            if not gp.driving and i in gp.race.active:
                buttons.append((f"watch-{i}", (14, 111 + pos * 39, 326, 39), ""))
        for i in range(2):
            if i not in gp.race.active:
                continue
            x = 14 + i * 632
            if not gp.driving:
                buttons.append((f"watch-{i}", (x, 519, 620, 38), ""))
            visit = gp.pits.visits[i]
            if visit:
                if not gp.driving:
                    buttons.append((f"watch-{i}", (x + 445, 584, 162, 37), ""))
            else:
                if self.reliability != "off":
                    buttons.append((f"health-{i}", (x + 162, 584, 82, 37), ""))
                next_stop = gp.pits.plans[i]
                label = f"PIT LAP {next_stop[0].lap}" if next_stop else "PIT PLAN"
                buttons.append((f"box-{i}", (x + 445, 584, 162, 37), label))
            for j, name in enumerate(MIX):
                buttons.append((f"mix-{i}-{j}", (x + 366 + j * 82, 630, 78, 30), name))
            if i == gp.human:
                continue
            for j, name in enumerate(PACE):
                buttons.append((f"pace-{i}-{j}", (x + 64 + j * 83, 630, 79, 30), name))
            for j, name in enumerate(ORDERS):
                if j >= 2 and 1 - i not in gp.race.active:
                    continue
                buttons.append((f"order-{i}-{j}", (x + 81 + j * 133, 667, 129, 30), name))
        return buttons

    def key(self, key):
        if key == pg.K_KP_ENTER:
            key = pg.K_RETURN
        if self.menu == "officials":
            from .paddock.officials import panel

            return panel(self).keys.get(key)
        if self.store:
            return self.store.key(key)
        if key == pg.K_b and self.phase == "live" and not self.menu and not self.editor and self.tread is None:
            if pg.key.get_mods() & pg.KMOD_SHIFT:
                return "black-flag"
            if self.gp.human in self.gp.black_flags:
                return "acknowledge-black-flag"
        if (key == pg.K_DELETE and self.phase == "live" and not self.menu and not self.editor
                and self.tread is None and getattr(self.gp, "control", None)):
            return "officials"
        if self.phase == "briefing" and not self.menu and key in (pg.K_7, pg.K_8):
            return self.weekend.key(key)
        if self._can_stock() and (
            key == pg.K_e or (key == pg.K_F8 and self.phase in ("entry", "briefing") and not self.menu)
        ):
            return "stock"
        if self.menu == "starts":
            return "start-close" if key in (pg.K_F5, pg.K_ESCAPE, pg.K_RETURN) else None
        engine_panel = {pg.K_BACKSPACE: "flex", pg.K_7: "strategy-live", pg.K_8: "crew", pg.K_9: "engineers", pg.K_PAGEDOWN: "politics", pg.K_PAGEUP: "relations", pg.K_INSERT: "mind", pg.K_END: "fitness", pg.K_HOME: "steering", pg.K_F11: "hydraulic", pg.K_F10: "electrical", pg.K_F1: "delivery", pg.K_F6: "thermal", pg.K_F7: "lubrication",
                        pg.K_F8: "internals", pg.K_F9: "combustion", pg.K_F12: "ignition"}.get(key)
        if engine_panel == "flex" and not structure_board.available(self):
            return None
        if engine_panel == "internals" and not self.tyre_run:
            return None
        if self.menu in ENGINE_PANELS:
            if key in (pg.K_ESCAPE, pg.K_RETURN) or engine_panel == self.menu:
                return self.menu + "-close"
            return engine_panel
        if engine_panel and self._can_cool(engine_panel):
            return engine_panel
        if key == pg.K_F5 and self._can_launch():
            return "starts"
        if key == pg.K_i and self._can_open_store():
            return "store"
        if self.supports_3d and not self.menu and key == pg.K_F4:
            return "clutch"
        if self.supports_3d and not self.menu and key == pg.K_F2:
            return "brakes"
        if self.menu in REPORTS:
            command = {
                pg.K_ESCAPE: "menu",
                pg.K_RETURN: "menu",
                pg.K_t: "forecast",
                pg.K_g: "surface",
                pg.K_k: "climate",
                pg.K_F2: "brakes",
                pg.K_F4: "clutch",
                pg.K_b: "box-0",
                pg.K_n: "box-1",
            }.get(key)
            if self.phase == "timed" and command not in ("menu", "brakes", "clutch"):
                return None
            return "menu" if command == self.menu else command
        if not self.menu and not self.editor and (self.supports_3d or self.tyre_report):
            if key == pg.K_u:
                return "tread-condition"
            if key == pg.K_o:
                return "tread-pressure"
            if self.tread is not None:
                if key in (pg.K_ESCAPE, pg.K_y):
                    return "tread-close"
                if key in (pg.K_7, pg.K_8, pg.K_9):
                    return ("tread-0", "tread-1", "tread-compare")[key - pg.K_7]
                if self.tyre_report:
                    return "tread-close" if key == pg.K_RETURN else None
            elif key == pg.K_y:
                return "tread-open"
        if self.team_radio_available and not self.menu and key in (pg.K_r, pg.K_i):
            return "radio" if key == pg.K_r else "position"
        if self.supports_3d and not self.menu and key in (pg.K_v, pg.K_z, pg.K_x, pg.K_F3):
            return {pg.K_v: "angle", pg.K_z: "expand", pg.K_x: "classic", pg.K_F3: "helicopter"}[key]
        if key == pg.K_0 and self.pedal_camera_available:
            return "pedals"
        if self.phase in SESSION_PHASES:
            return self.weekend.key(key)
        if self.editor:
            if key in (pg.K_F11, pg.K_HOME) and self.editor.workshop:
                return "hydraulic-work"
            if key == pg.K_e and self.editor.workshop:
                return "engine-work"
            cmd = self.editor.pressure_key(key)
            if cmd:
                return cmd
            return {
                pg.K_ESCAPE: "discard",
                pg.K_RETURN: "commit",
                pg.K_1: "car-0",
                pg.K_2: "car-1",
                pg.K_h: "repairs",
            }.get(key)
        if self.menu in ("report", "review"):
            return {
                pg.K_h: "close-report",
                pg.K_ESCAPE: "close-report",
                pg.K_RETURN: "close-report",
                pg.K_b: "close-report",
                pg.K_LEFT: "prev-report",
                pg.K_RIGHT: "next-report",
            }.get(key)
        if self.phase == "entry":
            if key == pg.K_k:
                return "start-hour"
            if self.season:
                return {
                    pg.K_ESCAPE: "garage",
                    pg.K_b: "strategy",
                    pg.K_RETURN: "lights" if self.weekend.grid else "practice",
                    pg.K_q: "qual-times" if self.weekend.grid else "qualify",
                    pg.K_f: None if self.weekend.grid else "fast-q",
                    pg.K_n: "nominations" if any(item[0] == "nominations" for item in self.buttons()) else None,
                    pg.K_w: "aero" if any(row[0] == "aero" for row in self.buttons()) else None,
                }.get(key)
            return {
                pg.K_ESCAPE: "garage",
                pg.K_1: "race-driver-team",
                pg.K_2: "race-driver-0",
                pg.K_3: "race-driver-1",
                pg.K_LEFT: "less",
                pg.K_RIGHT: "more",
                pg.K_DOWN: "less",
                pg.K_UP: "more",
                pg.K_RETURN: "lights" if self.weekend.grid else "practice",
                pg.K_q: "qual-times" if self.weekend.grid else "qualify",
                pg.K_r: "lights",
                pg.K_s: None if self.weekend.grid else "shuffle",
                pg.K_b: "strategy",
                pg.K_t: "weather",
            }.get(key)
        if self.phase == "result":
            if self.season:
                return {
                    pg.K_ESCAPE: "calendar",
                    pg.K_a: "calendar",
                    pg.K_c: "teams",
                    pg.K_RETURN: "honours" if self.season.complete else "drivers",
                    pg.K_d: "drivers",
                    pg.K_b: "report",
                    pg.K_h: "review",
                }.get(key)
            return {
                pg.K_ESCAPE: "garage",
                pg.K_g: "garage",
                pg.K_RETURN: "gp",
                pg.K_b: "report",
                pg.K_h: "review",
                pg.K_r: "replan",
            }.get(key)
        if self.menu == "log":
            return {
                pg.K_ESCAPE: "menu",
                pg.K_l: "menu",
                pg.K_RETURN: "menu",
                pg.K_RIGHT: "older",
                pg.K_LEFT: "newer",
            }.get(key)
        if self.menu:
            return {
                pg.K_ESCAPE: "menu",
                pg.K_RETURN: "menu",
                pg.K_g: "garage",
                pg.K_r: None if getattr(self.season, "ironman", False) else "restart",
            }.get(key)
        if key == pg.K_h and self.reliability != "off":
            i = next(
                (
                    i
                    for i in (self.focus, 0, 1)
                    if i < 2 and i in self.gp.race.active and not self.gp.pits.visits[i]
                ),
                None,
            )
            return f"health-{i}" if i is not None else None
        if self.gp.driving:
            if key in (pg.K_q, pg.K_e):
                return "upshift" if key == pg.K_e else "downshift"
        else:
            if pg.K_1 <= key <= pg.K_6:
                return f"watch-{key - pg.K_1}"
            if key in (pg.K_LEFT, pg.K_RIGHT):
                i = SPEEDS.index(self.rate)
                i = max(0, min(len(SPEEDS) - 1, i + (1 if key == pg.K_RIGHT else -1)))
                return f"rate-{SPEEDS[i]}"
            for i, keys in enumerate(((pg.K_q, pg.K_w, pg.K_e), (pg.K_a, pg.K_s, pg.K_d))):
                if key in keys:
                    return f"pace-{i}-{keys.index(key)}"
        return {
            pg.K_ESCAPE: "menu",
            pg.K_l: "events",
            pg.K_j: "commentary",
            pg.K_t: "forecast",
            pg.K_g: "surface",
            pg.K_k: "climate",
            pg.K_SPACE: "freeze",
            pg.K_p: "freeze",
            pg.K_TAB: "map",
            pg.K_c: "rotate",
            pg.K_MINUS: "out",
            pg.K_EQUALS: "in",
            pg.K_PLUS: "in",
            pg.K_KP_PLUS: "in",
            pg.K_KP_MINUS: "out",
            pg.K_f: "alerts",
            pg.K_b: "box-0",
            pg.K_n: "box-1",
        }.get(key)

    def _can_stock(self):
        return (
            self.phase in ("entry", "briefing", "times", "result") and not self.editor
            and not self.store and not self.waiting and self.tread is None
            and (not self.menu or self.menu in ENGINE_PANELS)
        )

    def _can_open_store(self):
        if self.editor:
            return not self.editor.workshop
        return self.phase in ("entry", "briefing") or (self.phase == "result" and not self.menu)

    def _can_cool(self, panel=None):
        inspect = panel in ("flex", "hydraulic", "steering", "fitness", "mind", "relations", "politics", "engineers", "crew") and self.phase == "times" and self.tyre_run is not None
        return (
            (self.phase in ("entry", "briefing", "live", "timed") or inspect or self.tyre_report)
            and not self.menu and not self.editor and not self.store
            and self.tread is None and not self.waiting
        )

    def _can_launch(self):
        return (self.phase in ("entry", "live", "result") and not self.menu and not self.editor
                and not self.store and self.tread is None and not self.waiting)

    def action(self, command):
        gp = self.gp
        if self.phase == "live" and command == "black-flag":
            gp.black_flag(self.focus)
            return
        if self.phase == "live" and command == "acknowledge-black-flag":
            gp.acknowledge_black_flag(gp.human)
            return
        if self.phase == "live" and getattr(gp, "control", None):
            from .paddock import officials

            if self.menu == "officials":
                officials.act(self, command)
                return
            if command == "officials":
                officials.open_notice(self)
                return
        engine_work = False
        if command == "flex" and not structure_board.available(self):
            return
        if command == "ignition":
            self.spark_retire = None
            self.spark_selection = {}
        if command == "stock" and self._can_stock():
            self.menu = False
            self.store = EngineStore(self)
            return
        if command == "internals":
            if not self.tyre_run:
                return
            self.internal_selection = {}
        if command == "crew" and self.menu != "crew":
            self.crew_tyre_feedback = ""
        if self.menu in ENGINE_PANELS:
            if command in ENGINE_PANELS:
                self.menu = command
                self.conditions = ENGINE_PANELS[command].report(self)
                return
            if command == self.menu + "-close":
                self.menu = False
                return
            if self.menu == "internals" and self.phase == "live" and command in ("engine-work-0", "engine-work-1"):
                engine_work = True
                command = f"health-{command[-1]}"
            if self.phase == "live" and command in ("health-0", "health-1"):
                self.menu = False
            else:
                panel = ENGINE_PANELS[self.menu]
                if self.menu in ("mind", "relations", "engineers", "strategy-live") and self.phase == "live":
                    # Establish the baseline even if the player calls before the first frame.
                    self.radio.prepare(gp)
                if panel.action(self, command) and self.menu in ENGINE_PANELS:
                    self.conditions = panel.report(self)
                return
        if command in ENGINE_PANELS:
            if self._can_cool(command):
                self.radio.clear()
                self.menu = command
                self.conditions = ENGINE_PANELS[command].report(self)
            return
        if self.menu == "starts":
            if command == "start-close":
                self.menu = False
            elif command.startswith("grid-") and launch_board.action(self, command):
                self.conditions = launch_board.report(self)
            return
        if command == "starts":
            if self._can_launch():
                self.radio.clear()
                self.menu = "starts"
                self.conditions = launch_board.report(self)
            return
        if self.store:
            if self.store.action(command):
                self.store = None
            return
        if command in ("store", "store-0", "store-1") and self._can_open_store():
            self.waiting = False
            driver = int(command[-1]) if command != "store" else None
            self.store = allocation_desk.TyreStore(self, driver)
            return
        if command.startswith(("tread-", "rubber-")):
            if not self.menu and not self.editor and (self.supports_3d or self.tyre_report):
                if command == "tread-close":
                    self.tread = None
                else:
                    self.expanded = False
                    if self.tread is None:
                        self.tyre_page = "heat"
                    if command in ("tread-open", "tread-condition", "tread-pressure"):
                        page = command.removeprefix("tread-")
                        self.tyre_page = "heat" if page in ("open", self.tyre_page) else page
                        if self.tread is None:
                            self.tread = self.focus if self.focus < 2 and self.supports_3d else 2
                    else:
                        self.tread = 2 if command == "tread-compare" else int(command[-1])
            return
        if command in ("map", "classic", "angle", "expand", "rotate", "in", "out") or command.startswith("watch-"):
            self.tread = None
        if self.editor:
            if command in ("commit", "discard"):
                if command == "commit" and not self.editor.save():
                    return
                self.editor = None
                self.menu = False
            elif not command.startswith("car-") or self.editor.available(int(command[-1])):
                self.editor.action(command)
            return
        if command == "pedals":
            if self.pedal_camera_available:
                self.cam.pedal_camera = (getattr(self.cam, "pedal_camera", 0) + 1) % 3
            return
        if self.supports_3d and not self.menu:
            if command == "commentary" and self.phase == "live":
                self.commentary.cycle()
                return
            if command == "radio":
                if self.team_radio_available:
                    self.radio.cycle()
                return
            session = gp if self.phase == "live" else self.weekend.run
            if command == "position":
                if self.team_radio_available:
                    self.radio.prepare(session)
                    self.radio.report(session, self.focus)
                return
            if self.team_radio_available:
                self.radio.prepare(session)
            if command in REPORTS or command in ("menu", "events") or (
                command == "freeze" and not self.paused
            ) or command.startswith(("box-", "health-")):
                self.radio.clear()
                self.commentary.clear()
        if command in ("angle", "expand", "classic", "helicopter") and self.supports_3d:
            self.overview = False
            if not self.render3d or self.classic:
                if not self.enable_3d():
                    return
                self.expanded = command == "expand"
                if command != "helicopter":
                    return
            if command in ("angle", "helicopter"):
                self.view_mode = change_view(
                    self.cam, CAMERAS, self.view_mode, helicopter=command == "helicopter"
                )
            elif command == "expand":
                self.expanded = not self.expanded
            else:
                self.expanded = False
                self.classic = True
            return
        if self.menu == "clutch" and command.startswith(("shift-", "bite-")):
            run = self.tyre_run
            if any(cmd == command for cmd, *_ in clutch_board.buttons(run)):
                from .gear_setup import SHIFT_MODES

                kind, number, setting = command.split("-")
                i = int(number)
                clutch = run.cars[i].clutch
                if kind == "shift":
                    name, value = "mode", int(setting)
                    notice = f"{SHIFT_MODES[value]} shifts"
                else:
                    name = "bite"
                    value = max(30, min(70, clutch.bite + (5 if setting == "up" else -5)))
                    notice = f"Clutch bite {value}%"
                if self.phase == "live":
                    setattr(clutch, name, value)
                    run.post(f"{i + 7:02}  {notice}", "team")
                else:
                    run.order_driver(name, i, value)
                self.conditions = clutch_board.report(run, self.name)
            return
        if command in REPORTS and (
            self.phase == "live" or (self.phase == "timed" and command in ("brakes", "clutch"))
        ):
            self.menu = command
            self.conditions = REPORTS[command](self.tyre_run, self.name)
            return
        if self.phase in SESSION_PHASES or (
            self.phase == "entry" and command in ("practice", "qualify", "qual-times")
        ):
            self.weekend.action(command)
            return
        if command.startswith("reliability-"):
            self.reliability = command.split("-")[1]
            return
        if command in RACE_DRIVERS:
            if self.phase == "entry" and self.season is None:
                self.race_driver = RACE_DRIVERS[command]
            return
        if command == "strategy" or command.startswith(("box-", "health-")):
            i = (self.race_driver or 0) if command == "strategy" else int(command[-1])
            if gp and (i not in gp.race.active or gp.pits.visits[i]):
                return
            self.editor = StrategySheet(self, i)
            self.editor.workshop = command.startswith("health-")
            self.editor.engine_work = engine_work
            self.menu = "strategy"
            self.waiting = False
            return
        if command == "start-hour" and self.phase == "entry":
            self.start_hour = HOURS[(HOURS.index(self.start_hour) + 1) % len(HOURS)]
            self._entry_climate()
        elif command.startswith("sky-") or command == "weather":
            mode = (
                MODES[(MODES.index(self.forecast.mode) + 1) % len(MODES)]
                if command == "weather"
                else command[4:]
            )
            if mode != self.forecast.mode:
                self._forecast(mode)
                self._entry_climate()
        elif command == "replan":
            self.gp = None
            self.overview = False
            self.entry_sheet()
        elif command in ("report", "review"):
            self.menu = command
            self.page = 0
            self.sheet = damage_report(gp, 0) if command == "review" else pit_report(gp, 0)
        elif command == "close-report":
            self.menu = False
            self.sheet = results(gp, self.round_no)
        elif command in ("next-report", "prev-report"):
            if any(b[0] == command for b in self.buttons()):
                self.page += 1 if command == "next-report" else -1
                self.sheet = (
                    damage_report(gp, self.page) if self.menu == "review" else pit_report(gp, self.page)
                )
        elif command in ("less", "more"):
            index = (DISTANCES.index(self.laps) + (1 if command == "more" else -1)) % len(DISTANCES)
            self.laps = DISTANCES[index]
            self._forecast(self.forecast.mode)
            self._entry_climate()
        elif command == "shuffle" and not self.weekend.grid:
            self.seed = (self.seed + 1) % 2**32
            if self.forecast.mode == "random":
                self._forecast("random")
            else:
                self.forecast = make_forecast(self.forecast.mode, self.seed, self.laps, self.practice)
            self.entry_sheet()
        elif command == "freeze":
            self.paused = not self.paused
        elif command == "menu":
            self.menu = not self.menu
        elif command == "events":
            self.menu = "log"
            self.page = 0
        elif command in ("older", "newer"):
            self.page = max(
                0,
                min(
                    (len(gp.board) - 1) // 12,
                    self.page + (1 if command == "older" else -1),
                ),
            )
        elif command == "map":
            self.expanded = False
            self.overview = not self.overview
        elif command == "rotate":
            self.cam.up = not self.cam.up
            self.overview = False
        elif command in ("in", "out"):
            self.overview = False
            self.cam.zoom = min(40, max(6, self.cam.zoom * (1.2 if command == "in" else 1 / 1.2)))
        elif command == "alerts":
            gp.auto_pause = self.alerts = not self.alerts
        elif command in ("upshift", "downshift"):
            if self.phase == "live" and not self.paused and not self.menu:
                gp.shift(1 if command == "upshift" else -1)
        elif command.startswith("watch-"):
            i = int(command[-1])
            if not gp.driving and i in gp.race.active:
                self.focus = i
                self.overview = False
        elif command.startswith("rate-"):
            if not gp.driving:
                self.rate = int(command.split("-")[1])
        elif command.startswith(("pace-", "order-", "mix-")):
            kind, car, val = command.split("-")
            if kind == "pace":
                gp.set_pace(int(car), int(val))
            elif kind == "mix":
                self.action_map(int(car), int(val))
            else:
                gp.order(int(car), TACTICS[int(val)])

    def action_map(self, i, value):
        self.gp.set_mix(i, value, report=True)

    def update(self, seconds, motor, muted, pressed=None):
        booth = getattr(self, "commentary", None)
        if self.phase == "result" and getattr(self, "final_reply", None):
            self.radio.remaining -= seconds
            if self.radio.remaining <= 0 or self.menu or muted or self.radio.active != self.final_reply:
                self.final_reply = None
                self.radio.clear()
                motor.silence()
            else:
                motor.update(self.gp.cars[self.focus], 0, False, bench=True, radio=self.final_reply)
            return
        if self.phase == "timed":
            return self.weekend.update(seconds, motor, muted, pressed)
        if self.phase != "live" or self.paused or self.menu:
            return
        gp = self.gp
        race = gp.race
        radio = getattr(self, "radio", None) if getattr(self, "team_radio_available", True) else None
        if radio:
            radio.prepare(gp)
        if booth:
            booth.prepare(gp)
        # The lights are always in real time. Speed changes only affect how
        # many whole steps are processed, never the length of a physics tick.
        formation = getattr(gp, "formation", None)
        forming = formation is not None and formation.active
        inputs = controls(pressed) if pressed and gp.driving else (0, 0, 0)
        self.accum += seconds * (1 if gp.countdown and not forming else self.rate)
        breakdowns = getattr(self, "_pending_breakdowns", ()) if not muted else ()
        self._pending_breakdowns = ()
        era = getattr(gp, "era", None)
        capture_trails = self.render3d or (self.cam and getattr(era, "year", None) == 1989)
        while self.accum + 1e-10 >= DT:
            self.accum -= DT
            previous = race.active
            if gp.driving:
                gp.step(inputs)
            else:
                gp.step()
            if forming and not formation.active:
                # Return to real time at the grid, even after a 16x warm-up lap.
                self.accum = 0.0
                self.rate = 1
            if not muted and previous != race.active:
                breakdowns += retirements(
                    gp, previous, self.focus, Listener.from_view(self),
                    0 if self.overview else self.cam.angle,
                )
            if capture_trails and gp.steps % 2 == 0:
                moving = (i for i in race.active if not gp.pits.visits[i])
                self.cam.trails.fleet(gp, moving, race.elapsed)
            if race.done:
                self.phase = "result"
                self.tread = None
                self.sheet = results(gp, self.round_no)
                self.final_reply = radio.finish_agreement(gp) if radio and not muted else None
                if booth:
                    booth.update(gp, seconds, self.final_reply)
                    booth.clear()
                if breakdowns and not muted:
                    motor.update(
                        gp.cars[self.focus], 0, False, bench=True,
                        crash=True, breakdowns=breakdowns,
                    )
                else:
                    motor.silence()
                return
            if gp.alert:
                if getattr(gp, "control", None) and gp.control.pending:
                    from .paddock.officials import open_notice

                    open_notice(self)
                self._pending_breakdowns = breakdowns
                self.paused = True
                self.accum = 0
                gp.alert = False
                if radio:
                    radio.clear()
                if booth:
                    booth.clear()
                motor.silence()
                break
        stopped_focus = self.focus not in race.active and wheel_loss.just_lost(gp.cars[self.focus], race.elapsed)
        if self.focus not in race.active and not stopped_focus:
            self.focus = next(i for i in race.order if i in race.active)
        call = radio.update(gp, seconds, muted) if radio and not self.paused else None
        if booth and not self.paused:
            booth.update(gp, seconds, call)
        if muted or gp.pits.visits[self.focus]:
            for vehicle in gp.cars:
                vehicle.strikes = ()
        if muted or self.paused:
            self._crowd = None
            return
        if stopped_focus:
            motor.update(gp.cars[self.focus], 0, False, bench=True,
                         breakdowns=breakdowns, crash=bool(breakdowns))
            return
        team_engine = getattr(self, "team_engine", getattr(motor, "team_engine", None))
        if gp.pits.visits[self.focus]:
            # The car's road velocity is frozen at the timing line. The
            # virtual lane and crew follow the visit clock instead.
            c = gp.cars[self.focus]
            listener = Listener("chase")
            rain = gp.weather.rain_at(c.x, c.y)
            motor.update(
                c,
                0.0,
                False,
                pits=pit_states(gp, self.focus, team_engine),
                breakdowns=breakdowns,
                radio=call,
                rain=rain,
                listener=listener,
                crowd=track_crowd(self, gp, listener, rain),
                fast=self.rate > 4,
            )
        else:
            i = self.focus
            c = gp.cars[i]
            running = tuple(k for k in race.active if not gp.pits.visits[k])
            listener = Listener.from_view(self)
            samples = conditions(gp, running)
            rain = rain_at_listener(gp.weather, listener, samples[c].rain)
            j = min(
                (k for k in running if k != i),
                key=lambda k: (c.x - gp.cars[k].x) ** 2 + (c.y - gp.cars[k].y) ** 2,
                default=None,
            )
            stopped = crash_stops(
                gp.cars, race.elapsed, ((k, gp.health[k].last_impact) for k in race.retired)
            )
            audible = (*running, *(k for k in race.retired if gp.cars[k] in stopped))
            engines = race_engines(
                gp.cars, audible, team_engine, era=getattr(gp, "era", None),
            )
            motor.update(
                c,
                gp.pack.drivers[i].gas,
                self.track.surface_at(c.x, c.y) != 1,
                gp.cars[j] if j is not None else None,
                gp.pack.drivers[j].gas if j is not None else 0,
                angle=0 if self.overview else self.cam.angle,
                departed=tuple(v for k, v in enumerate(gp.cars) if k not in running and v.strikes),
                breakdowns=breakdowns,
                radio=call,
                rain=rain,
                crowd=track_crowd(self, gp, listener, rain),
                water=samples[c].water,
                listener=listener,
                conditions=samples,
                engines=engines,
                fast=self.rate > 4,
                traffic=tuple(
                    (gp.cars[k], gp.pack.drivers[k].gas) for k in running if k != i and k != j
                ) + tuple((car, 0.0) for car in stopped),
                engine_damage={gp.cars[k]: gp.health[k].damage["Engine"] for k in running},
                ignitions=stopped if stopped or formation else grid_starts(gp.cars, gp.countdown),
                propagate=self.rate == 1,
                **circuit_inputs(self, listener, c, engines),
            )

    def draw(self, dst, mouse, muted):
        if self.store:
            return self.store.draw(dst, mouse)
        if self.tread is not None and self.tyre_report and not self.menu:
            return tread_desk.report(
                dst, mouse, self.tyre_run, self.tread, self.phase == "result", self.condition, self.pressure
            )
        if self.phase in SESSION_PHASES and self.menu not in REPORTS and self.menu not in ENGINE_PANELS:
            pointer = self.weekend.draw(dst, mouse)
            if self.phase in ("timed", "times") and not self.menu:
                for cmd, box, label, *_ in self.buttons():
                    if cmd in ("tread-condition", "tread-pressure") and self.tread is None:
                        pointer |= tread_desk.tab(dst, mouse, cmd, box, label, None)
                    elif cmd in ENGINE_PANELS and self.phase == "times":
                        over = pg.Rect(box).collidepoint(mouse)
                        pointer |= over
                        button(dst, box, label, over)
                    elif cmd == "tread-open" or cmd.startswith("rubber-"):
                        pointer |= tread_desk.shortcut(dst, mouse, cmd, box, self.tread, self.phase == "times")
            return self._radio_strip(dst, mouse, muted) or pointer
        if self.editor:
            return self.editor.draw(dst, mouse)
        if self.menu in REPORTS or self.menu in ENGINE_PANELS or self.menu == "starts":
            dst.blit(self.conditions, (0, 0))
        elif self.phase != "live":
            dst.blit(self.sheet, (0, 0))
            if self.phase == "result" and not self.menu and self.commentary.closing:
                text(dst, self.commentary.lead.name.upper(), 733, 565, 15, "code", TEAL)
                text(dst, self.commentary.closing, 850, 565, 17, "strong", INK, max_w=365)
            if self.phase == "entry":
                show_distance(
                    dst,
                    self.practice,
                    self.laps,
                    self.waiting,
                    self.plans,
                    self.forecast,
                    self.reliability,
                    bool(self.weekend.grid),
                    bool(self.season),
                    self.era,
                )
        elif self.menu == "officials":
            from .paddock.officials import panel

            dst.blit(paper(), (0, 0))
            self._bar(dst)
            self._standings(dst, mouse)
            self._view(dst)
            for i in range(2):
                self._driver(dst, i)
            return panel(self, dst, mouse).pointer
        elif self.wide_view:
            if not self._view(dst, expanded=True):
                return self.draw(dst, mouse, muted)
            self._broadcast(dst)
        else:
            dst.blit(paper(), (0, 0))
            self._bar(dst)
            self._standings(dst, mouse)
            self._view(dst)
            for i in range(2):
                self._driver(dst, i)
            if self.menu == "log":
                self._log(dst)
            elif self.menu:
                self._menu(dst)
        self.help = ""
        pointer = False
        for cmd, box, label, *side in self.buttons():
            r = pg.Rect(box)
            over = r.collidepoint(mouse)
            pointer |= over
            if cmd == "tread-open" or cmd.startswith("rubber-"):
                tread_desk.shortcut(dst, mouse, cmd, box, self.tread, self.phase == "result")
                if over:
                    self.help = "Y   Inspect inner, middle and outer temperatures and wear. 7 / 8 select a car. 9 compares."
                continue
            if cmd.startswith("tread-"):
                tread_desk.tab(dst, mouse, cmd, box, label, self.tread)
                if over and cmd == "tread-condition":
                    self.help = "U   Switch between temperature and tyre condition. 7 / 8 select a car. 9 compares."
                if over and cmd == "tread-pressure":
                    self.help = "O   Inspect live PSI, carcass and air temperatures. 7 / 8 select a car. 9 compares."
                continue
            if (self.menu in ENGINE_PANELS and cmd != self.menu + "-close"
                    and cmd.startswith(("cool-", "oil-", "internal-", "comb-", "spark-", "delivery-", "power-", "hyd-", "rack-", "fitness-", "mind-", "relations-", "politics-", "engineers-", "crew-", "strategy-live-"))):
                ENGINE_PANELS[self.menu].control(dst, self, cmd, over)
                continue
            if self.menu == "starts" and cmd.startswith("grid-"):
                launch_board.control(dst, self, cmd, over)
                continue
            if self.menu == "clutch" and cmd.startswith("shift-"):
                _, index, style = cmd.split("-")
                chosen = self.tyre_run.cars[int(index)].clutch.mode == int(style)
                _control(dst, r, label, over, chosen)
                continue
            if cmd.startswith("reliability-"):
                _control(dst, r, label, over, self.reliability == cmd[12:])
                continue
            if cmd.startswith("sky-"):
                _control(dst, r, label, over, self.forecast.mode == cmd[4:])
                continue
            if cmd in RACE_DRIVERS:
                _control(dst, r, label, over, RACE_DRIVERS[cmd] == self.race_driver)
                continue
            if self.menu or self.phase != "live":
                button(dst, r, label, over, bool(side), *side)
                continue
            if over:
                self.help = HELP.get(label, HELP.get(cmd, ""))
            if cmd in ("radio", "position", "commentary", "flex"):
                continue
            if cmd.startswith("watch-"):
                if over:
                    equipment = self.timing_equipment
                    self.help = (
                        "Positions and gaps are recorded at the timing line. Click to follow."
                        if equipment and equipment.paper else HELP["tower"]
                    )
                    pg.draw.rect(dst, GOLD, r, 2)
                continue
            if cmd.startswith("health-"):
                if over:
                    self.help = "H   Inspect the car, book repairs or fit fresh tyres."
                i = int(cmd[-1])
                h = self.gp.health[i]
                condition = 1 - max(*h.damage.values(), self.gp.cars[i].internals.severity, self.gp.cars[i].lube.bearing_wear)
                warn = h.urgent or condition <= 0.7 or h.suspect
                col = INK if over else RED if warn else TEAL
                pg.draw.rect(dst, col, r)
                text(dst, "CAR   H", r.centerx, 594, 13, "code", WHITE, "center")
                value = (
                    "FLAT"
                    if h.puncture
                    else "OIL LEAK"
                    if h.leaking
                    else (h.suspect or h.worst).upper()
                    if warn
                    else f"{condition:.0%}"
                )
                text(dst, value, r.centerx, 611, 15, "code", GOLD if warn else WHITE, "center", 77)
                continue
            if cmd.startswith("box-"):
                i = int(cmd[-1])
                if over:
                    self.help = (
                        "B / N   Change pit calls and tyres. No refuelling. Use Lean to save fuel."
                        if self.gp.stints[i].allowance
                        else "B / N   Pause to change pit calls, fuel targets, tyre choice and pressures."
                    )
                due = self.gp.pits.plans[i] and self.gp.pits.target(i) == self.gp.pits.next_lap(i)
                pg.draw.rect(dst, INK if over else RED if due else TEAL, r)
                text(
                    dst,
                    label + "   >",
                    *r.center,
                    16,
                    "code",
                    WHITE,
                    "center",
                    r.w - 9,
                    spacing=1,
                )
            elif cmd.startswith(("pace-", "order-", "mix-")):
                kind, num, val = cmd.split("-")
                i, j = int(num), int(val)
                selected = (
                    self.gp.pace[i] == j
                    if kind == "pace"
                    else (
                        self.gp.stints[i].mixture == j
                        if kind == "mix"
                        else self.gp.tactics[i] == TACTICS[j]
                    )
                )
                _control(
                    dst,
                    r,
                    "STD" if label == "Standard" else label.upper(),
                    over,
                    selected,
                )
                if self.timing_equipment and not self.timing_equipment.radio:
                    kind = "tactic" if kind == "order" else kind
                    pending = self.gp.period_timing.pending[i].get(kind)
                    match = pending[0] == TACTICS[j] if kind == "tactic" and pending else pending == j
                    if match:
                        pg.draw.rect(dst, GOLD, r, 2)
                        self.help = "This instruction will be read at the next pass." if over else self.help
            else:
                selected = (
                    cmd == f"rate-{self.rate}"
                    or (cmd == "freeze" and self.paused)
                    or (cmd == "alerts" and self.alerts)
                    or (cmd == "officials" and self._wheel_yellow(self.gp))
                )
                _control(dst, r, label, over, selected, cmd not in ("alerts", "forecast", "surface", "climate"))
        if self.phase == "live" and not self.menu and not self.wide_view:
            strip(dst, self.gp, self.help)
        self._radio_strip(dst, mouse, muted)
        return pointer

    def _display_revs(self, run):
        car = run.cars[self.focus]
        cue = None
        if is_1989(car.engine_spec) and getattr(run, "countdown", 0) and not getattr(run, "formation", None):
            cue = grid_starts(run.cars, run.countdown).get(car)
        return dashboard_revs(car, cue)

    def _broadcast(self, dst, session=None):
        run = session or self.gp
        if self._wheel_yellow(run):
            self._draw_wheel_yellow(dst, run)
        pg.draw.rect(dst, DARK, (200, 11, 300, 34))
        car = run.cars[self.focus]
        rank = (run.order if session else self._race_order()).index(self.focus) + 1
        if session:
            phase = "QUALIFYING" if session.qualifying else "PRACTICE"
            information = f"{phase}   {session.status[self.focus]}   {self.rate}x"
        else:
            driver = f"YOU · {run.human + 7:02}" if run.driving else self.name
            information = f"{driver}    LAP {run.lap:02}/{run.laps:02}   {self.rate}x"
        pg.draw.rect(dst, DARK, (473, H - 47, 334, 33))
        if self.live_telemetry:
            rpm, limit = self._display_revs(run)
            shift = rpm >= SHIFT_FRACTION_1989 * limit if is_1989(car.engine_spec) else rpm > 0.9 * limit
            caption = f"P{rank}   {round(car.speed * 3.6):3} KM/H    G{car.gear}    {rpm:5.0f} RPM"
            rule(dst, 473, H - 15, 473 + round(334 * min(1, rpm / limit)), H - 15, GOLD if shift else MINT, 3)
        else:
            caption = f"{self.focus + 7:02}  P{rank}  /  {self.timing_equipment.name.upper()}"
        text(
            dst,
            caption,
            640,
            H - 32,
            16,
            "code",
            WHITE,
            "center",
        )
        text(
            dst,
            information,
            350,
            28,
            16,
            "code",
            GOLD,
            "center",
            max_w=286,
        )

        if run.weather.enabled and self.live_telemetry:
            water = tyre_water(run.weather, car)
            rain = run.weather.rain_at(car.x, car.y)
            pg.draw.rect(dst, DARK, (780, 11, 306, 34))
            tyres = "WET" if run.stints[self.focus].compound == WET else "DRY"
            text(
                dst,
                f"RAIN {rain:3.0%}   ROAD {water:3.0%}   {tyres}",
                933,
                28,
                16,
                "code",
                MINT,
                "center",
            )
        if session:
            clock = session.timers[self.focus]
            stamp = lap_time(clock.elapsed) if clock.active else "OUT LAP"
            pg.draw.rect(dst, DARK, (844, H - 47, 184, 33))
            text(dst, stamp, 936, H - 31, 17, "code", WHITE, "center", cache=False)
        elif run.health[self.focus].urgent:
            health = run.health[self.focus]
            msg = "PUNCTURE" if health.puncture else health.worst.upper() + " DAMAGE"
            pg.draw.rect(dst, RED, (844, H - 47, 236, 33))
            text(dst, msg, 962, H - 31, 16, "code", WHITE, "center", 215)

    @staticmethod
    def _wheel_yellow(run):
        control = getattr(run, "control", None)
        return bool(getattr(run, "wheel_obstructions", ())) and not (control and control.pending)

    @staticmethod
    def _wheel_warning(run):
        hits = getattr(run, "npc_hits", ())
        if any(hit.exposed and hit.treatment for hit in hits):
            return MEDICAL_WARNING
        staff = getattr(run, "wheel_pickups", ()) or any(hit.exposed for hit in hits)
        return MARSHAL_WARNING if staff else WHEEL_WARNING

    @staticmethod
    def _draw_wheel_yellow(dst, run=None):
        _control(dst, pg.Rect(14, 12, 179, 34), PitWall._wheel_warning(run), False, True, True)

    def _bar(self, dst):
        gp = self.gp
        pg.draw.rect(dst, DARK, (0, 0, W, 63))
        if not getattr(gp, "control", None):
            if self._wheel_yellow(gp):
                self._draw_wheel_yellow(dst, gp)
            else:
                flag(dst, 17, 24, GOLD, 5)
                text(dst, "DOWNFORCE", 55, 31, 31, "title", WHITE)
        rule(dst, 224, 11, 224, 52, DARK_LINE)
        text(dst, self.name, 244, 32, 21, "code", WHITE, max_w=171)
        text(dst, f"LAP {gp.lap:02}/{gp.laps:02}", 435, 32, 19, "code", GOLD)
        equipment = self.timing_equipment
        format_time = period_timing_board.stopwatch if equipment and equipment.paper else lap_time
        text(
            dst,
            format_time(gp.race.elapsed),
            689,
            32,
            22,
            "code",
            WHITE,
            "right",
            cache=False,
        )

        if gp.driving:
            car = gp.cars[self.focus]
            rpm, limit = self._display_revs(gp)
            shift_at = SHIFT_FRACTION_1989 if is_1989(car.engine_spec) else 0.9
            shift = rpm >= shift_at * limit
            text(dst, f"YOU · {gp.human + 7:02}", 823, 32, 17, "code", GOLD)
            text(dst, f"{rpm:.0f} RPM", 917, 32, 17, "code", GOLD if shift else WHITE, cache=False)
            if shift and 0 < car.gear < max(car.REDLINE_SPEED) and not gp.countdown and not gp.pits.visits[gp.human]:
                text(dst, "SHIFT  E", 1078, 32, 16, "code", GOLD, "right")

    def _standings(self, dst, mouse):
        gp = self.gp
        r = gp.race
        equipment = self.timing_equipment
        if equipment and equipment.paper:
            period_timing_board.lap_chart(dst, gp, self.focus if not self.overview else None)
            if equipment.radio:
                self._team_log(dst, "TEAM RADIO")
            else:
                period_timing_board.boards(dst, gp)
            return
        pg.draw.rect(dst, DARK, (14, 76, 326, 434))
        for x, title in [
            (28, "P"),
            (61, "NO"),
            (101, "DRIVER"),
            (200, "TY"),
            (227, "LAP"),
            (285, "GAP"),
        ]:
            text(dst, title, x, 94, 14, "code", MUTED, spacing=1)
        backdrop, letters = current().tower
        for pos, i in enumerate(r.order):
            y = 111 + pos * 39
            if i < 2:
                pg.draw.rect(dst, backdrop, (15, y, 324, 39))
            rule(dst, 14, y, 339, y, DARK_LINE)
            col = WHITE if i >= 2 else letters
            if i in r.retired:
                col = MUTED
            if self.focus == i and not self.overview:
                pg.draw.rect(dst, GOLD, (14, y, 4, 39))
            text(dst, pos + 1, 33, y + 20, 20, "title", col, "center")
            pg.draw.rect(dst, current().colour(i), (53, y + 7, 37, 26))
            text(dst, f"{7 + i:02}", 71, y + 20, 17, "code", WHITE, "center")
            driver = "YOU" if i == gp.human else current().field[i].short
            text(dst, driver, 101, y + 20, 17, "code", col, max_w=92, spacing=1)
            badge(dst, (208, y + 20), gp.stints[i].compound, 13)
            text(dst, r.timers[i].laps, 239, y + 20, 16, "code", col, "center")
            if gp.reasons[i] == "Disqualified":
                gap = "DSQ"
            elif i in gp.black_flags:
                gap = "BOX / DSQ"
            else:
                gap = "PIT" if gp.pits.visits[i] else r.gap(i) if not gp.countdown else "GRID"
            text(
                dst,
                gap,
                329,
                y + 20,
                16,
                "code",
                GOLD if pos == 0 else col,
                "right",
                73,
            )
        self._team_log(dst, equipment.name.upper() if equipment else "PIT BOARD")

    def _team_log(self, dst, label):
        gp = self.gp
        pg.draw.rect(dst, DARK, (14, 345, 326, 165))
        rule(dst, 14, 345, 339, 345, DARK_LINE)
        text(dst, label, 28, 368, 16, "code", GOLD, max_w=170, spacing=1)
        for j, (stamp, msg, kind) in enumerate(list(gp.board)[:4]):
            y = 400 + 29 * j
            t = int(stamp)
            text(dst, f"{t // 60:02}:{t % 60:02}", 26, y, 14, "code", MUTED, max_w=48)
            col = {
                "alert": (255, 137, 95),
                "team": MINT,
                "fast": GOLD,
                "pit": GOLD,
            }.get(kind, WHITE)
            text(dst, msg, 82, y, 15, "code", col, max_w=246)

    def _driver(self, dst, i):
        gp, r = self.gp, self.gp.race
        x = 14 + 632 * i
        visit = gp.pits.visits[i]
        pg.draw.rect(dst, PAPER, (x, 519, 620, 188))
        pg.draw.rect(dst, INK, (x, 519, 620, 188), 1)
        pg.draw.rect(dst, current().colour(i), (x, 519, 620, 38))
        pg.draw.rect(dst, DARK, (x, 519, 56, 38))
        text(dst, f"{i + 7:02}", x + 28, 538, 26, "title", WHITE, "center")
        driver = "YOU" if i == gp.human else current().field[i].name.upper()
        text(dst, driver, x + 69, 538, 23, "title", WHITE, max_w=169)
        text(dst, f"P{self._race_order().index(i) + 1}", x + 261, 538, 22, "code", GOLD)
        if self.live_telemetry and i in r.active:
            temp = gp.temperature[i]
            col = (255, 152, 100) if gp.warned[i] or gp.cooling[i] else MINT
            car = gp.cars[i]
            gear = {-1: "R", 0: "N"}.get(car.gear, f"G{car.gear}")
            speed = f"{gear}  {round(abs(car.speed) * 3.6)} KM/H"
            text(
                dst,
                "IN PITS" if visit else "AQUAPLANE" if gp.stints[i].aquaplaning else speed,
                x + 390,
                538,
                15,
                "code",
                WHITE,
                "right",
                94,
            )
            t = car.turbo
            oil = car.lube
            label = f"{t.boost:.2f} BAR" if t and not visit else f"OIL {oil.pressure:.1f}"
            if oil.save:
                label = "LOW REV"
            if gp.cooling[i]:
                label = "COOLING"
            if car.internals.severity >= 0.65:
                label = "ENGINE !"
                col = (255, 152, 100)
            if oil.warning:
                label = "OIL CUT" if oil.protected else "OIL !"
                col = (255, 152, 100)
            text(
                dst,
                label,
                x + 404,
                538,
                14,
                "code",
                col,
                max_w=62,
                cache=False,
            )
            for offset, fluid, value, warning in ((473, "RAD", temp, 103), (542, "OIL", car.thermal.oil, 125)):
                shade = (255, 152, 100) if value >= warning else GOLD if value > warning - 7 else MINT
                text(dst, f"{fluid} {value:.0f}°", x + offset, 538, 14, "code", shade, max_w=66, cache=False)
        equipment = self.timing_equipment
        paper_timing = equipment and equipment.paper
        t = r.timers[i]
        format_time = period_timing_board.stopwatch if paper_timing else lap_time
        for tx, caption, value in [
            (13, "LAST", format_time(t.last)),
            (165, "BEST", format_time(t.best)),
        ]:
            text(dst, caption, x + tx, 572, 14, "code", DIM)
            text(dst, value, x + tx + 43, 572, 16, "code", INK)
        if paper_timing:
            text(dst, "HAND-TIMED", x + 323, 572, 14, "code", DIM)
        for j, value in enumerate(() if paper_timing else r.sectors[i]):
            xx = x + 321 + j * 98
            text(dst, f"S{j + 1}", xx, 572, 14, "code", DIM)
            text(
                dst,
                "--.---" if value is None else f"{value:.3f}",
                xx + 24,
                572,
                15,
                "code",
                INK,
                max_w=71,
            )
        if i not in r.active:
            msg = (
                "FINISHED    /    " + lap_time(r.finish[i])
                if i not in r.retired
                else "RETIRED    /    " + gp.reasons[i]
            )
            text(dst, msg, x + 310, 644, 22, "code", INK, "center", 594)
            return
        s = gp.stints[i]
        badge(dst, (x + 30, 604), s.compound, 18)
        if self.live_telemetry:
            rubber = RED if s.tread.peak >= 0.8 else TEAL
            text(dst, f"{100 * (1 - s.wear):.0f}%  {s.temp:.0f} C", x + 54, 596, 16, "code", rubber)
            flat = gp.cars[i].puncture
            life = f"{flat} FLAT" if flat else f"{s.life:.1f} LAPS"
            text(dst, life, x + 58, 615, 14, "code", RED if flat else DIM)
            pg.draw.rect(dst, LINE, (x + 180, 592, 58, 7))
            pg.draw.rect(dst, rubber, (x + 180, 592, round(58 * (1 - s.wear)), 7))
            text(dst, f"{len(gp.pits.history[i])} PIT", x + 179, 615, 14, "code", DIM)
        else:
            text(dst, TYRES[s.compound].upper(), x + 54, 595, 16, "code", TEAL, max_w=104)
            text(dst, f"{len(gp.pits.history[i])} STOPS", x + 54, 615, 14, "code", DIM)
        rule(dst, x + 247, 588, x + 247, 620, LINE)
        if self.live_telemetry:
            reach = s.fuel / s.burn
            colour = RED if reach + 0.03 < gp.pits.need(i) and not visit else TEAL
            fuel = s.allowance.label(s.fuel) if s.allowance else f"{s.fuel:.1f} / 30"
            text(dst, f"FUEL  {fuel}", x + 262, 596, 17, "code", colour, max_w=170)
            text(dst, f"RANGE  {reach:.1f} LAPS", x + 262, 615, 14, "code", colour)
        else:
            tyre_lap = next((stop.lap for stop in reversed(gp.pits.history[i]) if stop.compound is not None), 0)
            text(dst, "TYRE STINT", x + 262, 596, 15, "code", DIM)
            text(dst, f"{max(0, t.laps - tyre_lap)} LAPS", x + 262, 615, 14, "code", TEAL)
        if visit:
            pg.draw.rect(dst, DARK, (x + 445, 584, 162, 37))
            label = {
                "in": "ENTRY",
                "queue": "QUEUED",
                "service": "SERVICE",
                "out": "EXIT",
                "merge": "MERGING",
            }[visit.phase]
            if mechanics.correction(gp, i):
                label = "HOLD"
            text(
                dst,
                label + f"  {visit.remaining:.1f}s",
                x + 526,
                602,
                16,
                "code",
                GOLD,
                "center",
                152,
            )
        text(dst, "MIX", x + 328, 645, 14, "code", DIM, spacing=1)
        if i == gp.human:
            text(dst, "MANUAL GEARBOX · Q / E", x + 12, 645, 14, "code", TEAL, spacing=1)
            text(dst, "WASD / ARROWS    TAB MAP    C ROTATE 2D", x + 12, 682, 16, "code", INK)
        else:
            text(dst, "PACE", x + 12, 645, 14, "code", DIM, spacing=1)
            text(dst, "TACTIC", x + 12, 682, 14, "code", DIM, spacing=1)

    def _log(self, dst):
        shade = pg.Surface((W, H), pg.SRCALPHA)
        shade.fill((5, 20, 21, 170))
        dst.blit(shade, (0, 0))
        pg.draw.rect(dst, PAPER, (270, 84, 740, 596))
        pg.draw.rect(dst, INK, (278, 92, 724, 580), 1)
        text(dst, "RACE LOG", 305, 134, 39, "title", INK)
        text(
            dst,
            f"PAUSED   /   {self.page + 1} OF {(len(self.gp.board) + 11) // 12}",
            975,
            135,
            17,
            "code",
            RED,
            "right",
            spacing=1,
        )
        for j, (stamp, msg, kind) in enumerate(
            list(self.gp.board)[12 * self.page : 12 * (self.page + 1)]
        ):
            y = 193 + 33 * j
            rule(dst, 305, y - 17, 975, y - 17, LINE)
            text(dst, lap_time(stamp), 306, y, 16, "code", DIM)
            col = {"team": current().colours[0], "alert": RED, "fast": current().colours[2]}.get(
                kind, INK
            )
            text(dst, kind.upper(), 440, y, 15, "code", col, spacing=1)
            text(dst, msg, 541, y, 19, "strong", INK, max_w=432)

    def _menu(self, dst):
        shade = pg.Surface((W, H), pg.SRCALPHA)
        shade.fill((5, 20, 21, 158))
        dst.blit(shade, (0, 0))
        pg.draw.rect(dst, PAPER, (363, 127, 554, 492))
        pg.draw.rect(dst, INK, (371, 135, 538, 476), 1)
        flag(dst, 394, 160)
        text(dst, "GRAND PRIX    /    PAUSED", 445, 169, 17, "code", RED, spacing=1)
        text(dst, "PIT WALL", 394, 220, 47, "title", INK)
        rule(dst, 394, 257, 886, 257, LINE)
        for i, (key, desc) in enumerate(
            [
                ("SPACE", "Pause to give orders"),
                ("Q W E  /  A S D", "Set pace for 07 / 08"),
                ("1-6  /  TAB", "Follow car / map"),
                ("V  /  F3", "Camera / TV helicopter"),
                ("C  /  WHEEL", "Rotate view / zoom"),
                ("LEFT / RIGHT", "Race speed"),
                ("B/N  H  T  G", "Pit plans / repairs / sky / grip"),
                ("K  F2  F4", "Heat / brakes / clutch"),
                ("F  /  M", "Auto pause / mute"),
                ("SHIFT+B", "Black-flag the selected car"),
            ]
        ):
            text(dst, key, 394, 276 + i * 20, 16, "code", TEAL)
            text(dst, desc, 571, 276 + i * 20, 17, "strong", INK)

    def _view(self, dst, session=None, expanded=False):
        if self.tread is not None and not expanded:
            tread_desk.draw(dst.subsurface(VIEW), session or self.gp, self.tread, self.condition, pressure=self.pressure)
            return True
        gp, cam, s = session or self.gp, self.cam, dst if expanded else self.screen
        car = gp.cars[self.focus]
        w, h = s.get_size()
        active = (
            sorted(session.active) if session else [i for i in gp.race.active if gp.pits.route or not gp.pits.visits[i]]
        )
        now = session.elapsed if session else gp.race.elapsed
        stopped = [i for i, c in enumerate(gp.cars) if i not in active and wheel_loss.just_lost(c, now)]
        visible = active + stopped
        instruments = self.live_telemetry and not self.overview and self.focus in active
        show_boost = car.turbo and instruments
        meter = pg.Rect(w - 188, h - 65, 177, 54)
        show_floor = car.floor and car.floor.active and instruments
        floor_box = meter.move(0, -59 if show_boost else 0)
        ride = car.suspension if instruments else None
        ride_box = floor_box.move(0, -59 if show_floor else 0)
        angles = car.alignment if ride else None
        camber_box = ride_box.move(0, -59)
        visit = None if session else gp.pits.crew_view(self.focus)
        stages = () if session or self.overview else tyre_staging.readings(gp.pits, self.focus // 2, now)
        staging_camera = bool(stages) and self._watch_tyre_staging(stages)
        if not self.overview and (visit or staging_camera):
            mate = self.focus ^ 1
            second = gp.pits.visits[mate]
            queued = (
                mate + 7 if visit and second and (second.phase == "queue" or visit.phase == "queue") else None
            )
            st = gp.stints[self.focus]
            rendered = False
            if self.render3d and not self.classic:
                try:
                    self.render3d.pit(s, gp, self.focus, current().paint)
                    rendered = True
                except Exception as exc:  # noqa: BLE001 - recover without changing service time
                    self._fallback(exc)
            draw_pit(
                s,
                self.focus + 7,
                visit.phase if visit else "staging",
                visit.progress if visit else next(stage.progress for stage in stages if stage.car == self.focus),
                visit.remaining if visit else 0,
                st.compound,
                visit.stop.compound if visit else None,
                st.fuel,
                visit.stop.fuel if visit else st.fuel,
                queued,
                allowance=st.allowance,
                repairs=visit.stop.repairs if visit else (),
                repair_seconds=visit.repair_seconds if visit else 0,
                rendered=rendered,
                hold=mechanics.correction(gp, self.focus),
                wing=car.wing,
                wing_damage=tuple(gp.health[self.focus].damage[p] for p in WING_JOBS),
                pigment=getattr(car, "pigment", None),
                sponsors=getattr(car, "sponsors", ()),
                staging=stages,
                wrong_car=visit.wrong_car if visit else False,
                jam=wheel_jam.reading(gp, self.focus) if visit else None,
                skip_tyres=bool(visit and visit.jam and visit.jam.decision == "release"),
            )
            if self.paused:
                badge = pg.Rect(17, 141, 109, 30) if stages else pg.Rect(325, 60, 264, 35)
                pg.draw.rect(s, DARK, badge)
                text(s, "PAUSED", *badge.center, 17, "code", GOLD, "center", spacing=1)
            dst.blit(s, VIEW)
            pg.draw.rect(dst, DARK, VIEW, 2)
            return
        if self.overview:
            # Letterbox the live circuit with a dimmed, enlarged version behind.
            cam.angle = 0
            cam.origin = Vec(self.track.width, self.track.height) / 2
            map_width = w - 155 if self.timing_equipment is not None else w
            cam.middle = Vec(map_width / 2, h / 2)
            cam.ppm = min((map_width - 40) / self.track.width, (h - 14) / self.track.height)
            if cam.map_cache is None:
                cam.map_cache = pg.Surface((w, h))
                cam.map_cache.fill((29, 53, 46))
                terrain = pg.transform.smoothscale_by(cam.world, cam.ppm / cam.scale)
                rect = terrain.get_rect(center=cam.middle)
                cam.map_cache.blit(terrain, rect)
                pg.draw.rect(cam.map_cache, INK, rect, 2)
            s.blit(cam.map_cache, (0, 0))
            if gp.weather.water > 0.01:
                road_overlay(s, self.track, gp.weather.line, cam.middle - cam.origin * cam.ppm, cam.ppm)
            occupied = []
            # Leave room for each numbered marker even when a radio or
            # commentary strip covers the road at its true position.
            covered = [pg.Rect(11, 11, 177, 34)]
            if not self.menu:
                covered.extend(
                    pg.Rect(rect).move(-VIEW.x, -VIEW.y)
                    for _, rect, *_ in self.buttons() if VIEW.colliderect(rect)
                )
            if self.paused or (not session and (
                gp.countdown or gp.race.elapsed < 0.9 or gp.race.winner is not None
            )):
                covered.append(pg.Rect(w // 2 - 97, 11, 194, 76))
            if not session and self.commentary.active and not self.paused and not self.menu:
                covered.append(self._caption_box().move(-VIEW.x, -VIEW.y))
            blocked = [rect.inflate(30, 30) for rect in covered]
            # Keep markers distinct even when two rows are nose to tail.
            for i in session.order if session else gp.race.order:
                if i not in active:
                    continue
                body = gp.cars[i]
                v = cam.screen((body.x, body.y))
                p = _marker_position(v, map_width, h, blocked, occupied)
                occupied.append(p)
                if v.distance_to(p) > 16:
                    pg.draw.line(s, WHITE, v, p, 2)
                    pg.draw.circle(s, DARK, v, 3)
                selected = i == gp.human
                pg.draw.circle(s, GOLD if i < 2 else WHITE, p, 15 if selected else 13)
                pg.draw.circle(s, current().colour(i), p, 11)
                text(s, f"{i + 7:02}", *p, 15, "code", WHITE, "center")
        else:
            f = 0 if session or gp.driving else max(0, min(1, (5.5 - gp.race.elapsed) / 3.5))
            projected = False
            if self.render3d and not self.classic and self.focus in visible:
                try:
                    from .storm import Conditions

                    conditions = Conditions.sample(gp, self.focus)
                    if self.track.adelaide:
                        from .adelaide_event import Signals

                        cam.signals = None if session else Signals.sample(
                            gp.race, gp.countdown, gp.pits.visits
                        )
                    poses = tuple(
                        Pose.sample(
                            i,
                            gp.cars[i],
                            self.render3d.terrain,
                            None if session else gp.health[i],
                            gp.stints[i].compound == WET,
                            conditions.elapsed,
                            stint=gp.stints[i],
                        )
                        for i in visible
                    )
                    if not session and (conditions.responses or conditions.recoveries or conditions.medical):
                        parked = tuple(gp.rescue.parked(gp, self.render3d.terrain, conditions.elapsed))
                        numbers = {p.number for p in parked}
                        poses = tuple(p for p in poses if p.number not in numbers) + parked
                    view_mode = 1 if self.focus in stopped else self.view_mode
                    if view_mode == 3:
                        from .cockpit import instruments, panel_1989

                        paint = current().paint if self.focus < 2 else 3 + self.focus // 2
                        gauges = {
                            "rpm": self._display_revs(gp)[0],
                            "number": 7 + self.focus,
                            "leaking": not session and gp.health[self.focus].leaking,
                            "hot": car.thermal.warning or car.thermal.protected,
                        }
                        cam.panel_1989 = panel_1989(car, paint, **gauges)
                    cam = self.render3d.draw(
                        s,
                        cam,
                        poses,
                        self.focus,
                        view_mode,
                        f * f * (3 - 2 * f),
                        current().paint,
                        conditions,
                    )
                    if view_mode == 3:
                        instruments(s, car, self.render3d.mirror, paint, view=cam, **gauges)
                    projected = True
                except Exception as exc:  # noqa: BLE001 - recover even from driver failures
                    # The simulation has already stepped. Redraw this frame only.
                    self._fallback(exc)
                    if expanded:
                        return False
            if not projected:
                cam.draw(s, car, field=gp.cars, wide=f * f * (3 - 2 * f))
                if self.rain_art:
                    self.rain_art.draw(
                        s, cam, gp, active, self.focus, session.elapsed if session else None
                    )
                if not session:
                    draw_hazards(s, cam, gp.hazards, gp.race.elapsed)
                for i in visible:
                    c = gp.cars[i]
                    xy = cam.screen((c.x, c.y))
                    if s.get_rect().inflate(6 * cam.ppm, 6 * cam.ppm).collidepoint(xy):
                        health = gp.health[i] if not session else None
                        draw_car(
                            s,
                            xy,
                            cam.ppm,
                            c.heading + cam.angle,
                            c.steering,
                            c.roll,
                            c.pitch,
                            c.wheel_spin,
                            number=7 + i,
                            wing=c.wing,
                            wing_damage=tuple(health.damage[p] for p in WING_JOBS) if health else (0, 0),
                            brake_glow=classic_disc_glow(c),
                            pigment=getattr(c, "pigment", None),
                            sponsors=getattr(c, "sponsors", ()),
                            head=c.neck.pose(7 + i),
                            missing=c.wheel_loss.corner if c.wheel_loss else None,
                        )
                        if health:
                            draw_damage(s, cam, c, health, gp.race.elapsed)
                draw_loose_wheels(s, cam, gp.cars, now)
                draw_wheel_pickups(s, cam, gp.wheel_pickups, now, gp.npc_hits)
            placed = [meter] if show_boost else []
            if show_floor:
                placed.append(floor_box)
            if ride:
                placed.append(ride_box)
            if angles:
                placed.append(camber_box)
            for i in active:
                c = gp.cars[i]
                xy = cam.screen((c.x, c.y))
                if not s.get_rect().collidepoint(xy):
                    continue
                if projected:
                    # Float the number above the actual roof. Never place it over
                    # another number, the minimap, the view controls or the lights.
                    if expanded or cam.mode == 3 or (cam.mode == 1 and i == self.focus):
                        continue
                    if self.view_mode == 5 and self.cam.alongside:
                        continue
                    roof = cam.screen((c.x, c.y), 1.42 if c.wing.rear else 0.94)
                    if roof.distance_to(xy) > 170:
                        continue
                    anchor = roof - Vec(0, 22 if cam.mode != 2 else cam.ppm * 1.9 + 24)
                    if cam.mode == 2:
                        anchor = xy + Vec(1.3 * cam.ppm + 18, 0)
                    box = pg.Rect(0, 0, 34, 23)
                    box.center = anchor
                    if (
                        not s.get_rect().inflate(-8, -8).contains(box)
                        or box.y < 52
                        or box.bottom > h - 48
                        or box.right > w - 180
                        and box.y < (174 if self.relief else 116)
                        or box.collidelist(placed) >= 0
                    ):
                        continue
                    placed.append(box)
                    start = roof if cam.mode != 2 else xy + Vec(cam.ppm * 0.88, 0)
                else:
                    direction = Vec(math.cos(c.heading + cam.angle), math.sin(c.heading + cam.angle))
                    side = direction.rotate(90)
                    if gp.pack.drivers[i].offset < 0:
                        side = -side
                    offset = cam.ppm * 1.2 + 23
                    anchor = xy + side * offset
                    safe = s.get_rect().inflate(-36, -28)
                    if not safe.collidepoint(anchor):
                        side = -side
                        anchor = xy + side * offset
                    if not safe.collidepoint(anchor):
                        continue
                    start = xy + side * cam.ppm * 0.83
                pg.draw.line(s, INK, start, anchor, 3)
                pg.draw.line(s, WHITE, start, anchor, 1)
                badge = pg.Rect(0, 0, 30, 21)
                badge.center = anchor
                pg.draw.rect(s, current().colour(i), badge)
                pg.draw.rect(
                    s,
                    GOLD if i == self.focus else WHITE,
                    badge,
                    2 if i == self.focus else 1,
                )
                text(s, f"{7 + i:02}", *badge.center, 15, "code", WHITE, "center")
            corner = Vec(w - 171, 11)
            pg.draw.rect(s, DARK, (*corner, 160, 98))
            s.blit(self.mini, corner)
            if projected and self.relief:
                # The profile follows the edited start and driving direction.
                x = w - 171
                pg.draw.rect(s, DARK, (x, 109, 160, 57))
                driver = gp.pack.drivers[self.focus]
                j = round((driver.index or 0) / len(self.track.route) * (len(self.relief) - 1))
                heights = [(x + 7 + t, 113 + y) for t, y in enumerate(self.relief)]
                pg.draw.lines(s, MINT, False, heights, 2)
                pg.draw.circle(s, GOLD, heights[j % len(heights)], 4)
                terrain = self.render3d.terrain
                dx, dy = 3 * math.cos(car.heading), 3 * math.sin(car.heading)
                grade = (
                    terrain.road_sample(car.x + dx, car.y + dy, car.road_height)
                    - terrain.road_sample(car.x - dx, car.y - dy, car.road_height)
                ) * (100 / 6)
                altitude = terrain.road_sample(car.x, car.y, car.road_height)
                text(s, f"{altitude:.1f} M", x + 8, 152, 15, "code", WHITE)
                text(s, f"{grade:+.1f}%", x + 151, 152, 15, "code", GOLD, "right")
            for i in sorted(active, key=lambda i: i == self.focus):
                c = gp.cars[i]
                v = corner + self.origin + Vec(c.x, c.y) * self.scale
                pg.draw.circle(
                    s,
                    GOLD if i == self.focus else WHITE,
                    v,
                    6 if i == self.focus else 4,
                )
                pg.draw.circle(s, current().colour(i), v, 4 if i == self.focus else 3)
        pg.draw.rect(s, DARK, (11, 11, 177, 34))
        name = "YOU" if gp.human == self.focus else current().field[self.focus].short
        title = "CIRCUIT MAP" if self.overview else f"{7 + self.focus:02}   {name}"
        text(s, title, 99, 28, 16, "code", WHITE, "center", 156, spacing=1)
        if self.pedal_camera_available:
            pg.draw.rect(s, DARK, (11, 51, 102, 29))
            text(s, "0  Pedals", 62, 65, 16, "code", WHITE, "center")
        if angles:
            x, y = camber_box.topleft
            pg.draw.rect(s, DARK, camber_box)
            text(s, "CAMBER", x + 9, y + 13, 13, "code", WHITE)
            text(s, "L / R", x + 166, y + 13, 13, "code", WHITE, "right")
            for i, label in enumerate(("F", "R")):
                left, right = (math.degrees(a.camber) for a in angles[2*i:2*i+2])
                text(s, f"{label} {left:+5.1f}° {right:+5.1f}°", x + 9, y + 29 + 16*i,
                     14, "code", MINT if not i else GOLD, cache=False)
        if ride:
            x, y = ride_box.topleft
            pg.draw.rect(s, DARK, ride_box)
            text(s, "RIDE    mm", x + 10, y + 16, 14, "code", WHITE)
            state = "CONTACT" if ride.bottomed else f"{ride.roll * 57.296:+.1f}°"
            text(s, state, x + 167, y + 16, 14, "code", GOLD if ride.bottomed else MINT, "right")
            text(s, f"F {ride.front_mm:4.0f}", x + 10, y + 38, 16, "code", MINT)
            text(s, f"R {ride.rear_mm:4.0f}", x + 167, y + 38, 16, "code", GOLD, "right")
        if show_boost:
            boost_meter(s, car, *meter.topleft)
        if show_floor:
            r = car.floor_reading
            x, y = floor_box.topleft
            pg.draw.rect(s, DARK, floor_box)
            text(s, "FLOOR", x + 10, y + 16, 15, "code", WHITE)
            text(s, f"{r.load:.0f} N", x + 167, y + 16, 16, "code", MINT, "right")
            label = "BOTTOMING" if r.bottomed else f"SEAL {r.seal:.0%}"
            text(s, label, x + 10, y + 38, 14, "code", GOLD if r.bottomed else WHITE)
            text(s, f"{r.gap_mm:.0f} mm", x + 167, y + 38, 14, "code", GOLD, "right")
        if self.paused or (
            not session and (gp.countdown or gp.race.elapsed < 0.9 or gp.race.winner is not None)
        ):
            pg.draw.rect(s, DARK, (w // 2 - 97, 11, 194, 42))
            if self.paused:
                text(s, "PAUSED", w // 2, 32, 19, "code", GOLD, "center", spacing=2)
            elif gp.formation and gp.formation.active:
                pct = gp.formation.progress
                text(s, f"FORMATION  {pct:.0%}", w // 2, 29, 17, "code", GOLD, "center")
                pg.draw.rect(s, MINT, (w // 2 - 92, 47, round(184 * pct), 3))
            elif gp.race.winner is not None:
                flag(s, w // 2 - 72, 23, WHITE, 5)
                text(s, "CHEQUERED", w // 2 + 20, 32, 17, "code", WHITE, "center")
            else:
                for j in range(3):
                    col = (
                        MINT
                        if not gp.countdown
                        else (255, 88, 47)
                        if gp.countdown <= (3 - j) * 120
                        else DARK_LINE
                    )
                    pg.draw.circle(s, col, (w // 2 - 44 + j * 44, 32), 13)
        if not session and not self.paused and not gp.launch.legacy and gp.race.elapsed < 4:
            car = gp.cars[self.focus]
            row = gp.launch.rows[self.focus]
            if gp.formation and gp.formation.active:
                msg = f"TYRES  {gp.stints[self.focus].temp:.0f}°C    {self.rate}x"
            elif gp.driving and gp.countdown:
                msg = "WAIT FOR GREEN"
            elif gp.countdown:
                msg = f"{car.rpm:,.0f} RPM   {car.clutch.bite}%"
            elif row.jump:
                msg = "JUMP START  +10s"
            elif car.clutch.stalled:
                msg = "STALL   RESTARTING"
            elif gp.driving or not self.live_telemetry:
                msg = "GO" if gp.race.elapsed < 0.9 else None
            elif gp.race.elapsed < row.reaction:
                msg = "REACTION ..."
            else:
                msg = f"{row.reaction * 1000:.0f} ms    {abs(car.speed)*3.6:.0f} KM/H"
            if msg:
                pg.draw.rect(s, DARK, (w // 2 - 97, 56, 194, 31))
                text(s, msg, w // 2, 71, 16, "code", GOLD if row.jump and not gp.countdown else WHITE, "center")
        if not session and gp.black_flags:
            target = self.focus if self.focus in gp.black_flags else next(iter(gp.black_flags))
            if gp.pits.visits[target]:
                instruction = "IN PITS"
            elif target == gp.human:
                instruction = "BOX REQUESTED" if gp.black_flags[target].box_requested else "B TO BOX"
            else:
                instruction = "RETURN TO PITS"
            caption = f"#{target + 7:02}  BLACK FLAG  /  {instruction}"
            if len(gp.black_flags) > 1:
                caption += f"  +{len(gp.black_flags) - 1}"
            left = w // 2 - 205 if expanded else 12
            pg.draw.rect(s, DARK, (left, 91, 410, 34))
            marker = (left + 11, 100, 23, 15)
            pg.draw.rect(s, (0, 0, 0), marker)
            pg.draw.rect(s, WHITE, marker, 1)
            text(s, caption, left + 217, 108, 18, "code", WHITE, "center", max_w=365)
        if self.view_error and self.supports_3d and not self.overview:
            pg.draw.rect(s, DARK, (11, h - 44, 380, 33))
            text(s, self.view_error, 22, h - 28, 15, "code", GOLD, max_w=358)
        if not expanded:
            dst.blit(s, VIEW)
            pg.draw.rect(dst, DARK, VIEW, 2)
        return True
