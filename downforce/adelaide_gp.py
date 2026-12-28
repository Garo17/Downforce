"""Spectator cameras, live intervals and classification for the Adelaide field."""

import math
import os
from functools import lru_cache
from itertools import pairwise
from secrets import randbits

import pygame as pg

from . import npc_contact, tv89, wheel_loss
from .adelaide_1989 import ENGINE
from .adelaide_grid import SIZE, GridRace
from .car_1989_mesh import livery
from .car_art import (
    classic_disc_glow,
    draw_disc_glow,
    draw_loose_wheels,
    draw_wheel_pickups,
)
from .constructors_1989 import team_for
from .damage_art import draw_hazards
from .draw import DARK, RED, H, W, lap_time, rule
from .draw import WHITE as PAINT_WHITE
from .draw import text as car_text
from .drive import CAMERAS, DT, TestSession
from .driver_1989_mesh import helmet_colours
from .driver_head import HeadPose
from .grid_walk import CRANK, DELAY, DURATION, RECRANK, STALL_NUMBER, available
from .ignition_audio import START_TIME, Switch, crash_stops, grid_starts
from .incident_camera import subjects
from .incidents import CORNERS
from .livery_1989 import paint_for
from .media_feed import BOOTH_VIEW, CONTROL, PIT, PRESS, Broadcast
from .medical import DRILL_DRIVER, stage_drill
from .officiating import STRIKE_LIMIT
from .race_control import NAMES
from .scene3d import head_rotation
from .tv89 import GOLD, MINT, NAVY, ORANGE, WHITE, text
from .wall_data import CALL_TIME, priority
from .wings_1989_mesh import _LAYOUT, _paint

_OUT = {"Engine failure": "ENGINE", "Accident": "CRASH", "Stranded": "STUCK"}
_PLAN_WHEELS = ((157, 12, 12), (59, 14, 16))  # x, half-length, width in pixels.
_PLAN_DISC_AXLES = tuple(((x - 100) / 40, width / 80) for x, _, width in _PLAN_WHEELS)


@lru_cache(maxsize=SIZE)
def _plan_body(number, missing=None):
    """DF-89 seen from above, omitting the moving helmet."""
    team = team_for(number)
    paint = paint_for(team)
    nose, pods, cover = team.nose, team.pods, team.cover
    black = (17, 22, 25)
    car = pg.Surface((200, 96), pg.SRCALPHA)

    def rgb(c):
        return c >> 16, c >> 8 & 255, c & 255

    def shell(finish, *stations):
        # Sample the same paint cuts as the 3D panels along the upper skin.
        for (x, w, z), (end, width, top) in pairwise(stations):
            for i in range(round(40 * x), round(40 * end)):
                t = (i / 40 - x) / (end - x)
                span = round(40 * (w + (width - w) * t))
                colour = pg.Color(rgb(finish.at(i / 40, z + (top - z) * t)))
                pg.draw.line(car, colour, (100 + i, 48 - span), (100 + i, 48 + span))
                car.set_at((100 + i, 48 - span), colour.lerp(PAINT_WHITE, 0.25))
                car.set_at((100 + i, 48 + span), colour.lerp(black, 0.35))

    for i in (1, 0):
        x, r, w = _PLAN_WHEELS[i]
        for j, y in enumerate((19, 77)):
            pg.draw.lines(car, black, False, [(x - 13, 48), (x, y), (x + 11, 48)], 2)
            if missing != CORNERS[2 * i + j]:
                pg.draw.rect(car, black, (x - r, y - w // 2, 2 * r, w), border_radius=3)
    wing = _LAYOUT[team.code]
    colours = _paint(team.code, team.base, team.trim, team.ink)
    front, flap, fence, rear, upper, plate, _ = map(rgb, colours)
    a, b = round(100 + wing.tail * 40), round(100 + wing.lead * 40)
    pg.draw.rect(car, rear, (36, 28, 18, 41))
    pg.draw.rect(car, upper, (36, 28, round(wing.chord * 40), 41))
    pg.draw.rect(car, flap, (a, 18, 180 - a, 61))
    pg.draw.polygon(car, front, [(180, 18), (b, 18), (194, 48), (b, 78), (180, 78)])
    for side in (-1, 1):
        pg.draw.rect(car, plate, (35, 47 + side * 20, 21, 2))
        pg.draw.rect(car, fence, (a - 1, 47 + side * 30, b - a + 2, 2))

    w, h, x, _, inset, waist, slots = pods
    shell(
        paint.pods,
        (-1.16, 0.32, 0.24),
        (-0.76, waist, 0.31),
        (-0.40, w, h),
        (max(0.14, x - 3 * inset), w, h),
        (x, w - inset, h - 0.02),
    )
    shell(paint.cowl, (-1.16, 0.16, 0.45), (-0.73, 0.31, 0.58), (-0.19, 0.33, 0.66))
    shell(paint.cockpit, (-0.20, 0.33, 0.65), (0.50, 0.31, 0.58))
    shell(
        paint.nose,
        (0.50, 0.31, 0.58),
        (1.42, nose.beam, nose.height),
        (2.06, nose.beam * 0.53 + nose.tip * 0.48, 0.28),
        (nose.length, nose.tip, 0.15),
    )
    if team.code == "ORE-1":
        pg.draw.line(car, rgb(team.trim), (120, 48), (193, 48), 9)
        pg.draw.line(car, PAINT_WHITE, (120, 48), (193, 48), 6)
    if cover.scoop:
        shell(
            paint.cowl,
            (-1.05, 0.08, cover.profile[0]),
            (-0.55, cover.scoop, cover.profile[2]),
            (-0.14, cover.scoop, cover.roof),
        )
    for s in (-1, 1):
        for i in range(slots):
            pg.draw.line(
                car, black, (92 + i * 2, 48 + s * 16), (92 + i * 2, 48 + s * 23)
            )
        if not cover.scoop:
            pg.draw.rect(
                car, rgb(team.trim), (83, 43 + s * 15, 27, 10), border_radius=4
            )
            pg.draw.line(car, black, (109, 48 + s * 11), (109, 48 + s * 19), 2)
        pg.draw.line(car, black, (117, 48 + s * 11), (115, 48 + s * 17), 2)
        pg.draw.rect(car, black, (112, 43 + s * 18, 6, 10), border_radius=2)
        pg.draw.rect(car, rgb(paint.mirror), (113, 44 + s * 18, 5, 8), border_radius=2)
    pg.draw.ellipse(car, black, (91, 39, 28, 19))
    car_text(car, f"{number:02d}", 174, 48, 13, "code", rgb(team.ink), "center", max_w=13)
    return car


def _plan(number, head: HeadPose | None = None, missing=None):
    """Add the helmet at 40 px/m before zoom and rotation."""
    car = _plan_body(number, missing).copy()
    shell, band, stripe = (pg.Color(c << 8 | 255) for c in helmet_colours(number))
    axes = head_rotation(head)[:3, :3] if head is not None else None

    def point(x, y, height):
        # Project relative to the neck. An overhead view sees no vertical travel.
        if axes is None:
            return x, y
        dx, dy, _ = axes @ (x - 100, y - 48, height * 40)
        return round(dx + 100), round(dy + 48)

    pg.draw.circle(car, band, point(101, 48, 0.10), 8)
    pg.draw.circle(car, shell, point(101, 48, 0.16), 7)
    pg.draw.line(car, stripe, point(95, 48, 0.20), point(107, 48, 0.20), 3)
    pg.draw.line(car, (17, 22, 25), point(106, 43, 0.13), point(106, 53, 0.13), 3)
    return car


def _stripe(dst, x, y, index):
    body, trim = livery(index + 7)
    pg.draw.rect(dst, body, (x, y - 7, 12, 14))
    pg.draw.rect(dst, trim, (x, y + 2, 12, 5))


def _grid_titles(dst, seconds, delayed=False):
    """Leave the middle of the frame clear throughout the grid walk."""
    if delayed:
        label = "ENGINE STALLED" if seconds < RECRANK else "RESTARTING" if seconds < RECRANK + 2 else "CLEARING GRID"
        tv89.strip(dst, (28, H - 96, 318, 70))
        text(dst, "START DELAYED   /   #07", 46, H - 76, 17, "code", GOLD)
        text(dst, label, 46, H - 49, 24, "title", WHITE)
    elif seconds < 2.5:
        title = pg.Surface((325, 91), pg.SRCALPHA)
        text(title, "ADELAIDE 1995", 3, 15, 23, "title", GOLD, spacing=1)
        text(title, "STARTING GRID", 3, 48, 32, "title", WHITE, spacing=1)
        tv89.checks(title, 3, 71, 300, 6)
        title.set_alpha(round(255 * min(1, (2.5 - seconds) * 2)))
        dst.blit(title, (34, H - 124))
    tv89.strip(dst, (W - 170, H - 60, 142, 32))
    text(dst, "SPACE", W - 156, H - 44, 15, "code", GOLD)
    text(dst, "SKIP", W - 42, H - 44, 15, "code", WHITE, "right")


class AdelaideGP(TestSession):
    vintage = True
    grid_size = SIZE
    on_grid = True

    def __init__(self, track):
        self.race = GridRace(track, variation_seed=randbits(32))
        # Paint all 26 grid boxes on the software circuit before lights out.
        super().__init__(
            track, None, lambda _: None, team_engine=ENGINE, slots=self.race.cars
        )
        self.view_mode = 3

    @property
    def cars(self):
        return self.race.cars

    def post(self, message, kind):
        self.toast(message, 3.0)

    def reset(self, initial=False):
        super().reset(initial=True)
        if not initial:
            self.race = GridRace(self.track, variation_seed=randbits(32))
        self.hazards = []
        self.cam.incident = None
        self.cam.control_feed = False
        self.cam.media = None
        self.cam.wall_number = None
        self.cam.wall_timing = False
        self.cam.wall_since = 0.0
        self.cam.incident_path = self.rescue.road, self.rescue.normal, self.rescue.walls
        self.drill = False
        self.blockage = False
        self.start_order = tuple(self.race.order)
        self.follow(0 if initial else self.focus)
        self._fit_sigma_helmet()
        self.countdown = 360
        software = (
            self.classic
            or self.cam.overview
            or self.view_error
            or os.getenv("DOWNFORCE_SOFTWARE") == "1"
        )
        self.cam.grid_time = 0.0 if not software and available() else None
        self.cam.start_delay = self.stall_drill = False
        self._ignition_lead = 0.0
        self.finished = False
        self._crowd = None

    def follow(self, index):
        if index in self.race.retired:
            if not self.race.active:
                return
            index = self.race.order[0]
        self.focus = index
        self.car = self.race.cars[index]
        self.team_engine = self.car.engine_spec
        self.pilot = self.race.pilots[index]
        self.timer = self.race.timers[index]
        self.gas = self.pilot.gas

    @property
    def can_interview(self):
        winner = self.race.winner
        return (
            self.finished
            and winner is not None
            and self.race.finish[winner] is not None
            and not (self.classic or self.view_error)
            and os.getenv("DOWNFORCE_SOFTWARE") != "1"
        )

    def open_media(self, channel):
        if (self.classic or self.view_error or os.getenv("DOWNFORCE_SOFTWARE") == "1"
                or (self.cam.overview and channel != PRESS)):
            self.toast("TV cameras available in 3D")
        elif self.countdown:
            self.toast("TV cameras available after lights out")
        elif (channel == PRESS and self.can_interview) or (channel != PRESS and not self.finished):
            self.cam.overview = False
            self.cam.control_feed = False
            self.cam.incident = None
            self.cam.wall_number = None
            self.cam.media = Broadcast(channel, self.race, self.focus)

    @property
    def pedal_camera_available(self):
        cam = self.cam
        return (
            cam.grid_time is None
            and cam.media is None
            and cam.wall_number is None
            and cam.incident is None
            and not cam.control_feed
            and super().pedal_camera_available
        )

    def key(self, key):
        if key == pg.K_b and pg.key.get_mods() & pg.KMOD_SHIFT:
            if not self.race.director.black_flag(self.race, self.focus):
                self.toast("Choose a running car without a black flag")
            return
        if key == pg.K_F10:
            if self.cam.media:
                self.cam.media = None
            else:
                self.open_media(PRESS if self.finished else PIT)
            return
        if self.cam.media:
            if key == pg.K_SPACE:
                self.cam.media.cut()
                self.cam.media.advance(0, self.race, self.focus)
                return
            if not self.finished and key in (pg.K_1, pg.K_2, pg.K_3):
                self.open_media({pg.K_1: PIT, pg.K_2: BOOTH_VIEW, pg.K_3: CONTROL}[key])
                return
            if key in (pg.K_F1, pg.K_F5, pg.K_F6, pg.K_v, pg.K_c, pg.K_x, pg.K_TAB, pg.K_F3):
                self.cam.media = None
        if key == pg.K_F1:
            if self.cam.wall_number is not None:
                self.cam.wall_number = None
            elif self.classic or self.view_error or self.cam.overview:
                self.toast("Pit wall camera available in 3D")
            elif self.countdown:
                self.toast("Pit wall camera available after the start")
            else:
                self.cam.control_feed = False
                self.cam.incident = None
                self.cam.wall_number = self.focus + 7
                self.cam.wall_timing = False
                self.cam.wall_since = self.elapsed
            return
        if self.cam.wall_number is not None:
            if key == pg.K_t:
                self.cam.wall_timing = not self.cam.wall_timing
                self.cam.wall_since = self.elapsed
                return
            if key == pg.K_F2:
                i = self.cam.wall_number - 7
                calls = self.race.wall_calls
                if i in self.race.retired or self.race.finish[i] is not None:
                    self.toast("Choose a running car")
                elif any(self.elapsed - calls.get(j, -math.inf) < CALL_TIME for j in (i, i ^ 1)):
                    self.toast("Crew already on standby")
                else:
                    calls[i] = self.elapsed
                    self.cam.wall_timing = False
                    self.cam.wall_since = self.elapsed
                return
        if key == pg.K_F4:
            if not self.countdown or self.cam.start_delay:
                self.toast("Select a stall before the start")
            elif self.classic or self.view_error or self.cam.overview:
                self.toast("Stall drill available in the 3D race view")
            else:
                self.stall_drill = not self.stall_drill
                self.toast("Start delay   /   #07" if self.stall_drill else "Stall drill cancelled")
            return
        if key == pg.K_F5:
            if self.countdown:
                director = self.race.director
                director.enabled = not director.enabled
                self.toast("Safety car enabled" if director.enabled else "Safety car disabled")
            elif self.classic or self.view_error or self.cam.overview:
                self.toast("Race Control camera available in 3D")
            else:
                self.cam.incident = None
                self.cam.wall_number = None
                self.cam.control_feed = not self.cam.control_feed
            return
        if key in (pg.K_F7, pg.K_F9):
            if not self.countdown:
                self.toast("Select a drill before lights out")
            elif self.classic or self.view_error or self.cam.overview:
                self.toast("Drills available in the 3D race view")
            else:
                red = key == pg.K_F9
                self.drill = not self.drill or self.blockage != red
                self.blockage = self.drill and red
                label = "Red flag" if red else "Medical"
                self.toast(f"{label} drill on lap one   /   #08" if self.drill else "Drill cancelled")
            return
        if key == pg.K_F6:
            self.cam.control_feed = False
            self.cam.wall_number = None
            if self.cam.incident is not None:
                self.cam.incident = None
            elif self.classic or self.view_error or self.cam.overview:
                self.toast("Incident camera available in the 3D race view")
            else:
                self.cam.incident = next(iter(subjects(self.rescue, self.elapsed)), None)
                if self.cam.incident is None:
                    self.toast("No active incident")
            return
        if key in (pg.K_SPACE, pg.K_RETURN, pg.K_KP_ENTER):
            self._lights()
            return
        if key in (pg.K_LEFTBRACKET, pg.K_LEFT, pg.K_RIGHTBRACKET, pg.K_RIGHT):
            self._lights()
            self.cam.incident = None
            self.cam.control_feed = False
            order = [i for i in self.race.order if i not in self.race.retired]
            if not order:
                return
            step = -1 if key in (pg.K_LEFTBRACKET, pg.K_LEFT) else 1
            if self.focus in order:
                self.follow(order[(order.index(self.focus) + step) % len(order)])
            else:
                self.follow(order[0])
            if self.cam.wall_number is not None:
                self.cam.wall_number = self.focus + 7
                self.cam.wall_since = self.elapsed
            if self.cam.media and self.cam.media.channel == PIT:
                self.open_media(PIT)
        else:
            if key in (pg.K_v, pg.K_c, pg.K_x, pg.K_TAB, pg.K_F3):
                self._lights()
                self.cam.incident = None
                self.cam.control_feed = False
                self.cam.wall_number = None
            super().key(key)

    def field(self):
        for i in self.race.active:
            yield i, self.race.cars[i]

    def nearby(self, listener):
        """Reserve the detailed engine model for the closest cars."""
        x, y = listener.station[:2] if listener.station else (self.car.x, self.car.y)
        # The other running cars keep their own exhaust and Doppler in the
        # shared spectator mix. Onboard and start-up retain their old budget.
        spectator = listener.mode in ("trackside", "broadcast") and not self.countdown
        limit = 6 if spectator else 3
        sources = sorted(
            (math.hypot(c.x - x, c.y - y), i)
            for i, c in self.field()
            if c is not self.car
        )
        traffic = []
        for distance, i in sources:
            car = self.race.cars[i]
            if distance < 140 and len(traffic) < limit:
                traffic.append((car, self.race.pilots[i].gas))
            else:
                car.strikes = ()
        return traffic

    def engine_switches(self):
        if not self.countdown:
            return crash_stops(self.cars, self.elapsed, self.race.retired_at.items())
        t = self.cam.grid_time
        if self.cam.start_delay:
            car = self.cars[STALL_NUMBER - 7]
            if t < RECRANK:
                return {car: Switch(t, off=True)}
            return {car: Switch(t - RECRANK)} if t < RECRANK + START_TIME else {}
        # Seek to the mechanic's cue. An early skip starts the same sequence
        # at the lights. A late skip carries on without a second ignition.
        countdown = self.countdown - (self._ignition_lead if t is None else t - CRANK) / DT
        switches = {}
        for start in range(0, self.grid_size, 6):
            switches.update(grid_starts(self.cars[start : start + 6], countdown))
        for i in self.race.retired:
            switches.pop(self.cars[i], None)
        return switches

    def _lights(self):
        if self.cam.grid_time is not None:
            self._ignition_lead = (
                START_TIME + 1 if self.cam.start_delay else max(0, self.cam.grid_time - CRANK)
            )
            self.cam.grid_time = None
            self.cam.start_delay = False

    def tick(self, seconds, throttle, brake, steer):
        self.ttl = max(0.0, self.ttl - seconds)
        self.accum += seconds
        while not self.finished:
            if self.cam.grid_time is not None:
                duration = DELAY if self.cam.start_delay else DURATION
                end = self.cam.grid_time + self.accum
                if end < duration and not math.isclose(end, duration):
                    self.cam.grid_time = end
                    self.accum = 0.0
                    return
                # Only the part of this frame after the cut belongs to the lights.
                self.accum = max(0.0, end - duration)
                self.cam.grid_time = duration
                self._lights()
            if self.accum < DT - 1e-12:
                break
            self.accum = max(0.0, self.accum - DT)
            if self.countdown:
                self.countdown -= 1
                if self.stall_drill and self.countdown <= 120:
                    self.stall_drill = False
                    if not (self.classic or self.view_error or self.cam.overview):
                        # Abort before green. Both the retry and the full
                        # replacement light sequence precede physics tick 1.
                        self.countdown = 360
                        self.cam.start_delay = True
                        self.cam.grid_time = 0.0
                continue
            before = self.race.active
            passes = len(self.race.passes)
            self.race.step(dispatch=self.rescue)
            self.elapsed = self.race.elapsed
            for hit in self.race.npc_hits:
                if hit.elapsed == self.elapsed:
                    self.post(npc_contact.report(hit), "race")
            for move in self.race.passes[passes:]:
                self.spectator_events.passed(
                    move.time, self.cars[move.driver], self.cars[move.rival],
                    (move.driver + 7, move.rival + 7),
                )
            if self.drill and stage_drill(self.race):
                self.drill = False
                if self.blockage:
                    self.race.director.blocked.add(DRILL_DRIVER)
                    self.blockage = False
                if (self.cam.wall_number is None and not self.cam.media and not self.classic
                        and not self.view_error and not self.cam.overview):
                    self.cam.incident = DRILL_DRIVER
                    self.cam.control_feed = False
            self.spectator_events.impacts(self.elapsed, self.cars, before)
            self.rescue.grid_tick(self)
            if (self.focus in self.race.retired and self.race.active
                    and not wheel_loss.just_lost(self.car, self.elapsed)):
                self.follow(self.race.order[0])
            if self.race.ticks % 2 == 0:
                self._tyre_marks()
            self.gas = self.pilot.gas
            self.finished = self.race.finished
        if self.cam.media:
            if self.finished:
                self.cam.media = None
            else:
                self.cam.media.advance(seconds, self.race, self.focus)

    def _tyre_marks(self):
        """Sample at film rate. A lightly loaded inside wheel can spin on
        nearly every exit. Paint a pair of tracks only for an axle slide.
        """
        for i, car in self.field():
            braking = car._long_g < -0.45
            slip = car.slip
            if slip >= 0.36:
                left, right = car._contacts[:2] if braking else car._contacts[2:]
                # Normalised lateral and longitudinal demands at each patch.
                demand = min(max(abs(w[2]), abs(w[3])) for w in (left, right))
                slip = min(slip, max(0, (demand - 1) * 1.7))
            self.cam.trails.capture(i, car, self.elapsed, braking, slip=slip)

    def _software(self, dst, wide):
        cam = self.cam
        cam.draw(dst, self.car, wide)
        draw_hazards(dst, cam, self.hazards, self.elapsed)
        bounds = dst.get_rect().inflate(6 * cam.ppm, 6 * cam.ppm)
        for i, car in enumerate(self.cars):
            if i not in self.race.active and not wheel_loss.just_lost(car, self.elapsed):
                continue
            point = cam.screen((car.x, car.y))
            if cam.overview:
                pg.draw.circle(dst, DARK, point, 6)
                pg.draw.circle(dst, livery(i + 7)[1], point, 4)
            elif bounds.collidepoint(point):
                angle = car.heading + cam.angle
                number = i + 7
                plan = _plan(number, car.neck.pose(number), car.wheel_loss.corner if car.wheel_loss else None)
                sprite = pg.transform.rotozoom(plan, -math.degrees(angle), cam.ppm / 40)
                rect = sprite.get_rect(center=point)
                dst.blit(sprite, rect)
                draw_disc_glow(
                    dst, rect.center, cam.ppm, angle, classic_disc_glow(car),
                    axles=_PLAN_DISC_AXLES, half_track=29 / 40,
                )
        if not cam.overview:
            draw_loose_wheels(dst, cam, self.cars, self.elapsed)
            draw_wheel_pickups(dst, cam, self.race.wheel_pickups, self.elapsed, self.race.npc_hits)
        if cam.overview:
            point = cam.screen((self.car.x, self.car.y))
            pg.draw.circle(dst, MINT, point, 11, 3)
            text(dst, f"#{self.focus + 7:02}", point.x + 16, point.y, 18, "code", WHITE)

    def _tower(self, dst):
        race, order = self.race, self.race.order
        rank = order.index(self.focus)
        lead = min(race.progress[order[0]], race.laps * race.distance)
        first = max(0, min(rank - 2, len(order) - 5))
        tv89.plate(dst, (20, 19, 252, 222))
        lap = min(self.timer.laps + 1, race.laps)
        text(dst, "ADELAIDE", 34, 43, 21, "title", WHITE, max_w=121)
        text(dst, f"LAP {lap}/{race.laps}", 255, 43, 18, "code", GOLD, "right", 90)
        rule(dst, 25, 63, 266, 63, tv89.RULE, 2)
        for x, label in ((34, "POS"), (106, "CAR"), (192, "TO P1")):
            text(dst, label, x, 78, 14, "code", GOLD, spacing=1)
        for pos in range(first, first + 5):
            i = order[pos]
            y = 105 + (pos - first) * 29
            selected = i == self.focus
            if selected:
                pg.draw.rect(dst, NAVY, (25, y - 13, 242, 28))
                pg.draw.rect(dst, GOLD, (25, y - 13, 4, 28))
            rule(dst, 25, y - 14, 266, y - 14, tv89.RULE, 2)
            _stripe(dst, 83, y, i)
            text(dst, f"{pos + 1:02}", 35, y, 18, "code", GOLD if selected else MINT)
            text(dst, f"#{i + 7:02}", 106, y, 18, "code", WHITE)
            ink = GOLD if selected else WHITE
            if i in race.retired:
                gap = "DSQ" if race.reasons[i] == "Disqualified" else "OUT " + _OUT.get(race.reasons[i], "")
                ink = ORANGE
            elif i in race.director.black_flags:
                gap = "IN PITS" if i in race.pit_returns else "BOX"
                ink = ORANGE
            elif race.finish[i] is not None:
                gap = "FLAG"
            elif pos:
                gap = f"+{max(0, lead - race.progress[i]):.0f} m"
            else:
                gap = "LEADER"
            text(dst, gap, 255, y, 16, "code", ink, "right", max_w=97, cache=False)

    def _drill_hint(self, dst, y):
        enabled = self.race.director.enabled
        tv89.strip(dst, (W - 283, y, 255, 111))
        for row, (key, label, active) in enumerate((
            ("F4", "STALL DRILL  #07", self.stall_drill),
            ("F5", "SAFETY CAR   " + ("ON" if enabled else "OFF"), enabled),
            ("F7", "MEDICAL DRILL", self.drill and not self.blockage),
            ("F9", "RED FLAG DRILL", self.blockage),
        )):
            line = y + 18 + row * 25
            text(dst, key, W - 270, line, 16, "code", GOLD)
            text(dst, label, W - 226, line, 16, "code", GOLD if active else WHITE, max_w=172)
            if active:
                pg.draw.circle(dst, GOLD, (W - 44, line), 4)

    def _status(self, dst):
        control = self.race.director
        phase = control.phase
        if phase == "racing":
            return
        caption = NAMES[phase]
        if phase == "restart":
            caption += f"   {max(1, math.ceil(4 - self.elapsed + control.since))}"
        elif phase in ("yellow", "double") and self.focus not in control.restricted:
            caption = "LOCAL YELLOW" if phase == "yellow" else "LOCAL DOUBLE YELLOW"
        colour = RED if phase in ("red", "restart") else MINT if phase == "green" else GOLD
        tv89.strip(dst, (W//2-196, 20, 392, 42))
        pg.draw.rect(dst, colour, (W//2-181, 32, 26, 18))
        if phase == "double":
            pg.draw.rect(dst, colour, (W//2-186, 27, 26, 18), 2)
        text(dst, caption, W//2+17, 41, 18, "code", WHITE, "center", max_w=326)

    def _black_flag_status(self, dst):
        race = self.race
        orders = race.director.black_flags
        if orders:
            target = self.focus if self.focus in orders else next(iter(orders))
            instruction = "IN PITS" if target in race.pit_returns else "RETURN TO PITS"
            caption = f"#{target + 7:02}  BLACK FLAG / {instruction}"
            if len(orders) > 1:
                caption += f"  +{len(orders) - 1}"
        else:
            recent = (i for i, stamp in race.retired_at.items()
                      if race.reasons[i] == "Disqualified" and self.elapsed - stamp < 5)
            target = max(recent, key=race.retired_at.get, default=None)
            if target is None:
                return
            caption = f"#{target + 7:02}  DISQUALIFIED"
        tv89.strip(dst, (W//2-226, 66, 452, 39))
        flag = (W//2-213, 77, 26, 17)
        pg.draw.rect(dst, (0, 0, 0), flag)
        pg.draw.rect(dst, WHITE, flag, 1)
        text(dst, caption, W//2+16, 85, 18, "code", WHITE, "center", max_w=390)

    def _offence_status(self, dst):
        latest = self.race.director.last_offence
        if latest is None:
            return False
        stamp, driver, offence = latest
        if self.elapsed - stamp >= 5:
            return False
        label = f"#{driver + 7:02}  {offence.reason.upper()}"
        if not offence.black_flag:
            label = f"#{driver + 7:02}  WARNING {offence.strikes}/{STRIKE_LIMIT}  /  {offence.reason.upper()}"
        width = min(556, len(label) * 10 + 32)
        tv89.strip(dst, ((W - width) // 2, 107, width, 38))
        text(dst, label, W // 2, 126, 18, "code", GOLD, "center", max_w=width - 20)
        return True

    def _team_panel(self, dst):
        view = self.view
        pair = view.pair
        team = team_for(view.number)
        stage = view.stage
        event = priority(pair)
        if event and event.status == "OUT":
            stage = f"#{event.number:02}   {event.reason.upper()}"
        elif event and event.status == "WIN":
            stage = f"#{event.number:02}   VICTORY"
        elif any(row.drill for row in pair):
            stage = "PIT CALL DRILL"
        elif event and event.status == "PASS":
            stage = f"#{event.number:02}   OVERTAKE"
        tv89.strip(dst, (20, H - 89, 409, 69))
        _stripe(dst, 38, H - 66, view.number - 7)
        text(dst, f"{team.constructor.upper()}   /   #{view.number:02}", 62, H-66,
             18, "code", WHITE, max_w=218)
        text(dst, stage, 410, H-66, 15, "code", GOLD, "right", max_w=135)
        for i, row in enumerate(pair):
            pos = f"P{row.position:02}" if row.position else "OUT"
            last = lap_time(row.lap_ms / 1000) if row.lap_ms is not None else "–:––.–––"
            tint = GOLD if row.number == view.number else WHITE
            text(dst, f"{row.number:02}  {pos}  {last}", 38 + 198 * i, H-39,
                 16, "code", tint, max_w=178)
        tv89.strip(dst, (W-460, H-89, 440, 69))
        text(dst, "F1  RETURN     [ ]  DRIVER     T  " + ("AUTO" if self.cam.wall_timing else "TIMING"),
             W-440, H-66, 16, "code", WHITE, max_w=400)
        text(dst, "F2  CALL MECHANICS    /    DRILL", W-440, H-39, 16, "code", GOLD, max_w=400)
        if self.ttl > 0:
            tv89.strip(dst, (W//2-165, H-63, 330, 40))
            text(dst, self.notice, W//2, H-43, 16, "code", WHITE, "center", max_w=306)

    def draw(self, dst, muted):
        if not self.race.active:
            # No camera target remains behind the final classification.
            self.view = None
            dst.fill(DARK)
            return
        wide = max(0.0, 1 - self.elapsed / 2)
        incidents = subjects(self.rescue, self.elapsed)
        if self.cam.incident not in incidents:
            self.cam.incident = None
        self.view = None if self.cam.overview else self._circuit(dst, wide)
        if self.view is None:
            self.cam.incident = None
            self.cam.control_feed = False
            self.cam.wall_number = None
            self.cam.media = None
            self._lights()
            self._software(dst, wide)
        elif self.cam.grid_time is not None:
            _grid_titles(dst, self.cam.grid_time, self.cam.start_delay)
            if not self.cam.start_delay:
                self._drill_hint(dst, H - 183)
            return
        if self.cam.media:
            from .media_panel import draw

            draw(dst, self.cam.media, muted)
            self._black_flag_status(dst)
            self._offence_status(dst)
            return
        if self.finished:
            # The result sheet replaces the live instruments and key hints.
            dst.fill((93, 116, 116), special_flags=pg.BLEND_RGB_MULT)
            return
        self._status(dst)
        self._black_flag_status(dst)
        offence_visible = self._offence_status(dst)
        if self.cam.overview:
            text(dst, "ADELAIDE   /   DF-89", 28, 30, 21, "title", WHITE)
            text(dst, "TAB   RETURN", W - 28, 30, 18, "code", WHITE, "right")
            return
        if self.cam.wall_number is not None:
            self._team_panel(dst)
            return
        if self.cam.control_feed:
            tv89.strip(dst, (18, H - 60, 630, 42))
            text(dst, self.view.stage, 32, H - 39, 18, "code", GOLD, max_w=222)
            text(dst, f"SHIFT+B  BLACK FLAG #{self.focus + 7:02}", 410, H - 39, 16, "code", WHITE, "center")
            text(dst, "F5  RETURN", 632, H - 39, 16, "code", WHITE, "right")
            return
        if self.cam.incident is not None:
            tv89.strip(dst, (18, H - 60, 448, 42))
            label = f"#{self.cam.incident + 7:02}   {self.view.stage}"
            text(dst, label, 32, H - 39, 18, "code", GOLD, max_w=304)
            text(dst, "F6  RETURN", 452, H - 39, 16, "code", WHITE, "right")
            return
        if self.countdown:
            self._drill_hint(dst, 140)
        elif self.view and (incidents or self.race.director.phase != "racing" or self.elapsed < 5):
            tv89.strip(dst, (W - 236, 187, 218, 116 if incidents else 90))
            text(dst, "F1   PIT WALL", W - 127, 205, 16, "code", GOLD, "center")
            text(dst, "F5   RACE CONTROL", W - 127, 231, 16, "code", GOLD, "center")
            if incidents:
                text(dst, "F6   INCIDENT CAM", W - 127, 257, 16, "code", GOLD, "center")
            text(dst, "F10  MEDIA", W - 127, 283 if incidents else 257, 16, "code", GOLD, "center")
        self._tower(dst)
        race = self.race
        tv89.strip(dst, (W - 276, 19, 256, 114), alpha=108)
        for n, (label, value) in enumerate(
            (
                ("RACE", lap_time(self.elapsed)),
                ("BEST LAP", lap_time(self.timer.best)),
                ("PASSES", len(race.passes)),
                ("CONTACTS", race.contacts),
            )
        ):
            y = 36 + n * 26
            text(dst, label, W - 262, y, 17, "code", GOLD, max_w=108, spacing=1)
            text(dst, value, W - 34, y, 21, "code", WHITE, "right", 116, cache=n != 0)
        # Confirm a pass only once the traffic model records it as complete.
        if race.passes and self.elapsed - race.passes[-1].time < 3:
            move = race.passes[-1]
            tv89.strip(dst, (W - 274, 137, 254, 40))
            _stripe(dst, W - 261, 157, move.driver)
            _stripe(dst, W - 44, 157, move.rival)
            message = f"#{move.driver + 7:02} PASSES #{move.rival + 7:02}"
            text(dst, message, W - 147, 157, 17, "code", GOLD, "center", 186)
        if self.countdown or self.elapsed < 1:
            tv89.strip(dst, (537, 17, 206, 58))
            for n in range(3):
                colour = (
                    MINT
                    if not self.countdown
                    else (ORANGE if self.countdown <= (3 - n) * 120 else (71, 54, 47))
                )
                pg.draw.circle(dst, colour, (586 + 54 * n, 46), 17)
        if not self.view or self.view_mode != 3:
            self._gauges(dst)
        show_helmet = self.view and self.focus == 0
        show_pedals = self.view and self.pedal_camera_available
        number = self.focus + 7
        team = team_for(number)
        dst.blit(tv89.helmet(number), (26, H - 119))
        text(dst, f"#{number:02}", 94, H - 102, 23, "code", GOLD)
        name = text(dst, team.constructor.upper(), 156, H - 102, 23, "code", WHITE, max_w=211)
        text(dst, f"({race.order.index(self.focus) + 1})", name.right + 16, H - 102, 21,
             "code", WHITE)
        text(dst, f"DF-89   /   {team.code.upper()}", 94, H - 76, 17, "code", GOLD)
        keys = []
        if show_helmet:
            keys.append("H  HELMET")
        if show_pedals:
            keys.append("0  PEDALS")
        keys.append("[ ]  CHANGE CAR")
        if not self.countdown:
            keys.append("SHIFT+B  BLACK FLAG")
        width = 175 + 113 * (len(keys) - 1)
        tv89.strip(dst, (20, H - 57, width, 36))
        text(dst, "    ".join(keys), 32, H - 39, 15, "code", WHITE, max_w=width - 24)
        tv89.strip(dst, (W - 371, H - 57, 351, 36))
        mode = CAMERAS[self.view_mode] if self.view else "CLASSIC"
        hint = f"V  {mode}    TAB  MAP    ESC  PAUSE"
        if self.view and self.view_mode == 5:
            hint = self.helicopter_hint()
        text(dst, hint, W - 196, H - 39, 15, "code", WHITE, "center", max_w=328)
        if self.ttl > 0 and not offence_visible:
            width = min(556, len(self.notice) * 10 + 32)
            tv89.strip(dst, ((W - width) // 2, 107, width, 38))
            text(
                dst,
                self.notice,
                W // 2,
                126,
                18,
                "code",
                GOLD,
                "center",
                max_w=width - 20,
            )
        if muted:
            tv89.strip(dst, (W - 133, H - 103, 113, 35))
            text(dst, "M  MUTED", W - 77, H - 85, 15, "code", GOLD, "center")

    def classification(self, dst):
        race = self.race
        tv89.plate(dst, (100, 55, 1080, 658), (13, 100, 154))
        tv89.checks(dst, 142, 87, 48, 8)
        text(dst, "ADELAIDE   /   DF-89", 207, 98, 32, "title", WHITE)
        summary = f"{race.laps} LAPS     {len(race.passes)} PASSES     {race.contacts} CONTACTS"
        if race.retired:
            disqualified = sum(race.reasons[i] == "Disqualified" for i in race.retired)
            if disqualified:
                summary += f"     {disqualified} DSQ"
            if not race.active:
                summary += "     NO FINISHERS"
            elif len(race.retired) > disqualified:
                summary += f"     {len(race.retired) - disqualified} DNF"
        text(dst, summary, 1136, 100, 18, "code", GOLD, "right", max_w=555)
        rule(dst, 143, 134, 1136, 134, tv89.RULE, 2)
        winner = race.finish[race.winner] if race.winner is not None else None
        for x, start in ((143, 0), (660, 13)):
            for offset, label in (
                (0, "POS"),
                (68, "CAR"),
                (150, "GAIN"),
                (244, "BEST LAP"),
                (370, "TIME / GAP"),
            ):
                text(dst, label, x + offset, 158, 15, "code", GOLD, spacing=1)
            for row, i in enumerate(race.order[start : start + 13]):
                pos, y = start + row, 193 + row * 32
                rule(dst, x - 7, y - 16, x + 480, y - 16, tv89.RULE)
                colour = WHITE
                if i == self.focus or i == race.winner:
                    colour = GOLD if i == race.winner else MINT
                    pg.draw.rect(dst, NAVY, (x - 7, y - 15, 487, 31))
                    pg.draw.rect(dst, colour, (x - 7, y - 15, 4, 31))
                _stripe(dst, x + 46, y, i)
                if race.reasons[i] == "Disqualified":
                    gap = "DSQ"
                elif i in race.retired:
                    gap = "DNF " + _OUT.get(race.reasons[i], "")
                elif winner is None or race.finish[i] is None:
                    gap = "--"
                else:
                    gap = f"+{race.finish[i] - winner:.3f}" if pos else lap_time(winner)
                for offset, label in (
                    (0, "--" if race.reasons[i] == "Disqualified" else f"{pos + 1:02}"),
                    (68, f"#{i + 7:02}"),
                    (150, "--" if i in race.retired else f"{self.start_order.index(i) - pos:+d}"),
                    (244, lap_time(race.timers[i].best)),
                    (370, gap),
                ):
                    text(dst, label, x + offset, y, 17, "code", colour, max_w=108)
        rule(dst, 143, 610, 1136, 610, tv89.RULE, 2)
