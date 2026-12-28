"""Reproducible GP1 tyre failure and recovery tests on a controlled rig."""

import argparse
import os
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    sys.path.insert(0, str(ROOT))

from downforce.grand_prix import GrandPrix
from downforce.neural import DT
from downforce.practice import Practice
from downforce.stint import WET, Stint
from downforce.track import Track
from downforce.vehicle import Car
from downforce.wheel_data import Wheel


class Rig:
    """Flat, dry tarmac with one kilometre per lap."""

    length = 1000

    def grip_at(self, x, y):
        return 1.0

    def surface_at(self, x, y):
        return 1

    def bump_at(self, x, y):
        return 0.0


ROAD = Rig()
DRIVER = SimpleNamespace(gas=0.22)


def brake_test(brake):
    car = Car(50, 50, 0)
    car.vx, car.gear = 48, 4
    s = Stint(1, 8)
    s.apply(car)
    for _ in range(85):
        car.step(DT, 0, brake, 0.70, ROAD)
        s.step(car, ROAD, DRIVER, 1)
    return s


def benchmark():
    lines = [
        "DOWNFORCE | tyre condition | GP1 rig | 120 Hz",
        "All percentages describe simulated severity. Casing fatigue is cumulative damage.",
        "Controlled contacts at 35 m/s on a flat 1 km rig, plus two dynamic brake runs.",
        "",
    ]
    checks = {}
    coasting = Wheel(speed=35)
    sliding = Wheel(speed=35, lateral=1.4)
    car = Car(0, 0, 0)
    car.vx, car.rpm, car._lat_g = 35, 7350, 0.95
    car.wheels = (sliding, coasting, coasting, coasting)
    s = Stint(1, 15, 2)
    for _ in range(720):
        s.step(car, ROAD, DRIVER, 0)
    early = max(s.rubber.grain)
    car.wheels = (coasting,) * 4
    for _ in range(3600):
        s.step(car, ROAD, DRIVER, 2)
    late = max(s.rubber.grain)
    lines.append(
        f"Soft on high pressure. FL sliding for 6 s then warm rolling for 30 s. Grain {early:.2%} -> {late:.2%}"
    )
    checks["Cold slide forms grain and warm rolling clears it"] = (
        early > 0.10 and late < early * 0.5
    )
    mild = brake_test(0.35)
    lock = brake_test(0.75)
    lines.append(
        "Braking while turning right, from 48 m/s in fourth gear for 0.71 s. Flat spots FL / FR / RL / RR"
    )
    for title, test in (("35% pedal", mild), ("75% pedal", lock)):
        lines.append(title + "    " + "  ".join(f"{x:.2%}" for x in test.rubber.spots))
    checks["Braking beyond local grip shaves the inside tyre"] = (
        max(mild.rubber.spots) == 0
        and lock.rubber.spots[1] > 0.15
        and lock.rubber.spots[0] == 0
    )
    prep = Practice(Track(ROOT / "circuits/Goldstone.png"))
    prep.run()
    gp = GrandPrix(prep, 10, 1967)
    car = gp.cars[0]
    s = gp.stints[0]
    s.service(WET, 20, 0)
    car.vx, car.vy, car.rpm, car._lat_g = 35, 0, 7350, 1.35
    car.wheels = (
        coasting,
        coasting,
        Wheel(speed=35, load=2250, lateral=0.70),
        coasting,
    )
    lines.append("")
    lines.append(
        "Wet compound on dry tarmac, low pressure, Push, RL loaded. GP reliability enabled."
    )
    lines.append("Seconds   Laps     Peak C     Blister    Worst wear   RL casing")
    for step in range(1, 120 * 240 + 1):
        s.step(car, ROAD, DRIVER, 2)
        gp.steps = step
        gp.reliability.advance([0])
        if step % 2400 == 0 or car.puncture:
            lines.append(
                f"{step * DT:7.2f} {s.age:7.2f} {max(s.tread.temps):9.1f} {max(s.rubber.blister):11.2%} {s.tread.peak:13.2%} {s.rubber.risk[2]:11.2%}"
            )
        if car.puncture:
            break
    checks["Sustained heat creates persistent blisters"] = max(s.rubber.blister) > 0.25
    checks["The race director punctures the affected tyre"] = (
        car.puncture == "RL" and s.rubber.risk[2] == 1
    )
    original = s.rubber.to_dict()
    s.service(None, 21, 1)
    gp.health[0].service(car, (), False, 4)
    checks["Fuel alone keeps all damage"] = (
        s.rubber.to_dict() == original and car.puncture == "RL"
    )
    s.service(1, 21, 1)
    gp.health[0].service(car, (), True, 4)
    s.apply(car)
    checks["Fresh set clears damage and restores the tyre"] = (
        car.puncture is None
        and s.wear == 0
        and not any(map(any, s.rubber.to_dict().values()))
    )
    lines.append("")
    lines.extend(
        f"{'PASS' if ok else 'FAIL'} | {label}" for label, ok in checks.items()
    )
    return "\n".join(lines) + "\n", all(checks.values())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "output/qa/rubber")
    args = parser.parse_args()
    report, ok = benchmark()
    args.output.mkdir(exist_ok=True, parents=True)
    (args.output / "Rubber.txt").write_text(report, encoding="utf8")
    print(report, end="")
    raise SystemExit(0 if ok else 1)
