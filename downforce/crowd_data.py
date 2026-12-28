"""Camera-relative audience readings. All distances are in circuit metres."""

from dataclasses import dataclass, field
from math import cos, hypot, sin, sqrt

from .acoustics import Listener
from .spectator_events import overtakes
from .wheel_data import wind_at


@dataclass(frozen=True, slots=True)
class CrowdState:
    """Levels are fractions, pan runs from left (-1) to right (+1).

    Event and key together identify a single reaction. A continuous reading
    can cross the worker pipe many times between two race frames.
    """

    crowd: float = 0.0
    pan: float = 0.0
    excitement: float = 0.0
    wind: float = 0.0
    rain: float = 0.0
    event: str = ""
    key: float = 0.0
    occupancy: float = 1.0


def stand_positions(view):
    """Use the seats actually placed by the renderer, including on imports."""
    camera = view.cam
    if not view.classic and view.render3d is not None:
        positions = getattr(view.render3d, "grandstands", ())
        if positions:
            return positions
    positions = getattr(camera, "grandstands", ())
    if positions:
        return positions
    # Tight layouts and custom scenery need not have room for bleachers.
    # Put spectators at the start fence rather than around every corner.
    gates = getattr(view.track, "gates", ())
    if not isinstance(gates, (tuple, list)) or not gates:
        return ()
    x, y = gates[0].center
    dx, dy = gates[0].forward
    return ((x + 25 * dy, y - 25 * dx),)


def _seating(stands, x, y, angle):
    """Add energies of nearby sections and project their centroid in stereo."""
    ca, sa = cos(angle), sin(angle)
    total = side = 0.0
    for sx, sy in stands:
        dx, dy = sx - x, sy - y
        squared = dx * dx + dy * dy
        if squared >= 150**2:
            continue
        # An extended bank of seats has a broad near field. Fade to silence
        # on remote straights, with no sudden handover between adjacent banks.
        weight = (1 - squared / 150**2) ** 4 / (1 + squared / 35**2)
        total += weight
        side += weight * (dx * ca - dy * sa) / sqrt(14**2 + squared)
    return min(1.0, sqrt(total)), 0.92 * side / total if total else 0.0


@dataclass(slots=True)
class _Reactions:
    """Short history owned by the viewing session, never by a saved race."""

    source: int
    time: float
    countdown: int
    winner: int | None
    leads: dict = field(default_factory=dict)
    station: tuple | None = None
    close: set = field(default_factory=set)
    last: dict = field(default_factory=dict)

    def overtake(self, race, cars, near):
        self.leads, passes = overtakes(race, cars, near, self.leads)
        return bool(passes)

    def update(self, session, race, cars, near, station, now):
        countdown = session.countdown if race else 0
        winner = getattr(race, "winner", None)
        started = self.countdown and not countdown
        finished = self.winner is None and winner is not None
        self.countdown, self.winner, self.time = countdown, winner, now
        passed = race and not countdown and self.overtake(race, cars, near)
        # A camera cut to a car already alongside is not an arrival.
        close = {i for i, d in near.items() if d < 29 and cars[i].speed > 18}
        flyby = station is not None and self.station == station and close - self.close
        self.close, self.station = close, station
        crash = any(
            hit.kind != "debris" and hit.speed >= 3
            for i in near
            for hit in cars[i].strikes
        )
        for event, trigger, interval in (
            ("finish", finished, 0),
            ("start", started, 0),
            ("crash", crash, 1.2),
            ("pass", passed, 1.6),
            ("flyby", flyby, 1.0),
        ):
            if trigger and now - self.last.get(event, -10) >= interval:
                self.last[event] = now
                return event
        return ""


def _sample(view, session, listener, cars, focus, active, rain, occupancy):
    car = cars[focus]
    angle = (
        0.0
        if getattr(view, "overview", False) or getattr(view.cam, "overview", False)
        else view.cam.angle
    )
    station = listener.station if listener.mode == "trackside" else None
    x, y = car.x, car.y
    if station is not None:
        x, y, _ = station
        if listener.bearing is not None:
            angle = listener.bearing
    crowd, pan = _seating(stand_positions(view), x, y, angle)

    race = getattr(session, "race", None)
    clock = race or session
    now = getattr(clock, "elapsed", 0.0)
    weather = getattr(session, "weather", None)
    if weather:
        wind = min(1.0, hypot(*wind_at(session, weather, x, y, rain)) / 14)
    else:
        wind = 0.22 + 0.08 * sin(0.73 * now - 0.012 * x)

    near = {}
    peak = activity = 0.0
    for i in active:
        c = cars[i]
        distance = hypot(c.x - x, c.y - y)
        if distance >= 95:
            continue
        near[i] = distance
        energy = min(1.0, abs(c.speed) / 40) * (1 - (distance / 95) ** 2) ** 2
        peak = max(peak, energy)
        activity += energy
    excitement = min(1.0, 0.47 * peak + 0.24 * activity)
    history = getattr(view, "_crowd", None)
    if not history or history.source != id(clock) or not 0 <= now - history.time <= 2:
        # A new race, checkpoint restore or long suspension starts in place.
        history = view._crowd = _Reactions(
            id(clock),
            now,
            getattr(session, "countdown", 0),
            getattr(race, "winner", None),
        )
    event = history.update(session, race, cars, near, station, now)
    return CrowdState(
        crowd, pan, excitement, wind, rain, event, now if event else 0.0, occupancy
    )


def track_crowd(desk, session, listener, rain=0.0):
    """Race and timed-session views share the engine mixer's microphone."""
    if not hasattr(session, "race"):
        active = session.active
        occupancy = 0.76 if getattr(session, "qualifying", False) else 0.42
    else:
        active = (i for i in session.race.active if not session.pits.visits[i])
        occupancy = 1.0
    return _sample(
        desk, session, listener, session.cars, desk.focus, active, rain, occupancy
    )


def driving_crowd(session, listener=None):
    """Smaller audience for solo testing than for a head-to-head race."""
    listener = listener or Listener.from_view(session)
    if hasattr(session.race, "progress"):
        cars = session.race.cars
        return _sample(session, session, listener, cars, session.focus, session.race.active, 0.0, 1.0)
    cars = (session.car, session.rival) if session.rival else (session.car,)
    occupancy = 0.9 if session.race else 0.16
    return _sample(
        session, session, listener, cars, 0, range(len(cars)), 0.0, occupancy
    )
