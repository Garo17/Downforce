"""Works garage. Rotate the cars together under the same light and read the build sheet."""

import os
from contextlib import suppress
from math import cos, degrees, pi, radians, sin

import numpy as np
import pygame as pg

from .car_art import draw_car
from .car_mesh import _PAINT, _Mesh
from .draw import (
    DARK,
    DIM,
    GOLD,
    INK,
    LINE,
    RED,
    TEAL,
    WHITE,
    drawing_board,
    rule,
    text,
    toggle,
)
from .engineering import Design
from .grand_prix import FIELD, TEAMS
from .identity import PAINTS, identity
from .scene3d import Pose, loaded_wheels, rotation, transforms
from .technology import BARE, standard, trim
from .vehicle import Car

_FITTED = object()
STAGE = pg.Rect(23, 79, 1234, 454)
STUDIES = ("WING HISTORY", "1968   HIGH REAR", "1968   PAIR", "1969   LOW")
ORBIT = (159, 21)
VIEWS = (ORBIT, (180, 5), (270, 9), (180, 90))
FRONT = (90, 5)
PLANS = (ORBIT, (180, 90), (270, 90), (0, 90))


def _mount(wing):
    if not wing.fitted:
        return "Wingless"
    if not wing.rear:
        return "Front only"
    return "Low mount" if wing.stage == 3 else "High mount"


def _garage(colour):
    """Cast concrete bay with recessed joints, alignment marks and a fitted tool wall."""
    m = _Mesh()
    ivory, black, red, steel = 0xF6EBC9, 0x192C32, 0xBE3D1C, 0xB8C6C4
    m.box((0, 6, -0.065), (42, 38, 0.12), 0x5C625F, 0.05)
    for i in range(-8, 9):
        for j in range(-4, 8):
            shade = ((i * 19 + j * 17) % 9) * 0x010101
            m.box((i * 1.25, j * 1.25, -0.031), (1.243, 1.243, 0.062), 0xACAFA8 + shade, 0.13)
    for side in (-1, 1):
        m.box((0, side * 2.41, 0.002), (25, 0.051, 0.004), ivory)
        m.box((0, side * 2.52, 0.002), (25, 0.132, 0.004), colour)
        for x in (2.45, 4.9):
            m.box((x * side, 0, 0.002), (0.044, 4.65, 0.004), ivory)
            for y in (-2.07, 2.07):
                m.box((side * (x - 0.15), y, 0.002), (0.245, 0.037, 0.004), ivory)
    # Leave working space behind the cars for the garage crew.
    wall_start = len(m.vertices)
    m.box((0, -3.43, 3), (40, 0.2, 6), 0xDAD6C5)
    m.box((0, -3.30, 0.56), (40, 0.1, 1.12), colour)
    m.box((0, -3.30, 1.24), (40, 0.1, 0.07), colour)
    for i in range(-3, 4):
        x = i * 5
        # Cast-iron window frames, paired doors, a worktop and drawer pulls.
        m.box((x, -3.18, 2.4), (4.78, 0.11, 1.96), black)
        for k in range(6):
            for h in range(2):
                m.box(
                    (x - 1.95 + k * 0.78, -3.11, 1.94 + h * 0.92),
                    (0.73, 0.04, 0.87),
                    0xA5BEC0 if not h else 0xCDDAD5,
                )
        m.box((x - 0.28, -2.95, 0.52), (1.78, 0.57, 0.99), black)
        m.box((x - 0.28, -2.95, 1.05), (1.84, 0.62, 0.08), 0xB67A49)
        for j in range(2):
            xx = x - 0.72 + 0.875 * j
            m.box((xx, -2.65, 0.54), (0.85, 0.042, 0.91), colour)
            m.box((xx, -2.611, 0.85), (0.21, 0.044, 0.043), steel)
        m.box((x + 1.25, -2.91, 0.54), (0.94, 0.55, 0.82), black)
        for h in range(5):
            m.box((x + 1.25, -2.63, 0.224 + 0.157 * h), (0.9, 0.034, 0.14), red)
            m.box((x + 1.25, -2.605, 0.249 + 0.157 * h), (0.76, 0.025, 0.017), steel)
        for dx in (-0.36, 0.36):
            m.rod(
                (x + 1.25 + dx, -2.89, 0.09),
                (x + 1.25 + dx, -2.675, 0.09),
                0.09,
                black,
                caps=True,
                n=12,
            )
        for h in range(3):
            m.rod(
                (x - 1.76, -2.95, 0.30 * h),
                (x - 1.76, -2.95, 0.30 * h + 0.29),
                0.34,
                0x24292B,
                n=28,
                caps=True,
            )
            m.rod(
                (x - 1.76, -2.95, 0.30 * h + 0.09),
                (x - 1.76, -2.95, 0.30 * h + 0.115),
                0.343,
                black,
                n=28,
            )
    m.vertices[wall_start:] = [(x, y - 1.32, z, *v) for x, y, z, *v in m.vertices[wall_start:]]
    return m.finish()


def _details(design):
    """Inspection trim. Distinguish revised stacks, chassis seams and cooling lines."""
    m = _Mesh()
    for side in (-1, 1):
        if design.engine:
            for i in range(6):
                x, y = -0.36 - 0.118 * i, side * 0.151
                # Hollow intake collars on the V12's two banks.
                m.rod((x, y, 0.587), (x, y, 0.624), 0.056, 0xC6401A, n=16)
                m.rod((x, y, 0.624), (x, y, 0.635), 0.056, 0xEBB854, n=16)
        if design.chassis:
            for i in range(13):
                x = 0.64 + i * 0.071
                y = 0.353 - 0.071 * (x - 0.61)
                m.ball((x, y * side, 0.329), (0.011, 0.012, 0.011), 0xE4E2D0, n=6, m=4)
        if design.reliability:
            m.rod((-0.98, 0.28 * side, 0.485), (-0.29, 0.28 * side, 0.485), 0.019, 0x97391C)
            for x in (-0.95, -0.35):
                m.rod((x, 0.28 * side, 0.485), (x + 0.04, 0.28 * side, 0.485), 0.024, 0xEBC067)
    return m.finish()


class Showroom:
    """Reuse the racing meshes, including visible steering and suspension components."""

    def __init__(self, gpu):
        self.gpu = gpu
        self.floor = self.detail = self.grid = None

    def parts(self, view, paint):
        from .damage3d import parts

        if view.under:
            from .ground_art import measuring_grid

            if self.grid is None:
                self.grid = self.gpu._mesh(measuring_grid())
            yield self.grid, np.eye(4)
        else:
            if self.floor is None:
                self.floor = self.gpu._mesh(_garage(_PAINT[paint]))
            yield self.floor, np.eye(4)
        for pose in view.poses:
            if view.under:
                # Rotate the assembled car around its own centreline. Leave
                # the tyre compression data packed in the fourth row intact.
                turn = (rotation(pose.heading, x=pi) @ rotation(-pose.heading))[:3, :3]
                pivot = np.array([pose.x, pose.y, 0.5])
                for mesh, model in parts(self.gpu, pose, paint):
                    model = model.copy()
                    model[:3, :3] = turn @ model[:3, :3]
                    model[:3, 3] = turn @ (model[:3, 3] - pivot) + pivot
                    yield mesh, model
                continue
            yield from parts(self.gpu, pose, paint)
            if view.design != Design():
                if self.detail is None:
                    self.detail = self.gpu._mesh(_details(view.design))
                yield self.detail, next(transforms(pose))


class Bench:
    """A compact, serialisable camera request with no access to the player's career."""

    mode = 0
    inspection = True
    altitude = 0.0
    origin = (0.0, 0.0)
    size = STAGE.size

    def __init__(self, page):
        self.design = page.design
        self.under = page.under
        self.poses = []
        w, h = self.size
        heading, tilt = radians(page.angle), radians(page.tilt)
        c, s = cos(heading), sin(heading)
        ct, st = cos(tilt), sin(tilt)
        delta = 2.45 if page.selection == 2 else 0
        for i, wing in enumerate(page.pair):
            if page.selection not in (i, 2):
                continue
            car = Car(delta * (2 * i - 1) - 0.24 * c, -0.24 * s, heading)
            if page.works:
                build = page.works[i]
                build.design.fit(car)
                car.dry_mass = build.kg
                car.pigment, car.sponsors = page.pigment, page.sponsors
            else:
                page.design.fit(car)
            car.wing = wing
            car.fit_floor(page.floors[i])
            if page.suspension[i]:
                car.fit_suspension(page.suspension[i])
            car.steering = radians(page.steer)
            self.poses.append(Pose.sample(i, car))
        # Keep both cars at identical scale. Use the tyre and wing extents to fit
        # the whole assembly for the default zoom, including tall 1968 mounts.
        roof = 1.42 if any(p.wing.rear and p.wing.stage < 3 for p in self.poses) else 0.97
        extent = abs(c) * 0.93 + abs(s) * 2.17
        vertical = (extent * 2 - 0.3 * ct) * st + roof * ct
        clearance = st**4 * 58
        self.ppm = page.zoom * min((w - 48) / (2 * delta + 4.8), (h - 46 - clearance) / vertical)
        self.eye = (0.0, ct, st)
        axes = np.array([[1, 0, 0], [0, st, -ct], self.eye])
        self.matrix = np.eye(4)
        self.matrix[:3, :3] = np.diag([2 * self.ppm / w, 2 * self.ppm / h, -0.045]) @ axes
        self.matrix[1, 3] = (clearance + 12 * ct + self.ppm * roof * ct) / h
        self.matrix[:2, 3] += (2 * page.pan.x / w, 2 * page.pan.y / h)


class Inspection:
    def __init__(
        self, career=None, aero=None, ground=None, era=None, speed=None, suspension=_FITTED, steer=0
    ):
        c = aero.career if aero else career
        self.design = c.designs[0] if c else Design()
        self.paint = c.paint if c else 0
        self.team = c.teams[0] if c else TEAMS[0]
        self.year = aero.year if aero else c.year if c else 1967
        self.drivers = tuple(d.name for d in FIELD[:2])
        if c:
            self.drivers = tuple(
                c.market.drivers[seat.driver].entry.name if seat else "Vacant seat"
                for seat in c.market.seats[:2]
            )
        self.pair = tuple(aero.pair if aero else c.aero.wings[:2] if c else BARE[:2])
        self.works = self.pigment = None
        self.sponsors = ()
        if c and c.world and c.world.founded:
            self.pigment = tuple(c.season.register.colours[0])
            self.sponsors = tuple(c.world.sponsors.panels(c))
            # The setup desks send provisional choices. Only the team office
            # requests a view of the two completed, allocated builds.
            if not (aero or era or ground) and suspension is _FITTED:
                from .paddock.briefs import works_pair

                self.works = works_pair(c)
                self.pair = tuple(build.wing for build in self.works)
                suspension = tuple(build.setup for build in self.works)
        ground = ground or getattr(c, "ground", None)
        self.floors = ground.floors[:2] if ground else (None, None)
        self.tunnels = bool(ground and ground.tunnels)
        if suspension is _FITTED:
            suspension = getattr(c, "suspension", None)
        self.suspension = suspension or (None, None)
        self.geometry = tuple(setup.geometry if setup else None for setup in self.suspension)
        self.aligned = any(self.geometry)
        self.steer = max(-25, min(25, steer)) if self.aligned else 0
        self.under = False
        era = era or getattr(c, "era", None)
        if (ground or era) and not (c or aero):
            self.year = (ground or era).year
            self.pair = (standard(3),) * 2
        self.engine = era.engines[0] if era else None
        self.peak = era.peak(0, self.design.hp) if era else self.design.hp
        self.wear = self.design.wear
        if era:
            self.wear *= era.wear_factor(0)
        if self.engine and self.engine.turbo:
            self.wear *= era.fatigue
        self.selection = aero.car if aero else 0
        self.study = None if c or aero or ground or era else 0
        self.speed = speed if speed is not None else aero.speed if aero else 200
        self.angle, self.tilt = ORBIT
        self.zoom = 1.0
        self.pan = pg.Vector2()
        self.drag = None
        self.image = pg.Surface(STAGE.size)
        self.render = None
        self.error = ""
        self.last = None

    def close(self):
        if self.render:
            with suppress(Exception):
                self.render.close()
            self.render = None

    def _rotate(self, dx, dy):
        self.angle = (self.angle + dx) % 360
        self.tilt = min(90, max(4, self.tilt + dy))

    def _zoom(self, steps):
        self.zoom = min(2.4, max(0.72, self.zoom * 1.12 ** max(-12, min(12, steps))))
        self._pan(0, 0)

    def _pan(self, x, y):
        extra = max(0, self.zoom - 1) * 0.5
        self.pan.x = pg.math.clamp(self.pan.x + x, -STAGE.w * extra, STAGE.w * extra)
        self.pan.y = pg.math.clamp(self.pan.y + y, -STAGE.h * extra, STAGE.h * extra)

    @property
    def views(self):
        if self.error:
            return PLANS
        return (*VIEWS, FRONT) if self.aligned else VIEWS

    def _buttons(self):
        yield "back", (45, 705, 156, 36), "ESC  BACK", False
        if self.aligned and not self.error:
            yield "left", (477, 31, 65, 37), "A  <", self.steer < 0
            yield "centre", (548, 31, 129, 37), f"Z  {self.steer:+.1f}°", False
            yield "right", (683, 31, 65, 37), ">  D", self.steer > 0
            yield FRONT, (760, 31, 130, 37), "L   FRONT", (self.angle, self.tilt) == FRONT
        for i, name in enumerate(("1  CAR 07", "2  CAR 08", "3  COMPARE")):
            yield i, (45 + i * 126, 546, 118, 38), name, self.selection == i
        names = ("LEFT", "UP", "RIGHT") if self.error else ("SIDE", "REAR", "TOP")
        for i, name in enumerate(names, 1):
            preset = self.views[i]
            yield preset, (443 + (i - 1) * 82, 546, 75, 38), name, (self.angle, self.tilt) == preset
        yield "-", (703, 546, 44, 38), "-", False
        yield "+", (825, 546, 44, 38), "+", False
        yield "reset", (888, 546, 113, 38), "R  RESET", False
        if self.tunnels and not self.error:
            yield "under", (1020, 546, 216, 38), "U   UNDERFLOOR", self.under
        elif self.study is not None:
            yield "study", (1020, 546, 216, 38), "W   " + STUDIES[self.study], self.study > 0

    def _action(self, command):
        if command == "back":
            return True
        if command in (0, 1, 2):
            self.selection = command
        elif command == "under" and self.tunnels and not self.error:
            self.under = not self.under
            self.angle, self.tilt = (201, 42) if self.under else ORBIT
            self.pan.update(0, 0)
        elif command in self.views:
            self.under = False
            self.angle, self.tilt = command
            self.pan.update(0, 0)
        elif command in ("left", "centre", "right") and self.aligned and not self.error:
            self.steer = {
                "left": max(-25, self.steer - 5),
                "centre": 0,
                "right": min(25, self.steer + 5),
            }[command]
        elif command == "reset":
            self.steer = 0
            self.under = False
            self.angle, self.tilt = ORBIT
            self.zoom = 1.0
            self.pan.update(0, 0)
        elif command in ("+", "-"):
            self._zoom(1 if command == "+" else -1)
        elif command == "study" and self.study is not None:
            self.study = (self.study + 1) % len(STUDIES)
            self.pair = (standard(self.study), BARE[1])
            self.year = (1967, 1968, 1968, 1969)[self.study]
            self.selection = 2
        return False

    def key(self, key):
        if key in (pg.K_LEFT, pg.K_RIGHT, pg.K_UP, pg.K_DOWN):
            self._rotate(
                10 * ((key == pg.K_RIGHT) - (key == pg.K_LEFT)),
                5 * ((key == pg.K_UP) - (key == pg.K_DOWN)),
            )
            return False
        if key == pg.K_t:
            view = self.angle, self.tilt
            n = self.views.index(view) if view in self.views else -1
            return self._action(self.views[(n + 1) % len(self.views)])
        return self._action(
            {
                pg.K_ESCAPE: "back",
                pg.K_j: "back",
                pg.K_g: "back",
                pg.K_1: 0,
                pg.K_2: 1,
                pg.K_3: 2,
                pg.K_r: "reset",
                pg.K_w: "study",
                pg.K_u: "under",
                pg.K_l: FRONT,
                pg.K_a: "left",
                pg.K_d: "right",
                pg.K_z: "centre",
                pg.K_MINUS: "-",
                pg.K_KP_MINUS: "-",
                pg.K_PLUS: "+",
                pg.K_KP_PLUS: "+",
                pg.K_EQUALS: "+",
            }.get(key)
        )

    def event(self, e):
        if e.type == pg.KEYDOWN:
            return self.key(e.key)
        if e.type == pg.MOUSEWHEEL:
            self._zoom(e.y)
        elif e.type == pg.MOUSEBUTTONDOWN and e.button in (1, 3):
            if STAGE.collidepoint(e.pos):
                self.drag = e.button, e.pos
            elif e.button == 1:
                for command, bounds, _, _ in self._buttons():
                    if pg.Rect(bounds).collidepoint(e.pos):
                        return self._action(command)
        elif e.type == pg.MOUSEBUTTONUP or e.type == pg.WINDOWFOCUSLOST:
            self.drag = None
        elif e.type == pg.MOUSEMOTION and self.drag:
            button, pos = self.drag
            dx, dy = e.pos[0] - pos[0], e.pos[1] - pos[1]
            if button == 1:
                self._rotate(dx * 0.5, -dy * 0.25)
            else:
                self._pan(dx, dy)
            self.drag = button, e.pos
        return False

    def _render(self):
        signature = (
            self.selection, self.angle, self.tilt, self.zoom, self.pair, tuple(self.pan), self.under,
            self.steer,
        )
        if self.last == signature:
            return
        self.last = signature
        if not self.render and not self.error:
            if os.getenv("DOWNFORCE_SOFTWARE") == "1":
                self.error = "Software mode selected"
            else:
                try:
                    from .renderer3d import CircuitRenderer

                    self.render = CircuitRenderer(None)
                except Exception as exc:  # noqa: BLE001 - unsupported OpenGL driver
                    self.error = str(exc) or "3D unavailable"
        if self.render:
            try:
                view = Bench(self)
                self.render.inspect(self.image, view, self.paint)
            except Exception as exc:  # noqa: BLE001 - keep the sheet usable after device loss
                self.close()
                self.error = str(exc) or "3D unavailable"
            else:
                if self.aligned and not self.under:
                    self._angles(view)
                if (self.angle, self.tilt) == VIEWS[1] and not self.under:
                    self._gauges(view)
                return
        self.image.fill((200, 202, 184))
        for x in range(0, STAGE.width, 40):
            rule(self.image, x, 0, x, STAGE.height, LINE)
        for y in range(0, STAGE.height, 40):
            rule(self.image, 0, y, STAGE.width, y, LINE)
        for i, wing in enumerate(self.pair):
            if self.selection not in (i, 2):
                continue
            x = STAGE.width / 2 + (300 * self.zoom * (2 * i - 1) if self.selection == 2 else 0)
            angle = radians(self.angle)
            zoom = min(
                117 if self.selection == 2 else 205,
                354 / (4.6 * abs(sin(angle)) + 1.75 * abs(cos(angle))),
            )
            draw_car(
                self.image,
                self.pan + (x - 0.24 * zoom * self.zoom * cos(angle), 244),
                zoom * self.zoom,
                angle,
                number=i + 7,
                wing=wing,
                pigment=self.pigment,
                sponsors=self.sponsors,
            )

    def _gauges(self, view):
        """Project the two static ride and spring readouts below each side view."""
        w, h = view.size
        if view.ppm * (Car.FRONT + Car.REAR) < 226:
            return
        for pose in view.poses:
            setup = self.suspension[pose.number - 7]
            if not setup:
                continue
            for label, axle, offset in (("F", setup.front, Car.FRONT), ("R", setup.rear, -Car.REAR)):
                # The renderer reads the framebuffer directly into a downward-Y
                # surface. Match its near-side tyre contacts in the side preset.
                point = (pose.x - offset, pose.y + Car.HALF_TRACK)
                u, v = (view.matrix @ (*point, 0, 1))[:2]
                x, y = round((1 + u) * w / 2), round((1 + v) * h / 2)
                if not (114 <= x <= w - 114 and 0 <= y <= h - 66):
                    continue
                rule(self.image, x, y + 5, x, y + 22, DARK, 4)
                rule(self.image, x, y + 5, x, y + 22, GOLD, 2)
                pg.draw.rect(self.image, DARK, (x - 108, y + 22, 216, 35))
                pg.draw.rect(self.image, GOLD, (x - 108, y + 22, 32, 35))
                text(self.image, label, x - 92, y + 39, 18, "code", DARK, "center")
                text(self.image, f"{axle.height} mm", x - 66, y + 39, 17, "code", WHITE)
                text(self.image, f"{axle.spring} N/mm", x + 97, y + 39, 16, "code", GOLD, "right")

    def _angles(self, view):
        """Draw road verticals and the measured angles at the projected hubs."""
        preset = self.angle, self.tilt
        if preset not in (FRONT, *VIEWS[1:]) or view.ppm < 87:
            return
        w, h = view.size

        def pixel(p):
            u, v = (view.matrix @ (*p, 1))[:2]
            return pg.Vector2((1 + u) * w / 2, (1 + v) * h / 2)

        def axis(hub, direction, length):
            half = direction.normalize() * length
            pg.draw.line(self.image, DARK, hub - half, hub + half, 4)
            pg.draw.line(self.image, GOLD, hub - half, hub + half, 2)
            for p in (hub - half, hub + half):
                pg.draw.circle(self.image, DARK, p, 5)
                pg.draw.circle(self.image, GOLD, p, 3)

        def badge(x, y, label):
            if 83 <= x <= w - 83 and 17 <= y <= h - 17:
                pg.draw.rect(self.image, DARK, (x - 82, y - 16, 164, 32))
                text(self.image, label, x, y, 16, "code", GOLD, "center")

        for pose in view.poses:
            if not pose.alignment:
                continue
            _, *tyres = transforms(pose)
            loaded_wheels(pose, tyres)
            for i, (tyre, angle) in enumerate(zip(tyres, pose.alignment, strict=True)):
                point = tyre[:3, 3].astype(float)
                hub = pixel(point)
                if preset == FRONT and i < 2 or preset == VIEWS[2] and i >= 2:
                    # FL appears on the right when looking at the nose.
                    for offset in range(-64, 68, 8):
                        rule(self.image, hub.x, hub.y + offset, hub.x, hub.y + offset + 4, WHITE, 2)
                    axis(hub, pixel(point + tyre[:3, 2]) - hub, min(66, view.ppm * 0.34))
                    tag = ("FL", "FR", "RL", "RR")[i]
                    if Car.HALF_TRACK * view.ppm >= 84:
                        badge(hub.x, h - 35, f"{tag}   {degrees(angle.camber):+.2f}°")
                elif preset == VIEWS[1] and i == 0:
                    caster = self.geometry[pose.number - 7].caster / 100
                    # Positive caster puts the upper ball joint aft of the lower.
                    tip = point + (sin(radians(caster)), 0, cos(radians(caster)))
                    extent = min(88, round(view.ppm * 0.44))
                    for offset in range(-extent, extent, 8):
                        rule(self.image, hub.x, hub.y + offset, hub.x, hub.y + offset + 4, WHITE, 2)
                    axis(hub, pixel(tip) - hub, extent)
                    badge(hub.x, hub.y - extent - 25, f"CASTER  {caster:.2f}°")
                elif preset == VIEWS[3]:
                    axis(hub, pixel(point + tyre[:3, 0]) - hub, view.ppm * (0.39 if i < 2 else 0.43))
                    if i % 2 == 0:
                        badge(hub.x, h - 26, f"TOE  {degrees(angle.toe):+.2f}°")

    def _alignment_sheet(self, dst):
        for x, label in ((498, "CAR"), (575, "CAMBER F"), (726, "CAMBER R"),
                         (877, "CASTER"), (1000, "TOE F"), (1123, "TOE R")):
            text(dst, label, x, 618, 14, "code", DIM, spacing=1)
        for i, spec in enumerate(self.geometry):
            y = 646 + 28 * i
            chosen = self.selection in (i, 2)
            if chosen:
                pg.draw.rect(dst, (216, 229, 204), (491, y - 12, 744, 24))
            ink = INK if chosen else DIM
            text(dst, f"0{i + 7}", 498, y, 17, "code", ink)
            if not spec:
                text(dst, "STOCK", 575, y, 17, "code", ink)
                continue
            for x, value in ((575, spec.front_camber), (726, spec.rear_camber),
                             (877, spec.caster), (1000, spec.front_toe), (1123, spec.rear_toe)):
                text(dst, f"{value/100:+.2f}°", x, y, 17, "code", ink)

    def _sheet(self, dst):
        d = self.design
        power, mass, wear = f"{self.peak} hp", f"{d.kg} kg", f"{self.wear:.0%}"
        if self.works:
            selected = self.works if self.selection == 2 else (self.works[self.selection],)
            power = " / ".join(dict.fromkeys(str(b.peak) for b in selected)) + " hp"
            mass = " / ".join(dict.fromkeys(str(b.kg) for b in selected)) + " kg"
            wear = " / ".join(dict.fromkeys(f"{b.wear:.0%}" for b in selected))
        for i, (name, value, level) in enumerate(
            (
                ("PEAK POWER" if self.engine else "V12 ENGINE", power, d.engine),
                ("DRY MASS", mass, d.chassis),
                ("ENGINE WEAR" if self.engine else "WEAR RATE", wear, d.reliability),
            )
        ):
            x = 49 + i * 150
            text(dst, name, x, 620, 15, "code", DIM, spacing=1)
            text(dst, value, x, 650, 26, "strong", INK, max_w=132)
            for j in range(8):
                pg.draw.rect(dst, TEAL if j < level else (199, 199, 178), (x + 14 * j, 676, 11, 5))
        rule(dst, 475, 606, 475, 689)
        if self.aligned and not self.under:
            self._alignment_sheet(dst)
            return
        for x, title in (
            (498, "CAR"),
            (566, "AERO SETUP"),
            (757, "TRIM"),
            (888, "LOAD"),
            (1017, "DRAG"),
        ):
            text(dst, title, x, 618, 14, "code", DIM, spacing=1)
        text(dst, f"AT {self.speed} KM/H", 1234, 618, 14, "code", RED, "right", spacing=1)
        speed = self.speed / 3.6
        for i, wing in enumerate(self.pair):
            y = 646 + 28 * i
            selected = self.selection in (i, 2)
            if selected:
                pg.draw.rect(dst, (216, 229, 204), (491, y - 12, 744, 24))
            down = wing.front_force(speed) + wing.rear_force(speed)
            drag = wing.drag(speed)
            floor, setup = self.floors[i], self.suspension[i]
            ride = ""
            if floor and floor.active:
                reading = (
                    setup.floor_reading(floor, speed, wing) if setup else floor.sample(speed)
                )
                down += reading.load
                drag += reading.drag
                ride = f"RIDE {floor.height_mm} mm"
            if setup:
                ride = f"F {setup.front.height}  R {setup.rear.height} mm"
            if ride:
                text(dst, ride, 1230, y, 17, "code", INK if selected else DIM, "right", 137)
            for x, value in (
                (498, f"0{i + 7}"),
                (566, _mount(wing).upper()),
                (757, trim(wing)),
                (888, f"{down:.0f} N"),
                (1017, f"{drag:.0f} N"),
            ):
                text(dst, value, x, y, 17, "code", INK if selected else DIM)

    def draw(self, dst, mouse):
        with identity(self.year, paint=self.paint):
            unit = "DF-01   /   V12"
            if self.engine:
                induction = "TURBO" if self.engine.turbo else "N/A"
                unit = f"{self.engine.litres:.1f} L  {self.engine.code}  {induction}"
            heading = "ALIGNMENT" if self.aligned else "CAR INSPECTION   /   " + self.team.upper()
            drawing_board(dst, unit, heading)
            self._render()
        dst.blit(self.image, STAGE)
        for i, name in enumerate(self.drivers):
            if self.selection not in (i, 2):
                continue
            x = 43 + (i * STAGE.width // 2 if self.selection == 2 else 0)
            pg.draw.rect(dst, DARK, (x, 97, 303, 51))
            pg.draw.rect(dst, self.pigment or PAINTS[self.paint][1], (x, 97, 59, 51))
            text(dst, f"0{i + 7}", x + 29, 122, 32, "title", WHITE, "center")
            text(dst, name.upper(), x + 72, 113, 18, "code", WHITE, max_w=218, spacing=1)
            mount = _mount(self.pair[i]).upper()
            if self.tunnels:
                mount = self.floors[i].skirt.upper() + " SKIRTS"
            if self.works and self.works[i].article:
                mount += "  /  " + self.works[i].article
            text(dst, mount, x + 72, 134, 14, "code", GOLD, spacing=2, max_w=218)
        rule(dst, 23, STAGE.bottom, 1256, STAGE.bottom, INK)
        rule(dst, 23, 596, 1256, 596, INK)
        rule(dst, 23, 698, 1256, 698, INK)
        self._sheet(dst)
        text(dst, f"{self.zoom:.0%}", 786, 565, 16, "code", INK, "center")
        if self.study is None and (not self.tunnels or self.error):
            colour = PAINTS[self.paint][0].upper()
            if self.pigment and self.pigment != tuple(PAINTS[self.paint][1]):
                colour = "#" + bytes(self.pigment).hex().upper()
            text(dst, colour, 1129, 565, 17, "code", DIM, "center", spacing=1)
        text(
            dst,
            "A / D  Steer    Z  Centre    T  View    Drag to rotate    Wheel to zoom"
            if self.aligned and not self.error else
            "Drag or arrows to rotate   /   Wheel to zoom   /   Right drag to pan   /   T  View",
            235,
            723,
            16,
            "code",
            DIM,
            max_w=784,
        )
        text(
            dst,
            "2D PLAN" if self.error else "3D INSPECTION",
            1234,
            723,
            16,
            "code",
            RED if self.error else TEAL,
            "right",
            spacing=1,
        )
        pointer = STAGE.collidepoint(mouse)
        for _, bounds, label, selected in self._buttons():
            rect = pg.Rect(bounds)
            over = rect.collidepoint(mouse)
            toggle(dst, rect, label, over, selected)
            pointer |= over
        return pointer
