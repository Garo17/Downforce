"""Repeatable torsion, wheel input and delegated Goldstone checks."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce import __version__
from downforce.career import Career
from downforce.delegation import Delegation
from downforce.structure import Flex, bench


def kerb(build):
    """Isolate the shell in a right turn at fixed mass and suspension settings."""
    flex = Flex(build)
    for i in range(480):
        bumps = (0.035 if 60 <= i < 69 else 0, 0, 0, 0)
        loads = flex.stock.step(1 / 120, 600, -0.3 if i < 300 else 0,
                                1.3 if i < 300 else 0, 55, bumps, flex=flex)
    assert abs(flex.twist) < 0.001 and abs(sum(loads) - 600 * 9.81) < 1
    return flex.state.peak


def run():
    c = Career(331, "Wren Racing", laps=1, weather="dry", reliability="off")
    output = [f"DOWNFORCE v{__version__}    /    Chassis flex and structural dynamics",
              "1967    /    3,000 Nm test and a 35 mm left-front bump at 1.3 lateral g",
              "Both simulated kerb runs use 600 kg and the same springs, bars and dampers."]
    peaks = []
    for seat in range(2):
        c.sign(seat, seat, 30, 0, 2)
        c.materials.test(c, seat, seat * 2)
        c.materials.build(c, seat, seat, seat * 2)
        test = bench(c, seat, 3000, 5000)
        peaks.append(kerb(c.materials.effect(seat)))
        output.append(f"0{7 + seat}   {test.name}   {test.stiffness} Nm/deg   "
                      f"Rig {test.twist:.3f} deg   Kerb peak {peaks[-1]:.3f} deg")
    assert peaks[0] > peaks[1] > 0
    c.register()
    job = Delegation(c, ROOT / "circuits")
    assert job.practice.done.wait(180)
    while not job.run_slice(0.25):
        pass
    gp = job.gp
    assert all(car.flex for car in job.qualifying.cars[:2])
    c.record(gp, job.qualifying)
    output.extend(("", "Goldstone    /    Dry, one lap, six cars, random failures off"))
    for i, car in enumerate(gp.cars[:2]):
        motion = car.flex.state
        tub = c.materials.fitted[i]
        assert motion.peak > 0 and motion.fatigue > 0
        assert tub.peak == round(motion.peak, 3) and tub.condition < 1000
        output.append(f"0{7 + i}   Peak twist {motion.peak:.3f} deg   "
                      f"Zone peaks {', '.join(f'{v:.1%}' for v in car.flex.stress)}   "
                      f"Tub life {tub.condition / 10:.1f}%")
    with TemporaryDirectory() as folder:
        path = Path(folder) / "career.json"
        c.save(path)
        assert Career.load(path).materials == c.materials
    output.extend(("Post-race inspection and reload verified.", "PASS"))
    report = ROOT / "output/qa/structure/Structure test.txt"
    report.parent.mkdir(exist_ok=True, parents=True)
    report.write_text("\n".join(output) + "\n", encoding="utf8")
    print(*output, sep="\n")


if __name__ == "__main__":
    run()
