"""Run controlled stops and a six-car race with the production physics."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce.brakes import Brakes
from downforce.grand_prix import GrandPrix
from downforce.neural import DT
from downforce.practice import Practice
from downforce.track import Track
from downforce.vehicle import Car


class Straight:
    """Level, uninterrupted tarmac. No rolling start or gear change variation."""

    @staticmethod
    def surface_at(x, y):
        return 1


def stop(start, mass=600, speed=40.0, pedal=0.65, material="Iron"):
    car = Car(0, 0, 0)
    car.MASS = mass
    car.vx = speed
    car.gear = 0
    brakes = car.brakes = Brakes(material)
    brakes.temperature[:] = [start] * 4
    brakes.refresh()
    track = Straight()
    for _ in range(3600):
        car.step(DT, 0.0, pedal, 0.0, track)
        if car.speed == 0:
            return car
    raise AssertionError("Failed to stop on the test straight")


def cool(speed, rain):
    brakes = Brakes()
    brakes.temperature[0] = 500.0
    for _ in range(1200):
        brakes.step(DT, speed=speed, water=rain)
    return brakes.temperature[0]


def benchmark():
    lines = [
        "DOWNFORCE v0.14.23    /    BRAKES",
        "",
        "144 km/h to rest, 600 kg, 65% pedal, neutral, dry tarmac, 20 C air",
        "Controlled initial temperatures. Standalone stops have failures disabled.",
        "Iron discs        Start      Distance    Final FL     Final RL",
    ]
    distances = []
    for state, start in (("Cold", 20), ("Warm", 160), ("Overheated", 600)):
        car = stop(start)
        fl, _, rl, _ = car.brakes.temperature
        distances.append(car.x)
        lines.append(
            f"{state:15} {start:5} C   {car.x:8.2f} m  {fl:7.1f} C   {rl:7.1f} C"
        )
    cold, warm, faded = distances
    assert warm < cold < faded and faded > 1.25 * warm
    static, dry, wet = cool(0, 0), cool(35, 0), cool(35, 1)
    assert wet < dry < static < 500
    lines.extend(
        (
            "",
            "Iron disc cooled from 500 C for ten seconds",
            f"Stationary {static:.1f} C    126 km/h dry {dry:.1f} C    126 km/h wet {wet:.1f} C",
            "",
            "Goldstone    /    Three dry laps    /    1967 grid    /    Normal reliability",
            "No artificial heat or damage in the Grand Prix.",
            "Car  Peak disc   Final rim     Pad wear   Disc wear   Result",
        )
    )
    practice = Practice(Track(ROOT / "circuits/Goldstone.png"))
    practice.run()
    gp = GrandPrix(practice, 3, 1967)
    peaks = [0.0] * 6
    while not gp.race.done and gp.steps < 36000:
        gp.step()
        for i, car in enumerate(gp.cars):
            peaks[i] = max(peaks[i], *car.brakes.temperature)
    for i, car in enumerate(gp.cars):
        b = car.brakes
        result = gp.reasons[i] or f"P{gp.race.order.index(i) + 1}"
        lines.append(
            f"{7 + i:02}   {peaks[i]:7.1f} C  {max(b.rim):8.1f} C    "
            f"{max(b.pad_wear):7.2%}     {max(b.disc_wear):7.2%}    {result}"
        )
        assert min(b.disc_wear) > 0 and min(b.pad_wear) > 0 and not b.failed
    assert gp.race.done and all(t is not None for t in gp.race.finish)
    lines += ["", f"All six cars finished. Contacts {gp.contacts}.", "PASS"]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    result = benchmark()
    folder = ROOT / "output/qa/brakes"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "Brakes.txt").write_text(result, "utf8")
    print(result, end="")
