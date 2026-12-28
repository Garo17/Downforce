"""Place each running engine relative to the active camera, in track metres."""

from dataclasses import dataclass
from math import cos, hypot, sin, sqrt

_SOUND_SPEED = 343.0  # m/s


@dataclass(frozen=True, slots=True)
class Listener:
    mode: str = "broadcast"
    station: tuple[float, float, float] | None = None  # x, y, height above the car
    bearing: float | None = None
    world_z: float | None = None  # absolute mic altitude for shots away from the focus car
    alongside: bool = False

    @classmethod
    def from_view(cls, session):
        """Use the camera on screen. A map or a GPU fallback follows the selected car."""
        cam = session.cam
        if (
            session.classic
            or session.render3d is None
            or cam.overview
            or getattr(session, "overview", False)
        ):
            return cls()
        if (
            session.view_mode == 4 or getattr(cam, "incident", None) is not None
            or getattr(cam, "control_feed", False) is True or getattr(cam, "grid_time", None) is not None
            or getattr(cam, "wall_number", None) is not None
            or getattr(cam, "media", None) is not None
        ):
            return getattr(cam, "tv_mic", cls())
        if session.view_mode == 5:
            return cls(alongside=getattr(cam, "alongside", False))
        return cls({1: "chase", 3: "cockpit"}.get(session.view_mode, "broadcast"))


def listen(car, source, angle=0.0, listener=None):
    """Return left gain, right gain and observed / emitted frequency for one car.

    A fixed trackside microphone faces the rail even as the lens pans, so the
    selected car can cross the stereo field. Other views ride with the car.
    """
    if listener and listener.mode == "trackside" and listener.station is not None:
        x, y, dz = listener.station
        dx, dy = source.x - x, source.y - y
        distance = hypot(dx, dy, dz)
        observer = 0.0
        if listener.bearing is not None:
            angle = listener.bearing
        # Inverse distance with a soft near field and a fade beyond the stand.
        level = max(0, 1 - (distance / 140) ** 2) ** 2 / hypot(1, distance / 15)
    else:
        if source is car:
            return 1.0, 1.0, 1.0
        dx, dy = source.x - car.x, source.y - car.y
        distance = hypot(dx, dy)
        observer = (dx * car.vx + dy * car.vy) / max(2.0, distance)
        level = 0.72 * max(0, 1 - distance / 80) / (1 + (distance / 14) ** 2)

    radius = max(2.0, distance)
    pan = 0.9 * (dx * cos(angle) - dy * sin(angle)) / radius
    # Resolve both velocities along the line of sight. Two cars travelling
    # together retain their engine notes, regardless of their ground speed.
    radial = (dx * source.vx + dy * source.vy) / radius
    ratio = (_SOUND_SPEED + observer) / max(1.0, _SOUND_SPEED + radial)
    return level * sqrt(1 - pan), level * sqrt(1 + pan), min(1.5, max(0.67, ratio))
