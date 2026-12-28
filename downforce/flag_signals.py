"""Additional Adelaide race-control signals, in the marshal's local frame."""

from math import cos, sin, tau

import numpy as np

from . import finish_flag
from .car_mesh import _Mesh
from .flag_cloth import Cloth
from .grid_cache import model
from .human_mesh import INK, move
from .livery_1989 import lettering
from .marshal_mesh import (
    FINISH_MOTION,
    MOTION,
    _stroke,
    marshal,
    signal_parts,
    signalling_arm,
    signalling_body,
)
from .race_control import POSTS
from .scene3d import rotation


def _reflect(data):
    """Swap hands across the chest, reversing triangle winding and normals."""
    mirrored = data.reshape(-1, 3, 10)[:, ::-1].copy().reshape(-1, 10)
    mirrored[:, (0, 3)] *= -1
    return mirrored


def _pair(tick):
    """Stagger two strokes vertically so drivers can see both flags end-on."""
    phase = _stroke(tau * tick / MOTION)
    delay = _stroke(tau * ((tick + 3) % MOTION) / MOTION)
    high = 1.09 - 0.40 * sin(phase + 0.12), 0.15 - 0.40 * sin(phase - 0.30)
    # Turn the lower wrist up first to lift the trailing corner over the fence.
    low = 0.31 - 0.36 * sin(delay + 0.12), -0.72 - 0.11 * sin(delay + 0.14)
    right = signal_parts(phase, wave=high, yaw=-0.35 - 0.15 * cos(phase))
    left = signal_parts(delay, wave=low, yaw=-0.27 - 0.14 * cos(delay))
    return right, left


def _double_yellow(tick):
    right, left = _pair(tick)
    data = np.concatenate((*right, _reflect(np.concatenate(left))))
    data.setflags(write=False)
    return data


def _sc_board(finish, approach):
    """A double-sided panel swung out from the trackside edge of the deck."""
    steel = 0x86939F
    panel = _Mesh()
    panel.box((0, 0, 0), (0.05, 1, 0.64), INK)
    panel.box((0, 0, 0), (0.054, 0.96, 0.60), 0xFFFDF2, 0.08)
    for side in (-1, 1):
        lettering(
            panel,
            "SC",
            INK,
            lambda u, v, s=side: (s * 0.031, -s * u * 0.80, v * 0.45),
            (side, 0, 0),
            slant=0,
        )
    for y in (-0.44, 0.44):
        for z in (-0.26, 0.26):
            panel.rod((-0.03, y, z), (0.03, y, z), 0.013, steel, caps=True)
    mount = _Mesh()
    x, y = approach * 0.63, 0.30 if finish else 1.64
    if finish:
        mount.box((x, y, 0.025), (0.16, 0.15, 0.05), INK)
    else:
        # Extend the front rail over the catch fence, clear of its top wire.
        mount.rod((x, 0.52, 0.93), (x, y, 0.93), 0.035, steel, caps=True)
        mount.rod((x, 0.52, 0.70), (x, 1.30, 0.93), 0.022, steel, caps=True)
    mount.rod((x, y, 0.04 if finish else 0.43), (x, y, 0.99), 0.033, steel, caps=True)
    for z in (0.49, 0.93):
        mount.box((x, y + 0.05, z), (0.086, 0.17, 0.086), steel)
    axes = rotation(approach * 0.17)[:3, :3]
    centre = (x, y + 0.09, 0.71) + axes @ (0, 0.50, 0)
    mount.vertices.extend(move(panel.finish(), centre, axes))
    return mount.finish()


class FlagSignals:
    """Share the single-arm sweep across green, red and safety-car signals."""

    def __init__(self, gpu, *, separate_head=False):
        self.gpu = gpu
        self.separate_head = separate_head
        self.people = {}
        self.boards = {
            (finish, approach): gpu._mesh(_sc_board(finish, approach))
            for finish in (False, True)
            for approach in (-1, 1)
        }
        frames = [signal_parts(tau * j / MOTION) for j in range(MOTION)]
        self.arm = gpu._mesh(
            np.vstack([part for frame in frames for part in frame[:-1]])
        )
        self.arm_count = sum(map(len, frames[0][:-1]))
        yellow = np.stack([frame[-1] for frame in frames])
        self.templates = {"yellow": yellow, "safety": yellow}
        self.finish = tuple(gpu._mesh(data) for data in finish_flag.meshes())
        self.templates["finish"] = np.stack(
            [finish_flag.sheet(j) for j in range(FINISH_MOTION)]
        )
        for key, rgb in (("red", (1.55, 0.045, 0.03)), ("green", (0.025, 1.4, 0.22))):
            coloured = yellow.copy()
            coloured[:, :, 6:9] = rgb
            self.templates[key] = coloured
        pairs = [_pair(j) for j in range(MOTION)]
        self.high = np.stack([right[-1] for right, _ in pairs])
        self.low = np.stack([left[-1] for _, left in pairs])
        double = np.vstack(
            [
                np.vstack((*right[:-1], _reflect(np.vstack(left[:-1]))))
                for right, left in pairs
            ]
        )
        # Put the higher stroke on the approaching driver's side.
        self.double = {1: gpu._mesh(double), -1: gpu._mesh(_reflect(double))}
        self.double_count = len(double) // MOTION
        self.cloth = Cloth()
        self.streams = {}

    def sample(self, now, frames, states, posts, conditions, cars, reverse=False):
        """Simulate every active sheet once, even if its post is off camera."""
        if not frames:
            if self.cloth.keys:
                self.cloth = Cloth()
            return {}
        keys, faces, models = [], [], []
        for index, (station, post) in enumerate(posts.items()):
            if station not in frames:
                continue
            tick = frames[station]
            state = states.get(station, "finish" if station == 0 else "yellow")
            base = np.frombuffer(post, "f4").reshape(4, 4).T
            if state == "finish":
                models.append(base @ finish_flag.pose(tick).pole)
                keys.append((station, 0))
                faces.append(self.templates[state][tick])
                continue
            upper = base @ signalling_body(index, tick, state == "double")
            if state == "double":
                side = POSTS.get(station, 1) * (-1 if reverse else 1)
                for sign, cloth in ((side, self.high), (-side, self.low)):
                    model = upper.copy()
                    model[:, 0] *= sign
                    models.append(model)
                    keys.append((station, sign))
                    faces.append(cloth[tick])
            else:
                arm = signalling_arm(
                    index, tick, state == "safety", green=state == "green"
                )
                models.append(upper @ arm)
                keys.append((station, 0))
                faces.append(self.templates[state][tick])
        result = self.cloth.sample(
            now, tuple(keys), np.stack(faces), np.stack(models), conditions, cars
        )
        sheets = {}
        for (station, sign), data in zip(keys, result, strict=True):
            if sign < 0:
                data = _reflect(data)
            if station in sheets:
                data = np.vstack((sheets[station], data))
            data.setflags(write=False)
            sheets[station] = data
        return sheets

    def _draw_cloth(self, index, layer, sheet):
        # One stream per post. Reuse its upload for the other camera passes.
        if index not in self.streams:
            storage = np.empty((2 * len(self.low[0]), 10), "f4")
            self.streams[index] = self.gpu._mesh(storage, dynamic=True), None
        mesh, previous = self.streams[index]
        if previous is not sheet:
            mesh[2].write(sheet)
            self.streams[index] = mesh, sheet
        mesh[layer].render(vertices=len(sheet))

    def draw_finish(self, matrix, base, tick, layer, sheet):
        """Draw the two complete arms, with both gloves attached to the pole."""
        torso, upper, lower, held = self.finish
        pose = finish_flag.pose(tick)
        body = base @ pose.torso
        matrix.write(body.T.tobytes())
        torso[layer].render()
        for shoulder, elbow in (pose.right, pose.left):
            matrix.write((base @ shoulder).T.tobytes())
            upper[layer].render()
            matrix.write((base @ elbow).T.tobytes())
            lower[layer].render()
        matrix.write((base @ pose.pole).T.tobytes())
        held[layer].render()
        self._draw_cloth(0, layer, sheet)
        return body

    def prepare(self, index, approach):
        """Upload each two-handed pose once at circuit load."""
        key = index, approach
        if key not in self.people:
            parts = model(
                self.gpu,
                f"marshal-double-{index}-{approach}",
                marshal,
                index,
                approach,
                True,
                self.separate_head,
                count=3 if self.separate_head else 2,
            )
            # RaceControl reuses the planted legs and independently aimed head.
            vertices = parts[1] if self.separate_head else np.concatenate(parts)
            self.people[key] = self.gpu._mesh(vertices)
        return self.people[key]

    def draw(
        self,
        state,
        tick,
        layer,
        finish=False,
        *,
        index=0,
        approach=1,
        mount=None,
        sheet,
    ):
        """Draw under the bearer's transform, then return to the fixed SC mount."""
        tick %= MOTION
        if state == "double":
            self.prepare(index, approach)[layer].render()
            count = self.double_count
            self.double[approach][layer].render(vertices=count, first=tick * count)
        else:
            self.arm[layer].render(vertices=self.arm_count, first=tick * self.arm_count)
        self._draw_cloth(index, layer, sheet)
        if state == "safety":
            if mount is not None:
                matrix, post = mount
                matrix.write(post)
            self.boards[finish, approach][layer].render()
