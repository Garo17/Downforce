"""A wheel assembly released by a crash or by a loose fastening."""

from dataclasses import dataclass, replace
from math import atan2, cos, exp, expm1, hypot, sin, sqrt

from .contact_data import Strike

LIFETIME = 24.0
FOLLOW_TIME = 2.5
ROLLOUT_SPEED = 4.0
GRAVITY = 9.81


@dataclass(frozen=True, slots=True)
class WheelLoss:
    corner: str
    elapsed: float
    x: float
    y: float
    z: float
    vx: float
    vy: float
    lift: float
    heading: float
    spin: float
    wet: bool
    redirected: float | None = None
    rise: float = 0.0
    awaiting_pickup: bool = False
    collected: float | None = None


@dataclass(frozen=True, slots=True)
class WheelObstruction:
    x: float
    y: float
    source: int


@dataclass(frozen=True, slots=True)
class WheelContact:
    driver: int
    corner: str
    speed: float

    @property
    def puncture(self):
        return self.corner if self.speed >= 17 else None


@dataclass(frozen=True, slots=True)
class _Approach:
    fraction: float
    arm: tuple[float, float]
    normal: tuple[float, float]
    end: str
    side: str


@dataclass(frozen=True, slots=True)
class _Hit:
    driver: int
    approach: _Approach
    lever: float
    speed: float
    wheel_velocity: tuple[float, float]
    ground: float
    rise: float


def active(loss, elapsed):
    return (
        loss is not None and elapsed >= loss.elapsed
        and (loss.collected is None or elapsed < loss.collected)
        and (loss.awaiting_pickup or elapsed - max(loss.elapsed, loss.redirected or 0) < LIFETIME)
    )


def motion_age(loss, elapsed):
    return elapsed - (loss.elapsed if loss.redirected is None else loss.redirected)


def _landing(lift, rise):
    return (lift + sqrt(lift * lift + 2 * GRAVITY * rise)) / GRAVITY


def settled(loss, elapsed):
    landed = _landing(loss.lift, loss.rise)
    stopped = landed + 5 if hypot(loss.vx, loss.vy) > 0.25 else landed
    return motion_age(loss, elapsed) >= max(6.5, stopped)


def position(loss, age):
    """World position as the assembly rolls to a stop after the first bounce."""
    air = min(age, _landing(loss.lift, loss.rise))
    time_on_ground = min(5.0, age - air)
    travel = air - expm1(-0.85 * time_on_ground) / 0.85
    return loss.x + loss.vx * travel, loss.y + loss.vy * travel


def height(loss, age):
    lift, rise = loss.lift, loss.rise
    for _ in range(3):
        duration = _landing(lift, rise)
        if age < duration:
            return rise + age * (lift - 0.5 * GRAVITY * age)
        age -= duration
        lift = 0.39 * (GRAVITY * duration - lift)
        rise = 0.0
    return 0.0


def just_lost(car, elapsed):
    loss = getattr(car, "wheel_loss", None)
    return loss is not None and 0 <= elapsed - loss.elapsed < FOLLOW_TIME


def obstructions(track, cars, elapsed):
    """Report live wheels low enough to obstruct the racing surface."""
    found = []
    for i, car in enumerate(cars):
        loss = getattr(car, "wheel_loss", None)
        if not active(loss, elapsed):
            continue
        age = motion_age(loss, elapsed)
        if loss.redirected is None and age < _landing(loss.lift, loss.rise):
            continue
        x, y = position(loss, age)
        if track.racing_surface_at(x, y, loss.z):
            found.append(WheelObstruction(x, y, i))
    return tuple(found)


def _sweep(start, finish, half):
    """Sweep the wheel in the frame of the moving car's expanded hit box."""
    enter, leave, normal = 0.0, 1.0, None
    for axis, (a, b, extent) in enumerate(zip(start, finish, half, strict=True)):
        delta = b - a
        if abs(delta) < 1e-9:
            if abs(a) > extent:
                return None
            continue
        sign = -1 if delta > 0 else 1
        near, far = (sign * extent - a) / delta, (-sign * extent - a) / delta
        if near >= enter:
            enter, normal = near, (axis, sign)
        leave = min(leave, far)
        if enter > leave:
            return None
    if normal is None:
        axis = min((0, 1), key=lambda i: half[i] - abs(start[i]))
        normal = axis, 1 if start[axis] >= 0 else -1
    return enter, *normal


def _candidate(car, previous, p0, p1, radius):
    # Import only when a loose wheel is close. Use the same box as car contact.
    from .duel import _LENGTH, _OFFSET, _WIDTH

    c, s = cos(car.heading), sin(car.heading)

    def local(p, origin):
        dx, dy = p[0] - origin[0], p[1] - origin[1]
        return c * dx + s * dy - _OFFSET, c * dy - s * dx

    start, finish = local(p0, previous), local(p1, (car.x, car.y))
    half = _LENGTH + radius, _WIDTH + radius
    hit = _sweep(start, finish, half)
    if hit is None:
        return None
    fraction, axis, sign = hit
    along = start[0] + fraction * (finish[0] - start[0])
    across = start[1] + fraction * (finish[1] - start[1])
    # Expel a wheel that starts already overlapping, for example after a save.
    if axis == 0:
        along = sign * half[0]
    else:
        across = sign * half[1]
    along += _OFFSET
    nx, ny = (c * sign, s * sign) if axis == 0 else (-s * sign, c * sign)
    return _Approach(
        fraction, (c * along - s * across, s * along + c * across), (nx, ny),
        "front" if along >= 0 else "rear", "left" if across < 0 else "right",
    )


def collide(track, cars, running, elapsed, *, old=None, dt=1 / 120):
    """Apply the earliest car contact for each loose wheel this tick."""
    contacts = []
    for source, owner in enumerate(cars):
        loss = getattr(owner, "wheel_loss", None)
        if not active(loss, elapsed):
            continue
        age = motion_age(loss, elapsed)
        previous_age = max(0.0, age - dt)
        start, end = position(loss, previous_age), position(loss, age)
        radius = 0.306 if loss.corner[0] == "F" else 0.344
        hit = None
        for i in running:
            if i == source:
                continue
            car = cars[i]
            previous = (car.x, car.y) if old is None else old[i]
            if abs(end[0] - car.x) > 4 or abs(end[1] - car.y) > 4:
                continue
            approach = _candidate(car, previous, start, end, radius)
            if approach is None or (hit is not None and approach.fraction >= hit.approach.fraction):
                continue
            rx, ry = approach.arm
            nx, ny = approach.normal
            contact_age = previous_age + approach.fraction * (age - previous_age)
            x, y = position(loss, contact_age)
            ground = track.driving_height(x, y, loss.z)
            bottom = ground + height(loss, contact_age)
            if bottom > car.road_height + 0.90 or bottom + 2 * radius < car.road_height:
                continue
            rolling = max(0.0, contact_age - _landing(loss.lift, loss.rise))
            factor = exp(-0.85 * rolling) if rolling < 5 else 0.0
            vx, vy = loss.vx * factor, loss.vy * factor
            lever = rx * ny - ry * nx
            closing = (car.vx - vx) * nx + (car.vy - vy) * ny + car.yaw_rate * lever
            if closing >= 1.0:
                hit = _Hit(i, approach, lever, closing, (vx, vy), ground, bottom - ground)
        if hit is None:
            continue
        car = cars[hit.driver]
        nx, ny = hit.approach.normal
        rx, ry = hit.approach.arm
        end_name, side = hit.approach.end, hit.approach.side
        speed, lever = hit.speed, hit.lever
        mass = 19 if loss.corner[0] == "F" else 23
        impulse = 1.22 * speed / (1 / mass + 1 / car.MASS + lever * lever / car.YAW_INERTIA)
        dvx, dvy = -nx * impulse / car.MASS, -ny * impulse / car.MASS
        car.vx += dvx
        car.vy += dvy
        car.yaw_rate = max(-3.0, min(3.0, car.yaw_rate - lever * impulse / car.YAW_INERTIA))
        car.neck.impulse(car.heading, dvx, dvy)
        car.record_strike(Strike("debris", speed, 0.0, end_name, side))
        contacts.append(WheelContact(hit.driver, end_name[0].upper() + side[0].upper(), speed))

        vx, vy = hit.wheel_velocity
        vx, vy = vx + nx * impulse / mass, vy + ny * impulse / mass
        scale = min(1.0, 29.0 / max(1.0, hypot(vx, vy)))
        owner.wheel_loss = replace(
            loss, redirected=elapsed, rise=max(0.0, min(0.9, hit.rise)),
            x=car.x + rx + 0.04 * nx, y=car.y + ry + 0.04 * ny, z=hit.ground,
            vx=vx * scale, vy=vy * scale, lift=min(2.4, speed * 0.09),
            heading=atan2(vy, vx), spin=loss.spin + hypot(end[0] - loss.x, end[1] - loss.y) / radius,
            awaiting_pickup=False,
        )
    return tuple(contacts)


def release(car, corner, elapsed, *, wet=False, impact_speed=0.0):
    if car.wheel_loss is not None:
        return None
    c, s = cos(car.heading), sin(car.heading)
    side = -1 if corner[1] == "L" else 1
    along = car.FRONT if corner[0] == "F" else -car.REAR
    across = side * car.HALF_TRACK
    kick = side * (2.5 + min(9.0, 0.29 * impact_speed))
    forward = min(6.0, 0.18 * impact_speed) * (1 if along > 0 else -1)
    vx = 0.63 * car.vx + c * forward - s * kick
    vy = 0.63 * car.vy + s * forward + c * kick
    scale = min(1.0, 29.0 / max(1.0, hypot(vx, vy)))
    loss = WheelLoss(
        corner, elapsed, car.x + along * c - across * s, car.y + along * s + across * c,
        car.road_height, vx * scale, vy * scale, 2.2 + min(3.7, 0.15 * impact_speed),
        car.heading, car.wheel_spin, wet,
    )
    car.wheel_loss = loss
    car.loose_wheel = None
    return loss


def crash(car, hit, elapsed, *, wet=False):
    """Side hits load the exposed uprights sooner than an end-on hit."""
    if hit is None or hit.speed < 20 or car.wheel_loss is not None:
        return None
    limit = 20 if hit.end == "side" else 24
    if hit.side == "centre":
        limit += 5
    if hit.speed < limit:
        return None
    contact = car.impact
    side = hit.side if hit.side != "centre" else contact.side if contact else "right"
    axle = hit.end
    if axle == "side":
        axle = car._impact_axle if contact and contact.end == "side" else "rear"
    return release(car, axle[0].upper() + side[0].upper(), elapsed, wet=wet, impact_speed=hit.speed)
