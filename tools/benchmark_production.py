"""Verify a factory order, a real spare change and a saved two-car weekend."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce import __version__
from downforce.career import Career
from downforce.delegation import Delegation
from downforce.production import BOXES, RACK, quote
from downforce.strategy import Stop


def run():
    c = Career(331, "Wren Racing", laps=3, weather="dry", reliability="off")
    c.sign(0, 0, 30, 0, 2)
    c.sign(1, 1, 30, 0, 2)
    store = c.parts
    store.place(c, quote(c, 0, 2))
    rush = store.rows[0][-1]
    store.act(c, rush, "Inspect")
    assert rush.failed
    store.place(c, quote(c, 0, 3, rush))
    assert rush.usable and rush.rebuilds == 1
    store.place(c, quote(c, 0, 1))
    spare = store.rows[0][-1]
    store.act(c, spare, "Inspect")
    store.act(c, spare, BOXES[0])
    c.register()
    store.place(c, quote(c, 2, 2))
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "career.json"
        c.save(path)
        c = Career.load(path)
        store = c.parts
        job = Delegation(c, ROOT / "circuits")
        assert job.practice.done.wait(180)
        while not job.gp:
            assert not job.run_slice(0.1)
        gp = job.gp
        assert gp.hardware == job.qualifying.hardware == store.lineup(c)
        before = gp.cars[0].build_drive
        gp.pits.schedule(0, [Stop(1, None, 0, repairs=("Gearbox",))])
        while not job.run_slice(0.25):
            pass
        assert gp.health[0].repairs[0] == (1, ("Gearbox",))
        assert gp.cars[0].build_drive != before == gp.cars[1].build_drive
        assert store.box(0).serial == spare.serial
        c.record(gp, job.qualifying)
        first = store.rows[0][0]
        replacement = store.find(0, "07")
        assert replacement.serial == spare.serial and replacement.km > 0
        assert first.location == RACK and first.km > 0 and not store.box(0)
        assert store.find(0, "08").number == 2
        assert not store.orders and len(store.rows[2]) == 4
        c.save(path)
        assert Career.load(path).parts == store
        lines = [
            f"DOWNFORCE v{__version__}    /    Manufacturing and quality control",
            "Wren Racing    Goldstone    1967    3 laps    Six cars    Random failures off",
            f"{rush.serial}    Rush rejected, reworked and certified",
            f"{first.serial}    Removed on lap one    {first.km:.2f} km    {first.condition}% life",
            f"{replacement.serial}    Fitted during pit service    {replacement.km:.2f} km",
            f"Car 07 drive efficiency    {before:.2%} to {gp.cars[0].build_drive:.2%}",
            "Car 08 retained GB-02. BR-04 delivered after classification. Reload verified.",
            "PASS",
        ]
    report = ROOT / "output/qa/production/Production test.txt"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("\n".join(lines) + "\n", encoding="utf8")
    print(*lines, sep="\n")


if __name__ == "__main__":
    run()
