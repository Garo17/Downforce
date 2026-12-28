"""Motion on the 1989 virtual pit apron, sampled on the GP clock.

Negative seconds count down to the mark, positive seconds run from release.
The car is stationary at zero for the duration of the service. No state from
an earlier frame is required for the camera, replays or saved races.
"""

from dataclasses import replace
from math import atan, cos, exp, hypot, sin, sqrt, tau

from .scene3d import WHEEL_NAMES, rotation
from .vehicle import Car

FAST_LANE = 5.35
TURN_IN = 56.0
_PULL_OUT = 13.0
_UNWIND = 28.0
SPIN_TIME = 0.55
_LAUNCH = 7.8
SHIFT_START = 3.35
SHIFT_END = 3.58
# Acceleration changes in m/s². Take up the clutch, ease through the
# bend and interrupt the drive briefly as second gear engages.
_EXIT_RAMPS = (
    (SPIN_TIME, 1.00, 0.8),
    (2.00, 2.56, -1.1),
    (2.87, 3.24, 1.5),
    (SHIFT_START, SHIFT_START + 0.07, -8.1),
    (SHIFT_END - 0.10, SHIFT_END, 8.1),
)
_SAMPLE = 0.25
_BRAKE = 11.5
STRAIGHT = 5.8
_DIVE = 0.02125
_SQUAT = 0.002


def entry_profile(remaining):
    """Metres to go, forward m/s and brake load, shared with the pit mixer.

    Work backwards from the stop. Keep the last second at 9 m/s² for
    the rear jack, bleed off the initial 11.5 m/s² peak on the way in, and
    coast at about 95 km/h before the brakes bite.
    """
    return _integrate(
        remaining, 9.0, ((1.0, 1.60, _BRAKE - 9), (2.30, 2.75, 0.45 - _BRAKE)), _BRAKE
    )


def exit_profile(seconds):
    """Travel, forward speed and load for the launch, blend and upshift."""
    return _integrate(seconds, _LAUNCH, _EXIT_RAMPS, 9.0)


def _integrate(t, initial, ramps, peak):
    distance, speed, accel = 0.5 * initial * t**2, initial * t, initial
    for start, end, change in ramps:
        if t <= start:
            break
        # Integrate each smooth acceleration change twice. Continue
        # at constant acceleration past the end of the transition.
        width = end - start
        u = min(1.0, (t - start) / width)
        tail = max(0, t - end)
        accel += change * u**2 * (3 - 2 * u)
        speed += change * (width * u**3 * (1 - 0.5 * u) + tail)
        distance += change * (width**2 * u**4 * (0.25 - 0.1 * u) + 0.5 * tail * (width + tail))
    return distance, speed, accel / peak


def _profile(seconds):
    """Return signed distance, speed and longitudinal load on the same curve."""
    if seconds < 0:
        d, speed, load = entry_profile(-seconds)
        return -d, speed, load
    return exit_profile(seconds)


def distance(seconds):
    """Signed distance from the box in metres."""
    return _profile(seconds)[0]


def _merge(x):
    """Rear-axle offset and its first two derivatives along the lane.

    Turn out briskly once clear of the jack, then unwind the wheel more
    slowly as the car gathers speed. Both ends join the straights at
    zero steering and the two halves share a tangent.
    """
    run = x - STRAIGHT
    length = _PULL_OUT + _UNWIND
    if run <= 0:
        return 0.0, 0.0, 0.0
    if run >= length:
        return FAST_LANE, 0.0, 0.0
    slope = 2 * FAST_LANE / length
    if run < _PULL_OUT:
        u, width, start = run / _PULL_OUT, _PULL_OUT, 0.0
    else:
        u, width, start = (length - run) / _UNWIND, -_UNWIND, FAST_LANE
    return (
        start + slope * width * u**3 * (1 - 0.5 * u),
        slope * u**2 * (3 - 2 * u),
        slope * 6 * u * (1 - u) / width,
    )


def _line(x):
    # The rear axle follows the tangent. Keep the car straight by the crew.
    if x >= 0:
        offset, slope, bend = _merge(x)
    else:
        u = min(1.0, max(0.0, (-x - STRAIGHT) / TURN_IN))
        offset = FAST_LANE * u**3 * (10 - 15 * u + 6 * u * u)
        slope = -FAST_LANE * 30 * u**2 * (1 - u) ** 2 / TURN_IN
        bend = FAST_LANE * 60 * u * (1 - u) * (1 - 2 * u) / TURN_IN**2
    heading = atan(slope)
    curvature = bend / (1 + slope**2) ** 1.5
    steer = atan((Car.FRONT + Car.REAR) * curvature)
    return offset + Car.REAR * sin(heading), heading, steer, curvature


def lane_y(x):
    """Follow the car across the lane when framing the approach."""
    return _line(x)[0]


def lane_pose(car, x, seconds, stopped=0.0):
    """Add cornering, brake dive, rebound at rest and rear squat on launch."""
    _, speed, load = _profile(seconds)
    y, heading, steer, curvature = _line(x)
    roll = -0.0017 * speed**2 * curvature
    if seconds < 0:
        # Springs take a moment to load. Release some pressure as the car
        # lines up, then catch it on the last stroke of the pedal.
        _, _, compression = entry_profile(0.054 - seconds)
        finish = exp(-((seconds / 0.37) ** 2))
        dive = compression + (1 - compression) * finish
        heave = -_SQUAT * dive
        # Limit front travel at the bump stops, including the loaded
        # outside endplate. Its lower edge sits 58 mm above the apron.
        pitch = -min(_DIVE * dive, (0.053 + heave - 0.76 * abs(roll)) / 2.40)
    elif seconds > 0:
        # The rear takes the clutch load quickly and settles as the tyres
        # hook up. Let the springs lag the brief break in drive on the shift.
        squat = 1 - exp(-seconds * 15)
        bite = exp(-(((seconds - 0.19) / 0.117) ** 2))
        _, _, delayed = exit_profile(max(0, seconds - 0.067))
        drive = 0.42 * load + 0.58 * delayed
        pitch = squat * (0.016 * drive + 0.014 * bite)
        heave = -squat * (0.006 * drive + 0.004 * bite)
    else:
        # Damped release from full compression with zero initial velocity.
        rebound = 0
        if 0 <= stopped < 0.65:
            rebound = exp(-stopped * 9.5) * (cos(23 * stopped) + 9.5 / 23 * sin(23 * stopped))
        pitch, heave = -_DIVE * rebound, -_SQUAT * rebound
    # The original alignment and tyre spin belong to the car parked on the
    # timing line. The wheel meshes are spun after building the uprights.
    return replace(
        car,
        x=x,
        y=y,
        heading=heading,
        steering=steer,
        speed=speed,
        head=None,
        yaw_rate=speed * curvature,
        lat_g=speed**2 * curvature / 9.81,
        long_g=load * (-_BRAKE if seconds < 0 else 9.0) / 9.81 if seconds else 0.0,
        roll=roll,
        pitch=pitch,
        wheel_spin=0,
        alignment=(),
        heave=heave,
    )


def _extra_travel(direction, length):
    """Tabulate the arc length beyond straight-line travel for both axles."""
    table = [(0.0, 0.0)]
    previous = (0.0, 0.0)
    for i in range(1, round(length / _SAMPLE) + 1):
        y, yaw, _, _ = _line(direction * (STRAIGHT + i * _SAMPLE))
        offsets = (y + Car.FRONT * sin(yaw), y - Car.REAR * sin(yaw))
        table.append(
            tuple(
                arc + hypot(_SAMPLE, b - a) - _SAMPLE
                for arc, a, b in zip(table[-1], previous, offsets, strict=True)
            )
        )
        previous = offsets
    return table


_IN = _extra_travel(-1, TURN_IN)
_OUT = _extra_travel(1, _PULL_OUT + _UNWIND)


def rolling_wheel(m, car, corner):
    """Roll each wheel by its own radius. Keep the contact patch facing down."""
    radius = 0.306 if corner < 2 else 0.344
    if car.puncture == WHEEL_NAMES[corner]:
        radius *= 0.67
    # In a turn the outside wheel travels farther by track radius * yaw.
    travel = car.x + (1 if corner % 2 == 0 else -1) * Car.HALF_TRACK * car.heading
    if abs(car.x) > STRAIGHT:
        table, direction = (_IN, -1) if car.x < 0 else (_OUT, 1)
        u = min(len(table) - 1, (abs(car.x) - STRAIGHT) / _SAMPLE)
        i = min(int(u), len(table) - 2)
        a = corner // 2
        extra = table[i][a] + (u - i) * (table[i + 1][a] - table[i][a])
        travel += direction * extra
    spin = travel / radius
    if corner >= 2 and car.x > 0:
        # One and a half extra rotations. Slip peaks early then dies away
        # with zero slope at grip. Travel is quadratic during clutch slip.
        t = min(1.0, sqrt(2 * car.x / _LAUNCH) / SPIN_TIME)
        spin += 1.5 * tau * t**2 * (6 - 8 * t + 3 * t**2)
    m[:3, :3] = m[:3, :3] @ rotation(y=spin)[:3, :3]
    if m[3, 2]:
        m[3, :2] = -sin(spin), cos(spin)
