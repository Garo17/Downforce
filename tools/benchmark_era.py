"""Compare period engine grids on the same three-lap dry Goldstone race."""

import argparse
import os
import sys
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ["OPENBLAS_NUM_THREADS"] = "1"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.stint import MIX
from downforce.track import Track
from downforce.turbo_era import EraGrid


def benchmark():
    practice = Practice(Track(ROOT / "circuits" / "Goldstone.png"))
    practice.run()
    if practice.error:
        raise RuntimeError(practice.error)
    lines = [
        "DOWNFORCE | Goldstone | dry | three laps | six neural drivers | seed 1967",
        "Model comparison using the same roster, chassis and grid each year.",
        "Car 07 selects a turbo when legal. All team orders start at Normal pace.",
        "Pressure in gauge bar, fuel in tank units, litres or percent as shown.",
        "",
        "Year  Car  Engine    Turbos  Mixture   Target  Peak   Start      Left       Finish",
    ]
    failures = []
    # Expected values stand apart from the formula being tested. The final
    # 1988 run changes the mixture on each car without changing the grid.
    for year, count, target, litres, mixes in (
        (1977, 4, 1.0, None, [1, 1]),
        (1984, 6, 2.45, 220, [1, 1]),
        (1986, 6, 3.0, 195, [1, 1]),
        (1987, 4, 3.0, 195, [1, 1]),
        (1988, 4, 1.5, 150, [1, 1]),
        (1988, 4, 1.5, 150, [2, 0]),
        (1989, 0, 0.0, None, [1, 1]),
    ):
        grid = EraGrid(year, year < 1989)
        gp = GrandPrix(practice, 3, 1967, mixes=mixes, era=grid)
        actual = sum(c.turbo is not None for c in gp.cars)
        peak = [0.0] * 6
        start = [s.fuel for s in gp.stints]
        for _ in range(120 * 220):
            gp.step()
            for i, c in enumerate(gp.cars):
                if c.turbo:
                    peak[i] = max(peak[i], c.turbo.boost)
            if gp.race.done:
                break
        if actual != count or not gp.race.done:
            failures.append(f"{year} unexpected grid or race timeout")
        for i, car in enumerate(gp.cars):
            tool = car.turbo
            engine = grid.engines[i // 2]
            bar = tool.spec.boost if tool else 0
            if tool and not (0 < peak[i] <= bar <= target and engine.litres == 1.5):
                failures.append(f"{year} car {i + 7:02} unexpected boost or displacement")
            if not tool and (peak[i] or engine.litres != grid.rules.na_litres):
                failures.append(f"{year} car {i + 7:02} invalid atmospheric engine")
            if i >= 2:
                continue
            stint = gp.stints[i]
            tank = stint.allowance
            if bar != target or (tank.litres if tank else None) != litres:
                failures.append(f"{year} car {i + 7:02} incorrect pressure target or tank")
            finish = gp.race.finish[i]
            stamp = f"{finish:.3f} s" if finish else gp.reasons[i] or "Unclassified"
            fuel = tank.label if tank else lambda value: f"{value:.2f} u"
            lines.append(
                f"{year}   {i+7:02}  {engine.litres:.1f} {engine.code:<3}     {actual}/6   "
                f"{MIX[mixes[i]]:9}  {bar:.2f}   {peak[i]:.2f}  "
                f"{fuel(start[i]):10} {fuel(stint.fuel):10} {stamp}"
            )
            if mixes[i] != 2 and not (finish and 0 < stint.fuel < start[i]):
                failures.append(f"{year} car {i + 7:02} did not finish with fuel in reserve")
            if mixes[i] == 2 and gp.reasons[i] != "Out of fuel":
                failures.append("1988 sustained Rich setting did not exhaust the budget")
    lines.append("")
    lines.extend(f"FAIL | {message}" for message in failures)
    if not failures:
        lines.append("PASS | Engine eligibility, pressure, fuel and 1988 mixture comparison.")
    return "\n".join(lines) + "\n", not failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "output" / "qa" / "era")
    folder = parser.parse_args().output
    report, passed = benchmark()
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "Era.txt").write_text(report, encoding="utf-8")
    print(report, end="")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
