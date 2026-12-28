"""Headless CPU comparison of the trained driver and its demonstration policy."""

import math
import os
import shutil
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ["OPENBLAS_NUM_THREADS"] = "1"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce.neural import DT, Driver, Road, weights
from downforce.track import ROAD, LapTimer, Track
from downforce.vehicle import Car
from tools import make_circuits
from tools.train_rival import reference

OUTPUT = ROOT / "output" / "qa" / "benchmark"
LAPS = 3


def held_out():
    """Generate a new layout without touching the game's circuits directory."""
    knots = [
        (220, 90),
        (485, 90),
        (780, 90),
        (977, 112),
        (1065, 206),
        (1030, 316),
        (896, 324),
        (785, 369),
        (800, 466),
        (934, 521),
        (893, 614),
        (620, 630),
        (484, 528),
        (400, 382),
        (305, 402),
        (230, 553),
        (110, 528),
        (83, 365),
        (142, 262),
        (104, 153),
    ]
    with TemporaryDirectory() as tmp, patch.object(make_circuits, "TRACKS", Path(tmp)):
        make_circuits.build("Sandwort", (1150, 720), knots, 16, 21)
        path = OUTPUT / "Sandwort.png"
        shutil.copyfile(Path(tmp) / path.name, path)
    return path


def on_road(track, car):
    c, s = math.cos(car.heading), math.sin(car.heading)
    for u in (car.FRONT, -car.REAR):
        for v in (car.HALF_TRACK, -car.HALF_TRACK):
            if track.surface_at(car.x + c * u - s * v, car.y + s * u + c * v) != ROAD:
                return False
    return True


class Contacts:
    """Debounce rapid contact on/off transitions while pushing against a wall."""

    def __init__(self):
        self.hits = self.ticks = 0
        self.previous = -math.inf

    def record(self, tick, car):
        if car.contact:
            self.hits += int((tick - self.previous) * DT > 0.25)
            self.previous = tick
            self.ticks += 1

    def __str__(self):
        return f"wall contacts {self.hits} ({self.ticks * DT:.3f}s)"


def solo(road, driver):
    track = road.track
    car, timer = Car(*track.spawn), LapTimer(track)
    times = []
    contacts = Contacts()
    invalid = off = clean = 0
    peak = 0.0
    spoiled = False
    start = time.perf_counter()
    timeout = 2 * LAPS * track.length / 10
    for tick in range(1, math.ceil(timeout / DT) + 1):
        xy = car.x, car.y
        retries = driver.recoveries
        car.step(DT, *driver.controls(car), track)
        event = timer.step(xy, (car.x, car.y), DT)
        contacts.record(tick, car)
        invalid += int(event == "invalid")
        peak = max(peak, car.speed)
        excursion = not on_road(track, car)
        off += int(excursion)
        incident = car.contact or excursion or driver.recoveries != retries
        spoiled = spoiled or incident
        if event in ("best", "lap"):
            clean += int(not spoiled)
            times.append(timer.last)
            if len(times) == LAPS:
                break
        if event in ("start", "best", "lap", "invalid"):
            spoiled = incident
    elapsed = time.perf_counter() - start
    sim = tick * DT
    recorded = " / ".join(f"{t:.3f}" for t in times) or "none"
    result = (
        f"laps (s) {recorded} | valid {len(times)}/{LAPS}, clean {clean}/{LAPS}, "
        f"invalid {invalid}, {contacts}, off-road {off * DT:.3f}s, "
        f"recoveries {driver.recoveries}, peak {peak * 3.6:.1f} km/h\n"
        f"    {sim:.3f}s simulated in {elapsed:.3f}s elapsed, "
        f"{sim / elapsed:.1f}x real time, {tick / elapsed:,.0f} physics ticks/s"
    )
    return result, clean == LAPS and not (
        invalid or contacts.hits or driver.recoveries or off
    )


def recovery(road, driver):
    track = road.track
    gate = track.gates[0]
    dx, dy = gate.forward
    # Face the right wall perpendicularly. Locate the last clear position
    # in 5 cm steps. The driver's own throttle must cause the initial hit.
    car = Car(*gate.center, math.atan2(dy, dx) + math.pi / 2)
    for _ in range(math.ceil(math.hypot(track.width, track.height) / 0.05)):
        old = car.x, car.y
        car.x -= dy * 0.05
        car.y += dx * 0.05
        if not car.clear_of_barriers(track):
            car.x, car.y = old
            break
    contacts = Contacts()
    streak = 0
    for tick in range(1, round(30 / DT) + 1):
        car.step(DT, *driver.controls(car), track)
        contacts.record(tick, car)
        recovered = not car.contact and car.speed >= 10 and on_road(track, car)
        if recovered:
            tx, ty = road.tangent[road.nearest(car, driver.index)]
            recovered = tx * car.vx + ty * car.vy >= 10
        streak = streak + 1 if contacts.hits and recovered else 0
        if streak * DT >= 1:
            break
    passed = streak * DT >= 1
    outcome = f"recovered in {tick * DT:.3f}s" if passed else "FAIL after 30s"
    return (
        f"{outcome}, {contacts}, reverse attempts {driver.recoveries}",
        passed,
    )


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    bundled = [ROOT / "circuits" / f"{name}.png" for name in ("Goldstone", "Mizuki")]
    weights()  # Exclude model initialisation from the timed loop.
    lines = []

    def log(line):
        lines.append(line)
        print(line, flush=True)

    log("DOWNFORCE | Solo rival benchmark | CPU, Grand Prix pace, 120 Hz")
    log("Goldstone and Mizuki supplied demonstrations. Sandwort is a held-out layout.")
    log(
        "Both use the same route planner, gearbox and recovery logic. No traffic or rendering."
    )
    log(
        "Clean = valid, no wall contact or recovery, all tyre centres on road for the lap."
    )
    log(
        "Wall contact episodes require a 250 ms gap. Seconds report actual contact ticks."
    )
    log(
        "Throughput includes controls, physics, lap timing and checks, excluding loading."
    )
    log("Recovery = start facing the right wall, make contact, then sustain four tyres")
    log("on road and at least 10 m/s forward progress for 1 second, within 30 seconds.")
    ok = True
    for path in bundled + [held_out()]:
        track = Track(path)
        road = Road(track)
        log(
            f"\n{path.stem} | {track.length:.1f} m | {len(track.gates)} gates including finish"
        )
        for title, args in (("Trained", ()), ("Reference", (reference,))):
            result, passed = solo(road, Driver(road, 1.0, *args))
            log(f"  {title} | {result}")
            outcome, escaped = recovery(road, Driver(road, 1.0, *args))
            log(f"    Wall challenge | {outcome}")
            ok = ok and passed and escaped
    log(
        "\n"
        + ("PASS" if ok else "FAIL")
        + " | Three clean laps and wall recovery per policy and circuit."
    )
    (OUTPUT / "benchmark.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
