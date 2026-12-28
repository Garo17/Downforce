"""Film an Adelaide intervention from standby to fire out with the race renderer."""

import argparse
import os
import sys
from math import atan2
from pathlib import Path

import numpy as np

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pygame as pg

from downforce import graphics
from downforce.adelaide import CIRCUIT
from downforce.adelaide_1989 import Car1989
from downforce.adelaide_event import _warning_posts
from downforce.draw import INK, PAPER, RED, text
from downforce.intervention import Dispatch
from downforce.renderer3d import _GPU
from downforce.scene3d import Pose, rotation
from downforce.storm import Conditions
from downforce.track import Track
from tools.preview_marshals import _camera

OUTPUT = ROOT / "output/Adelaide 1995/Fire and rescue"
SIZE = (1920, 1152)
FPS = 30


def _incident(gpu, track, post=1462):
    """Stage one engine failure. Race control chooses the bay and times the response."""
    dispatcher = Dispatch(track)
    station = post + 18
    nx, ny = dispatcher.normal[station]
    car = Car1989(
        *(dispatcher.road[station] + dispatcher.normal[station] * 3),
        atan2(-nx, ny),
        number=8,
    )
    call = dispatcher._send(1, car, 8.0, retired=True, fire=True)
    if call.post != post:
        raise RuntimeError(f"Unexpected assignment to station {call.post}")
    car.x, car.y = call.x, call.y
    controller = gpu.race_control
    bay = controller.rescue.bases[post]
    frame = rotation(car.heading - np.pi)
    frame[:3, 3] = (car.x, car.y, gpu.terrain.sample(car.x, car.y))
    (flag,) = _warning_posts(controller.road, controller.reverse, (call,))
    marshal = np.frombuffer(controller.posts[flag], dtype="f4").reshape(4, 4).T
    return car, call, bay, frame, marshal


def _shots(gpu, track, movie, post=1462):
    car, call, bay, frame, marshal = _incident(gpu, track, post)
    started, end, aim = call.started, call.arrival, call.nozzle_on
    # Keep the incident clock continuous across cuts. The running shot follows
    # the actual crew as the verge curves and changes height.
    sequence = (
        ("Standby", started - 2, started, 60),
        ("Engine fire", started, started + 1.4, 48),
        ("Local yellow", started + 1.4, started + 2.85, 45),
        ("Response", started + 2.85, end - 0.48, 91),
        ("On scene", end - 0.48, aim + 0.48, 57),
        ("Discharge", aim + 0.48, aim + 1.89, 54),
        ("Fire out", aim + 1.89, call.out + 2.56, 144),
    )
    for cut, (name, start, finish, count) in enumerate(sequence):
        still = round((0.4, 0.7, 0.47, 0.5, 0.94, 0.16, 0.9)[cut] * count)
        for tick in range(count) if movie else (still,):
            t = tick / count
            now = start + (finish - start) * t
            pose = Pose.sample(call.driver, car, gpu.terrain, elapsed=now)
            base = frame
            if cut == 0:
                base = bay
                centre, offset, span = (
                    (0, 0, 1.42),
                    (1.02 - 1.4 * t, 5.4, 0.44),
                    5.06 - 0.53 * t,
                )
            elif cut == 1:
                centre, offset, span = (0, 0, 0.93), (-3.8 + 1.9 * t, 7.4, 0.58), 6.26
            elif cut == 2:
                base = marshal
                centre, offset, span = (0, 1, 1.51), (-9, 7, 2.4), 5.78 - 0.35 * t
            elif cut == 3:
                lead, _, _ = gpu.race_control.rescue._move(
                    call, False, now, frame[:3, 3]
                )
                base = frame.copy()
                base[:3, 3] = lead[:3, 3]
                centre, offset, span = (
                    (1.05, 0, 1.05),
                    (-3.6 + 2.1 * t, 6.25, 0.15),
                    5.94,
                )
            elif cut == 4:
                centre, offset, span = (
                    (1.54, -0.46, 1.02),
                    (1.08 - 1.0 * t, 7.34, 0.30),
                    9.59 - 0.42 * t,
                )
            elif cut == 5:
                centre, offset, span = (
                    (2.40, -0.45, 1.01),
                    (-1.5 + 1.4 * t, 3.45, 0.61),
                    4.88,
                )
            else:
                centre, offset, span = (
                    (1.08, -0.42, 0.95),
                    (-2.1 - 2.4 * t, 7.95, 0.56 + 1.02 * t),
                    8.72 + 0.74 * t,
                )
            view = _camera(base.T.astype("f4").tobytes(), centre, offset, span)
            view.matrix[1] *= (view.size[1] / view.size[0]) * (SIZE[0] / SIZE[1])
            view.size = SIZE
            conditions = Conditions(now, responses=(call,) if now >= started else ())
            gpu.draw(view, (pose,), 0, conditions)
            image = pg.image.frombuffer(gpu.pixels, SIZE, "RGBX")
            if tick == still:
                yield name, image.copy()
            if movie:
                movie.send(pg.image.tobytes(image, "RGB"))


def preview(output, movie=False):
    pg.font.init()
    output.mkdir(parents=True, exist_ok=True)
    sheet = pg.Surface((1980, 1986))
    sheet.fill(PAPER)
    text(sheet, "DOWNFORCE", 20, 42, 54, "title", INK)
    text(sheet, "ADELAIDE    /    FIRE AND RESCUE", 1960, 42, 32, "code", RED, "right")
    track = Track(CIRCUIT)
    gpu = _GPU(
        track, bytearray(4 * SIZE[0] * SIZE[1]), grid_size=2, quality=graphics.HIGH
    )
    video = None
    try:
        if movie:
            import imageio_ffmpeg

            video = imageio_ffmpeg.write_frames(
                str(output / "Adelaide fire crews.mp4"),
                SIZE,
                fps=FPS,
                quality=8,
                output_params=["-movflags", "+faststart"],
            )
            video.send(None)
        i = 0
        for name, image in _shots(gpu, track, video):
            pg.image.save(image, output / f"{name}.png")
            if name == "On scene":
                continue
            x, y = 20 + 980 * (i % 2), 84 + 634 * (i // 2)
            sheet.blit(pg.transform.smoothscale(image, (960, 576)), (x, y))
            text(sheet, name.upper(), x, y + 602, 25, "code", INK, spacing=2)
            i += 1
        pg.image.save(sheet, output / "Adelaide fire crews.png")
    finally:
        gpu.close()
        if video:
            video.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--movie", action="store_true", help="Film the response")
    args = parser.parse_args()
    preview(args.output, args.movie)
