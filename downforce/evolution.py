"""A weekend's track surface, shared by the cars but never by separate races.

The three layers hold bonded rubber, loose marbles and visible braking marks.
Traffic writes in metres travelled, rain in weather seconds. All three layers
are bounded game scales, independent of the camera and the frame rate.
"""

import math
import zlib

import numpy as np

from .track import PX_PER_M, ROAD


def grip_change(rubber, marbles, water):
    """Fractional change relative to clean asphalt with the same water film."""
    return rubber * (0.048 - 0.13 * min(1.0, water * 2.5)) - 0.105 * marbles


class Surface:
    def __init__(self, track):
        self.track = track
        rows, cols = track.cells.shape
        stride = max(PX_PER_M, math.ceil(max(rows, cols) / 1024))
        self.scale = PX_PER_M / stride
        self.ny, self.nx = math.ceil(rows / stride), math.ceil(cols / stride)
        self.grid = np.zeros((self.ny, self.nx, 3), dtype=np.float32)
        self._data = memoryview(self.grid)
        mask = np.zeros((self.ny, self.nx), dtype=bool)
        cells = track.cells[stride // 2 :: stride, stride // 2 :: stride]
        mask[: cells.shape[0], : cells.shape[1]] = cells == ROAD
        self._road = memoryview(mask)
        self._rain = None
        self._image = b""
        self._profile = None
        # Measure the best-used strip across the track, including corners
        # where the real racing line is several metres from the centre.
        route = np.asarray(track.route, dtype=float)
        tangent = np.roll(route, -1, axis=0) - np.roll(route, 1, axis=0)
        norm = np.maximum(0.001, np.linalg.norm(tangent, axis=1))
        dx, dy = (tangent / norm[:, None]).T
        x, y = route.T
        lanes = np.arange(-5, 6)[:, None]
        self._samples = (
            ((y + dx * lanes) * self.scale).astype(int).clip(0, self.ny - 1),
            ((x - dy * lanes) * self.scale).astype(int).clip(0, self.nx - 1),
        )

    def copy(self):
        other = Surface(self.track)
        other.grid[:] = self.grid
        other._image = self._image
        return other

    def to_dict(self):
        from .race_save import _encode

        return {"size": [self.nx, self.ny], "layers": _encode(self.grid)}

    @classmethod
    def from_dict(cls, track, data):
        from .race_save import _decode

        obj = cls(track)
        if (
            type(data) is not dict
            or data.keys() != {"size", "layers"}
            or data["size"] != [obj.nx, obj.ny]
        ):
            raise ValueError("Invalid circuit surface dimensions")
        try:
            obj.grid[:] = _decode(data["layers"], obj.grid)
        except (TypeError, ValueError, zlib.error) as exc:
            raise ValueError("Invalid circuit surface data") from exc
        obj._image = None
        return obj

    def pixels(self):
        """Immutable RGB for both renderers. A green track needs no upload."""
        if self._image is None:
            self._image = (
                (self.grid * 255 + 0.5).astype("u1").tobytes()
                if self.grid.any()
                else b""
            )
        return self._image

    def profile(self):
        """Rubber on the line and loose material on either side, by route metre."""
        if self._profile is None:
            cross = self.grid[self._samples]
            self._profile = cross[2:-2, :, 0].max(axis=0), cross[:, :, 1].max(axis=0)
        return self._profile

    def summary(self):
        level = self.profile()[0].mean()
        state = "Green" if level < 0.12 else "Building" if level < 0.55 else "Rubbered"
        return f"{state}   {level:.0%} rubber"

    def grip_at(self, x, y, weather, pickup=0.0):
        """Each contact patch sees the film and loose rubber at its own location."""
        loss = 0.065 * pickup
        i, j = int(y * self.scale), int(x * self.scale)
        if x < 0 or y < 0 or i >= self.ny or j >= self.nx:
            return 1.0 - loss
        data = self._data
        rubber = data[i, j, 0]
        loose = data[i, j, 1]
        if not rubber and not loose:
            return 1.0 - loss
        water = weather.water_at(x, y) if weather.enabled else 0.0
        return 1.0 + grip_change(rubber, loose, water) - loss

    def wash(self, weather, seconds):
        """Apply the moving rain front only where it actually falls."""
        if not weather.enabled or not weather.rain or seconds <= 0:
            return
        if self._rain is None:
            i, j = np.nonzero(np.asarray(self._road))
            x, y = (j + 0.5) / self.scale, (i + 0.5) / self.scale
            self._rain = (
                (i, j),
                (x * weather.dx + y * weather.dy - weather.mid) * weather.sweep,
            )
        indices, lag = self._rain
        forecast = weather.forecast
        rain = np.interp(weather.elapsed - lag, forecast.times, forecast.levels)
        # Loose fragments move fastest. Heavy braking marks persist longer.
        exposure = (rain * (seconds * forecast.rate)).astype("f4")
        rates = np.array((0.012, 0.038, 0.007), dtype="f4")
        self.grid[indices] *= np.exp(-exposure[:, None] * rates)
        self._image = self._profile = None

    def _stamp(self, x, y, bonded, loose, marks):
        """Share each deposit between nearby cell centres to avoid dotted tracks."""
        x, y = x * self.scale - 0.5, y * self.scale - 0.5
        j, i = math.floor(x), math.floor(y)
        a, b = x - j, y - i
        g = self._data
        for row, v in ((i, 1 - b), (i + 1, b)):
            if row < 0 or row >= self.ny:
                continue
            for col, u in ((j, 1 - a), (j + 1, a)):
                if col < 0 or col >= self.nx or not self._road[row, col]:
                    continue
                f = u * v
                if loose:
                    g[row, col, 1] += f * loose * (1 - g[row, col, 1])
                else:
                    g[row, col, 0] += f * bonded * (1 - g[row, col, 0])
                    if marks:
                        g[row, col, 2] += f * marks * (1 - g[row, col, 2])

    def pass_car(self, car, compound, weather, dt):
        """Stamp the four tyre paths after the whole field has sampled grip."""
        distance = min(3.0, math.hypot(car.vx, car.vy) * dt)
        if distance < 0.01 or not car._contacts:
            return
        c, s = math.cos(car.heading), math.sin(car.heading)
        rate = distance * self.scale * (0.75, 1.0, 1.26, 0.60)[compound]
        pickup = list(car.pickup)
        for k, contact in enumerate(car._contacts):
            side = 1 if k % 2 else -1
            along = car.FRONT if k < 2 else -car.REAR
            across = side * car.HALF_TRACK
            x = car.x + c * along - s * across
            y = car.y + s * along + c * across
            if self.track.surface_at(x, y, car.road_height) != ROAD:
                continue
            i, j = int(y * self.scale), int(x * self.scale)
            loose = self._data[i, j, 1]
            # Each wheel sheds pickup by rolling on clean road. Traffic also
            # sweeps the loose layer away from a newly established line.
            pickup[k] += distance * (
                0.083 * loose * (1 - pickup[k]) - 0.018 * pickup[k]
            )
            if loose:
                self._data[i, j, 1] *= 1 - 0.21 * distance * self.scale
            wet = weather.water_at(x, y) if weather.enabled else 0.0
            amount = rate * max(0.0, 1 - 3 * wet)
            if not amount:
                continue
            lateral, longitudinal, brake = contact[2:5]
            work = min(1.5, abs(lateral) + 0.55 * abs(longitudinal))
            mark = min(0.8, amount * brake * max(0.0, -longitudinal - 0.32) * 0.75)
            self._stamp(x, y, amount * (0.012 + 0.013 * work), 0, mark)
            # Fragments are cast beyond the tyre paths. Wider scatter from
            # the rear axle keeps two narrow, clean wheel tracks in the middle.
            scatter = side * (2.25 if k < 2 else 3.30)
            self._stamp(
                x - s * scatter, y + c * scatter, 0, amount * (0.005 + 0.022 * work), 0
            )
        car.pickup = tuple(pickup)
        self._image = self._profile = None
