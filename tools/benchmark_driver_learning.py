"""Compare conventional, imitation and race-prepared drivers on a held-out circuit."""

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce.neural import Driver, predict
from downforce.practice import Practice
from downforce.track import Track
from tools.benchmark_rival import recovery, solo
from tools.train_rival import reference


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--track", default=ROOT / "circuits" / "Sandwort.png", type=Path)
    practice = Practice(Track(parser.parse_args().track))
    start = time.perf_counter()
    practice.run()
    elapsed = time.perf_counter() - start
    if practice.error or practice.route_policy is None:
        raise RuntimeError(practice.error or "Circuit practice did not finish.")

    road, route = practice.road, practice.route_policy
    print(f"{road.track.path.stem} | {road.track.length:.1f} m | fixed 120 Hz")
    print(f"Background practice {elapsed:.3f} s, including {practice.training_seconds:.3f} s learning")
    print(f"Learned circuit actions | clear {route.clear}, traffic {route.traffic}")
    print("Both baselines and the learned driver use the same car physics and lap gates.")
    for title, policy, prepared in (
        ("Conventional reference", reference, None),
        ("Shared imitation policy", predict, None),
        ("Race-prepared policy", predict, route),
    ):
        driver = Driver(road, policy=policy)
        driver.attach_learning(None, route_policy=prepared)
        result, _ = solo(road, driver)
        print(f"{title} | {result}")
        driver = Driver(road, policy=policy)
        driver.attach_learning(None, route_policy=prepared)
        outcome, _ = recovery(road, driver)
        print(f"    Wall challenge | {outcome}")


if __name__ == "__main__":
    main()
