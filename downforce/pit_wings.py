"""Two fitters exchange one wing on the same seekable clock as the wheel crews."""

from dataclasses import replace
from functools import lru_cache
from math import pi, sin

import numpy as np

from .car_mesh import _Mesh, wing_mesh
from .crew_motion import Part, _at, _body, _point, _proportions, ease
from .damage import REPAIR_TIME, WING_JOBS
from .damage3d import wing_piece
from .pit_compact import _mix, _stride, compact_body, compact_pose

_RELEASE = 0.22
_PARK = 0.42
_BAY = 1.32


@lru_cache(maxsize=2)
def _stand(fresh):
    """Padded service trolleys. The red cradle receives the damaged part."""
    m = _Mesh()
    col = 0xE6BB38 if fresh else 0xB33827
    m.box((0, 0, 0.116), (0.49, 1.18, 0.065), col)
    m.box((0, 0, 0.19), (0.47, 1.16, 0.10), 0x29333B)
    for side in (-1, 1):
        for x in (-0.14, 0.14):
            m.rod(
                (x - 0.03, side * 0.41, 0.058),
                (x + 0.03, side * 0.41, 0.058),
                0.057,
                0x192125,
                n=10,
                caps=True,
            )
    return m.finish()


@lru_cache(maxsize=48)
def _assembly(key):
    """Find handholds on the actual outer edges, including crumpled metal."""
    number, paint, wing, sponsors, front, level = key
    block = wing_mesh(number, paint, wing, sponsors)
    vertices = wing_piece(block, front, level)
    # Find the outermost edge intersecting each hand's span station. Interpolate
    # along the triangle edge, so even a long unbroken blade has exact contacts.
    xyz = vertices[:, :3].reshape(-1, 3, 3)
    a = xyz.reshape(-1, 3)
    b = np.roll(xyz, 1, axis=1).reshape(-1, 3)
    grips = []
    for side in (-1, 1):
        span = (side * a[:, 1]).max()
        for fraction in (0.47, 0.82):
            y = side * span * fraction
            hit = (a[:, 1] < y) != (b[:, 1] < y)
            start = a[hit]
            delta = b[hit] - start
            points = start + delta * ((y - start[:, 1]) / delta[:, 1])[:, None]
            edge = points[:, 0] if front else -points[:, 0] + 0.35 * points[:, 2]
            grips.append(points[edge.argmax()])
    return vertices, np.array(grips).reshape(2, 2, 3)


class WingChange:
    """Only the active end leaves the chassis. Both trolleys stay put at handover."""

    @classmethod
    def sample(cls, job, paint):
        if not job or job.repair not in WING_JOBS:
            return None
        front = job.repair == "Front wing"
        if not (job.car.wing.front if front else job.car.wing.rear):
            return None
        start = job.service_age - job.repair_age
        delay = max(0, 0.75 - start) if job.wait else 0
        t = max(0, (job.repair_age - delay) / (REPAIR_TIME[job.repair] - delay))
        return cls(job.car, paint, front, t)

    def __init__(self, car, paint, front, t):
        self.front = front
        self.direction = 1 if front else -1
        self.level = car.front_wing if front else car.rear_wing
        self.missing = abs(self.level) == 3
        self.t = t
        self.key = car.number, car.pigment or paint, car.wing, car.sponsors, front
        self.name = "Front wing" if front else "Rear wing"
        # The DF-89's deep front plane has to slide out beneath the nose
        # before it can be lifted. Rear pylons lift out of the gearbox first.
        self.x = 2.10 if front else (-1.38 if car.vintage else -1.66)
        # The high GP wing stands on forward-swept struts under the mainplane.
        self.tall = not front and car.wing.stage < 3
        self.pad = -1.20 if self.tall else self.x
        self.run = 0.90 if front else 0.85
        age = min(t, 1 - t)
        # Set the car back on its tyres before moving a jack. Roll the stands
        # in along the apron, once the fitters have stepped through the gap.
        self.on_jacks = 1 - ease(age, 0, 0.035)
        self.clear = ease(age, 0.035, 0.12)
        self.approach = 5.0 * (1 - ease(age, 0.115, 0.215))

    def chassis(self, car):
        if self.t < _RELEASE:
            return car
        level = 3 if self.t < 1 - _RELEASE else 0
        return (
            replace(car, front_wing=level)
            if self.front
            else replace(car, rear_wing=level)
        )

    def clearance(self, part):
        """Roll the jack clear of this end, leaving the other station in place."""
        name = part.name
        jack = "Front jack/" if self.front else "Rear jack/"
        if name.startswith(jack) or (
            name in ("Jack frame", "Saddle") and self.direction * part.model[0, 3] > 0
        ):
            shift = 2.95 if name.startswith(jack) else 1.80
            return part._replace(model=_at(0, shift * self.clear) @ part.model)
        if self.front and (
            name.startswith("Chief/") or name in ("Paddle", "Lift valve")
        ):
            return part._replace(
                model=_at(-0.41 * self.clear, -0.69 * self.clear) @ part.model
            )
        return part

    def _motion(self, fresh, body, vertices, grips):
        age = 1 - self.t if fresh else self.t
        if age <= _RELEASE:
            return body
        slide = ease(age, _RELEASE if self.front else 0.253, 0.319)
        across = ease(age, 0.305, 0.396)
        lift = ease(
            age, 0.267 if self.front else _RELEASE, 0.321 if self.front else 0.280
        )
        lower = ease(age, 0.382, _PARK)
        # Keep tall early wings upright and the low split planes at belt height.
        high = 0.095 if self.tall else max(0.20, 0.91 - grips[:, :, 2].mean())
        above_pad = (abs(vertices[:, 0] - self.pad) < 0.235) & (
            abs(vertices[:, 1]) < 0.58
        )
        rest = 0.24 - vertices[above_pad, 2].min()
        z = _mix(_mix(body[2, 3], high, lift), rest, lower)
        pose = _at(
            self.direction * (self.run + self.approach) * slide,
            (-_BAY if fresh else _BAY) * across,
            z,
        )
        if slide < 1:
            pose[:3, :3] = _mix(body[:3, :3], pose[:3, :3], slide)
            pose[:2, 3] += (1 - slide) * body[:2, 3]
        return pose

    def _path(self, t):
        """Centre between the fitters, in the crew's local right/forward frame."""
        age = min(t, 1 - t)
        arrival = 4.65 * (1 - ease(age, 0, 0.147))
        away = ease(age, _RELEASE if self.front else 0.253, 0.319)
        across = ease(age, 0.305, 0.396)
        side = 1 - 2 * ease(t, 0.435, 0.565)
        if self.missing and t < 0.565:
            away = ease(t, 0.345, 0.45)
            across = ease(t, 0.438, 0.554)
            side = -1
        return np.array(
            (self.direction * (arrival + _BAY * side * across), -self.run * away)
        )

    def _fitter(self, kit, extended, side, contacts):
        t = self.t
        age = min(t, 1 - t)
        centre = self._path(t)
        # Plant alternate shoes along the path. The hands remain constrained
        # to the blade while the hips shift toward the loaded foot.
        stance = ((-0.17, 0.06, 0.17), (0.17, -0.06, -0.17))

        def footprint(at, i):
            x, y = self._path(at)
            dx, dy, angle = stance[i]
            return x + dx, y + dy, angle

        feet = [footprint(0, i) for i in (0, 1)]
        steps = []
        for begin, end, count in (
            (0, 0.15, 10),
            (0.212, 0.319, 5),
            (0.319, 0.43, 5),
            (0.43, 0.57, 8),
            (0.57, 0.70, 5),
            (0.70, 0.79, 4),
            (0.85, 1, 10),
        ):
            if t < begin:
                break
            for i in range(count):
                a = begin + i * (end - begin) / count
                b = begin + (i + 1) * (end - begin) / count
                foot = len(steps) % 2
                steps.append(
                    (a, b, foot, *footprint(min(end, b + (b - a) * 0.5), foot))
                )
        shoes, weight = _stride(t, feet, steps)
        # Face the mounts at either end. Each fitter carries one of the
        # original GP winglets, or both support the full-width DF-89 plane.
        offset = 0.59 if self.tall else 0.49 if self.front else 0.40
        reach = 0.70 if self.tall else 0.79
        base = _at(
            self.x + self.direction * reach, side * offset, yaw=self.direction * pi / 2
        )
        grip = ease(age, 0.135, 0.18) * (1 - ease(age, _PARK, 0.445))
        if self.missing and t < 0.5:
            grip = ease(t, 0.135, 0.18) * (1 - ease(t, 0.30, 0.345))
        hands = []
        for i, hand in enumerate(contacts):
            target = base[:3, :3].T @ (hand - base[:3, 3])
            loose = np.array((*centre, 0.91)) + ((2 * i - 1) * 0.23, 0.24, 0)
            hands.append(_mix(loose, target, grip))
        low = max(0, min(1, (0.94 - np.mean([hand[2] for hand in hands])) / 0.76))
        tighten = sin(124 * t + side) * (ease(age, 0.14, 0.18) - ease(age, 0.21, 0.22))
        lean = 0.18 + 0.27 * grip + 0.72 * low + 0.045 * tighten
        hips = (
            centre[0] + 0.05 * (weight - 0.5),
            centre[1] + 0.025 * grip,
            0.85 - 0.40 * low - 0.07 * grip - 0.04 * abs(weight - 0.5),
        )
        joints = compact_pose(
            "carrier",
            hips,
            lean,
            -side * 0.20,
            -0.24 - 0.56 * low,
            shoes,
            hands,
            size=_proportions(kit),
            twist=0.08 * tighten,
            tuck=0.64,
        )
        draw = _body if extended else compact_body
        yield from draw(
            f"{self.name} {side}",
            "carrier",
            kit,
            base,
            joints,
            variant="alternate" if side < 0 else None,
        )

    def parts(self, body, kit, extended):
        active = self.t >= 0.5
        for fresh in (False, True):
            if not fresh and self.missing:
                continue
            key = (*self.key, 0 if fresh else self.level)
            vertices, grips = _assembly(key)
            model = self._motion(fresh, body, vertices, grips)
            label = "Fresh" if fresh else "Used"
            if (fresh and self.t < 1 - _RELEASE) or (not fresh and self.t >= _RELEASE):
                yield Part(f"{self.name}/{label}", ("wing", *key), vertices, model)
            bay = _at(
                self.pad + self.direction * (self.run + self.approach),
                -_BAY if fresh else _BAY,
            )
            yield Part(
                f"{self.name}/{label} stand", ("wing stand", fresh), _stand(fresh), bay
            )
            if fresh == active:
                hands = grips @ model[:3, :3].T + model[:3, 3]
        if self.missing and not active:
            # Inspect the exposed attachment points. There is no wreck to remove.
            point = (2.29, 0.14, 0.20) if self.front else (-1.45, 0.11, 0.34)
            hands = np.array(
                [
                    [
                        _point(body, (point[0], s * (point[1] + i * 0.10), point[2]))
                        for i in (0, 1)
                    ]
                    for s in (-1, 1)
                ]
            )
        for i, side in enumerate((-1, 1)):
            contacts = hands[i] if side == self.direction else hands[i, ::-1]
            yield from self._fitter(kit, extended, side, contacts)
