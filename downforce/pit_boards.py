"""One pit wall station per race number, independent of camera and running order."""

from math import hypot
from typing import TYPE_CHECKING, NamedTuple

import numpy as np

from . import pit_board_mesh
from .car_1989_mesh import livery
from .car_mesh import _PAINT
from .crew_motion import ease
from .grid_cache import model as cached_model
from .pit_board_data import Board
from .pit_board_operator import Motion, operator, pose

if TYPE_CHECKING:
    from .staff_attention import StaffAttention

_REST = Motion(0, 0, 0, 0, 0, 0)
_PRESENT = 100
_STOWED = -52


def station(number, grid_size):
    """Signed metres along Victoria Park's pit divider, upstream of the finish."""
    index = number - 7
    if grid_size == 26:
        return -190 + 7 * index
    from .adelaide_lane import BOXES

    return BOXES[index // 2] + (-4 if index % 2 == 0 else 4)


def _colours(number, vintage, paint):
    if vintage:
        primary, secondary = livery(number)
        return int.from_bytes(primary, "big"), int.from_bytes(secondary, "big")
    base = paint if number < 9 else (4 if number < 11 else 5)
    return _PAINT[base], 0xFFF6DE


def _motion(board, model, approach, elapsed, previous=_REST):
    """Return the gesture and whether this car has entered its presentation."""
    dx, dy = board.x - model[0, 3], board.y - model[1, 3]
    across = float(dx * model[0, 1] + dy * model[1, 1])
    distance = float(approach * (dx * model[0, 0] + dy * model[1, 0]))
    # The last stations are close enough to the finish that the timer can
    # stop halfway through withdrawal. Let that movement finish on the cool-down.
    if not board.remaining and (distance >= 0 or not previous.work):
        return _REST._replace(elapsed=elapsed), False
    ready = ease(elapsed, -2, 0)
    if 1 < across < 22 and _STOWED <= distance <= _PRESENT:
        # Finish pressing the last card, re-grip, lift and swing. After the
        # pass draw the board in before tipping it back towards the operator.
        travel = min(_PRESENT - distance, elapsed * 60)
        grasp = ease(travel, 0, 10) * ease(distance, _STOWED, -34)
        lift = ease(travel, 8, 24) * ease(distance, -35, -9)
        amount = ease(min(travel / 30, (distance + 18) / 18), 0, 1)
        look = 1 - ease(distance, -27, 23) * ease(ready, 0.64, 1)
        motion = Motion(amount, lift, grasp, ready, ready * look, elapsed)
        return motion, elapsed > 0 and distance > -18

    # The first few operators start work while the car is still rounding
    # the last bend. Measure proximity to the straight, not just along it.
    before, after = abs(distance - _PRESENT), abs(distance - _STOWED)
    near = hypot(min(before, after), across - 8)
    work = ready * (1 - ease(near, 7, 75))
    look = ease(work, 0, 0.35)
    if before < after:
        look *= 1 - ease(work, 0.64, 1)
    return Motion(0, 0, 0, work, look, elapsed), False


class _Operator:
    def __init__(self, gpu, number, colours, approach):
        self.colours = colours
        self.approach = approach
        self.index = number - 7
        label = f"operator-{number}-{colours[0]}-{colours[1]}"
        bones, _ = pose(self.index, approach, _REST)
        parts = cached_model(
            gpu, label, operator, self.index, *colours, count=len(bones)
        )
        self.parts = [gpu._mesh(vertices) for vertices in parts]
        self.previous_pose = None
        self.frame = gpu._mesh(pit_board_mesh.frame(*colours))
        self.tiles = gpu._mesh(np.zeros((32 * 6, 10), "f4"), dynamic=True)
        self.message = None

    def draw(self, matrix, model, motion, board, layer, attention):
        watch = (
            attention.watch(f"board/{self.index}", model, number=board.number)
            if attention is not None
            else None
        )
        key = motion, watch
        if key != self.previous_pose:
            bones, frame = pose(self.index, self.approach, motion, attention=watch)
            self.transforms = [(model @ local).T.tobytes() for local in bones.values()]
            self.board_transform = (model @ frame).T.tobytes()
            self.previous_pose = key
        for part, transform in zip(self.parts, self.transforms, strict=True):
            matrix.write(transform)
            part[layer].render()
        matrix.write(self.board_transform)
        self.frame[layer].render()
        if layer == 0:
            message = (
                board.number,
                board.position,
                board.ahead,
                board.behind,
                board.remaining,
            )
            if self.message != message:
                data = pit_board_mesh.cards(*message, self.approach)
                self.tiles[2].write(data)
                self.count = len(data)
                self.message = message
            self.tiles[0].render(vertices=self.count)


class _Display(NamedTuple):
    person: _Operator
    motion: Motion
    board: Board
    presenting: bool
    attention: "StaffAttention | None"


class PitBoards:
    def __init__(self, gpu, road, normal, terrain, grid_size, reverse):
        from .adelaide import PIT_WALL

        self.gpu = gpu
        self.approach = -1 if reverse else 1
        self.models = {}
        self.posts = {}
        self.people = {}
        self.liveries = {}
        self.previous = {}
        self.elapsed = 0
        self.rostrum = None
        numbers = (7, 9) if grid_size == 2 else range(7, 7 + grid_size)
        for number in numbers:
            s = station(number, grid_size)
            x, y = road[s] + normal[s] * (PIT_WALL + 1.14)
            vx, vy = -normal[s]
            model = np.eye(4, dtype="f4")
            model[:2, :2] = ((vy, vx), (-vx, vy))
            model[:3, 3] = (x, y, terrain.sample(x, y) + 0.60)
            self.models[number] = model
            self.posts[number] = model.T.tobytes()
        self.numbers = tuple(self.models)
        self.centres = np.array([m @ (0, 0.7, 0.8, 1) for m in self.models.values()])

    def prepare(self, vintage, paint):
        """Build the rigs before racing so a camera cut never constructs a person."""
        if (vintage, paint) in self.liveries:
            return self.liveries[vintage, paint]
        if self.rostrum is None:
            self.rostrum = self.gpu._mesh(pit_board_mesh.step())
        team = {}
        for number in self.numbers:
            colours = _colours(number, vintage, paint)
            key = number, colours
            if key not in self.people:
                self.people[key] = _Operator(self.gpu, number, colours, self.approach)
            team[number] = self.people[key]
        self.liveries[vintage, paint] = team
        return team

    def frame(self, signals, vintage, paint, *, now=None, attention=None):
        if not signals or not signals.boards:
            return {}
        team = self.prepare(vintage, paint)
        if signals.elapsed < self.elapsed:
            self.previous = {}
        state = {}
        for board in signals.boards:
            number = board.number
            model = self.models[number]
            last = self.previous.get(number)
            motion, presenting = _motion(
                board,
                model,
                self.approach,
                signals.elapsed,
                last.motion if last else _REST,
            )
            if now is not None and now != signals.elapsed:
                motion = motion._replace(elapsed=now)
            # Lock the physical cards before any camera culling. A saved
            # photograph can draw this reading again long after the next pass.
            if last and (not presenting or last.presenting):
                board = last.board
            state[number] = _Display(team[number], motion, board, presenting, attention)
        self.previous = state
        self.elapsed = signals.elapsed
        return state

    def draw(self, matrix, planes, state, layer):
        reach = 2.6 * np.linalg.norm(planes[:, :3], axis=1)
        visible = (self.centres @ planes.T >= -reach).all(axis=1)
        for index in np.flatnonzero(visible):
            number = self.numbers[index]
            if number not in state:
                continue
            display = state[number]
            matrix.write(self.posts[number])
            self.rostrum[layer].render()
            display.person.draw(
                matrix,
                self.models[number],
                display.motion,
                display.board,
                layer,
                display.attention,
            )
