"""Compare starts under matched conditions using the six-car Grand Prix solver."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce.grand_prix import GrandPrix
from downforce.launch import STYLES, LaunchPlan
from downforce.practice import Practice
from downforce.track import Track


def grid(practice, first, second=None):
    # Keep driver, grid slot, team machinery, weather seed and opposition fixed.
    return GrandPrix(
        practice, 3, 1967, order=range(6), launch_plans=(first, second or LaunchPlan())
    )


def compare(practice, lines):
    lines += [
        "Driver 07 on pole. Six cars at Goldstone, seed 1967, standard five-speed.",
        "0-100 km/h includes reaction. Spin is peak excess wheel demand before 100 km/h.",
        "Style       RPM   Bite   Reaction    2s km/h    0-100 s    Spin   Clutch peak",
    ]
    results = []
    for plan in (
        LaunchPlan(0), LaunchPlan(1), LaunchPlan(2),
        LaunchPlan(0, 4000, 40), LaunchPlan(2, 8250, 70), LaunchPlan(1, 3000, 70),
    ):
        gp = grid(practice, plan)
        car, row = gp.cars[0], gp.launch.rows[0]
        peak = car.clutch.temperature
        while gp.steps < 1440:
            gp.step()
            if gp.steps == 240:
                speed = car.speed * 3.6
            peak = max(peak, car.clutch.temperature)
        assert row.time100 is not None and not row.jump
        results.append(row)
        lines.append(
            f"{STYLES[plan.style]:9}  {plan.rpm:4}    {plan.bite:2}%   {row.reaction*1000:5.0f} ms"
            f"     {speed:6.1f}      {row.time100:5.3f}    {row.spin:5.0%}     {peak:5.1f} C"
            + ("   stalled and restarted" if row.stalled else "")
        )
    safe, normal, attack, soft, firm, fault = results
    assert safe.reaction > normal.reaction > attack.reaction
    assert soft.spin < normal.spin < firm.spin and normal.time100 < soft.time100
    assert fault.bogged and fault.stalled and fault.time100 > normal.time100


def race(practice, lines):
    gp = grid(practice, LaunchPlan(), LaunchPlan(2, 5750, 55))
    while not gp.race.done and gp.steps < 36000:
        gp.step()
    assert gp.race.done and all(f is not None for f in gp.race.finish), gp.reasons
    assert gp.launch.rows[1].jump and gp.launch.rows[1].reaction < 0
    assert gp.race.winner == gp.race.order[0]
    lines += [
        "",
        "Three dry laps. Car 08 anticipates green and is assessed ten seconds.",
        "Car   Lane      Style      Reaction    0-100 s    Penalty    Adjusted s    Place",
    ]
    for i, row in enumerate(gp.launch.rows):
        assert row.time100 is not None
        lines.append(
            f"{7+i:02}    {row.lane:8}  {STYLES[row.plan.style]:8}   {row.reaction*1000:+5.0f} ms"
            f"      {row.time100:5.3f}      {10 if row.jump else 0:+3}s"
            f"       {gp.race.finish[i]:7.3f}       P{gp.race.order.index(i)+1}"
        )
    lines.append(f"All six finished. Contacts {gp.contacts}.")


def benchmark():
    practice = Practice(Track(ROOT / "circuits/Goldstone.png"))
    practice.run()
    lines = ["DOWNFORCE v0.14.27    /    RACE STARTS    /    120 Hz", ""]
    compare(practice, lines)
    race(practice, lines)
    return "\n".join([*lines, "", "PASS", ""])


if __name__ == "__main__":
    result = benchmark()
    report = ROOT / "output/qa/launch/Starts.txt"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(result, encoding="utf8")
    print(result)
