"""Adelaide race control, camera crews and spectators in the November sun."""

import math
import random
from bisect import bisect_right
from dataclasses import dataclass
from typing import NamedTuple

import numpy as np

from . import marshal_medical, pit_board_data, wall_data
from .adelaide_cranes import beam
from .flag_cloth import traffic
from .goldstone import IVORY, STEEL, _Mesh, _Site
from .grid_cache import model
from .marshal_mesh import MOTION as _MOTION  # noqa: F401 - shared with the mesh previews
from .marshal_mesh import (
    index_finger,
    marshal,
    pointing_finger,
    post_pose,
    signal_tick,
    signalling_arm,
    signalling_body,
    signalling_head,
)
from .marshal_mesh import signal_arm as _wave
from .race_control import POSTS as _POSTS
from .race_control import Neutral
from .spectator_flags import FLAGS
from .spectators import fan
from .staff_attention import StaffAttention
from .staff_conversation import Gesture, exchange

_NAVY = 0x20334A
_BLACK = 0x141921
_WHITE = 0xFFFDF1
_SKIN = 0xCB8962


@dataclass(frozen=True, slots=True)
class Signals:
    elapsed: float
    chequered: bool
    boards: tuple[pit_board_data.Board, ...] = ()
    neutral: Neutral | None = None
    wall: tuple[wall_data.Reading, ...] = ()

    @classmethod
    def sample(cls, race, countdown, visits=()):
        """Freeze only race-control information for the isolated renderer."""
        # Raise the flag as the leader enters the last timing sector. An
        # unstarted timer also has gate zero next, as does an invalid lap.
        active = getattr(race, "active", range(len(race.timers)))
        finish = race.winner is not None or any(
            t.active and not t.invalid and t.laps == race.laps - 1 and t.next_gate == 0
            for t in (race.timers[i] for i in active)
        )
        director = getattr(race, "director", None)
        neutral = director.sample() if director else None
        boards = pit_board_data.sample(race)
        return cls(race.elapsed - countdown / 120, finish, boards, neutral,
                   wall_data.sample(race, boards, countdown, visits))

    @property
    def lights(self):
        if self.neutral:
            if self.neutral.phase in ("red", "restart"):
                return "red"
            if self.neutral.phase == "green":
                return "green"
        # The five-red-lights-out procedure arrived in 1996.
        return "red" if self.elapsed < 0 else "green" if self.elapsed < 3 else "off"


def _strut(site, a, b, radius, paint):
    """Two crossed strips for an angled scaffold member or monopod."""
    p = site.p
    x, y, z = a
    u, v, w = b
    span = math.hypot(w - z, v - y)
    r = radius / span
    for dx, dy, dz in ((radius, 0, 0), (0, r * (w - z), r * (y - v))):
        site.mesh.quad(
            p(x - dx, y - dy, z - dz),
            p(x + dx, y + dy, z + dz),
            p(u + dx, v + dy, w + dz),
            p(u - dx, v - dy, w - dz),
            paint,
        )


def camera_crane(site):
    """Counterbalanced television jib, console and fixed upper swivel."""
    box = site.box
    blue, red = 0x1A4093, 0xE83427
    # A four-legged pedestal and a monitor beside the pan controls.
    for x in (-1.18, 1.18):
        for y in (-1.13, 1.13):
            box(x, y, 0, 0.32, 0.32, 0.14, _BLACK)
            beam(site, (x, y, 0.12), (0, 0, 1.25), 0.14, STEEL)
    box(0, 0, 0.73, 0.4, 0.4, 1.68, _NAVY)
    box(0, 0, 1.58, 0.78, 0.55, 0.58, blue)
    box(0, 0, 2.31, 0.74, 0.54, 0.55, red)
    box(1.03, -0.62, 0, 0.81, 0.72, 0.06, _NAVY)
    box(0.71, -0.03, 1.10, 1.29, 0.58, 0.1, _BLACK)
    box(1.03, 0.07, 1.2, 0.38, 0.35, 0.32, _NAVY)
    box(1.03, -0.11, 1.24, 0.3, 0.02, 0.24, 0x709FA6)
    for x in (0.825, 1.235):
        box(x, -0.23, 1.15, 0.105, 0.105, 0.05, 0x3C4754)

    # Three long chords, diagonal webbing and stays over the king post.
    beam(site, (0, -2, 1.16), (0, 0, 2.6), 0.38, _NAVY)
    for j in range(3):
        box(0, -2, 0.78 + 0.25 * j, 1.08, 0.68, 0.23, red if j == 1 else _BLACK)

    def chord(x, y):
        return x, y, (2.38 if x else 2.85) + 0.72 * y

    beam(site, chord(0, 0), chord(0, 6.5), 0.088, red)
    for x in (-0.19, 0.19):
        beam(site, chord(x, 0), chord(x, 6.5), 0.115, blue)
        for j in range(10):
            y = j * 0.65
            apex = chord(0, y + 0.325)
            _strut(site, chord(x, y), apex, 0.038, STEEL)
            _strut(site, chord(x, y + 0.65), apex, 0.038, STEEL)
        top = (x, 1.24, 5.56)
        beam(site, chord(x, 2.44), top, 0.075, _NAVY)
        _strut(site, (x, -2, 1.45), top, 0.024, _BLACK)
        _strut(site, top, (x, 6.5, 7.45), 0.024, _BLACK)

    box(0, 6.5, 7.0, 0.78, 0.32, 0.56, blue)
    site.lettering("TV", (0, 6.67, 7.28), 0.053, (0, -0.057), _WHITE)
    box(0, 6.5, 6.94, 0.24, 0.24, 0.07, _BLACK)


def _broadcast(site, index, deck):
    """Scaffold, guardrails and the fixed legs of the pan head."""
    from .tv_mesh import AXIS

    box = site.box
    floor = deck - 0.07
    mid = floor / 2
    for x in (-1.31, 1.31):
        for y in (-1.31, 1.31):
            box(x, y, 0, 0.094, 0.094, deck + 0.84, STEEL, 0.22)
            for lo, hi in ((0.22, mid), (mid, floor - 0.11)):
                _strut(site, (x, y, lo), (-x, y, hi), 0.041, STEEL)
                _strut(site, (x, y, lo), (x, -y, hi), 0.041, STEEL)
        for z in (mid, deck + 0.71):
            box(x, 0, z, 0.074, 2.68, 0.07, STEEL)
            box(0, x, z, 2.68, 0.074, 0.07, STEEL)
    for i in range(round(floor / 0.34)):
        box(-1.37, 0, 0.22 + i * 0.34, 0.07, 0.72, 0.06, STEEL)
    box(0, 0, floor - 0.24, 2.84, 2.84, 0.24, _NAVY)
    box(0, 1.37, floor - 0.04, 2.72, 0.04, 0.74, 0x1A4093)
    site.lettering("TV", (0, 1.40, floor + 0.33), 0.103, (0, -0.083), _WHITE)
    site.lettering(
        f"{index + 1:02}", (0.99, 1.40, floor + 0.33), 0.045, (0, -0.051), _WHITE
    )
    top = deck + AXIS - 0.25
    for x, y in ((0, 0.56), (-0.48, -0.28), (0.48, -0.28)):
        box(x, y, floor, 0.12, 0.12, 0.06, _BLACK)
        beam(site, (x, y, floor + 0.04), (0, 0, top - 0.04), 0.062, STEEL)
        beam(
            site,
            (x * 0.88, y * 0.88, floor + 0.19),
            (0, 0, floor + 0.29),
            0.029,
            _BLACK,
        )
    box(0, 0, top - 0.105, 0.28, 0.28, 0.105, _BLACK)


def _press(site):
    """A low timber step behind the wall, level with a gap in the catch wire."""
    from .adelaide_press import DECK

    box = site.box
    for x in (-1.12, 0, 1.12):
        for y in (-0.35, 0.35):
            box(x, y, 0, 0.069, 0.069, DECK - 0.04, STEEL)
        box(x, 0, DECK - 0.13, 0.072, 0.86, 0.08, _NAVY)
    for y in (-0.32, -0.105, 0.11, 0.325):
        box(0, y, DECK - 0.05, 2.52, 0.209, 0.05, 0xAC865D)
    box(0, -0.5, 0.30, 1.24, 0.33, 0.055, _NAVY)
    for x in (-0.54, 0.54):
        box(x, -0.54, 0, 0.07, 0.07, 0.31, STEEL)


def _rail_fans(site, rng):
    """Two flags per bank, with space for their tips inside the end posts."""
    site.box(0, 0.55, 0.94, 6.65, 0.06, 0.08, STEEL)
    for x in (-3.2, 0, 3.2):
        site.box(x, 0.55, 0, 0.06, 0.06, 1.02, STEEL)
    flags = {2: "AU", 6: rng.choice(FLAGS[1:])}
    if rng.random() < 0.5:
        flags[2], flags[6] = flags[6], flags[2]
    for i in range(9):
        x = (i - 4) * 0.73 + rng.uniform(-0.06, 0.06)
        y = rng.uniform(-0.31, 0.08)
        shirt = rng.choice((_NAVY, IVORY, _WHITE, 0xEE3333, 0x378BC6, 0xEABA23, 0x15978D))
        cap = rng.choice((_WHITE, IVORY, _NAVY, 0xE72D2D, 0x563827))
        skin = rng.choice((0xF5BE93, 0xAC6743, _SKIN))
        size = rng.uniform(0.93, 1.06)
        turn = rng.uniform(-0.39, 0.39)
        fan(site, x, y, 0, shirt, skin, cap, turn, size, standing=True, flag=flags.get(i))


_OBSERVER = -1.05
_SIDES = (_OBSERVER - 0.63, 0.63)
_LEGS = tuple((x, y) for x in _SIDES for y in (-0.52, 0.52))
_LEG_WIDTH = 0.075


def _flag_rack(site, z):
    """Rolled spare flags strapped inside the left rail."""
    site.box(_OBSERVER - 0.41, 0.41, z, 0.34, 0.123, 0.156, _NAVY)
    for index, colour in enumerate((0x1E54DE, 0x229D40, 0xEB342F)):
        x = _OBSERVER - 0.52 + index * 0.11

        def ring(h, r, x=x):
            return [
                site.p(
                    x + r * math.cos(i * math.pi / 4),
                    0.41 + r * math.sin(i * math.pi / 4),
                    z + h,
                )
                for i in range(8)
            ]

        top = 0.81 - 0.04 * index
        site.mesh.rings(ring(0.145, 0.04), ring(top, 0.045), colour)
        site.mesh.rings(ring(top, 0.045), ring(top, 0.015), colour)
        site.mesh.rings(ring(0.47, 0.044), ring(0.5, 0.044), _NAVY)
        site.box(x, 0.41, z + top - 0.01, 0.029, 0.029, 0.089, 0xD9AC70)


def _stand(site, finish):
    """Extend the regular platforms to the left, keeping the flag mount fixed."""
    box = site.box
    z = _stand_height(finish)
    if not finish:
        for x, y in _LEGS:
            box(x, y, 0, _LEG_WIDTH, _LEG_WIDTH, z + 0.92, STEEL)
        for x in _SIDES:
            box(x, 0, z + 0.9, 0.06, 1.13, 0.06, STEEL)
        for y in (-0.5166, 0.5166):
            box(_OBSERVER / 2, y, z + 0.9, 1.33 - _OBSERVER, 0.06, 0.06, STEEL)
        box(_OBSERVER / 2, 0, z - 0.17, 1.41 - _OBSERVER, 1.21, 0.17, _NAVY)
        _flag_rack(site, z)
    else:
        for x in (-0.61, 0.61):
            box(x, 0, 0.91, 0.085, 0.55, z - 0.99, STEEL)
            box(x, 0.344, z, 0.056, 0.056, 0.9, STEEL)
        box(0, 0, z - 0.10, 1.54, 0.76, 0.1, _NAVY)
        box(0, 0.344, z + 0.9, 1.33, 0.06, 0.06, STEEL)


def _stand_height(finish):
    return 1.34 if finish else 2.86


def _platform_height(terrain, centre, front, finish):
    """Match the scenery plinth, level with the highest of the scaffold feet."""
    base = terrain.sample(*centre)
    if not finish:
        # _Mesh.vertices samples the corners of the four square feet in float32.
        edges = (-_LEG_WIDTH / 2, _LEG_WIDTH / 2)
        points = [(x + dx, y + dy) for x, y in _LEGS for dx in edges for dy in edges]
        vx, vy = front
        xy = np.asarray(centre + np.asarray(points) @ ((vy, -vx), (vx, vy)), "f4")
        base = max(base, terrain.sample(*xy.T).max())
    return base + _stand_height(finish)


def _offset(station, wall):
    from .adelaide import PIT_WALL

    return PIT_WALL + 0.4 if station == 0 else wall + 1.61


def event_furniture(grounds, site, wall, television=None):
    """Resolve the broadcast and public areas against the other scenery."""
    from .adelaide_press import SITES
    from .rescue_posts import build_posts

    rng = random.Random(19951112)
    for i, side in ((0, 1), *_POSTS.items()):
        perch = site(i, side * _offset(i, wall(i, side)))
        first = len(grounds.mesh.faces)
        _stand(perch, i == 0)
        grounds.mesh.foundation(first, perch.ox, perch.oy)
        grounds.reserved.append((perch.ox, perch.oy, 1.08))
        if i:
            grounds.reserved.append((*perch.p(_OBSERVER, 0, 0)[:2], 1.08))

    def place(i, side, setback, yaw, w, d, h, draw, *args):
        for step in (0, -8, 9, -16, 16):
            k = i + step
            at = site(k, side * (wall(k, side) + setback), yaw)
            if grounds.place(at, w, d, h, draw, *args):
                return at, k
        return None

    for index, (i, side) in enumerate(
        (
            (209, 1),
            (370, 1),
            (649, -1),
            (982, 1),
            (1457, 1),
            (1821, -1),
            (2072, 1),
            (2707, -1),
            (2979, 1),
            (3241, -1),
            (3498, -1),
            (3571, 1),
        )
    ):
        # Narrow streets need another metre to see over the catch fencing.
        deck = 7.0 if wall(i, side) < 10 else 6.0
        placed = place(i, side, 11.2, 1.08, 3.68, 3.65, deck, _broadcast, index, deck)
        if placed and television is not None:
            at, k = placed
            television.install(at, k, index, deck=deck)
    for i, side in SITES.items():
        at = site(i, side * (wall(i, side) + 1.6))
        first = len(grounds.mesh.faces)
        _press(at)
        grounds.mesh.foundation(first, at.ox, at.oy)
        grounds.reserved.append((at.ox, at.oy, 1.5))
        if television is not None:
            television.press.install(at, i)
    build_posts(grounds, site, wall)
    for i in range(282, 3490, 58):
        side = 1 if i < 1910 or (i // 58) % 2 else -1
        place(i, side, 5.6, 0, 6.8, 1.6, 3.4, _rail_fans, rng)


def _gantry(state):
    """Visored red and green lenses facing the oncoming grid."""
    mesh = _Mesh()
    site = _Site(mesh, (0, 0), (0, 1))
    for x in (-2.05, 2.05):
        site.box(x, 1.24, 5.59, 2.02, 0.35, 0.58, _BLACK)
        site.box(x, 1.53, 6.1, 2.02, 0.49, 0.06, _NAVY)
        for dx in (-0.7, 0.7):
            site.box(x + dx, 1, 5.67, 0.081, 0.19, 0.55, STEEL)
        for j in range(4):
            cx = x + (j - 1.5) * 0.477
            red = j < 2
            on = state == ("red" if red else "green")
            tint = (
                (0xFF2113 if red else 0x19FA4C)
                if on
                else (0x59221C if red else 0x13443A)
            )

            # A bevelled rim keeps the lamps round at the front of the grid.
            def ring(y, radius, cx=cx):
                return [
                    (
                        cx + radius * math.cos(k * math.tau / 12),
                        y,
                        5.86 + radius * math.sin(k * math.tau / 12),
                    )
                    for k in range(12)
                ]

            border = ring(1.48, 0.212)
            lens = ring(1.5, 0.184)
            mesh.rings(ring(1.41, 0.211), border, _BLACK)
            mesh.rings(border, lens, 0x405161)
            for k in range(0, 12, 2):
                mesh.quad(lens[k - 2], lens[k - 1], lens[k], (cx, 1.55, 5.86), tint)
    vertices = mesh.vertices()
    # Light sources must still read clearly under the bridge in wet conditions.
    bright = vertices[:, 6:9].max(axis=1) > 0.94
    vertices[bright, 6:9] *= 2.45
    return vertices


def _transform(centre, front, z):
    """Same local axes as goldstone._Site, column-major for OpenGL."""
    x, y = centre
    vx, vy = front
    return np.array(
        (vy, -vx, 0, 0, vx, vy, 0, 0, 0, 0, 1, 0, x, y, z, 1), "f4"
    ).tobytes()


def _warning_posts(road, reverse, hazards):
    """The preceding station waves yellow until the local hazard clears."""
    posts = list(_POSTS)
    result = set()
    for hazard in hazards:
        dx, dy = road.T
        index = int(np.argmin((dx - hazard.x) ** 2 + (dy - hazard.y) ** 2))
        slot = bisect_right(posts, index) - (0 if reverse else 1)
        result.add(posts[slot % len(posts)])
    return result


class TracksideFrame(NamedTuple):
    """One shutter-time snapshot for the main, mirror and shadow passes."""

    lights: str
    flags: dict
    boards: dict
    television: tuple
    crew: tuple
    plumes: tuple
    cranes: tuple
    recovery: tuple
    medical: tuple
    states: dict
    officials: tuple
    safety: tuple
    wall: tuple
    elapsed: float
    attention: StaffAttention
    sheets: dict


class RaceControl:
    """Upload each signal once and sample by simulation time for all cameras."""

    def __init__(self, gpu, track, terrain, grid_size=6):
        from .adelaide import cross_sections, wall_distances
        from .adelaide_recovery import Removal
        from .adelaide_rescue import Rescue
        from .adelaide_tv import Television
        from .flag_signals import FlagSignals
        from .garage_activity import GarageActivity
        from .medical_crew import MedicalCrew
        from .medical_vehicles import MedicalVehicles
        from .pedestrians import Pedestrians
        from .pit_boards import PitBoards
        from .race_officials import RaceOfficials
        from .safety_car import SafetyCar
        from .wall_teams import WallTeams

        self.road, normal, _ = cross_sections(track)
        self.reverse = track.reverse
        self.tv = Television(gpu, self.road, terrain, self.reverse)
        self.pedestrians = Pedestrians(gpu, track, terrain)
        self.garage = GarageActivity(gpu, self.road, normal, terrain)
        self.boards = PitBoards(gpu, self.road, normal, terrain, grid_size, self.reverse)
        self.original_grid = not self.reverse and np.allclose(
            self.road[0], track.route[0]
        )
        self.wall = (
            WallTeams(gpu, grid_size, self.road, normal, terrain)
            if self.original_grid and grid_size in (6, 26) else None
        )
        n = normal[32]
        centre = self.road[32]
        self.gantry = _transform(centre, (-n[1], n[0]), terrain.sample(*centre))
        self.lights = {key: gpu._mesh(_gantry(key)) for key in ("off", "red", "green")}
        walls = wall_distances(track)
        self.rescue = Rescue(gpu, self.road, normal, walls, terrain, self.reverse)
        self.removal = Removal(gpu, track, self.road, normal, walls, terrain)
        self.vehicles = MedicalVehicles(gpu, self.road, normal, walls, terrain)
        self.medics = MedicalCrew(gpu, self.road, normal, walls, terrain)
        self.officials = RaceOfficials(gpu, track, terrain)
        self.safety = SafetyCar(gpu, track, terrain) if grid_size == 26 else None
        self.extra = FlagSignals(gpu, separate_head=True)
        self.posts = {}
        self.people = {}
        self.observers = {}
        centres = []
        for index, (i, side) in enumerate(((0, 1), *_POSTS.items())):
            centre = self.road[i] + side * normal[i] * _offset(
                i, walls[int(side > 0)][i]
            )
            front = -side * normal[i]
            z = _platform_height(terrain, centre, front, i == 0)
            self.posts[i] = _transform(centre, front, z)
            centres.append((*centre, z + 1.4, 1))
            approach = -side if self.reverse else side
            parts = model(gpu, f"marshal-{index}", marshal, index, approach, False, True, count=4)
            self.people[i] = tuple(gpu._mesh(part) for part in parts)
            self.extra.prepare(index, approach)
        self.stations = tuple(self.posts)
        self.centres = np.asarray(centres)
        for index, station in enumerate(self.stations[1:], 1):
            # Share the existing roster's meshes, with a different face and
            # independent idle timing for the observer on the same platform.
            other = 1 + (index + 4) % len(_POSTS)
            source = self.stations[other]
            approach = -_POSTS[source] if self.reverse else _POSTS[source]
            base = np.frombuffer(self.posts[station], "f4").reshape(4, 4).T.copy()
            base[:3, 3] += _OBSERVER * base[:3, 0]
            self.observers[station] = other, approach, base, self.people[source]
        self.observer_arm = gpu._mesh(_wave())
        self.finger = gpu._mesh(index_finger())
        self.idle = {
            finish: gpu._mesh(_wave(finish=finish)) for finish in (False, True)
        }

    def frame(self, signals, conditions, vintage=False, paint=0, poses=(), *, now=None, wakes=None):
        """Sample once for the camera, shadows and wet road reflection."""
        race = signals if self.original_grid else None
        calls = conditions.responses if conditions else ()
        hazards = (*conditions.hazards, *conditions.wheel_obstructions, *conditions.wheel_pickups, *calls) if conditions else ()
        if now is None:
            clock = conditions or signals or (poses[0] if poses else None)
            now = clock.elapsed if clock else 0
        attention = StaffAttention(now, poses, conditions)
        jobs = conditions.recoveries if conditions else ()
        clearances = conditions.clearances if conditions else ()
        hits = getattr(conditions, "npc_hits", ())
        hazards += tuple(marshal_medical.caution_positions(hits, now))
        cranes, recovery, warnings = self.removal.frame(
            poses, jobs, clearances, now, npc_hits=hits
        )
        medical = conditions.medical if conditions else ()
        response = self.vehicles.frame(medical, now) + self.medics.frame(medical, now)
        hazards += (*warnings, *clearances, *medical)
        neutral = race.neutral if race else None
        if neutral is not None:
            states = dict(neutral.flags)
            posts = set(states)
            phase = neutral.phase
        else:
            posts = _warning_posts(self.road, self.reverse, hazards) if hazards else set()
            states = {}
            phase = "yellow" if posts else "racing"
        if race and race.chequered and phase not in ("red", "restart"):
            states.pop(0, None)
            posts.add(0)
        frames = {}
        if posts:
            clock = race.elapsed if race else now
            frames = {
                i: signal_tick(i, clock, states.get(i, "finish" if i == 0 else "yellow"))
                for i in posts
            }
        if wakes is None:
            wakes = traffic(poses, conditions)
        sheets = self.extra.sample(now, frames, states, self.posts, conditions, wakes, self.reverse)
        boards = self.boards.frame(signals, vintage, paint, now=now, attention=attention)
        crew, plumes = self.rescue.frame(poses, calls, now, attention)
        television = self.tv.frame(
            poses,
            now=now,
            incidents=attention.incidents,
            passes=tuple(e for e in conditions.crowd_events if e.kind == "pass") if conditions else (),
            in_pits=conditions.in_pits if conditions else (),
        )
        wall = self.wall.frame(race, paint, now=now, attention=attention) if self.wall else ()
        return TracksideFrame(
            race.lights if race else "off", frames, boards, television, crew, plumes,
            cranes, recovery, response, states, self.officials.frame(phase, now),
            self.safety.frame(neutral, now) if self.safety else (),
            wall, now, attention, sheets,
        )

    def _waiting(self, matrix, layer, now, index, approach, base, kit, glove,
                 key, cue, gesture):
        legs, coat, sleeve, face = kit
        torso, neck, upper, arm = post_pose(index, approach, now, cue, gesture, key=key)
        matrix.write(base.T.tobytes())
        legs[layer].render()
        matrix.write((base @ torso).T.tobytes())
        coat[layer].render()
        if upper is not torso:
            matrix.write((base @ upper).T.tobytes())
        sleeve[layer].render()
        matrix.write((base @ neck).T.tobytes())
        face[layer].render()
        matrix.write((base @ arm).T.tobytes())
        glove[layer].render()
        if gesture.point:
            matrix.write((base @ pointing_finger(arm, gesture.point)).T.tobytes())
            self.finger[layer].render()

    def draw(self, matrix, camera, frame, *, shadow=False, surface=None):
        (light, frames, boards, television, crew, _, cranes, recovery, medical, states,
         officials, safety, wall, now, attention, sheets) = frame
        layer = 1 if shadow else 0
        matrix.write(self.gantry)
        self.lights[light][layer].render()
        # Include the full sweep of the flag even with its bearer off screen.
        # Unnormalised planes also work with the infinite far plane in chase view.
        planes = np.vstack((camera[3] + camera[:3], camera[3] - camera[:3]))
        self.pedestrians.draw(matrix, camera, planes, layer, attention)
        self.garage.draw(matrix, camera, planes, layer, attention)
        if boards:
            self.boards.draw(matrix, planes, boards, layer)
        self.tv.draw(matrix, planes, television, layer)
        self.removal.cranes.draw(matrix, planes, cranes, layer)
        radius = 3.0 * np.linalg.norm(planes[:, :3], axis=1)
        visible = (self.centres @ planes.T >= -radius).all(axis=1)
        for index in np.flatnonzero(visible):
            station = self.stations[index]
            post = self.posts[station]
            state = states.get(station, "finish" if station == 0 else "yellow")
            side = _POSTS.get(station, 1)
            approach = -side if self.reverse else side
            legs, body, sleeve, head = self.people[station]
            base = np.frombuffer(post, "f4").reshape(4, 4).T
            key = f"marshal/{index}"
            cue = attention.watch(key, base)
            gesture = Gesture()
            if station in self.observers:
                other, facing, partner, kit = self.observers[station]
                reply = Gesture()
                if station not in frames:
                    gesture, reply = exchange(f"post/{station}", now, attention, base, partner)
                observer = f"observer/{station}"
                self._waiting(matrix, layer, now, other, facing, partner, kit,
                              self.observer_arm, observer, attention.watch(observer, partner), reply)
            if station not in frames:
                self._waiting(matrix, layer, now, int(index), approach, base, self.people[station],
                              self.idle[station == 0], key, cue, gesture)
                continue
            matrix.write(post)
            legs[layer].render()
            tick = frames[station]
            if state == "finish":
                upper = self.extra.draw_finish(matrix, base, tick, layer, sheets[station])
            else:
                upper = base @ signalling_body(int(index), tick, state == "double")
                matrix.write(upper.T.tobytes())
                if state != "double":
                    body[layer].render()
                    arm = signalling_arm(int(index), tick, state == "safety", green=state == "green")
                    matrix.write((upper @ arm).T.tobytes())
                    sleeve[layer].render()
                self.extra.draw(state, tick, layer, finish=station == 0, index=int(index),
                                approach=approach, mount=(matrix, post), sheet=sheets[station])
            neck = signalling_head(int(index), approach, now, cue)
            matrix.write((upper @ neck).T.tobytes())
            head[layer].render()
        # The scenery cutaway can slice through a bearer standing between
        # the lens and the stretcher. Draw responders as foreground figures.
        if surface is not None:
            surface.value = 5
        if wall:
            self.wall.draw(matrix, planes, wall, layer)
        self.tv.draw(matrix, planes, officials, layer, radius=7.5)
        self.rescue.draw(matrix, planes, crew, layer)
        self.rescue.draw(matrix, planes, recovery, layer)
        self.tv.draw(matrix, planes, medical, layer, radius=4.15)
        self.tv.draw(matrix, planes, safety, layer, radius=3.6)
