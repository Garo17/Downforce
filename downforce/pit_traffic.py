"""Two through-cars in the fast lane, sampled on the service clock."""

from dataclasses import replace
from functools import lru_cache

import numpy as np

from .adelaide_1989 import Car1989
from .car_1989_mesh import chassis
from .car_mesh import suspension_mesh, wheel_mesh
from .crew_motion import Part
from .pit_approach import FAST_LANE
from .scene3d import WHEEL_NAMES, Pose, rotation, transforms


@lru_cache(maxsize=4)
def _parked(number):
    return Pose.sample(number - 7, Car1989(0, 0, 0))


@lru_cache(maxsize=4)
def _running_gear(number):
    body, *hubs = transforms(_parked(number))
    links = suspension_mesh(body, hubs, 0, vintage=True, number=number)
    return np.concatenate([chassis(number), links]), hubs


def traffic_poses(seconds, *, export=False, team=0):
    """Share positions and velocities between the moving meshes and staff."""
    # Decorative cars have no influence on the pit queue or track physics.
    # Leave an open slot in the fast lane when the serviced car blends in.
    for number, arrival, velocity in ((9, 2.94, 18.6), (11, 9.30, 22.5)):
        if (number - 7) // 2 == team:
            number = 13
        x = (seconds - arrival) * velocity
        if not export and not -102 <= x <= 102:
            continue
        capped = max(-104 - arrival, min(x, 104 + arrival))
        yield replace(_parked(number), x=capped, y=FAST_LANE, speed=velocity if capped == x else 0)


def traffic(seconds, *, export=False, team=0, poses=None):
    if poses is None:
        poses = traffic_poses(seconds, export=export, team=team)
    for car in poses:
        number = car.number
        x = car.x
        shell, hubs = _running_gear(number)
        body = np.eye(4, dtype="f4")
        body[:3, 3] = x, car.y, car.z
        name = f"Fast lane {number}/"
        yield Part(name + "Car", ("traffic", number), shell, body)
        for i, label in enumerate(WHEEL_NAMES):
            wheel = wheel_mesh(i < 2, vintage=True, number=number)
            model = rotation(y=x / (0.306 if i < 2 else 0.344))
            model[:3, 3] = body[:3, 3] + hubs[i][:3, 3]
            yield Part(name + label, ("traffic tyre", number, i < 2), wheel, model)
