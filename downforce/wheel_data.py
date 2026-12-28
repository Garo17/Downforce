"""Read-only contact, weather and component measurements for the sound mixer."""

from dataclasses import dataclass
from math import cos, sin

from .contact_data import footprints
from .damage import FLAT_LIMIT
from .stint import WET


@dataclass(frozen=True, slots=True)
class Wheel:
    """One contact patch, before sharing out the available grip.

    Speed is signed along the steered wheel in m/s. Lateral and longitudinal
    demand are signed fractions of grip, so they can exceed one. Strike
    accumulates absolute bump-height changes between audio samples.
    """

    speed: float = 0.0
    load: float = 1500.0  # N
    lateral: float = 0.0
    longitudinal: float = 0.0
    brake: float = 0.0
    bump: float = 0.0  # metres
    grass: bool = False
    flat: bool = False
    strike: float = 0.0  # metres


@dataclass(frozen=True, slots=True)
class BrakeReading:
    """A mixer snapshot in FL, FR, RL, RR order. Temperatures are in °C."""

    material: str
    temperature: tuple[float, ...]
    rim: tuple[float, ...]
    disc_wear: tuple[float, ...]
    pad_wear: tuple[float, ...]
    crack: tuple[float, ...]
    fade: tuple[float, ...]

    @classmethod
    def capture(cls, car):
        brakes = getattr(car, "brakes", None)
        if brakes is None:
            return None
        return cls(
            brakes.material,
            tuple(brakes.temperature),
            tuple(brakes.rim),
            tuple(brakes.disc_wear),
            tuple(brakes.pad_wear),
            tuple(brakes.crack),
            tuple(brakes.fade),
        )


@dataclass(frozen=True, slots=True)
class Condition:
    """Track water, fitted rubber, damage and world-space wind velocity."""

    water: float = 0.0
    wet: bool = False
    wear: float = 0.0
    brakes: float = 0.0  # shared fault beyond any localised pad or disc damage
    front: float = 0.0
    rear: float = 0.0
    set_id: int = 0
    aquaplaning: bool = False
    clutch: float = 0.0
    wind_x: float = 0.0  # m/s, positive towards the right of the map
    wind_y: float = 0.0  # m/s, positive towards the bottom
    wake: float = 0.0  # scripted turbulence for the Sound Lab, 0..1
    rain: float = 0.0  # local rainfall at this car
    patches: tuple = ()  # water at FL, FR, RL, RR or empty without a weather grid
    plume: float = 0.0  # scripted spray in the Sound Lab, 0..1
    plume_side: float = 0.0  # -1 left to +1 right
    temperature: float = 85.0  # engine coolant, degrees C
    flat_run: float | None = None  # fraction of the GP distance limit on a flat
    tyre_test: str = ""  # isolated Sound Lab playback
    spots: tuple[float, ...] = ()  # FL, FR, RL, RR. Empty for cars without a fitted set.
    rotors: BrakeReading | None = None


def driving_conditions(cars):
    """Solo and head-to-head driving have no stint or GP damage sheet."""
    return {car: Condition(rotors=BrakeReading.capture(car)) for car in cars}


def wind_at(session, weather, x, y, rain):
    """Estimate gusts along the weather front for audio only.

    Nearby cars share the front and its slow gusts. Local rain increases
    their strength. Dry sessions do not tick the weather grid, so use the
    race or timed-session clock there. Sampling never advances an RNG.
    """
    bearing = getattr(getattr(weather, "forecast", None), "bearing", None)
    if not isinstance(bearing, (int, float)):
        return 0.0, 0.0
    t = getattr(weather, "elapsed", 0.0)
    if not getattr(weather, "enabled", False):
        t = getattr(getattr(session, "race", session), "elapsed", t)
    dx, dy = cos(bearing), sin(bearing)
    along = x * dx + y * dy
    gust = 1 + 0.21 * sin(0.73 * t - 0.012 * along) + 0.12 * sin(1.97 * t + bearing)
    speed = (3.2 + 7.8 * rain) * gust
    return speed * dx, speed * dy


def _patches(car, water_at):
    """Read the four tyre centres even if the car straddles a dry cell."""
    return tuple(water_at(x, y) for x, y in footprints(car))


def rain_at_listener(weather, listener, local_rain):
    """Trackside rain stays at the microphone while the camera pans."""
    if listener.mode == "trackside" and listener.station is not None:
        x, y, _ = listener.station
        return weather.rain_at(x, y)
    return local_rain


def conditions(session, running):
    """Map each audible car to its current stint and any race-only damage."""
    weather = getattr(session, "weather", None)
    water_at = getattr(weather, "water_at", None)
    rain_at = getattr(weather, "rain_at", None)
    sample_patches = water_at and getattr(weather, "enabled", False)
    stints = getattr(session, "stints", None)
    health = getattr(session, "health", None)
    temperatures = getattr(session, "temperature", None)
    history = getattr(getattr(session, "pits", None), "history", None)
    result = {}
    for i in running:
        car = session.cars[i]
        rain = rain_at(car.x, car.y) if rain_at else 0.0
        wind_x, wind_y = wind_at(session, weather, car.x, car.y, rain)
        stint = stints[i] if stints else None
        damage = health[i].damage if health else {}
        rotors = BrakeReading.capture(car)
        fault = damage.get("Brakes", 0.0)
        if rotors is not None and fault:
            # The GP already counts the worst wheel in its overall rating.
            # Keep a single crack out of the car-wide failure sound.
            fault = max(0.0, fault - car.brakes.damage)
        result[car] = Condition(
            water=water_at(car.x, car.y) if water_at else 0.0,
            wet=stint is not None and stint.compound == WET,
            wear=stint.wear if stint else 0.0,
            spots=tuple(stint.rubber.spots) if stint else (),
            brakes=fault,
            rotors=rotors,
            front=damage.get("Front", 0.0),
            rear=damage.get("Rear", 0.0),
            # Fuel and repair-only stops keep any flat spots on the fitted set.
            set_id=sum(r.compound is not None for r in history[i]) if history else 0,
            aquaplaning=stint.aquaplaning if stint else False,
            clutch=damage.get("Clutch", 0.0),
            temperature=temperatures[i] if temperatures is not None else 85.0,
            flat_run=health[i].flat_distance / FLAT_LIMIT if health and health[i].puncture else None,
            wind_x=wind_x,
            wind_y=wind_y,
            rain=rain,
            patches=_patches(car, water_at) if sample_patches else (),
        )
    return result
