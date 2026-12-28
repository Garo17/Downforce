"""Persistent tread defects and casing fatigue on a single fitted set.

Surface values are per strip, from inner to outer. Lock duration, the worst
flat spot and fatigue are per tyre in FL, FR, RL, RR order. The rates are
GP1 gameplay calibrations. Reaching fatigue 1 allows the race director to
trigger its existing puncture, including the distance limit on a flat.
"""

from dataclasses import dataclass, field

from .neural import DT


def _strips():
    return [0.0] * 12


def _corners():
    return [0.0] * 4


@dataclass(slots=True)
class Rubber:
    grain: list[float] = field(default_factory=_strips)
    blister: list[float] = field(default_factory=_strips)
    spots: list[float] = field(default_factory=_corners)
    risk: list[float] = field(default_factory=_corners)
    lock: list[float] = field(default_factory=_corners)

    def to_dict(self):
        return {k: getattr(self, k).copy() for k in self.__slots__}

    @classmethod
    def from_dict(cls, data):
        if type(data) is not dict or data.keys() != set(cls.__slots__):
            raise ValueError("Invalid tyre condition.")
        for k, row in data.items():
            size = 12 if k in ("grain", "blister") else 4
            if (
                type(row) is not list
                or len(row) != size
                or any(type(x) not in (int, float) or not 0 <= x <= 1 for x in row)
            ):
                raise ValueError(f"Invalid tyre condition for {k}.")
        return cls(**{k: list(map(float, row)) for k, row in data.items()})

    def advance(self, tread, wheels, laps, wet, contact):
        """Use actual wheel demand and road distance, independent of rendering."""
        if not laps or not wheels:
            self.lock[:] = _corners()
            return
        cold, hot = (57, 98) if wet else (82, 122)
        grain, blister = self.grain, self.blister
        temps, wear = tread.temps, tread.wear
        for k, (speed, load, side, drive, brake, bump, grass, flat, _) in enumerate(
            wheels
        ):
            if flat or load <= 0:
                self.lock[k] = 0.0
                continue
            speed_abs = abs(speed)
            work = min(1.4, load / 1500) * min(1.0, speed_abs / 15) * contact
            # Excess brake demand beyond the local friction circle, signed
            # for reverse travel. A brief chirp or driven-wheel spin is safe.
            braking = -drive if speed >= 0 else drive
            if brake > 0.02 and braking > 1.135 and speed_abs > 10 and not grass:
                self.lock[k] = min(1.0, self.lock[k] + DT)
                if self.lock[k] > 0.23:
                    gouge = min(1.0, (braking - 1.0) * 2.5) * speed_abs * work
                    self.spots[k] = min(1.0, self.spots[k] + DT * 0.035 * gouge)
            else:
                self.lock[k] = 0.0

            shear = min(1.5, abs(side) + abs(drive) * 0.85)
            spot = self.spots[k]
            fatigue = 0.0
            for j in range(3 * k, 3 * k + 3):
                temp = temps[j]
                # Cold sliding rolls rubber into grains. Gentle running
                # within the operating band abrades those grains away.
                if temp < cold and shear > 0.55:
                    growth = min(1.0, (cold - temp) / 24) * (shear - 0.55)
                    grain[j] = min(1.0, grain[j] + DT * work * 0.065 * growth)
                elif grain[j] and cold <= temp <= hot and shear < 0.90:
                    grain[j] = max(0.0, grain[j] - DT * work * (0.90 - shear) * 0.037)
                # Heat damage integrates with time. Cooling slows new
                # blister formation but cannot fill a pit in the rubber.
                if temp > hot:
                    excess = min(2.0, (temp - hot) / 15)
                    blister[j] = min(1.0, blister[j] + DT * work * 0.006 * excess)
                # The thinnest, most damaged part of the tread limits
                # the casing. A worn shoulder can fail on its own.
                if wear[j] > 0.85 or blister[j] > 0.35:
                    bald = max(0.0, (wear[j] - 0.85) / 0.15)
                    split = max(0.0, blister[j] - 0.35)
                    fatigue = max(fatigue, 0.32 * bald * bald + 0.45 * split)
            if spot > 0.25:
                fatigue += 0.49 * (spot - 0.25)
            if abs(bump) > 0.025:
                fatigue += min(3.0, (abs(bump) - 0.025) * 40) * (1 + fatigue)
            if fatigue:
                self.risk[k] = min(1.0, self.risk[k] + laps * work * fatigue)

    def loss(self, k):
        """Independent grip losses from reversible pickup, pits and shaved tread."""
        j = 3 * k
        g, b = self.grain, self.blister
        return (
            0.025 * (g[j]*g[j] + g[j + 1]*g[j + 1] + g[j + 2]*g[j + 2])
            + 0.035 * (b[j] + b[j + 1] + b[j + 2])
            + 0.065 * self.spots[k]
        )
