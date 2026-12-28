"""Run a six-car Goldstone pressure test with two different cold settings."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    sys.path.insert(0, str(ROOT))

from downforce.damage import CORNERS
from downforce.grand_prix import GrandPrix
from downforce.neural import DT
from downforce.practice import Practice
from downforce.strategy import Stop
from downforce.track import Track


def benchmark():
    practice = Practice(Track(ROOT / "circuits/Goldstone.png"))
    practice.run()
    if practice.error:
        raise RuntimeError(practice.error)
    plans = [[Stop(0, 1, 6)], [Stop(0, 1, 6, (17.5, 18.5, 16.5, 17.5))]]
    gp = GrandPrix(practice, 3, 1967, plans, weather="dry", reliability="normal")
    lines = [
        "DOWNFORCE    /    Goldstone    /    Three laps    /    Dry    /    Soft tyres",
        "07 Standard    08 Custom    |    Gauge PSI at 20 C cold    |    Temperatures in C",
        "Each row records the car at the timing line. Surface is the mean across the tread.",
        "",
        "Lap  Car  Tyre    Cold    Live    Gain    Surface    Carcass     Air",
    ]
    seen = [-1, -1]
    for _ in range(round(300 / DT)):
        for i in (0, 1):
            lap = gp.race.timers[i].laps
            if seen[i] == lap:
                continue
            seen[i] = lap
            stint = gp.stints[i]
            p = stint.pressure
            for k, corner in enumerate(CORNERS):
                surface = sum(stint.tread.temps[3 * k:3 * k + 3]) / 3
                lines.append(
                    f"{lap:3}   {7 + i:02}    {corner}  {p.cold[k]:6.1f}  {p.psi[k]:6.2f}"
                    f"  {p.psi[k] - p.cold[k]:+6.2f}  {surface:9.1f}  {p.carcass[k]:9.1f}  {p.air[k]:6.1f}"
                )
        if gp.race.done:
            break
        gp.step()
    if not gp.race.done or seen != [3, 3] or not all(gp.race.finish):
        raise RuntimeError(f"Incomplete field at Goldstone. Finishes {gp.race.finish}")
    for s in gp.stints:
        p = s.pressure
        if not all(p.psi[k] > p.cold[k] for k in range(4)) or len(set(p.carcass)) != 4:
            raise RuntimeError("Missing individual tyre response")
    lines += ["", "PASS    Six finishers. All 24 tyres have gained pressure and independent thermal readings."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    report = benchmark()
    folder = ROOT / "output/qa/pressure"
    folder.mkdir(exist_ok=True, parents=True)
    (folder / "Pressure.txt").write_text(report, encoding="utf8")
    print(report)
