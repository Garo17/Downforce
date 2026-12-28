"""Driver motion in chassis space. The neck never feeds forces back into the car."""

from dataclasses import dataclass
from math import cos, sin, tanh, tau
from typing import NamedTuple


class HeadPose(NamedTuple):
    """Radians about the neck and vertical travel in metres."""

    yaw: float = 0.0
    pitch: float = 0.0
    roll: float = 0.0
    heave: float = 0.0


def _targets(speed, steer, rate, long_g, lat_g):
    # Steer leads the bend. The car's actual change of heading still matters
    # while unwinding the wheel or correcting a slide.
    moving = speed * speed / (speed * speed + 25)
    # +X forward, +Y right. Braking tips the chin down, positive
    # lateral acceleration loads the left side of the headrest.
    return (
        0.44 * moving * tanh(5.5 * steer + 0.82 * rate),
        -0.155 * tanh(long_g * 0.63),
        0.17 * tanh(lat_g * 0.56),
    )


def _spring(x, velocity, target, frequency, damping, dt):
    # Implicit damped spring, with angular frequency in rad/s. Integrate in
    # simulation time so a mirror, a paused photo or a skipped draw costs no step.
    k = frequency * frequency * dt
    velocity = (velocity + k * (target - x)) / (1 + dt * (damping + k))
    return x + dt * velocity, velocity


@dataclass(slots=True)
class Neck:
    yaw: float = 0.0
    pitch: float = 0.0
    roll: float = 0.0
    heave: float = 0.0
    yaw_rate: float = 0.0
    pitch_rate: float = 0.0
    roll_rate: float = 0.0
    vertical_speed: float = 0.0
    engine_phase: float = 0.0
    road_phase: float = 0.0
    buzz: float = 0.0
    shake: float = 0.0
    glance: float = 0.0
    cooldown: float = 0.0

    def impulse(self, heading, dvx, dvy):
        """A sudden change in chassis velocity throws the head the other way."""
        c, s = cos(heading), sin(heading)
        self.pitch_rate = min(5.0, max(-5.0, self.pitch_rate - 0.85 * (c * dvx + s * dvy)))
        self.roll_rate = min(5.0, max(-5.0, self.roll_rate + 0.85 * (c * dvy - s * dvx)))

    def alongside(self, ahead, right):
        """Check a rival's side once, then return attention to the road."""
        if self.cooldown <= 0 and -2.4 < ahead < 1.8 and abs(right) > 1.3:
            self.glance = 0.52 if right > 0 else -0.52
            self.cooldown = 2.4

    def advance(self, dt, car, speed, long_g, lat_g, bump):
        # Aim the eyes independently of the inertial tilt. Limit a side
        # check while loaded up, and keep the visor steady for a tear-off.
        aim, nod, lean = _targets(speed, car.steering, car.yaw_rate, long_g, lat_g)
        if self.cooldown > 0:
            self.cooldown -= dt
            if self.cooldown > 2.05 and speed > 4:
                attention = max(0.0, 1 - 0.48 * abs(lat_g) - 0.55 * max(0, -long_g))
                aim += (self.glance - aim) * attention
        if car.visor and car.visor.phase:
            aim *= 0.28
        self.yaw, self.yaw_rate = _spring(self.yaw, self.yaw_rate, aim, 17, 30, dt)

        self.pitch, self.pitch_rate = _spring(self.pitch, self.pitch_rate, nod, 24, 27, dt)
        self.roll, self.roll_rate = _spring(self.roll, self.roll_rate, lean, 21, 25, dt)
        # A rising wheel pushes the seat up under the driver. Both edges
        # of a short kerb excite the neck, even between rendered frames.
        self.vertical_speed -= 7.0 * bump
        self.heave, self.vertical_speed = _spring(
            self.heave, self.vertical_speed, 0.0, 35, 30, dt
        )

        # Low-frequency vibration transmitted through the seat. Integrate
        # phase through gear changes instead of multiplying time by live RPM.
        rev = min(1.0, car.rpm / car.REDLINE_RPM) if car.POWER and car.drive_factor else 0.0
        speed = abs(speed)
        self.engine_phase = (self.engine_phase + tau * (8 + 8 * rev) * dt) % tau
        self.road_phase = (self.road_phase + tau * (5 + min(7, speed * 0.10)) * dt) % tau
        self.buzz = rev
        rough = sum(c[6] for c in car._contacts) * 0.25
        road = min(1.0, speed / 45) * (0.22 + rough + 0.6 * bool(car.puncture))
        self.shake += (road - self.shake) * min(1.0, 25 * dt)

    def pose(self, number):
        # Different cars don't shake in unison on the starting straight.
        motor = self.buzz * sin(self.engine_phase + 2.4 * number)
        road = self.shake * sin(self.road_phase + 1.7 * number)
        # The collar and headrest limit travel even after repeated impacts.
        return HeadPose(
            self.yaw,
            min(0.21, max(-0.17, self.pitch + 0.006 * motor + 0.014 * road)),
            min(0.23, max(-0.23, self.roll + 0.004 * motor - 0.009 * road)),
            0.014 * tanh(self.heave / 0.014) + 0.0014 * motor + 0.004 * road,
        )


def head_angles(car):
    """Also support static poses and previews without a simulation history."""
    head = getattr(car, "head", None)
    if head is not None:
        return head
    speed = car.speed
    moving = speed**2 / (speed**2 + 25)
    lat_g = getattr(car, "lat_g", 0.0)
    rate = getattr(car, "yaw_rate", 0.0) or 9.81 * lat_g / max(5, abs(speed))
    yaw, pitch, roll = _targets(speed, car.steering, rate, car.long_g, lat_g)
    return HeadPose(yaw, pitch * moving, roll * moving)
