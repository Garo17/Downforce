"""Deterministic background track practice against the GP1 pack."""

import math
from collections import OrderedDict
from threading import Lock

from .driver_learning import (
    ACTIONS,
    SECTORS,
    WINDOW_TICKS,
    RoutePolicy,
    circuit_key,
    reward,
)
from .pack import Pack
from .track import ROAD
from .vehicle import Car

_CACHE_SIZE = 32
_CACHE = OrderedDict()
_LOCK = Lock()


def train_route(road, cancel):
    """Compare small policy corrections on the same starts and car physics."""
    key = road.learning_key = circuit_key(road.track)
    with _LOCK:
        if key in _CACHE:
            _CACHE.move_to_end(key)
            return _CACHE[key]
    clear, traffic = [], []
    for section in range(SECTORS):
        lo = (section * road.n + SECTORS - 1) // SECTORS
        hi = ((section + 1) * road.n + SECTORS - 1) // SECTORS
        # The speed threshold moves braking points before the tightest bend.
        # A second start puts a slower car within reach on the same section.
        middle = (lo + hi) // 2
        bend = min(range(lo, hi), key=lambda i: (road.limits[i], abs(i - middle)))
        starts = ((False, clear, max(lo, bend - 18)), (True, traffic, max(lo, middle - 14)))
        for congested, actions, index in starts:
            scores = []
            for arm in range(len(ACTIONS)):
                if cancel.is_set():
                    return None
                scores.append(_probe(road, index, arm, congested, cancel))
            # Require a measurable improvement over the imitation driver.
            best = max(range(len(ACTIONS)), key=lambda arm: (scores[arm], -arm))
            actions.append(best if scores[best] > scores[0] + 0.30 else 0)
    if cancel.is_set():
        return None
    route = RoutePolicy(key, tuple(clear), tuple(traffic))
    with _LOCK:
        _CACHE[key] = route
        _CACHE.move_to_end(key)
        if len(_CACHE) > _CACHE_SIZE:
            _CACHE.popitem(last=False)
    return route


def _rolling_car(road, index, speed_factor):
    index %= road.n
    dx, dy = road.tangent[index]
    x, y = road.points[index]
    car = Car(x, y, math.atan2(dy, dx))
    height = road.track.route_elevations
    car.road_height = height[index] if height is not None else road.track.height_at(x, y)
    speed = speed_factor * road.limits[index]
    car.vx, car.vy = speed * dx, speed * dy
    car.gear = 3 if speed > 36 else 2 if speed > 25 else 1
    return car


def _probe(road, index, arm, congested, cancel):
    cars = [_rolling_car(road, index, 0.86)]
    paces = [1.0]
    if congested:
        cars.append(_rolling_car(road, index + min(12, road.n // 10), 0.52))
        paces.append(0.63)
    active = range(len(cars))
    pack = Pack(road, cars, paces)
    driver, car = pack.drivers[0], cars[0]
    policy = (arm,) * SECTORS
    driver.attach_learning(None, route_policy=RoutePolicy(road.learning_key, policy, policy))
    starts = [racer.position for racer in pack.drivers]
    contacts = offroad = 0
    touching = False
    tactics = ["race"] * len(cars)
    for i in range(WINDOW_TICKS):
        if i % 32 == 0 and cancel.is_set():
            return 0.0
        collisions = pack.step(active, paces, tactics)
        contact = bool(collisions or car.contact)
        contacts += contact and not touching
        touching = contact
        offroad += road.track.surface_at(car.x, car.y, car.road_height) != ROAD
    distance = []
    for racer, entry, start in zip(pack.drivers, cars, starts, strict=True):
        racer.locate(entry)
        distance.append((racer.position - start + road.n / 2) % road.n - road.n / 2)
    gain = congested and distance[0] > distance[1] + (starts[1] - starts[0]) % road.n + 3
    return reward(distance[0], contacts, offroad, driver.recoveries, gain)
