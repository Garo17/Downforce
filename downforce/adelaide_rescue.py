"""Render the two-person crews from the race director's frozen dispatches."""

from math import atan2, cos, hypot, pi, remainder, sin, tau

import numpy as np

from . import rescue_mesh as mesh
from . import rescue_posts as posts
from .adelaide_tv import Television
from .grid_cache import model
from .intervention import CROSS, LAG, READY, RUN
from .rescue_effects import Plume
from .scene3d import rotation
from .staff_conversation import Gesture, exchange
from .trackside_idle import idle, pivot


def _face(v):
    return atan2(-v[0], v[1])


def _turn(a, b, t):
    t = max(0, min(1, t))
    return a + remainder(b - a, tau) * t * t * (3 - 2 * t)


def _mount(base, pivot, yaw=0, pitch=0):
    m = rotation(yaw, x=pitch)
    m[:3, 3] = pivot
    return base @ m


class Rescue:
    def __init__(self, gpu, road, normal, walls, terrain, reverse):
        self.road, self.normal, self.terrain = road, normal, terrain
        self.direction = -1 if reverse else 1
        self.legs = {
            p: gpu._mesh(model(gpu, f"rescue-legs-{p}", mesh.lower, p))
            for p in (None, *range(mesh.STEPS))
        }
        self.heads = [gpu._mesh(model(gpu, f"rescue-head-{i}", mesh.head, i)) for i in range(6)]
        self.coats = {
            (b, w): gpu._mesh(model(gpu, f"rescue-torso-{b}-{w}", mesh.torso, b, w))
            for b in (False, True)
            for w in (False, True)
        }
        self.nozzle = gpu._mesh(mesh.nozzle())
        self.verge = {}
        for side in (-1, 1):
            # Track the edge of the circuit even round a blind corner.
            xy = road + side * normal * (walls[int(side > 0)] - 0.62)[:, None]
            self.verge[side] = np.column_stack((xy, terrain.sample(*xy.T)))
        self.bases = {}
        self.idle = {}
        for index, (s, side) in enumerate(posts.SITES.items()):
            front = -side * normal[s]
            xy = road[s] - front * (walls[int(side > 0)][s] + posts.SETBACK)
            base = rotation(_face(front))
            base[:3, 3] = (*xy, posts.floor(terrain, xy, front))
            self.bases[s] = base
            for backup in (False, True):
                feet = _mount(base, (0.65 if backup else -0.65, 0, 0))
                head = self.heads[(2 * index + backup) % len(self.heads)]
                self.idle[s, backup] = feet, head
        self.previous = None

    def _move(self, call, backup, now, target):
        """Climb the step and wall, then follow the verge to the rear of the car."""
        post = call.post
        side = posts.SITES[post]
        path = self.verge[side]
        base = self.bases[post]
        t = call.travel(now, backup)
        returning = now >= call.leave
        direction = 1 if call.route >= 0 else -1
        # The second responder stands a pace back and operates the radio.
        d = max(0, RUN * (t - CROSS))
        end = abs(call.route)
        if backup:
            d *= max(0, end - 1.35) / max(0.01, end)
        along = post + direction * d
        k = int(along // 1)
        pos = path[k % len(path)] + (along - k) * (
            path[(k + 1) % len(path)] - path[k % len(path)]
        )
        normal = self.normal[k % len(path)]
        yaw = _face(direction * np.array((normal[1], -normal[0])))
        if returning:
            yaw += pi
        if t < CROSS:
            # The break in the fence is above an unbroken concrete block.
            u = t / CROSS
            foot = self.idle[post, backup][0][:3, 3]
            edge = path[post]
            v = np.interp(u, (0, 0.25, 0.47, 0.7, 1), (0, 0.24, 0.47, 0.69, 1))
            pos = foot + v * (edge - foot)
            top = edge[2] + 1.03
            pos[2] = np.interp(
                u,
                (0, 0.21, 0.42, 0.73, 1),
                (foot[2], foot[2] + 0.3, top, top, edge[2]),
            )
            crossing = _face(base[:2, 1]) + (pi if returning else 0)
            yaw = _turn(crossing, yaw, (u - 0.68) / 0.32)
            if returning:
                yaw = _turn(crossing - pi, yaw, u / 0.28)
        ready = call.arrival + (LAG if backup else 0)
        working = ready <= now < call.leave
        if t == 0 or end < 3:
            # A live car could stop right in front of the opening. Observe
            # and radio from the platform rather than stepping onto the car.
            return self.idle[post, backup][0], None, working
        # Turn to the engine while planting the final step.
        if now < call.leave:
            yaw = _turn(yaw, _face(target - pos), (now - ready + 0.32) / 0.52)
        elif call.leave >= ready:
            yaw = _turn(_face(target - pos), yaw, (now - call.leave) / 0.42)
        model = rotation(yaw)
        model[:3, 3] = pos
        stride = (min(1, t / CROSS) * 2.6 + d) / mesh.STRIDE
        phase = round(stride * mesh.STEPS * (-1 if returning else 1)) % mesh.STEPS
        return model, None if working else phase, working

    def _person(self, parts, s, backup, now, target, call, attention, gesture):
        body, head = self.idle[s, backup]
        phase, working = None, False
        if call:
            body, phase, working = self._move(call, backup, now, target)
        parts.append((self.legs[phase], body))
        cycle = now * 1.61 + s * 0.37 + backup
        if phase is not None:
            body = _mount(
                body,
                (0, 0, 0.024 * (1 - cos(2 * tau * phase / mesh.STEPS))),
                0.077 * sin(tau * phase / mesh.STEPS),
            )
        yaw = 0.20 * sin(cycle * 0.51) - posts.SITES[s] * self.direction * 0.44
        pitch = -0.08 + 0.035 * sin(cycle)
        # The assistant leaves the post a little after the nozzle operator.
        # Once underway, keep both responders focused on the assignment.
        ready = 0
        if call:
            elapsed = now - call.started - (LAG if backup else 0)
            ready = max(0, min(1, elapsed / READY)) ** 2
        if ready < 1:
            key = f"rescue/{s}/{backup}"
            cue = attention.watch(key, body)
            rest = idle(key, now)
            twist = (0.21 * rest.yaw * (1 - cue.weight) + 0.22 * cue.yaw * cue.weight) * (1 - ready)
            twist += gesture.weight * (0.19 * gesture.yaw - twist)
            lean = -rest.lean * (1 - cue.alert) + 0.19 * cue.flinch - 0.09 * cue.alert
            lean *= 1 - ready
            body = body @ pivot(mesh.HIPS, twist, rest.shift * 1.4 * (1 - ready), lean)
            # Both hands are occupied. Answer with a nod and indicate
            # passing traffic with the head, keeping the nozzle on its grip.
            check = rest.strength * (rest.gesture == 0)
            yaw += rest.yaw
            pitch += rest.pitch - 0.46 * check
            yaw += cue.weight * (cue.yaw - twist - yaw)
            pitch += cue.weight * (cue.pitch - lean - pitch) - 0.13 * cue.flinch
            yaw += gesture.weight * (gesture.yaw - twist - yaw)
            pitch += gesture.weight * (gesture.pitch - lean - pitch)
        parts.append((self.coats[backup, working], body))
        if target is not None:
            local = body[:3, :3].T @ (target - body[:3, 3])
            yaw += ready * (max(-1.17, min(1.17, _face(local))) - yaw)
            aim = atan2(local[2] - mesh.CHIN[2], hypot(*local[:2]))
            pitch += ready * (max(-0.42, min(0.3, aim)) - pitch)
        if phase is not None:
            yaw *= 0.35
        parts.append((head, _mount(body, mesh.CHIN, yaw, pitch)))
        if not backup:
            turn, tilt = 0, -0.55 + 0.035 * sin(cycle)
            if working and call.fire:
                vector = local - mesh.GRIP
                lift = (now - call.arrival) / (call.nozzle_on - call.arrival)
                turn = _turn(turn, _face(vector), lift)
                tilt = _turn(tilt, atan2(vector[2], hypot(*vector[:2])), lift)
            nozzle = _mount(body, mesh.GRIP, turn, tilt)
            parts.append((self.nozzle, nozzle))
            if working:
                return tuple(nozzle[:3, 3] + nozzle[:3, :3] @ mesh.MUZZLE)

    def frame(self, poses, calls, now, attention):
        subjects = {p.number: p for p in poses}
        # A mirror can submit the same field in another order.
        key = (
            now,
            calls,
            attention.cars,
            attention.incidents,
            attention.passes,
            {n: (p.x, p.y, p.z, p.speed, p.heading) for n, p in subjects.items()},
        )
        if key == self.previous:
            return self.parts, self.plumes
        assigned = {c.post: c for c in calls}
        parts, plumes = [], []
        for s in posts.SITES:
            call = assigned.get(s)
            target = None
            if call:
                car = subjects.get(call.driver + 7)
                if car and now < call.leave:
                    target = np.array((car.x, car.y, car.z + 0.74))
                    target[:2] -= 0.85 * np.array((cos(car.heading), sin(car.heading)))
                else:
                    target = np.array(
                        (call.x, call.y, self.terrain.sample(call.x, call.y) + 0.74)
                    )
                lead, reply = Gesture(), Gesture()
            else:
                lead, reply = exchange(
                    f"bay/{s}",
                    now,
                    attention,
                    self.idle[s, False][0],
                    self.idle[s, True][0],
                    point_hands=(False, False),
                )
            muzzle = self._person(parts, s, False, now, target, call, attention, lead)
            self._person(parts, s, True, now, target, call, attention, reply)
            if call and call.fire:
                heat, spray = call.suppression(now)
                if heat or spray:
                    plumes.append(
                        Plume(tuple(target), muzzle, heat, spray, now - call.started)
                    )
        self.previous = key
        self.parts, self.plumes = tuple(parts), tuple(plumes)
        return self.parts, self.plumes

    draw = staticmethod(Television.draw)
