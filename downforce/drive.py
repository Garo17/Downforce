"""Solo tests and head-to-head racing, with a shared camera and instruments."""

import math
import os
from contextlib import suppress
from dataclasses import replace
from secrets import randbits

import pygame as pg

from . import npc_contact, tv89, wheel_loss, wheel_recovery
from .brake_setup import setup_at
from .brakes import Brakes
from .car_art import classic_disc_glow, draw_car, draw_loose_wheels, draw_wheel_pickups
from .draw import (
    DARK,
    GOLD,
    INK,
    LINE,
    PAPER,
    RED,
    WHITE,
    H,
    W,
    arrow,
    boost_meter,
    flag,
    lap_time,
    route_image,
    rule,
    text,
)
from .driver_1989_mesh import SIGMA_NUMBER
from .driver_gestures import GRID_WARNING_TIME, gesture, note_contact
from .duel import grid, resolve
from .engine_specs import ENGINES, dashboard_revs, for_number, is_1989, rpm_for
from .garage import track_name
from .gear_setup import check_pair as check_gears
from .ignition_audio import START_TIME, Switch, grid_starts, revs
from .incidents import measured_contact
from .neural import MULTIPLIER, Driver
from .race import Race
from .scene3d import Pose
from .scenery import Camera, change_view
from .spectator_events import SpectatorEvents
from .track import LapTimer
from .vehicle import Car
from .visor import CLEAR

DT = 1 / 120
PANEL_TOP_1989 = H - 188
Vec = pg.Vector2
ORANGE = (250, 102, 57)
SILVER = (186, 196, 177)
MINT = (98, 226, 174)
CAMERAS = {1: "CHASE", 3: "COCKPIT", 4: "TRACKSIDE", 0: "GRANDSTAND", 2: "OVERHEAD", 5: "HELICOPTER"}


def controls(pressed):
    return (
        float(pressed[pg.K_w] or pressed[pg.K_UP]),
        float(pressed[pg.K_s] or pressed[pg.K_DOWN]),
        int(pressed[pg.K_d] or pressed[pg.K_RIGHT]) - int(pressed[pg.K_a] or pressed[pg.K_LEFT]),
    )


def _plate(dst, box, fill=DARK):
    r = pg.Rect(box)
    pg.draw.rect(dst, (28, 38, 27), r.move(3, 4), border_radius=4)
    pg.draw.rect(dst, fill, r, border_radius=4)
    pg.draw.rect(dst, (94, 103, 83), r, 1, border_radius=4)
    return r


def _instruments(v10=False):
    panel = pg.Surface((W, H), pg.SRCALPHA)
    # The V10 sound model has its own 15,500 rpm redline.
    center = Vec(541, 688)
    _plate(panel, (537, 639, 253, 93))
    pg.draw.circle(panel, (31, 36, 32), center + (2, 3), 72)
    pg.draw.circle(panel, (191, 187, 164), center, 71)
    pg.draw.circle(panel, (77, 83, 75), center, 68)
    pg.draw.circle(panel, (16, 28, 29), center, 65)
    ticks = 32 if v10 else 44
    for i in range(ticks + 1):
        d = Vec(1, 0).rotate(135 + i / ticks * 270)
        a = center + d * 60
        b = center + d * (51 if not i % 4 else 56)
        cl = ORANGE if i >= (29 if v10 else 38) else WHITE
        pg.draw.line(panel, cl, a, b, 2 if i % 4 == 0 else 1)
        if i % 4 == 0:
            text(panel, i // (2 if v10 else 4), *(center + d * 41), 14, "code", cl, "center")
    text(panel, "x 1000", 541, 712, 11, "code", SILVER, "center")
    text(panel, "RPM", 541, 725, 12, "code", SILVER, "center")
    text(panel, "KM/H", 670, 712, 14, "code", SILVER, "center", spacing=2)
    rule(panel, 716, 654, 716, 716, (90, 108, 102))
    text(panel, "GEAR", 751, 712, 14, "code", SILVER, "center", spacing=1)
    return panel


class TestSession:
    race = rival = None
    focus = 0
    pilot = None
    car_type = Car
    vintage = False
    on_grid = False
    finished = False
    impact = False
    countdown = 0

    def __init__(self, track, best, save_best, *, team_engine=None, suspension=None, brake_setup=None, gear_setup=None, slots=None):
        check_gears(gear_setup)
        self.gear_setup = gear_setup
        self.brake_setup = brake_setup
        self.suspension = suspension
        self.team_engine = team_engine
        self.track = track
        self.timer = LapTimer(track)
        self.timer.best = best
        self.save_best = save_best
        self.cam = Camera(track, (W, H), slots if slots is not None else self.on_grid)
        self.cam.zoom = 20.0
        self.render3d = None
        self.view_mode = 1
        self.classic = False
        self.view_error = ""
        self.sigma_helmet = False
        self.name = track_name(track.path).upper()
        self.v10 = self.vintage or team_engine == ENGINES["V10"]
        self.dashboard = None if self.vintage else _instruments(self.v10)
        self.map_rect = pg.Rect(W - 229, 17, 212, 132)
        self.mini, self.origin, self.k = route_image(
            track, self.map_rect, DARK, WHITE, ORANGE, False, 3
        )
        self.reset(initial=True)

    def close(self):
        if self.render3d is not None:
            renderer, self.render3d = self.render3d, None
            with suppress(Exception):
                renderer.close()

    def _fallback(self, exc):
        self.close()
        self.view_error = str(exc).split("\n")[0][:48] or "Renderer stopped"
        self.toast("Software view  /  " + self.view_error, 4)

    def field(self):
        yield 0, self.car
        if self.rival:
            yield 2, self.rival

    def loose_wheel_field(self):
        return self.field()

    def _fit_sigma_helmet(self):
        # In the grid race the camera may currently follow another car.
        sigma = self.race.cars[0] if self.on_grid else self.car
        sigma.visor = CLEAR if self.sigma_helmet else None

    def _circuit(self, dst, wide):
        if self.classic or self.view_error:
            return None
        if os.getenv("DOWNFORCE_SOFTWARE") == "1":
            self.view_error = "Software mode selected"
            return None
        try:
            if self.render3d is None:
                from .renderer3d import CircuitRenderer

                self.render3d = CircuitRenderer(self.track, grid_size=self.grid_size)
            renderer = self.render3d
            grid_walk = getattr(self.cam, "grid_time", None) is not None
            if grid_walk and self._parked_poses is not None:
                poses = self._parked_poses
            else:
                race = self.race
                winner = race.winner if race else None
                winning_car = race.cars[winner] if winner is not None else None
                finish = race.finish[winner] if winner is not None else None
                victory_age = self.elapsed - finish if finish is not None else None
                poses = tuple(
                    Pose.sample(
                        i, car, renderer.terrain, elapsed=self.elapsed,
                        victory_age=victory_age if car is winning_car else None,
                    )
                    for i, car in self.field()
                )
                self._parked_poses = poses if grid_walk else None
            if grid_walk and self.cam.start_delay:
                from .grid_walk import STALL_NUMBER

                warning = gesture("stall", self.cam.grid_time, GRID_WARNING_TIME)
                if warning:
                    poses = tuple(
                        replace(p, gesture=warning) if p.number == STALL_NUMBER else p for p in poses
                    )
            if self.track.adelaide and self.race:
                from .adelaide_event import Signals

                self.cam.signals = None if grid_walk else Signals.sample(self.race, self.countdown)
            conditions = None
            intervention = self.rescue and (
                self.rescue.calls or self.rescue.medical or self.rescue.recoveries
                or self.rescue.clearances or getattr(self, "hazards", ())
            )
            loose = any(wheel_loss.active(car.wheel_loss, self.elapsed) for _, car in self.loose_wheel_field())
            crew = self.wheel_pickups or self.npc_hits or getattr(self.race, "wheel_pickups", ())
            if intervention or loose or crew or getattr(self.race, "npc_hits", ()) or self.spectator_events.recent:
                from .storm import Conditions

                conditions = Conditions.sample(self, self.focus)
                if self.rescue:
                    poses += tuple(self.rescue.parked(self, renderer.terrain, self.elapsed))
            stopped = wheel_loss.just_lost(self.car, self.elapsed) and not any(
                p.number == self.focus + 7 for p in poses
            )
            if stopped:
                poses += (Pose.sample(self.focus, self.car, renderer.terrain, elapsed=self.elapsed),)
            if self.sigma_helmet:
                # Apply after retrieving cached grid poses so H also works
                # during the walk and never changes a previous press photo.
                poses = tuple(
                    replace(p, sigma_helmet=True) if p.number == SIGMA_NUMBER else p for p in poses
                )
            # The aircraft is already flying while the cars wait for the lights.
            self.cam.flight_time = self.elapsed - self.countdown * DT
            if grid_walk:
                from .grid_walk import DELAY, DURATION

                duration = DELAY if self.cam.start_delay else DURATION
                self.cam.flight_time += self.cam.grid_time - duration
            mode = 1 if wheel_loss.just_lost(self.car, self.elapsed) and not self.car.speed else self.view_mode
            cockpit = mode == 3 and not grid_walk
            if cockpit:
                from .cockpit import instruments, panel_1989

                rpm = self._gauge_rpm()
                self.cam.panel_1989 = panel_1989(self.car, 0, rpm=rpm, number=self.focus + 7)
            view = renderer.draw(dst, self.cam, poses, self.focus, mode, wide, 0, conditions)
            self.cam.angle = view.angle
            if cockpit and getattr(view, "incident", False) is not True:
                instruments(
                    dst,
                    self.car,
                    renderer.mirror,
                    0,
                    rpm=rpm,
                    v10=self.v10,
                    number=self.focus + 7,
                    view=view,
                )
            return view
        except Exception as exc:  # noqa: BLE001 - preserve timing if a graphics worker stops
            self._fallback(exc)
            return None

    @property
    def grid_size(self):
        return 2 if self.on_grid else 1

    def reset(self, initial=False):
        from .intervention import for_track

        self.rescue = for_track(self.track)
        self.spectator_events = SpectatorEvents()
        self._parked_poses = None
        self.elapsed = 0.0
        self.wheel_obstructions = ()
        self.wheel_pickups = ()
        self.npc_hits = ()
        self.switch_at = 0.0
        self.ignition_off = False
        self.view = None
        self.car = self.car_type(*self.track.spawn)
        self.car.fit_suspension(self.suspension)
        self.car.fit_engine(self.team_engine)
        if self.gear_setup:
            self.car.fit_gears(self.gear_setup[0])
        self.car.brakes = Brakes(setup=setup_at(self.brake_setup, 0))
        t = self.timer
        t.next_gate = 0
        t.active = t.invalid = False
        t.elapsed = self.accum = 0.0
        self.event = ""
        self.notice = ""
        self.ttl = 0
        self.left_grid = False
        self.cam.trails.restart()
        self.gas = 0.0
        self.contact_age = 0.0
        if not initial:
            self.toast("Back on the grid")

    def toast(self, label, seconds=2.2):
        self.notice = label
        self.ttl = seconds

    def change_zoom(self, inc):
        if self.cam.overview:
            self.cam.overview = False
        else:
            self.cam.zoom = max(4.0, min(44.0, self.cam.zoom * 1.23**inc))

    @property
    def pedal_camera_available(self):
        return (
            self.view_mode == 3
            and not (self.classic or self.view_error or self.cam.overview or self.finished)
            and not getattr(self.cam, "driver_closeup", False)
            and os.getenv("DOWNFORCE_SOFTWARE") != "1"
            and (is_1989(self.car.engine_spec) or getattr(self.car.wing, "year", None) == 1989)
        )

    def key(self, key):
        c = self.car
        if self.pilot and key in (pg.K_i, pg.K_q, pg.K_e):
            return
        if key == pg.K_i and not self.on_grid:
            if abs(c.speed) > 0.2 or self.gas:
                self.toast("Stop and release the throttle first")
                return
            self.ignition_off = not self.ignition_off
            self.switch_at = self.elapsed
            self.toast("Ignition off" if self.ignition_off else "Starting engine")
        elif key == pg.K_e:
            c.shift(1)
        elif key == pg.K_q:
            c.shift(-1)
        elif key == pg.K_r:
            self.reset()
        elif key == pg.K_h and self.vintage and not (self.classic or self.view_error):
            self.sigma_helmet = not self.sigma_helmet
            self._fit_sigma_helmet()
            self.toast("SIGMA   /   Helmet " + ("on" if self.sigma_helmet else "off"), 1)
        elif key == pg.K_0 and self.pedal_camera_available:
            self.cam.pedal_camera = (getattr(self.cam, "pedal_camera", 0) + 1) % 3
        elif key in (pg.K_v, pg.K_x, pg.K_F3):
            self.cam.overview = False
            if key == pg.K_x or (key == pg.K_v and (self.classic or self.view_error)):
                self.classic = not (self.classic or self.view_error)
                self.view_error = ""
                if not self.classic:
                    self.cam.up = True
            else:
                self.classic, self.view_error = False, ""
                self.view_mode = change_view(self.cam, CAMERAS, self.view_mode, helicopter=key == pg.K_F3)
            self.toast("Classic" if self.classic else CAMERAS[self.view_mode], 1)
        elif key == pg.K_c:
            self.cam.overview = False
            if not self.classic and not self.view_error:
                self.view_mode = 2
            self.cam.up = not self.cam.up
            self.toast("Car up" if self.cam.up else "North up", 1.1)
        elif key == pg.K_TAB:
            self.cam.overview = not self.cam.overview
        elif key in (pg.K_EQUALS, pg.K_KP_PLUS, pg.K_PLUS):
            self.change_zoom(1)
        elif key in (pg.K_MINUS, pg.K_KP_MINUS):
            self.change_zoom(-1)

    def engine_switches(self):
        if self.on_grid:
            return grid_starts((self.car, self.rival), self.countdown)
        age = self.elapsed - self.switch_at
        if self.ignition_off or age < START_TIME:
            return {self.car: Switch(age, self.ignition_off)}
        return {}

    def _gauge_rpm(self):
        cue = self.engine_switches().get(self.car)
        if self.vintage:
            return dashboard_revs(self.car, cue)[0]
        if cue is None:
            return rpm_for(self.team_engine, self.car.rpm) if self.v10 else self.car.rpm
        return float(revs(for_number(7, self.team_engine), cue.age, cue.off))

    def tick(self, seconds, throttle, brake, steer):
        self.ttl = max(0.0, self.ttl - seconds)
        self.contact_age = max(0.0, self.contact_age - seconds)
        self.accum += seconds
        if not self.pilot:
            self.gas = 0 if self.countdown else throttle
        if not self.on_grid and (self.pilot or throttle or abs(self.car.speed) > 0.2):
            # The ignition control is audible only. Never delay a launch.
            if self.ignition_off:
                self.ttl = 0
            self.switch_at = -START_TIME
            self.ignition_off = False
        self.impact = False
        c = self.car
        t = self.timer
        while self.accum >= DT and not self.finished:
            self.accum -= DT
            if self.countdown:
                self.countdown -= 1
                continue
            self.elapsed += DT
            car_pos = c.x, c.y
            if self.pilot:
                # Both drivers observe the same instant before either car moves.
                if self.rival:
                    throttle, brake, steer = self.pilot.controls(c, self.rival)
                else:
                    throttle, brake, steer = self.pilot.controls(c)
                self.gas = throttle
            if self.rival:
                command = self.driver.controls(self.rival, c)
                other_pos = self.rival.x, self.rival.y
                self.rival.step(DT, *command, self.track)
                self.cam.trails.capture(2, self.rival, self.elapsed, command[1])
            c.step(DT, throttle, brake, steer, self.track)
            self.cam.trails.capture(0, c, self.elapsed, brake)
            if c.contact:
                self.contact_age = 0.25
            if abs(c.speed) > 0.6:
                self.left_grid = True
            if self.race:
                event = self._score(car_pos, other_pos if self.rival else None)
                running = (0, 1) if self.rival else (0,)
                self.spectator_events.impacts(self.elapsed, self.race.cars, running)
                self.spectator_events.contest(self.race, running)
            else:
                self._crash_wheels()
                self._recover_wheels((c,), (0,), old=(car_pos,))
                event = t.step(car_pos, (c.x, c.y), DT, c.road_height)
                self.spectator_events.impacts(self.elapsed, (c,), (0,))
            if self.rescue:
                self.rescue.follow(self.elapsed, tuple(self.field()))
            if event:
                self.event = event
                if event == "best":
                    self.save_best(t.best)
                if event != "start":
                    end = "   " + lap_time(t.last) if event in ("lap", "best") else ""
                    label = "V10 session best" if self.pilot and event == "best" else t.message
                    self.toast(label + end, 3.2)

    def _crash_wheels(self):
        for i, car in self.field():
            if car.impact and (loss := wheel_loss.crash(
                car, measured_contact(car, car.impact), self.elapsed,
            )):
                timer = self.timer if i == 0 else self.race.timers[1]
                timer.invalid = True
                self.toast(f"{i + 7:02}  {loss.corner} wheel lost", 3.2)

    def _recover_wheels(self, cars, running, *, numbers=None, old=None):
        self.wheel_pickups, self.npc_hits, strikes = wheel_recovery.advance(
            self.track, cars, running, self.elapsed, self.wheel_pickups, self.npc_hits, numbers=numbers, old=old,
        )
        self.wheel_obstructions = wheel_recovery.warnings(
            self.track, cars, self.elapsed, self.wheel_pickups, self.npc_hits,
        )
        for hit in strikes:
            self.toast(npc_contact.report(hit), 2.5)

    def _draw_next(self, dst, cam):
        if getattr(cam, "pedal_camera", 0) == 2 and cam is self.view:
            return
        gate = self.track.gates[self.timer.next_gate]
        if not self.timer.next_gate and not self.cam.overview:
            return
        left, right = cam.screen(gate.a), cam.screen(gate.b)
        if self.view and not all(
            dst.get_rect().inflate(180, 180).collidepoint(v) for v in (left, right)
        ):
            return
        color = GOLD
        if self.cam.overview:
            for g in self.track.gates[1:]:
                pg.draw.line(dst, WHITE, cam.screen(g.a), cam.screen(g.b), 2)
            pg.draw.line(dst, color, left, right, 5)
        else:
            v = (right - left).normalize() if right != left else Vec(0, 0)
            for p, d in ((left, v), (right, -v)):
                pg.draw.line(dst, INK, p - d * 14, p + d * 10, 6)
                pg.draw.line(dst, color, p - d * 13, p + d * 9, 3)
            # A pair of arrowheads on the verge makes the route easy to follow.
            f = cam.screen(Vec(gate.center) + Vec(gate.forward)) - cam.screen(gate.center)
            for p, d in ((left, v), (right, -v)):
                arrow(dst, p - d * 26, math.atan2(f.y, f.x), INK, 12)
                arrow(dst, p - d * 26, math.atan2(f.y, f.x), color, 8)

    def _timing(self, dst):
        t = self.timer
        write = tv89.text if self.vintage else text
        plate = tv89.plate if self.vintage else _plate
        white, gold, warning = (tv89.WHITE, tv89.GOLD, tv89.ORANGE) if self.vintage else (WHITE, GOLD, ORANGE)
        edge = tv89.RULE if self.vintage else (90, 108, 102)
        plate(dst, (18, 17, 251, 135))
        flag(dst, 34, 32, gold if self.vintage else ORANGE, 4, tv89.NAVY if self.vintage else None)
        write(dst, self.name, 66, 38, 17, "code", white, max_w=182, spacing=1)
        write(
            dst,
            lap_time(t.last if self.race and self.race.finish[0] is not None else t.elapsed),
            33,
            75,
            33,
            "code",
            warning if t.invalid else white,
            max_w=166,
            cache=False,
        )
        label = "LAP" if self.race else f"L{t.laps + 1:02}"
        write(dst, label, 251, 76, 19, "code", gold, "right", 53)
        rule(dst, 34, 99, 251, 99, edge)
        write(dst, "LAST", 34, 116, 14, "code", white if self.vintage else SILVER)
        write(dst, "BEST", 34, 136, 14, "code", white if self.vintage else SILVER)
        write(dst, lap_time(t.last), 251, 116, 17, "code", white, "right")
        write(dst, lap_time(t.best), 251, 136, 17, "code", gold, "right")
        r = self.map_rect
        if not self.cam.overview:
            plate(dst, (r.x, r.y, r.w, r.h + 27))
            dst.blit(self.mini, r)
            g = self.track.gates[t.next_gate]
            pg.draw.circle(dst, gold, self.origin + Vec(g.center) * self.k, 4)
            v = self.origin + Vec(self.car.x, self.car.y) * self.k
            if self.rival:
                xy = self.origin + Vec(self.rival.x, self.rival.y) * self.k
                if xy.distance_to(v) < 11:
                    # The dots overlap in close formation. Retain a red halo.
                    pg.draw.circle(dst, warning, v, 10)
                else:
                    pg.draw.circle(dst, DARK, xy, 7)
                    pg.draw.circle(dst, warning, xy, 5)
            pg.draw.circle(dst, DARK, v, 8)
            mint = tv89.MINT if self.vintage else MINT
            arrow(dst, v, self.car.heading, mint if self.race else warning, 7)
            label = (
                f"GATE  {t.next_gate:02} / {len(t.gates) - 1:02}" if t.next_gate else "START / FINISH"
            )
            if t.invalid:
                label = "LAP INVALID"
            write(
                dst,
                label,
                r.centerx,
                r.bottom + 7,
                15,
                "code",
                warning if t.invalid else white,
                "center",
                spacing=1,
            )
        if self.finished or (self.race and self.race.elapsed < 0.9):
            message = ""
        elif self.ttl > 0:
            message = self.notice.upper()
        elif self.ignition_off:
            message = "IGNITION OFF    /    I   RESTART    /    W   DRIVE"
        elif t.invalid:
            message = "LAP INVALID    /    RETURN TO THE LINE"
        elif self.contact_age > 0:
            message = "BARRIER CONTACT"
        elif self.pilot:
            message = ""
        elif not self.left_grid:
            message = "W   THROTTLE      /      E   SHIFT UP      /      S   BRAKE"
        elif self.car.clutch and self.car.clutch.failure:
            message = f"{self.car.clutch.failure.upper()}    /    RESET TO REPAIR"
        elif self.car.clutch and self.car.clutch.event_time > 0:
            message = self.car.clutch.event.upper()
        elif self.car.gear == 0:
            message = "NEUTRAL     /     E   FIRST     Q   REVERSE"
        elif self.car.gear < 0:
            message = "REVERSE    /    E TWICE FOR FIRST"
        elif self.car.rpm > self.car.REDLINE_RPM:
            message = f"OVER-REV    /    GEARBOX WEAR {self.car.gear_wear:.0%}"
        elif self.car.rpm > 9700 and self.car.gear + 1 in self.car.REDLINE_SPEED:
            message = "E   SHIFT UP"
        elif self.track.surface_at(self.car.x, self.car.y, self.car.road_height) == 0:
            message = "RUNOFF    /    LOW GRIP"
        else:
            message = ""
        if message:
            box = pg.Rect(0, 0, min(615, 52 + len(message) * 10), 43)
            box.midtop = (W // 2, 27)
            if self.vintage and not t.invalid:
                tv89.strip(dst, box)
            else:
                plate(dst, box, RED if t.invalid else DARK)
            write(dst, message, *box.center, 17, "code", white, "center", box.w - 24)

    def draw(self, dst, muted):
        c = self.car
        cam = self.cam
        # Pull back from the grid as the cars accelerate away.
        opening = max(0, 1 - self.race.elapsed / 2.0) if self.race else 0.0
        wide = opening * opening * (3 - 2 * opening)
        self.view = None if cam.overview else self._circuit(dst, wide)
        if self.view is None:
            cam.draw(dst, c, wide)
        if cam.overview or (not self.pilot and not self.watching_aircraft):
            self._draw_next(dst, self.view or cam)
        xy = (self.view or cam).screen((c.x, c.y))
        if self.rival and not self.view:
            self._draw_rival(dst)
        write = tv89.text if self.vintage else text
        white = tv89.WHITE if self.vintage else WHITE
        if cam.overview:
            pg.draw.circle(dst, DARK if self.race else WHITE, xy, 14)
            arrow(dst, xy, c.heading, MINT if self.race else RED, 11)
            if self.vintage:
                tv89.strip(dst, (18, 13, W - 36, 38))
                tv89.strip(dst, (18, H - 50, W - 36, 38))
            label_ink = white if self.vintage else PAPER
            write(dst, self.name, 32, 32, 23, "title", label_ink, max_w=335)
            write(dst, "TAB   /   RETURN TO CAR", W - 32, 32, 17, "code", label_ink, "right")
            write(
                dst, lap_time(self.timer.elapsed), W // 2, 32, 25, "code", white, "center", cache=False
            )
            info = (
                "FINISHED"
                if self.finished
                else "INVALID LAP"
                if self.timer.invalid
                else (
                    f"GATE {self.timer.next_gate:02} / {len(self.track.gates) - 1:02}"
                    if self.timer.next_gate
                    else "START / FINISH"
                )
            )
            write(dst, info, 32, H - 31, 18, "code", tv89.GOLD if self.vintage else GOLD)
            write(
                dst,
                f"{round(math.hypot(c.vx, c.vy) * 3.6)} KM/H    /    GEAR {c.gear}",
                W - 32,
                H - 31,
                18,
                "code",
                white,
                "right",
            )
            return
        if not self.view:
            draw_car(
                dst, xy, cam.ppm, c.heading + cam.angle,
                c.steering, c.roll, c.pitch, c.wheel_spin,
                brake_glow=classic_disc_glow(c),
                head=c.neck.pose(7),
                missing=c.wheel_loss.corner if c.wheel_loss else None,
            )
            draw_loose_wheels(dst, cam, (car for _, car in self.loose_wheel_field()), self.elapsed)
            draw_wheel_pickups(dst, cam, self.wheel_pickups, self.elapsed, self.npc_hits)
        self._timing(dst)
        if self.wheel_obstructions:
            pg.draw.rect(dst, GOLD, (W // 2 - 144, 76, 288, 31), border_radius=4)
            if any(hit.exposed and hit.treatment for hit in self.npc_hits):
                warning = "MEDICS"
            else:
                warning = "MARSHALS" if self.wheel_pickups or any(hit.exposed for hit in self.npc_hits) else "LOOSE TYRE"
            write(dst, f"YELLOW FLAG  /  {warning}", W // 2, 92, 16, "code", DARK, "center")
        if not self.view or self.view_mode != 3:
            self._gauges(dst)
        if c.turbo:
            boost_meter(dst, c, 18, 646)
        action = "AI  V10" if self.pilot else "Q/E  Shift"
        width = 337
        if self.vintage and self.view:
            if not self.on_grid:
                action = "J  Return" if getattr(cam, "driver_closeup", False) else "J  SIGMA"
            action += "    H  Helmet"
            width = 424
        if self.view and self.pedal_camera_available:
            action += "    0  Pedals"
            width += 110
        strip = tv89.strip if self.vintage else _plate
        hint_size = 14 if self.vintage else 16
        strip(dst, (18, 710, width, 39))
        hint = "ESC  Pause    R  Restart    " + action
        write(dst, hint.upper() if self.vintage else hint, 34, 729, hint_size, "code", white, max_w=width - 27)
        strip(dst, (W - 367, 710, 349, 39))
        label = CAMERAS[self.view_mode] if self.view else "CLASSIC"
        if self.view and getattr(cam, "driver_closeup", False):
            label = "SIGMA"
        hint = f"V  {label}    C  Axis    TAB  Map    X  {'2D' if self.view else '3D'}"
        if self.view and self.view_mode == 5:
            hint = self.helicopter_hint()
        write(
            dst,
            hint.upper() if self.vintage else hint,
            W - 351,
            729,
            hint_size,
            "code",
            white,
            max_w=318,
        )

    @property
    def watching_aircraft(self):
        return self.view is not None and self.view_mode == 5 and self.cam.alongside

    def helicopter_hint(self):
        other = "LIVE FEED" if self.cam.alongside else "AIRCRAFT"
        return f"V  HELICOPTER    F3  {other}    TAB  MAP"

    def _gauges(self, dst):
        c = self.car
        if self.vintage:
            from .cockpit_1989 import dashboard

            dashboard(dst, c, self._gauge_rpm(), top=PANEL_TOP_1989)
            return
        dst.blit(self.dashboard, (0, 0))
        top = 16000 if self.v10 else 11000
        d = Vec(1, 0).rotate(135 + 270 * min(1, self._gauge_rpm() / top))
        center = Vec(541, 688)
        pg.draw.line(dst, ORANGE, center - d * 10, center + d * 49, 3)
        pg.draw.circle(dst, LINE, center, 6)
        pg.draw.circle(dst, DARK, center, 3)
        text(
            dst, f"{round(math.hypot(c.vx, c.vy) * 3.6):03}", 670, 674, 47, "title", WHITE, "center", 90
        )
        gear = {-1: "R", 0: "N"}.get(c.gear, str(c.gear))
        text(dst, gear, 751, 674, 46, "title", ORANGE if c.rpm > 9700 else GOLD, "center")


class AdelaideSession(TestSession):
    """Watch autonomous laps without reading or writing a player's lap record."""

    def __init__(self, track, *, vintage=False):
        from .adelaide_1989 import ENGINE, AttackDriver, Car1989
        from .adelaide_driver import AdelaideDriver
        from .neural import Road

        self.vintage = vintage
        # Restarting a solo demonstration replays the same driver's inputs.
        self.variation_seed = randbits(32)
        self.car_type = Car1989 if vintage else Car
        self.driver_type = AttackDriver if vintage else AdelaideDriver
        self.road = Road(track)
        engine = ENGINE if vintage else ENGINES["V10"]
        super().__init__(track, None, lambda _: None, team_engine=engine)
        self.name = "DF-89  /  ATTACK" if vintage else "ADELAIDE  /  V10 AI"
        self.view_mode = 3
        self.cam.driver_closeup = False

    def key(self, key):
        if key == pg.K_j and self.vintage and not (self.classic or self.view_error):
            self.cam.overview = False
            if self.cam.driver_closeup:
                self.view_mode = self.previous_view
            else:
                self.previous_view = self.view_mode
                self.view_mode = 1  # Use the moving chase microphone.
            self.cam.driver_closeup = not self.cam.driver_closeup
            self.toast("SIGMA" if self.cam.driver_closeup else CAMERAS[self.view_mode], 1)
            return
        if self.cam.driver_closeup and key in (pg.K_v, pg.K_c, pg.K_x, pg.K_F3):
            self.cam.driver_closeup = False
            self.view_mode = self.previous_view
        super().key(key)

    def reset(self, initial=False):
        super().reset(initial)
        # Both Adelaide hot-lap drivers trained with the fixed-force brakes
        # used by the sprint and grid, without the player's heat and wear model.
        self.car.brakes = None
        if self.vintage:
            self._fit_sigma_helmet()
        self.pilot = self.driver_type(self.road, variation_seed=self.variation_seed)
        label = "1989   /   3.5 L V10" if self.vintage else "Adelaide 1995   /   V10"
        self.toast(label + "   /   AI driving", 3)

    def _timing(self, dst):
        super()._timing(dst)
        if not self.vintage:
            return
        # Show actual pedal inputs after smoothing, just below the lap timer.
        tv89.plate(dst, (18, 161, 251, 63))
        for name, y, value, colour in (
            ("THR", 181, self.gas, tv89.MINT),
            ("BRK", 204, self.pilot.brake, tv89.ORANGE),
        ):
            tv89.text(dst, name, 34, y, 15, col=tv89.WHITE, max_w=34)
            pg.draw.rect(dst, tv89.NAVY, (74, y - 5, 177, 10))
            pg.draw.rect(dst, colour, (74, y - 5, round(177 * value), 10))


class RaceSession(TestSession):
    on_grid = True

    def __init__(self, practice, pace, distance, best, save_best, *, team_engine=None, suspension=None, brake_setup=None, gear_setup=None):
        self.practice, self.pace, self.distance = practice, pace, distance
        super().__init__(
            practice.road.track, best, save_best, team_engine=team_engine,
            suspension=suspension, brake_setup=brake_setup, gear_setup=gear_setup,
        )

    def reset(self, initial=False):
        best = self.timer.best
        super().reset(initial=True)
        self.car, self.rival = grid(self.track)
        if self.gear_setup:
            self.car.fit_gears(self.gear_setup[0])
        self.car.brakes = Brakes(setup=setup_at(self.brake_setup, 0))
        self.rival.brakes = Brakes()
        self.car.fit_suspension(self.suspension)
        self.car.fit_engine(self.team_engine)
        tuned = self.practice.best.pace if self.practice.best else 0.72
        self.driver = Driver(self.practice.road, tuned * MULTIPLIER[self.pace], variation_seed=randbits(32))
        self._start_race(best)

    def _start_race(self, best):
        self.race = Race(self.track, self.distance, self.car, self.rival)
        self.timer = self.race.timers[0]
        self.timer.best = best
        self.countdown = 360
        self.impact = self.finished = False
        self.race_bests = [None, None]
        self.contacts = 0
        self.last_hit = -1.0

    def loose_wheel_field(self):
        return tuple(zip((0, 2), self.race.cars, strict=True))

    def key(self, key):
        if self.countdown and key in (pg.K_e, pg.K_q):
            return
        super().key(key)

    def _score(self, old, other):
        race = self.race
        if self.rival and resolve(self.track, self.car, self.rival):
            if race.elapsed - self.last_hit > 0.35:
                self.contacts += 1
                note_contact(self.car, race.elapsed)
                note_contact(self.rival, race.elapsed)
                self.impact = True
                self.toast("Wheel to wheel contact", 0.85)
            self.last_hit = race.elapsed
        previous = (old, other) if self.rival else (old,)
        for hit in wheel_loss.collide(self.track, race.cars, range(len(previous)), self.elapsed, old=previous):
            car = race.cars[hit.driver]
            if car.puncture is None:
                car.puncture = hit.puncture
            if hit.driver == 0:
                self.toast("Hit a loose tyre", 2.5)
        self._crash_wheels()
        self._recover_wheels(race.cars, range(len(previous)), numbers=(7, 9), old=previous)
        events = race.step(old, other, DT)
        for i, event in enumerate(events):
            if event in ("lap", "best"):
                self.race_bests[i] = min(self.race_bests[i] or math.inf, race.timers[i].last)
        if self.pilot:
            # Keep the winner moving on the cooldown lap and classify both
            # cars at their precise line crossing before showing the result.
            self.finished = None not in race.finish
            return events[0]
        if self.rival and race.finish[1] is not None:
            # A classified car leaves the racing surface and cannot block the line.
            self.rival = None
            self.toast("09 finished    /    Complete your race", 3)
        self.finished = race.finish[0] is not None
        return events[0]

    def _draw_rival(self, dst):
        b, cam = self.rival, self.cam
        xy = cam.screen((b.x, b.y))
        if cam.overview:
            pg.draw.circle(dst, DARK, xy, 14)
            arrow(dst, xy, b.heading, ORANGE, 11)
            text(dst, "09", xy.x + 18, xy.y, 17, "code", WHITE)
        elif dst.get_rect().inflate(6 * cam.ppm, 6 * cam.ppm).collidepoint(xy):
            draw_car(
                dst,
                xy,
                cam.ppm,
                b.heading + cam.angle,
                b.steering,
                b.roll,
                b.pitch,
                b.wheel_spin,
                rival=True,
                brake_glow=classic_disc_glow(b),
                head=b.neck.pose(9),
                missing=b.wheel_loss.corner if b.wheel_loss else None,
            )

    def _proximity(self, dst):
        # Keep the rival visible when the tachometer obscures its approach.
        if self.countdown or not self.rival or self.watching_aircraft:
            return
        top = PANEL_TOP_1989 if self.vintage else 615
        half_width = 174 if self.vintage else 157
        if self.view:
            if self.view_mode == 3:
                return
            v = Vec(self.rival.x - self.car.x, self.rival.y - self.car.y).rotate_rad(self.view.angle)
            if v.length() > 22 or v.y < 0:
                return
            xy = self.view.screen((self.rival.x, self.rival.y))
            if dst.get_rect().inflate(-50, -50).collidepoint(xy) and xy.y < top:
                return
            v *= 36
        else:
            v = self.cam.screen((self.rival.x, self.rival.y)) - self.cam.middle
            if v.y + self.cam.middle.y < top + 2 or v.length() > self.cam.ppm * 36:
                return
            if abs(v.x) > half_width and v.y + self.cam.middle.y < H:
                return
        x = round(W / 2 + max(-140, min(140, v.x)))
        y = top - 17
        pg.draw.circle(dst, DARK, (x, y), 14)
        arrow(dst, (x, y), math.atan2(v.y, v.x), ORANGE, 10)

    def _lights(self, dst):
        # Keep the launch prompt above the working bridge lights at Adelaide.
        top = 12 if self.track.adelaide and self.view and self.view_mode in (1, 3) else 112
        write = tv89.text if self.vintage else text
        plate = tv89.plate if self.vintage else _plate
        mint, orange = (tv89.MINT, tv89.ORANGE) if self.vintage else (MINT, ORANGE)
        plate(dst, (513, top, 254, 109))
        for i in range(3):
            p = (574 + i * 66, top + 39)
            pg.draw.circle(dst, (6, 17, 18), p, 26)
            color = (
                mint
                if not self.countdown
                else (orange if self.countdown <= (3 - i) * 120 else (69, 55, 44))
            )
            pg.draw.circle(dst, color, p, 21)
            pg.draw.circle(dst, tuple(min(255, int(x * 1.14)) for x in color), (p[0] - 4, p[1] - 6), 10)
        msg = "GO!"
        if self.countdown:
            msg = "2 LAP SPRINT" if self.pilot else "HOLD W TO LAUNCH"
        write(dst, msg, 640, top + 85, 18, "code", tv89.WHITE if self.vintage else WHITE, "center", spacing=2)
        if (
            self.countdown
            and not self.cam.overview
            and not self.watching_aircraft
            and not (self.view and self.view_mode == 3)
        ):
            cam = self.view or self.cam
            labels = ("07 ARDEN", "09 VALLI") if self.pilot else ("07  YOU", "09  AI")
            for car, label, col in ((self.car, labels[0], mint), (self.rival, labels[1], orange)):
                xy = cam.screen((car.x, car.y))
                other = self.car if car is self.rival else self.rival
                other_x = cam.screen((other.x, other.y)).x
                direction = 1 if (xy.x > other_x or (xy.x == other_x and car is self.rival)) else -1
                if not dst.get_rect().collidepoint(xy):
                    continue
                anchor = xy + Vec(direction * (cam.ppm * 1.4 + 65), 15)
                anchor.x = max(60, min(W - 60, anchor.x))
                anchor.y = max(275, min(PANEL_TOP_1989 - 16 if self.vintage else 599, anchor.y))
                pg.draw.line(dst, DARK, xy, anchor, 4)
                pg.draw.line(dst, col, xy, anchor, 2)
                plate(dst, (anchor.x - 48, anchor.y - 16, 96, 32))
                write(dst, label, *anchor, 17, "code", tv89.WHITE if self.vintage else col, "center",
                      max_w=82 if self.vintage else None)

    def draw(self, dst, muted):
        super().draw(dst, muted)
        race = self.race
        write = tv89.text if self.vintage else text
        white, gold, mint = (tv89.WHITE, tv89.GOLD, tv89.MINT) if self.vintage else (WHITE, GOLD, MINT)
        if not self.cam.overview:
            self._proximity(dst)
            plate = tv89.plate if self.vintage else _plate
            plate(dst, (18, 162, 251, 88))
            write(dst, f"P{race.leader + 1}", 32, 204, 44, "title", mint if not race.leader else white,
                  max_w=54 if self.vintage else None)
            rule(dst, 94, 175, 94, 237, tv89.RULE if self.vintage else (90, 108, 102))
            lap = min(self.timer.laps + 1, race.laps)
            write(dst, f"LAP  {lap:02} / {race.laps:02}", 109, 187, 18, "code", white)
            if self.finished:
                gap = "FINISHED"
            elif self.countdown:
                gap = "STANDING START"
            elif self.pilot and race.winner is not None:
                gap = "07 FINISHED" if race.winner == 0 else "09 FINISHED"
            elif self.rival is None:
                gap = "09 FINISHED"
            elif abs(race.gap) < 1:
                gap = "SIDE BY SIDE"
            else:
                gap = f"{abs(race.gap):.0f} m " + ("AHEAD" if not race.leader else "BEHIND")
            write(dst, gap, 109, 221, 17, "code", gold, max_w=145, cache=False)
        else:
            write(
                dst,
                f"P{race.leader + 1}    /    LAP {min(self.timer.laps + 1, race.laps)} OF {race.laps}",
                W // 2,
                H - 31,
                19,
                "code",
                white,
                "center",
            )
        if race.elapsed < 0.85:
            self._lights(dst)


class AdelaideSprint(RaceSession):
    """Two independent DF-89 pilots, timed from the lights to the flag."""

    vintage = True
    distance = 2

    def __init__(self, track):
        from .adelaide_1989 import ENGINE
        from .neural import Road

        self.road = Road(track)
        TestSession.__init__(self, track, None, lambda _: None, team_engine=ENGINE)
        self.name = "ADELAIDE  /  DF-89"
        self.view_mode = 3

    def reset(self, initial=False):
        from .adelaide_1989 import AttackDriver
        from .adelaide_duel import pair

        TestSession.reset(self, initial=True)
        self.car, self.rival, self.pilot, self.driver = pair(self.road, AttackDriver, variation_seed=randbits(32))
        self._start_race(None)
        self._fit_sigma_helmet()
