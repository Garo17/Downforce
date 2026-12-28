"""Compare brake settings at fixed pedal travel, on a coast and in a dry GP."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from downforce.brake_setup import BrakeSetup
from downforce.brakes import Brakes
from downforce.grand_prix import GrandPrix
from downforce.neural import DT
from downforce.practice import Practice
from downforce.track import Track
from downforce.vehicle import Car
from tools.benchmark_brakes import Straight

ROOT = Path(__file__).resolve().parents[1]


def rig(setup, speed=40.0, temperature=100.0):
    car = Car(0, 0, 0)
    car.vx, car.gear = speed, 0
    car.brakes = Brakes(setup=setup)
    car.brakes.temperature[:] = [temperature] * 4
    car.brakes.refresh()
    return car


def stop(setup, pedal):
    car = rig(setup)
    track = Straight()
    lock = [0.0, 0.0]
    for _ in range(round(30 / DT)):
        car.step(DT, 0, pedal, 0, track)
        for axle, wheel in enumerate(car.wheels[::2]):
            if wheel.speed > 10 and wheel.longitudinal < -1:
                lock[axle] += DT
        if car.speed == 0:
            return car, lock
    raise AssertionError(f"Failed to stop with {setup}")


def coast(front, rear):
    car = rig(BrakeSetup(front=front, rear=rear), 60, 500)
    track = Straight()
    for _ in range(round(10 / DT)):
        car.step(DT, 0, 0, 0, track)
    return car


def race(lines):
    practice = Practice(Track(ROOT / "circuits/Goldstone.png"))
    practice.run()
    team = BrakeSetup(72, 70, 1, 5), BrakeSetup(48, 120, 5, 1)
    gp = GrandPrix(practice, 3, 1967, brake_setup=team)
    peaks = [[0.0, 0.0] for _ in gp.cars]
    while not gp.race.done and gp.steps < 36000:
        gp.step()
        for car, peak in zip(gp.cars, peaks, strict=True):
            fl, fr, rl, rr = car.brakes.temperature
            peak[0] = max(peak[0], fl, fr)
            peak[1] = max(peak[1], rl, rr)
    assert gp.race.done and all(t is not None for t in gp.race.finish)
    assert tuple(car.brakes.setup for car in gp.cars) == team + (BrakeSetup(),) * 4
    lines.extend(
        (
            "",
            "Goldstone    /    Three dry laps    /    Normal reliability    /    Seed 1967",
            "Car   Bias    bar   Ducts   Peak F/R (C)   Worst pad   Finish (s)   Place",
        )
    )
    for i, car in enumerate(gp.cars):
        b = car.brakes
        s = b.setup
        assert min(b.pad_wear) > 0 and min(b.disc_wear) > 0 and not b.failed
        lines.append(
            f"{i + 7:02}    {s.bias:3}%   {s.pressure:4}    {s.front}/{s.rear}    "
            f"{peaks[i][0]:5.1f}/{peaks[i][1]:5.1f}     {max(b.pad_wear):7.2%}   "
            f"{gp.race.finish[i]:10.3f}      P{gp.race.order.index(i) + 1}"
        )
    recoveries = sum(driver.recoveries for driver in gp.pack.drivers)
    lines.extend(
        ("", f"All six cars finished. Contacts {gp.contacts}. Recoveries {recoveries}.")
    )


def benchmark():
    lines = [
        "DOWNFORCE v0.14.24    /    BRAKE SETUP    /    120 Hz",
        "",
        "144 km/h to rest, 600 kg, neutral, dry asphalt, ducts 3/3, air 20 C.",
        "Iron discs start at 100 C. Front/rear readings use the two left wheels.",
        "Lock time counts braking demand above tyre grip at speeds over 36 km/h.",
        "",
        "Pedal  Bias   bar   Distance   Final F/R (C)     Pad wear F/R    Lock F/R (s)",
    ]
    settings = (
        BrakeSetup(bias=48),
        BrakeSetup(),
        BrakeSetup(bias=72),
        BrakeSetup(pressure=70),
        BrakeSetup(pressure=120),
    )
    for pedal in (0.45, 0.75):
        stops = [stop(s, pedal) for s in settings]
        for car, (front, rear) in stops:
            b = car.brakes
            lines.append(
                f"{pedal:5.0%}  {b.setup.bias:3}%  {b.setup.pressure:4}   {car.x:6.2f} m   "
                f"{b.temperature[0]:5.1f}/{b.temperature[2]:5.1f}    "
                f"{b.pad_wear[0]:5.2%}/{b.pad_wear[2]:5.2%}    {front:5.2f}/{rear:4.2f}"
            )
        (back, rl), (stock, sl), (nose, fl), (low, ll), (high, hl) = stops
        assert high.x < stock.x < low.x
        if pedal == 0.45:
            assert abs(back.x - nose.x) < 0.001
            assert (
                back.brakes.temperature[0]
                < stock.brakes.temperature[0]
                < nose.brakes.temperature[0]
            )
            assert (
                back.brakes.pad_wear[2]
                > stock.brakes.pad_wear[2]
                > nose.brakes.pad_wear[2]
            )
        else:
            assert fl[0] > sl[0] > rl[0] and rl[1] > sl[1] == fl[1]
            assert sum(hl) > sum(sl) > sum(ll)
    lines.extend(
        (
            "",
            "Ten seconds coasting from 216 km/h, neutral, discs start at 500 C.",
            "Ducts F/R    Final F/R (C)    Speed (km/h)",
        )
    )
    coasts = [coast(f, r) for f, r in ((1, 1), (5, 1), (3, 3), (1, 5), (5, 5))]
    for car in coasts:
        b = car.brakes
        lines.append(
            f"   {b.setup.front}/{b.setup.rear}      {b.temperature[0]:5.1f}/{b.temperature[2]:5.1f}"
            f"         {3.6 * car.speed:6.2f}"
        )
    small, front, stock, rear, large = coasts
    assert small.speed > front.speed == stock.speed == rear.speed > large.speed
    assert (
        front.brakes.temperature[0]
        < stock.brakes.temperature[0]
        < rear.brakes.temperature[0]
    )
    assert (
        front.brakes.temperature[2]
        > stock.brakes.temperature[2]
        > rear.brakes.temperature[2]
    )
    race(lines)
    return "\n".join([*lines, "PASS", ""])


if __name__ == "__main__":
    result = benchmark()
    folder = ROOT / "output/qa/bias"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "Setup.txt").write_text(result, "utf8")
    print(result, end="")
