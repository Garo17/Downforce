"""Film a staged DF-89 retirement using the same dispatch and meshes as a GP."""

import argparse
import os
import sys
from math import atan2
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pygame as pg

from downforce import graphics
from downforce.adelaide import CIRCUIT
from downforce.adelaide_1989 import Car1989
from downforce.damage import Hazard
from downforce.draw import INK, PAPER, RED, text
from downforce.intervention import Dispatch
from downforce.recovery import Clearance, location, schedule
from downforce.renderer3d import _GPU
from downforce.scene3d import rotation
from downforce.storm import Conditions
from downforce.track import Track
from tools.preview_marshals import _camera

OUTPUT = ROOT / "output/Adelaide 1995/Recovery"
SIZE = (1600, 896)
FPS = 30


def _scene(gpu, track, movie):
    from types import SimpleNamespace

    dispatch = Dispatch(track)
    s = 767
    nx, ny = dispatch.normal[s]
    car = Car1989(
        *(dispatch.road[s] + dispatch.normal[s] * 3), atan2(-nx, ny), number=8
    )
    call = dispatch._send(1, car, 0, retired=True, fire=True)
    job = schedule(call, ())
    gp = SimpleNamespace(
        cars=[None, car],
        health=[None, None],
        stints=[None, SimpleNamespace(compound="hard")],
    )
    dispatch.recoveries.append(job)
    path = dispatch.road, dispatch.normal, dispatch.walls, gpu.terrain
    oil = Hazard("oil", *dispatch.road[s], 2, job.ready + 12, 1, job.ready - 23)
    work = Clearance("oil", 1, oil.dropped, oil.x, oil.y, job.ready - 4)
    # Time-compress the tow and the long carry while keeping body movements readable.
    shots = (
        ("Fire out", call.nozzle_on + 0.1, call.out + 0.8, 72),
        ("Tow to East Terrace", job.depart + 0.25, job.ready - 4, 99),
        ("Clear the spill", work.started + 2.7, job.ready + 1.3, 78),
        ("Attach slings", job.ready + 1.3, job.lift, 123),
        ("Lift clear", job.lift, job.lift + 4, 90),
        ("Over the fence", job.lift + 4, job.landed - 4, 120),
        ("Set down", job.landed - 4, job.landed + 2.9, 105),
    )
    for cut, (caption, first, last, count) in enumerate(shots):
        key = int(count * (0.27, 0.56, 0.29, 0.52, 0.29, 0.41, 0.56)[cut])
        for frame in range(count) if movie else (key,):
            u = frame / count
            now = first + u * (last - first)
            (pose,) = dispatch.parked(gp, gpu.terrain, now)
            if cut == 0:
                centre, eye, span = (-0.9, 0, 0.91), (-4.8 + u, -8, 1.4), 8.5
            elif cut == 1:
                centre, eye, span = (1.77, 0, 0.91), (7 - 10 * u, -10, 2.4), 10.2
            elif cut == 2:
                centre, eye, span = (0, 0, 0.88), (4 - 3 * u, -6.4, 2.02), 5.84
            elif cut == 3:
                centre, eye, span = (0.1, 0, 1.29), (3.8 - 4 * u, -7.45, 1.56), 6.74
            elif cut == 4:
                centre, eye, span = (0.65, 0, 1.22), (-5 - 4 * u, -10, 1.81), 10.9 + 2 * u
            elif cut == 5:
                centre, eye, span = (0, 5 - 5 * u, 1.5), (17, -20 + 3 * u, 5.0), 31
            else:
                centre, eye, span = (0, 0, 1.3), (-7 + 2 * u, -5.2, 3.4), 8.9
            base = rotation(pose.heading)
            base[:3, 3] = pose.x, pose.y, pose.z
            if cut == 2:
                base = rotation(car.heading)
                base[:3, 3] = oil.x, oil.y, gpu.terrain.sample(oil.x, oil.y)
            elif cut == 5:
                base = rotation(location(job, job.lift, *path)[1])
                base[:3, 3] = pose.x, pose.y, pose.z
            view = _camera(base.T.tobytes(), centre, eye, span)
            if cut == 5:
                # Keep the scenery cutaway centred on the load under the hook.
                view.origin = pose.x, pose.y
            view.matrix[1] *= view.size[1] / view.size[0] * SIZE[0] / SIZE[1]
            view.size = SIZE
            conditions = Conditions(
                now,
                hazards=(oil,) if oil.dropped <= now < work.finished else (),
                responses=(call,) if not call.clear(now) else (),
                recoveries=(job,) if now >= job.started else (),
                clearances=(work,) if work.started <= now < work.end else (),
            )
            gpu.draw(view, (pose,), 0, conditions)
            image = pg.image.frombuffer(gpu.pixels, SIZE, "RGBX")
            if frame == key:
                yield caption, image.copy()
            if movie:
                movie.send(pg.image.tobytes(image, "RGB"))


def preview(output, movie=False):
    pg.font.init()
    output.mkdir(parents=True, exist_ok=True)
    track = Track(CIRCUIT)
    gpu = _GPU(
        track, bytearray(4 * SIZE[0] * SIZE[1]), grid_size=2, quality=graphics.HIGH
    )
    video = None
    try:
        if movie:
            import imageio_ffmpeg

            video = imageio_ffmpeg.write_frames(
                str(output / "Adelaide recovery.mp4"),
                SIZE,
                fps=FPS,
                quality=8,
                output_params=["-movflags", "+faststart"],
            )
            video.send(None)
        sheet = pg.Surface((1660, 1670))
        sheet.fill(PAPER)
        text(sheet, "DOWNFORCE", 20, 49, 55, "title", INK)
        text(
            sheet,
            "ADELAIDE    /    VEHICLE RECOVERY",
            1640,
            49,
            29,
            "code",
            RED,
            "right",
        )
        index = 0
        for name, image in _scene(gpu, track, video):
            print(name, flush=True)
            pg.image.save(image, output / f"{name}.png")
            if name == "Fire out":
                continue
            x, y = 20 + 820 * (index % 2), 102 + 522 * (index // 2)
            sheet.blit(pg.transform.smoothscale(image, (800, 448)), (x, y))
            text(sheet, f"0{index + 1}", x, y + 480, 24, "code", RED)
            text(sheet, name.upper(), x + 54, y + 480, 24, "code", INK, spacing=2)
            index += 1
        pg.image.save(sheet, output / "Adelaide recovery.png")
    finally:
        gpu.close()
        if video:
            video.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--movie", action="store_true", help="Film the full recovery")
    args = parser.parse_args()
    preview(args.output, args.movie)
