"""Film the optional safety-car and red-flag drills on Adelaide's live DF-89 grid."""

import argparse
import os
import sys
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pygame as pg

from downforce import graphics
from downforce.adelaide import CIRCUIT
from downforce.adelaide_event import Signals
from downforce.draw import DARK, GOLD, INK, PAPER, RED, WHITE, text
from downforce.drive import MINT
from downforce.incident_camera import ControlCamera
from downforce.medical import DRILL_DRIVER
from downforce.renderer3d import _GPU
from downforce.safety_car import car_transform
from downforce.scene3d import Pose, rotation
from downforce.storm import Conditions
from downforce.track import Track
from tools.preview_marshals import _camera
from tools.preview_medical import FPS, SIZE, _stage

OUTPUT = ROOT / "output/Adelaide 1995/Race Control"


def _shots(run, blocked):
    race, d = run.race, run.race.director
    d.enabled = not blocked
    if blocked:
        d.blocked.add(DRILL_DRIVER)
        yield "Red flag", 27, 69, 25
        yield "Field stopped", 43, 72, 43
        yield "Green flag", lambda: d.phase == "green", 61, 26
        yield "Restart", race.elapsed, 82, 32
    else:
        yield "Double yellow", 24.92, 72, 26
        yield "Race director", 32.1, 84, 39
        yield "Safety car boards", 36, 66, 24
        yield "Pit exit", lambda: d.car and d.car > 64, 112, 66
        yield "Leading the field", lambda: d.car and d.car > 1990, 129, 70
        yield "Back to the pits", lambda: d.returning and d.car > 3492, 117, 80


def _camera_for(gpu, run, signals, name, u):
    d = run.rescue
    path = d.road, d.normal, d.walls, gpu.terrain
    if name in ("Race director", "Pit exit"):
        return ControlCamera(SIZE, signals.neutral, path)
    if name in ("Leading the field", "Back to the pits"):
        car = car_transform(signals.neutral, d.road, d.normal, gpu.terrain)
        if name == "Leading the field":
            view = _camera(
                car.T.tobytes(), (-2.6, 0, 0.75), (14, -4 - u * 3, 2.3 + 1.5 * u), 13.8
            )
        else:
            view = _camera(car.T.tobytes(), (-5, -1, 0.96), (-11, -9, 5.2), 26)
    elif name in ("Field stopped", "Restart"):
        driver = run.race.cars[run.race.order[0]]
        car = rotation(driver.heading)
        car[:3, 3] = driver.x, driver.y, gpu.terrain.sample(driver.x, driver.y)
        view = _camera(car.T.tobytes(), (-2.8, 0, 0.59), (13, 4, 3.3 + u * 2.8), 15)
    else:
        s = {
            "Double yellow": 758,
            "Safety car boards": 133,
            "Red flag": 133,
            "Green flag": 133,
        }[name]
        aim = (0, 1.2, 1.25) if name == "Safety car boards" else (0, 0.86, 1.70)
        view = _camera(
            gpu.race_control.posts[s],
            aim,
            (-8 + 2 * u, 8, 1.9),
            7.5 if name == "Safety car boards" else 6.6,
        )
    view.matrix[1] *= view.size[1] / view.size[0] * SIZE[0] / SIZE[1]
    view.size = SIZE
    return view


def _step(run):
    if run.race.finished:
        raise RuntimeError("The field finished before the requested shot")
    run.race.step()
    run.rescue.grid_tick(run)


def _scene(gpu, track, video):
    for blocked in (False, True):
        run = _stage(track)
        race = run.race
        for name, start, count, key in _shots(run, blocked):
            while not (start() if callable(start) else race.elapsed >= start):
                _step(run)
            print(name, round(race.elapsed, 2), race.director.phase, flush=True)
            tick = race.ticks
            for f in range(count) if video else (key,):
                while race.ticks < tick + 120 * f // FPS:
                    _step(run)
                now = race.elapsed
                signals = Signals.sample(race, 0)
                conditions = Conditions.sample(run, 0)
                poses = tuple(
                    Pose.sample(i, race.cars[i], gpu.terrain, elapsed=now)
                    for i in race.active
                )
                poses += tuple(run.rescue.parked(run, gpu.terrain, now))
                view = _camera_for(gpu, run, signals, name, f / count)
                view.signals = signals
                gpu.draw(view, poses, 0, conditions)
                image = pg.image.frombuffer(gpu.pixels, SIZE, "RGBX")
                if f == key:
                    yield name, image.copy()
                if video:
                    tint = (
                        MINT
                        if name in ("Restart", "Green flag")
                        else RED
                        if blocked
                        else GOLD
                    )
                    pg.draw.rect(image, DARK, (38, SIZE[1] - 99, 427, 67))
                    pg.draw.rect(image, tint, (38, SIZE[1] - 99, 7, 67))
                    label = (
                        "02   /   RED FLAG DRILL"
                        if blocked
                        else "01   /   SAFETY CAR DRILL"
                    )
                    text(image, label, 58, SIZE[1] - 80, 16, "code", PAPER, spacing=2)
                    text(
                        image,
                        name.upper(),
                        57,
                        SIZE[1] - 53,
                        27,
                        "title",
                        WHITE,
                        spacing=1,
                    )
                    video.send(pg.image.tobytes(image, "RGB"))


def preview(output, movie=False):
    pg.font.init()
    output.mkdir(exist_ok=True, parents=True)
    track = Track(CIRCUIT)
    gpu = _GPU(
        track, bytearray(4 * SIZE[0] * SIZE[1]), grid_size=26, quality=graphics.HIGH
    )
    video = None
    try:
        if movie:
            import imageio_ffmpeg

            video = imageio_ffmpeg.write_frames(
                str(output / "Adelaide race control.mp4"),
                SIZE,
                fps=FPS,
                quality=7,
                output_params=["-movflags", "+faststart"],
            )
            video.send(None)
        sheet = pg.Surface((1660, 1670))
        sheet.fill(PAPER)
        text(sheet, "DOWNFORCE", 20, 49, 55, "title", INK)
        text(sheet, "ADELAIDE    /    RACE CONTROL", 1640, 49, 29, "code", RED, "right")
        index = 0
        for name, image in _scene(gpu, track, video):
            pg.image.save(image, output / f"{name}.png")
            if name in (
                "Back to the pits",
                "Safety car boards",
                "Field stopped",
                "Restart",
            ):
                continue
            x, y = 20 + 820 * (index % 2), 102 + 522 * (index // 2)
            sheet.blit(pg.transform.smoothscale(image, (800, 448)), (x, y))
            text(sheet, f"0{index + 1}", x, y + 480, 24, "code", RED)
            text(sheet, name.upper(), x + 54, y + 480, 24, "code", INK, spacing=2)
            index += 1
        pg.image.save(sheet, output / "Adelaide race control.png")
    finally:
        gpu.close()
        if video:
            video.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--movie", action="store_true")
    args = parser.parse_args()
    preview(args.output, args.movie)
