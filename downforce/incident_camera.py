"""A trackside cutaway that keeps following the same car through each handover."""

from dataclasses import replace
from math import atan2, hypot

import numpy as np

from .acoustics import Listener
from .rescue_posts import SITES
from .scene3d import Projection, rotation


def subjects(dispatch, now):
    """Prefer a medical response when the viewer opens the incident feed."""
    return dict.fromkeys(
        [j.driver for j in dispatch.medical]
        + [c.driver for c in dispatch.calls.values() if c.retired and now < c.leave]
        + [j.driver for j in dispatch.recoveries]
    )


def _follow_truck(job, now):
    return job.medical and job.route != 0 and job.depart - 5 <= now < job.ready - 3.5


def framing(driver, conditions):
    """Aim, camera offset and frame width relative to the current subject."""
    now = conditions.elapsed
    for job in conditions.medical:
        if driver != job.driver or now < job.arrival - 5:
            continue
        s = -job.side
        if now < job.arrival + 0.4:
            return "MEDICAL CAR", (0, 0, 1), (5, 8 * s, 1.15), 8.6
        if now < job.ambulance + 1:
            return "MEDICAL RESPONSE", (0, s, 1.1), (-4, 16 * s, 4), 24
        if now < job.extract:
            return "ASSESSMENT", (0, 0.63 * s, 0.95), (-3.9, 4.2 * s, 4.4), 4.4
        if now < job.lift - 0.6:
            return "EXTRACTION TEAM", (0, -0.29 * s, 1.08), (-0.98, 3.32 * s, 3.28), 3.38
        if now < job.lift + 3.1:
            if now < job.lift + 1.55:
                return "EXTRICATION", (0, 0.27 * s, 1.00), (0.7, 5.43 * s, 3.68), 4.26
            return "EXTRICATION", (0, 1.3 * s, 1), (-2.9, 6.8 * s, 2.5), 5.95
        if now < job.loaded + 0.4:
            return "TRANSFER", (3.6, s, 1), (-4.6, 7.2 * s, 2.1), 9
        # Look across the bonnet from the wall as attendants step behind
        # the van, then pan towards the road when the ambulance sets off.
        turn = min(1, max(0, now - job.depart) / 3)
        sweep = turn * turn * (3 - 2 * turn)
        return "DEPARTURE", (0.45, 0, 1.2), (10, (9.3 * sweep - 1.8) * s, 1.55), 7.5
    for call in conditions.responses:
        if call.driver == driver and call.retired and now < call.leave:
            stage = "FIRE RESPONSE" if call.fire and now < call.out else "RESCUE"
            return stage, (-0.75, 0, 0.95), (-4, -8 * SITES[call.post], 1.9), 9.6
    for job in conditions.recoveries:
        if job.driver != driver:
            continue
        if job.lift <= now < job.landed:
            return "CRANE LIFT", (0, 0, 0.8), (11, -15 * job.side, 5), 19
        if _follow_truck(job, now):
            sign = 1 if job.route > 0 else -1
            side = -job.side * sign
            t = now - job.depart
            if -3.65 <= t < -1.68:
                return "WINCH OPERATOR", (-1.29, 0.43 * side, 1.58), (-2.3, 3.9 * side, 0.94), 2.77
            if -1.68 <= t < 0.18:
                return "RECOVERY DRIVER", (1.58, 0.44 * side, 1.85), (0.95, 3.92 * side, 0.19), 2.24
            if t >= 0.18:
                return "HEAVY RECOVERY", (-2.26, 0, 1.16), (4.9, 12.24 * side, 3.68), 12.65
            return "RECOVERY", (-3.0, 0, 1.13), (5.5, 14.34 * side, 3.69), 15.8
        return "RECOVERY", (1.1, 0, 1), (4.5, -9 * job.side, 2.3), 11
    job = next(j for j in conditions.medical if j.driver == driver)
    return "AWAITING MEDICAL", (0, 0, 0.9), (-5, -9 * job.side, 2.3), 13


class IncidentCamera(Projection):
    mode = 4
    incident = True

    def __init__(self, pose, size, conditions, path):
        from .emergency import AIR, dispatch, studio

        self.emergency = dispatch(pose.number - 7, conditions)
        if self.emergency:
            self.stage = self.emergency.title
            self.base, frame = studio(self.emergency, path)
            self._compose(size, self.base, *frame, (pose.x, pose.y, pose.z))
            if self.emergency.unit == AIR:
                self.mic = replace(self.mic, alongside=True)
            return
        self.stage, aim, offset, span = framing(pose.number - 7, conditions)
        truck = next(
            (j for j in conditions.recoveries
             if j.driver == pose.number - 7 and _follow_truck(j, conditions.elapsed)), None
        )
        if truck:
            from .adelaide_recovery import tow_pose

            base = tow_pose(truck, conditions.elapsed, path[:3], path[3])[0]
        elif self.stage in ("MEDICAL CAR", "DEPARTURE"):
            from .medical_vehicles import moving_vehicle

            job = next(j for j in conditions.medical if j.driver == pose.number - 7)
            base = moving_vehicle(
                job, conditions.elapsed, self.stage == "DEPARTURE", *path
            )
        else:
            base = rotation(pose.heading)
            base[:3, 3] = pose.x, pose.y, pose.z
        self._compose(size, base, aim, offset, span, (pose.x, pose.y, pose.z))

    def _compose(self, size, base, aim, offset, span, reference):
        axes = base[:3, :3]
        target = base[:3, 3] + axes @ aim
        delta = axes @ offset
        distance = hypot(*delta)
        eye = delta / distance
        right = np.cross(eye, (0, 0, 1))
        right /= np.linalg.norm(right)
        view = np.eye(4)
        view[:3, :3] = (right, np.cross(eye, right), eye)
        view[:3, 3] = -view[:3, :3] @ target
        w, h = self.size = size
        self.ppm = w / span
        clip = np.diag((2 / span, 2 * self.ppm / h, 1, 1))
        clip[3, 2] = -1 / distance
        clip[2] = clip[3]
        clip[2, 3] -= 0.4 / distance
        self.matrix = clip @ view
        self.origin, self.altitude = tuple(target[:2]), target[2]
        self._heights = {tuple(reference[:2]): reference[2]}
        self._terrain = None
        self.eye = tuple(eye)
        self.angle = atan2(*eye[:2])
        self.tilt = atan2(hypot(*eye[:2]), eye[2])
        horizon = 0.5 - self.ppm * distance / h * eye[2] / hypot(*eye[:2])
        self.sky_heading = (-self.angle, horizon, distance / span)
        x, y, z = target + delta
        # Pan from the local geometry. The active racer can be on an entirely
        # different part of the circuit, so carry the true altitude as well.
        self.mic = Listener("trackside", (x, y, z - reference[2]), self.angle, world_z=float(z))


class ControlCamera(IncidentCamera):
    """A cut between the director and the safety car, leaving focus alone."""

    def __init__(self, size, neutral, path):
        road, normal, _, terrain = path
        if neutral.car is not None:
            from .safety_car import car_transform

            self.stage = "SAFETY CAR"
            base = car_transform(neutral, road, normal, terrain)
            # Use the road side of the pit wall when leaving and returning.
            aim, offset, span = (0, 0, 1.0), (7.4, -5.2, 1.5), 8.4
        else:
            from .race_officials import tower_transform

            self.stage = "RACE CONTROL"
            base = tower_transform(road, normal, terrain)
            aim, offset, span = (0, 0, 1.39), (1.45, 8.7, .78), 6.05
        self._compose(size, base, aim, offset, span, base[:3, 3])
