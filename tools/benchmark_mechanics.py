"""Compare back-to-back services at Goldstone using a repeatable race seed."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce import __version__, mechanics
from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.strategy import Stop
from downforce.technology import standard
from downforce.track import Track
from downforce.turbo_era import EraGrid


def grid(practice, mode):
    crew = mechanics.trial()
    crew.mode = mode
    return GrandPrix(
        practice, 3, 2013, [[Stop(0, 1, 6), Stop(1, 2, 0)] for _ in range(2)],
        [1, 1], "dry", "off", wings=(standard(3),) * 6, era=EraGrid(1995, False),
        mechanics_setup=crew.record(),
    )


def run():
    practice = Practice(Track(ROOT / "circuits/Goldstone.png"))
    practice.run()
    lines = [f"DOWNFORCE v{__version__}    /    Pit crew test",
             "Goldstone   1995   3 laps   Dry   Six cars   Both team cars box on lap 1", ""]
    losses = {}
    for mode in ("normal", "careful"):
        gp = grid(practice, mode)
        resumed = False
        for _ in range(120 * 360):
            gp.step()
            history = gp.crews[0].history
            if not resumed and history and history[0].revealed:
                assert len(history) == 2 and history[1].wait > 0
                twin = grid(practice, mode)
                restore(twin, json.loads(json.dumps(snapshot(gp), allow_nan=False)))
                for _ in range(1200):
                    twin.step()
                    gp.step()
                assert snapshot(twin) == snapshot(gp)
                resumed = True
            if gp.race.done:
                break
        assert gp.race.done and len(history) == 2 and all(r.done for r in history)
        assert resumed == (mode == "normal") and not history[1].error
        assert history[1].wait > 0 and history[0].start + history[0].service <= history[1].start + 1e-6
        lines.append(f"{mode.upper()}    Crew pace")
        losses[mode] = 0
        for r in history:
            receipt = gp.pits.history[r.car][0]
            losses[mode] += receipt.loss
            lines.append(f"  {7+r.car:02}   service {r.service:.2f}s incl. correction {r.delay:.2f}s"
                         f"   wait {r.wait:.2f}s   total pit loss {receipt.loss:.2f}s   {r.error or 'Clean'}")
        lines.append(f"  Combined pit loss {losses[mode]:.2f}s")
        restored = grid(practice, mode)
        restore(restored, snapshot(gp))
        assert snapshot(restored) == snapshot(gp)
    assert losses["careful"] < losses["normal"]
    lines.extend(["", "Restored mid-correction. Identical state after 1,200 steps and verified both finished saves.",
                  "PASS"])
    path = ROOT / "output/qa/mechanics/Crew test.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    run()
