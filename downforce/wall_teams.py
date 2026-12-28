"""Pit-side timing stations, crew gestures and call-outs on Victoria Park's straight."""

from math import hypot

import numpy as np

from . import wall_desk, wall_people, wall_standby
from .adelaide_grid import ENTRIES
from .constructors_1989 import team_for
from .pit_boards import _colours
from .scene3d import rotation
from .staff_conversation import Gesture, exchange
from .trackside_idle import personal_time
from .wall_data import CALL_TIME, REACTION, Reading, priority
from .wall_view import anchor

_X = (-1.875, -0.625, 0.625, 1.875)


def _at(base, x):
    frame = rotation()
    frame[0, 3] = x
    return base @ frame


def _actions(pair, boards, base, now):
    """Watch a car on the straight, then follow it past the station with the head."""
    approaching = {}
    for row in pair:
        board = boards.get(row.number)
        if board is None or not board.remaining or now <= 0:
            continue
        dx = board.x - base[0, 3]
        dy = board.y - base[1, 3]
        across = dx * base[0, 1] + dy * base[1, 1]
        along = dx * base[0, 0] + dy * base[1, 0]
        if 1 < across < 22 and abs(along) < 98:
            approaching[row.number] = float(along)
    event = priority(pair)
    for index in range(4):
        engineer = index in (1, 2)
        own = pair[index - 1] if engineer else None
        if event and (not engineer or event == own or event.event in ("win", "out")):
            yield event.event, event.age, 0
        elif own and own.event:
            yield own.event, own.age, 0
        elif approaching and (not engineer or own.number in approaching):
            along = (
                approaching[own.number]
                if engineer
                else min(approaching.values(), key=abs)
            )
            yield "approach", (98 - along) / 196 * REACTION, along / hypot(along, 11)
        elif engineer and own.status not in ("GRID", "OUT", "FIN", "WIN"):
            # Stagger headset conversations across teams and channels.
            phase = personal_time(f"radio/{own.number}", now) % 11.63
            yield "radio" if phase < REACTION else "watch", phase, 0
        else:
            yield "watch", 0, 0


class _Screen:
    def __init__(self, gpu, frame):
        self.frame = frame.T.tobytes()
        self.mesh = gpu._mesh(np.zeros((wall_desk.VERTICES, 10), "f4"), dynamic=True)
        self.previous = None

    def draw(self, matrix, row):
        if self.previous != row.screen:
            data = wall_desk.screen(*row.screen)
            self.mesh[2].write(data)
            self.count = len(data)
            self.previous = row.screen
        matrix.write(self.frame)
        self.mesh[0].render(vertices=self.count)


class _Station:
    def __init__(self, gpu, team, first, base):
        self.team = team
        self.frame = base.T.tobytes()
        self.desk = gpu._mesh(wall_desk.station(team, first))
        self.screens = [_Screen(gpu, _at(base, x)) for x in _X[1:3]]
        self.staff = []
        shared = {}
        for index, x in enumerate(_X):
            models = wall_people.rig(team, index)
            for vertices in models.values():
                if id(vertices) not in shared:
                    shared[id(vertices)] = gpu._mesh(vertices)
            self.staff.append(
                (_at(base, x), {k: shared[id(v)] for k, v in models.items()})
            )
        self.previous = None

    def draw(self, matrix, layer, now, pair, cues, attention):
        matrix.write(self.frame)
        self.desk[layer].render()
        if not layer:
            for screen, row in zip(self.screens, pair, strict=True):
                screen.draw(matrix, row)
        first = pair[0].number
        watches = (None,) * len(self.staff)
        gestures = [Gesture()] * len(self.staff)
        if attention is not None:
            numbers = (None, first, pair[1].number, None)
            watches = tuple(
                attention.watch(f"wall/{first}/{i}", base, number=number)
                for i, ((base, _), number) in enumerate(
                    zip(self.staff, numbers, strict=True)
                )
            )
            for i in (0, 2):
                if cues[i][0] == cues[i + 1][0] == "watch":
                    gestures[i : i + 2] = exchange(
                        f"wall/{first}/{i}-{i + 1}",
                        now,
                        attention,
                        self.staff[i][0],
                        self.staff[i + 1][0],
                        numbers=numbers[i : i + 2],
                        point_hands=(True, i == 0),
                    )
        key = now, cues, watches, tuple(gestures)
        if self.previous != key:
            # Reuse the solved limbs in the mirrors, sun map and reflections.
            self.parts = []
            for i, (base, kit) in enumerate(self.staff):
                bones = wall_people.pose(
                    i,
                    now,
                    *cues[i],
                    first=first,
                    attention=watches[i],
                    gesture=gestures[i],
                )
                for name, local in bones.items():
                    self.parts.append((kit[name], (base @ local).T.tobytes()))
            self.previous = key
        for mesh, transform in self.parts:
            matrix.write(transform)
            mesh[layer].render()


class WallTeams:
    def __init__(self, gpu, size, road, normal, terrain):
        self.gpu = gpu
        self.size = size
        self.posts = []
        self.bays = []
        self.kits = {}
        self.equipment = {}
        for first in range(7, 7 + size, 2):
            self.posts.append(anchor(first, size, road, normal, terrain))
            self.bays.append(anchor(first, size, road, normal, terrain, bay=True))
        self.points = np.array([m @ (0, 0, 1, 1) for m in self.posts])
        self.grid = ()
        if size == 26:
            self.grid = tuple(
                Reading(n, ENTRIES.index(n) + 1, 0, None, "GRID", 0)
                for n in range(7, 33)
            )
            self._prepare(0)

    def _prepare(self, paint):
        if paint not in self.kits:
            teams = []
            for i, base in enumerate(self.posts):
                first = i * 2 + 7
                team = team_for(first)
                if self.size == 6:
                    main, trim = _colours(first, False, paint)
                    team = team._replace(base=main, trim=trim)
                teams.append(_Station(self.gpu, team, first, base))
            self.kits[paint] = teams
        return self.kits[paint]

    def frame(self, signals, paint, *, now=None, attention=None):
        """Keep shutter-time values separate from the GPU's last displayed text."""
        rows = signals.wall if signals else self.grid
        if len(rows) != self.size:
            return ()
        if now is None:
            now = signals.elapsed if signals else 0
        boards = {b.number: b for b in signals.boards} if signals else {}
        return now, rows, boards, paint if self.size == 6 else 0, attention

    def draw(self, matrix, planes, state, layer):
        now, rows, boards, paint, attention = state
        teams = self._prepare(paint)
        scale = np.linalg.norm(planes[:, :3], axis=1)
        visible = (self.points @ planes.T >= -3.12 * scale).all(axis=1)
        for i, team in enumerate(teams):
            pair = rows[2 * i : 2 * i + 2]
            if visible[i]:
                cues = tuple(_actions(pair, boards, self.posts[i], now))
                team.draw(matrix, layer, now, pair, cues, attention)
            # The race GP has its own staffed service scene. This rehearsal
            # belongs to the DF-89 exhibition and never takes a car off track.
            for row in pair:
                if not row.drill or row.age >= CALL_TIME:
                    continue
                bay = self.bays[i]
                if (planes @ (bay @ (0, 2, 1, 1)) < -4.2 * scale).any():
                    continue
                watches = (
                    wall_standby.watch(
                        attention, bay, pair[0].number, row.number, row.age
                    )
                    if attention is not None
                    else None
                )
                for key, vertices, local in wall_standby.parts(
                    team.team, row.age, watches=watches
                ):
                    if key not in self.equipment:
                        self.equipment[key] = self.gpu._mesh(vertices)
                    matrix.write((bay @ local).T.tobytes())
                    self.equipment[key][layer].render()
