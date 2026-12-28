"""Compare the same Goldstone grid at three start times, then run a shower."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    sys.path.insert(0, str(ROOT))

from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.track import Track


def photograph(grids, folder):
    """Capture the same pair of cameras before the lights go out."""
    import pygame as pg

    from downforce.draw import DARK, GOLD, WHITE, flag, text
    from downforce.identity import current
    from downforce.renderer3d import CircuitRenderer
    from downforce.scene3d import Pose
    from downforce.scenery import Camera
    from downforce.storm import Conditions

    pg.font.init()
    renderer = CircuitRenderer(grids[0].track)
    try:
        sheet = pg.Surface((1544, 732))
        sheet.fill(DARK)
        flag(sheet, 26, 22, GOLD)
        text(sheet, "DOWNFORCE", 74, 31, 25, "title", WHITE)
        text(
            sheet,
            "GOLDSTONE    /    STARTING GRID",
            259,
            31,
            17,
            "code",
            GOLD,
            spacing=2,
        )
        text(
            sheet,
            "SUNLIGHT & SHADOWS     /     v0.14.22",
            1518,
            31,
            17,
            "code",
            WHITE,
            "right",
        )
        for i, gp in enumerate(grids):
            c = gp.climate
            state = Conditions.sample(gp, 0)
            x = i * 516
            poses = tuple(
                Pose.sample(j, car, renderer.terrain) for j, car in enumerate(gp.cars)
            )
            for mode, y, height, zoom in ((1, 62, 343, 16), (0, 409, 245, 27)):
                frame = pg.Surface((512, height))
                cam = Camera(gp.track, frame.get_size())
                cam.up, cam.zoom = True, zoom
                renderer.draw(frame, cam, poses, 0, mode, 0.0, current().paint, state)
                sheet.blit(frame, (x, y))
            text(sheet, f"{c.start_hour:02}:00", x + 23, 694, 34, "title", GOLD)
            for offset, label, value in (
                (142, "AIR", c.ambient),
                (245, "TRACK", c.road),
            ):
                text(sheet, label, x + offset, 681, 14, "code", WHITE, spacing=1)
                text(sheet, f"{value:.1f}°C", x + offset, 706, 19, "code", WHITE)
            text(sheet, "SUNLIGHT", x + 372, 681, 14, "code", WHITE, spacing=1)
            text(sheet, f"{c.exposure.mean():.0%}", x + 372, 706, 19, "code", WHITE)
        pg.image.save(sheet, folder / "Sunlight.png")
    finally:
        renderer.close()


def benchmark(folder, render=False):
    p = Practice(Track(ROOT / "circuits/Goldstone.png"))
    p.run()
    if p.error:
        raise RuntimeError(p.error)
    headings = [
        "DOWNFORCE    /    Goldstone    /    Sunlight and temperature",
        "Matched six-car grids. Start times are local. Temperatures are in degrees Celsius.",
        "",
        "Start     Race     Air    Mean track   Coolest   Hottest   Sunlight    Water   07 tread",
    ]

    def reading(gp):
        c = gp.climate
        headings.append(
            f"{c.start_hour:02}:00   {gp.race.elapsed:5.1f}s  {c.ambient:5.1f}       {c.road:5.1f}"
            f"     {c.line.min():5.1f}     {c.line.max():5.1f}     {c.exposure.mean():6.1%}"
            f"   {gp.weather.water:6.1%}      {gp.stints[0].temp:5.1f}"
        )

    def field(hour, weather="dry"):
        return GrandPrix(
            p,
            3,
            1967,
            weather=weather,
            start_hour=hour,
            order=range(6),
            reliability="off",
        )

    grids = [field(hour) for hour in (9, 13, 17)]
    for gp in grids:
        reading(gp)
    assert grids[0].climate.sun[0] < 0 < grids[-1].climate.sun[0]
    assert grids[0].climate.road < grids[1].climate.road
    if render:
        photograph(grids, folder)
    headings.extend(("", "Moving showers in a three-lap Grand Prix", ""))
    gp = field(15, "showers")
    reading(gp)
    initial = gp.climate.road
    coolest = initial
    while not gp.race.done:
        gp.step()
        if gp.steps and gp.steps % 2400 == 0:
            reading(gp)
            coolest = min(coolest, gp.climate.road)
        if gp.steps > 120 * 360:
            raise RuntimeError("Race time limit reached")
    reading(gp)
    assert coolest < initial - 3 and gp.climate.road > coolest and all(gp.race.finish)
    headings.extend(
        (
            "",
            "Sunlight is the mean direct light along the route. Water is the mean water film.",
            "PASS    Track cooled in rain, warmed on the drying line and all six drivers finished.",
        )
    )
    return "\n".join(headings) + "\n"


if __name__ == "__main__":
    output = ROOT / "output/qa/sun"
    output.mkdir(parents=True, exist_ok=True)
    report = benchmark(output, "--render" in sys.argv)
    (output / "Sunlight.txt").write_text(report, encoding="utf8")
    print(report)
