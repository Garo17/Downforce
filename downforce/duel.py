"""Standing starts and two-body contact for the fixed 120 Hz simulation."""

from math import atan2, cos, sin

from pygame import Vector2 as Vec

from .track import ROAD, Track
from .vehicle import Car, _barriers, _wall_overlap

# Match the oriented barrier collision box in vehicle.py. The centre of the
# body is 35 cm forward of the centre of mass used by the simulation.
_LENGTH, _WIDTH, _OFFSET = 2.05, 0.88, 0.35


def _slot(track, centre, forward):
    """Accept only positions with the whole nose behind the line and tyres on road."""
    gate = track.gates[0]
    side = Vec(-forward.y, forward.x)
    if forward.dot(gate.forward) <= 0:
        return None
    nose = centre + (_LENGTH + _OFFSET) * forward
    if (nose - gate.center).dot(gate.forward) + _WIDTH * abs(
        side.dot(gate.forward)
    ) >= 0:
        return None
    for x in (-Car.REAR, 0, Car.FRONT):
        for y in (-Car.HALF_TRACK, Car.HALF_TRACK):
            if track.surface_at(*(centre + forward * x + side * y)) != ROAD:
                return None
    car = Car(centre.x, centre.y, atan2(forward.y, forward.x))
    return car if car.clear_of_barriers(track) else None


def grid(track: Track) -> tuple[Car, Car]:
    """Player left, rival right. On narrow starts use two single-file slots."""
    if not track.spawn or not track.gates:
        raise ValueError("Mark the start and direction before placing two cars.")
    x, y, heading = track.spawn
    forward = Vec(cos(heading), sin(heading))
    right = Vec(-forward.y, forward.x)
    for offset in (1.7, 1.4, 1.12):
        player = _slot(track, Vec(x, y) - offset * right, forward)
        rival = _slot(track, Vec(x, y) + offset * right, forward)
        if player and rival:
            return player, rival

    # Follow the actual centreline back around a bend instead of projecting
    # a second car straight into the grass. Do not wrap around a short lap.
    front = None
    route = track.route
    step = track.length / len(route)
    for j in range(round(3 / step), min(len(route) // 3, round(21 / step))):
        centre = Vec(route[-j])
        if front and centre.distance_to((front.x, front.y)) < 6:
            continue
        tangent = Vec(route[-j + 2]) - route[-j - 2]
        if tangent.length_squared() < 1e-8:
            continue
        tangent.normalize_ip()
        # An even number of road pixels can leave the traced centre half
        # a pixel off the true middle. Check both sub-pixel corrections.
        across = Vec(-tangent.y, tangent.x)
        for offset in (0, 0.25, -0.25):
            slot = _slot(track, centre + offset * across, tangent)
            if slot:
                if front:
                    return front, slot
                front = slot
                break
    raise ValueError(
        "No room for two cars. Move the start to a wider or straighter section."
    )


def _box(car):
    axis = Vec(cos(car.heading), sin(car.heading))
    return Vec(car.x, car.y) + axis * _OFFSET, axis, Vec(-axis.y, axis.x)


def _radius(box, axis):
    return _LENGTH * abs(box[1].dot(axis)) + _WIDTH * abs(box[2].dot(axis))


def _free_space(track, car, direction, amount):
    """Sweep the correction against the same half-metre cells as Car.step."""
    walls = _barriers(track, car.x, car.y, 2.6 + amount, car.road_height)
    if not walls:
        return amount

    def blocked(d):
        return (
            _wall_overlap(
                car.x + d * direction.x, car.y + d * direction.y, car.heading, walls
            )
            is not None
        )

    safe = 0.0
    while safe < amount:
        end = min(amount, safe + 0.20)
        if blocked(end):
            for _ in range(12):
                mid = (safe + end) * 0.5
                if blocked(mid):
                    end = mid
                else:
                    safe = mid
            break
        safe = end
    return safe


def _impulse(a, b, arm_a, arm_b, axis, friction=None):
    """Equal and opposite impulse, including rotation at the contact patch."""
    lever_a = arm_a.cross(axis)
    lever_b = arm_b.cross(axis)
    relative = Vec(a.vx - b.vx, a.vy - b.vy)
    closing = relative.dot(axis)
    closing += a.yaw_rate * lever_a - b.yaw_rate * lever_b
    inv_mass = 1 / a.MASS + 1 / b.MASS
    inv_mass += lever_a**2 / a.YAW_INERTIA + lever_b**2 / b.YAW_INERTIA
    if friction is None:
        # Measure tangential motion before the normal impulse changes yaw.
        slide = (
            axis.cross(relative)
            + a.yaw_rate * arm_a.dot(axis)
            - b.yaw_rate * arm_b.dot(axis)
        )
        a.record_impact(closing, arm_a.x, arm_a.y, "car", slide)
        b.record_impact(closing, arm_b.x, arm_b.y, "car", slide)
        # No bounce between slowly rubbing cars, limited restitution at speed.
        j = max(0, closing) * (1.12 if closing > 1 else 1) / inv_mass
    else:
        j = max(-friction, min(friction, closing / inv_mass))
    if not j:
        return 0.0
    for car, impulse, lever in ((a, -j, lever_a), (b, j, lever_b)):
        dvx = impulse * axis.x / car.MASS
        dvy = impulse * axis.y / car.MASS
        car.neck.impulse(car.heading, dvx, dvy)
        car.vx += dvx
        car.vy += dvy
        spin = car.yaw_rate + impulse * lever / car.YAW_INERTIA
        car.yaw_rate = max(-3.0, min(3.0, spin))
    return j


def resolve(track: Track, car1: Car, car2: Car) -> bool:
    """Call after both cars step, before timing. Keep barrier flags independent."""
    a, b = car1, car2
    if (b.x - a.x) ** 2 + (b.y - a.y) ** 2 > 5.2**2:
        return False
    if abs(a.road_height - b.road_height) > 1.2:
        return False
    first, second = _box(a), _box(b)
    delta = second[0] - first[0]
    # Reuse the same-deck proximity check for side glances, including
    # clean passes where the cars never actually touch.
    if first[1].dot(second[1]) > 0.8 and a.speed > 4 and b.speed > 4:
        a.neck.alongside(delta.dot(first[1]), delta.dot(first[2]))
        b.neck.alongside(-delta.dot(second[1]), -delta.dot(second[2]))
    axes = []
    for axis in (first[1], first[2], second[1], second[2]):
        distance = delta.dot(axis)
        depth = _radius(first, axis) + _radius(second, axis) - abs(distance)
        if depth < -1e-9:
            return False
        if distance < 0:
            axis = -axis
        axes.append((depth, axis))

    # Split penetration evenly where possible. If a wall pins one car, let
    # the other one absorb the remainder. Try another axis in tight corners.
    options = sorted(axes, key=lambda item: item[0])
    for depth, normal in options:
        gap = depth + 0.0001
        room_a = _free_space(track, a, -normal, gap)
        room_b = _free_space(track, b, normal, gap)
        if room_a + room_b >= gap:
            break
    else:
        # An impossible squeeze should never force either car through a wall.
        _, normal = options[0]
        room_a = room_b = gap = 0.0

    # Take the midpoint of the overlap on the contact face. A symmetrical
    # nose-to-tail bump then transfers momentum without inventing a spin.
    tangent = Vec(-normal.y, normal.x)
    near = first[0].dot(normal) + _radius(first, normal)
    far = second[0].dot(normal) - _radius(second, normal)
    u, v = first[0].dot(tangent), second[0].dot(tangent)
    h, k = _radius(first, tangent), _radius(second, tangent)
    patch = 0.5 * (
        (near + far) * normal + (max(u - h, v - k) + min(u + h, v + k)) * tangent
    )
    arm_a, arm_b = patch - (a.x, a.y), patch - (b.x, b.y)
    j = _impulse(a, b, arm_a, arm_b, normal)
    _impulse(a, b, arm_a, arm_b, tangent, friction=0.18 * j)

    push_a = min(room_a, max(gap * 0.5, gap - room_b))
    a.x, a.y = Vec(a.x, a.y) - normal * push_a
    b.x, b.y = Vec(b.x, b.y) + normal * (gap - push_a)
    return True
