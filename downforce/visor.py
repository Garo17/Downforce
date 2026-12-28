"""1989 visor film, advanced by the simulation clock, independent of body dirt."""

from typing import NamedTuple

PINCH = 0.34
RELEASE = 0.62
DURATION = 1.20


class Visor(NamedTuple):
    dirt: float = 0.0
    rubber: float = 0.0
    phase: float = 0.0
    layer: int = 0
    # The discarded sheet is still visible while the fresh one starts collecting dirt.
    discarded_dirt: float = 0.0
    discarded_rubber: float = 0.0

    @property
    def visible(self):
        return bool(self.dirt or self.rubber or self.phase)

    def advance(self, car, dt, speed, metres, wet, brake):
        """Wait for a straight and a free hand. Never change the driver's controls."""
        dirt, rubber, phase, layer, old_dirt, old_rubber = self
        if phase:
            phase += dt / DURATION
            if self.phase < RELEASE <= phase:
                old_dirt, old_rubber = dirt, rubber
                dirt = rubber = 0.0
                layer += 1
            if phase >= 1.0:
                phase = 0.0
                old_dirt = old_rubber = 0.0
        elif metres == 0:
            return self

        # While the top sheet is being peeled, its marks travel with it.
        if not PINCH <= phase < RELEASE:
            loose = int(sum(contact[6] for contact in car._contacts))
            dirt = min(1.0, dirt + metres * (1 + 2.8 * wet + 13 * loose) / 5900)
            chips = (1 + 2 * car.slip + 12 * max(car.pickup)) * (1 - 0.65 * wet)
            rubber = min(1.0, rubber + metres * chips / 7400)

        if (
            not phase
            and dirt + rubber >= 1.55
            and speed > 25
            and brake < 0.05
            and abs(car.steering) < 0.015
            and abs(car.yaw_rate) < 0.12
            and abs(car._lat_g) < 0.45
            and car.gear >= 3
            and (
                car.gear + 1 not in car.REDLINE_SPEED or speed < 0.79 * car.REDLINE_SPEED[car.gear]
            )
            and not (car._shift_time or car.lever_shift or any(car._paddle_shifts))
        ):
            phase = dt / DURATION
        return Visor(dirt, rubber, phase, layer, old_dirt, old_rubber)


CLEAR = Visor()
