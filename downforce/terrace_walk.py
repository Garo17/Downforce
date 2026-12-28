"""Move a spectator between the rear access path and their actual bench."""

from bisect import bisect_right
from dataclasses import dataclass
from math import atan2, cos, pi, remainder, sin, sqrt, tau

from . import terrace_steps
from .adelaide_grandstands import FRONT, STAIR_RUN, TREAD
from .adelaide_stand_mesh import _RISE
from .crew_motion import ease


@dataclass(frozen=True, slots=True)
class Flight:
    x: float
    y: float
    z: float | None
    yaw: float
    count: int
    tread: float
    rise: float
    seconds: float
    turn: float

    @property
    def duration(self):
        return (self.count + 1) * self.seconds


def _knee(y, z):
    """Knee in the forward/vertical plane, with both links of equal length."""
    lift = sqrt(max(0, 0.39**2 / (y * y + z * z) - 0.25))
    return 0.5 * y - lift * z, 0.5 * z + lift * y


class Journey:
    def __init__(self, bank, aisle, seat, terrain, rng):
        self.bank = bank
        self.terrain = terrain
        self.lead = rng.choice((-1, 1))
        self.size = float(seat[3])
        self.bearing = atan2(-bank.vx, bank.vy)
        self.seat_yaw = remainder(
            atan2(float(seat[5]), float(seat[4])) - self.bearing, tau
        )
        dx, dy = float(seat[0]) - bank.x, float(seat[1]) - bank.y
        x = bank.vy * dx - bank.vx * dy
        self.chair = bank.vx * dx + bank.vy * dy
        row = round((FRONT - self.chair - 0.64) / TREAD)
        self.floor = float(seat[2]) + 0.09 * self.size - 0.435
        deck = self.floor - row * _RISE
        toe = FRONT + STAIR_RUN
        self.ground = float(terrain.sample(*self.world(aisle, toe)))
        steps = max(1, round((deck - self.ground) / 0.18))
        run = STAIR_RUN / steps
        # Some downhill aprons need fourteen risers instead of the usual
        # nine. Place the ankles near the lip so the toes clear the next one.
        landing = max(run / 2, 0.123 * self.size + 0.12 * run)
        side = 1 if aisle > 0 else -1
        margin = side * (bank.width / 2 + 0.45)
        y = FRONT - row * TREAD - TREAD / 6
        straight = rng.uniform(0.38, 0.52)
        pace = rng.uniform(0.33, 0.48)
        self.sit = rng.uniform(1.05, 1.69)
        self.glance = rng.uniform(-0.32, 0.32)
        start = bank.rear - 0.7
        lane = toe + 0.35
        self.runs = []

        def add(x, y, z, yaw, length, rise=0, count=0):
            seconds = pace if count else straight
            count = count or max(1, round(length / (0.54 * self.size)))
            self.runs.append(
                Flight(
                    x,
                    y,
                    z,
                    yaw,
                    count,
                    length / count,
                    rise,
                    seconds,
                    rng.uniform(0.38, 0.64),
                )
            )

        # Round the end of the stand and follow the public strip to the foot
        # of the stairs. The stand hides the rear end from the circuit.
        add(margin, start, None, 0, lane - start)
        add(margin, lane, None, side * pi / 2, abs(margin - aisle))
        add(aisle, lane, None, pi, lane - toe - landing)
        add(
            aisle,
            toe + landing,
            self.ground,
            pi,
            STAIR_RUN,
            (deck - self.ground) / steps,
            steps,
        )
        add(aisle, FRONT + landing, deck, pi, landing + TREAD / 6)
        if row:
            add(aisle, FRONT - TREAD / 6, deck, pi, TREAD * row, _RISE / 3, 3 * row)
        add(aisle, y, self.floor, pi / 2, aisle - x)
        self.ends = []
        t = 0
        for k, leg in enumerate(self.runs):
            t += leg.duration
            self.ends.append(t)
            if k == len(self.runs) - 1 or self.runs[k + 1].yaw != leg.yaw:
                t += leg.turn
        self.duration = t + self.sit

    def world(self, x, y):
        b = self.bank
        return b.x + b.vy * x + b.vx * y, b.y - b.vx * x + b.vy * y

    def sample(self, elapsed, leaving):
        """Reverse the route on exit, but walk and climb facing forward."""
        t = self.duration - elapsed if leaving else elapsed
        size = self.size
        k = min(len(self.runs) - 1, bisect_right(self.ends, t))
        leg = self.runs[k]
        age = t - (self.ends[k] - leg.duration)
        body = 0.845 * size
        ly = ry = swing = turn = 0.0
        lz = rz = -0.755 * size
        lean = pitch = 0.0
        stand = 1.0
        yaw = leg.yaw + pi * leaving
        h = leg.z
        x, y = leg.x, leg.y
        if age < 0 or t >= self.ends[-1]:
            # Pivot on the level strip beside the row, then settle onto the
            # bench. On exit stand up before turning towards the stairs.
            if t >= self.ends[-1]:
                x -= leg.count * leg.tread
                age = t - self.ends[-1]
                u = min(1.0, age / leg.turn)
                turn = remainder(self.seat_yaw - yaw, tau)
                yaw += turn * ease(u, 0, 1)
                sit = ease(age, leg.turn, leg.turn + self.sit)
                stand = 1 - sit
                y += (self.chair - y) * sit
                body += (0.435 - body) * sit
                lean = -0.41 * sin(pi * sit)
                ly = ry = 0.35 * sit
                lz = rz = 0.09 * size - body
            else:
                prev = self.runs[k - 1]
                u = 1 + age / prev.turn
                turn = remainder(leg.yaw - prev.yaw, tau)
                yaw -= turn * ease(u, 1, 0)
            lz += 0.058 * size * sin(tau * min(0.5, u)) ** 2
            rz += 0.058 * size * sin(tau * max(0.5, u)) ** 2
            turn *= sin(pi * u)
        else:
            sign = -1 if leaving else 1
            d, body, ly, lz, ry, rz, swing = terrace_steps.sample(
                leg.duration - age if leaving else age,
                leg.count,
                leg.tread,
                leg.rise * sign,
                leg.seconds,
                size,
                self.lead,
            )
            if leaving:
                d = leg.count * leg.tread - d
                body += leg.count * leg.rise
            x -= sin(leg.yaw) * d
            y += cos(leg.yaw) * d
            walk = ease(age, 0, leg.seconds) * ease(
                age, leg.duration, leg.duration - leg.seconds
            )
            lean = walk * (-0.14 if leg.rise and not leaving else -0.043)
            pitch = walk * (-0.33 if leg.rise else -0.065)

        wx, wy = self.world(x, y)
        if h is None:
            h = self.terrain.sample(wx, wy)
            if k == 2:
                h += (self.ground - h) * ease(
                    y, FRONT + STAIR_RUN + 0.35, self.runs[3].y
                )
        angle = yaw + self.bearing
        gaze = (0.29 * turn + self.glance * stand * sin(0.83 * t)) * (
            -1 if leaving else 1
        )
        # Reuse the four instanced cue attributes for the articulated walk.
        ly, lz, ry, rz = ly / size, lz / size, ry / size, rz / size
        return (wx, wy, h + body, cos(angle), sin(angle)), (
            stand,
            lean,
            swing,
            *_knee(ly, lz),
            pitch,
            *_knee(ry, rz),
            gaze,
            ly,
            lz,
            ry,
            rz,
        )
