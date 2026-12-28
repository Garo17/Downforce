"""Stage one DF-89 rear impact and film the Adelaide incident feed."""

import argparse
import os
import sys
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pygame as pg

from downforce import graphics
from downforce.adelaide import CIRCUIT
from downforce.adelaide_grid import GridRace
from downforce.draw import INK, PAPER, RED, text
from downforce.incident_camera import IncidentCamera
from downforce.intervention import Dispatch
from downforce.medical import stage_drill
from downforce.renderer3d import _GPU
from downforce.scene3d import Pose
from downforce.storm import Conditions
from downforce.track import Track

OUTPUT = ROOT / "output/Adelaide 1995/Medical"
SIZE = (1600, 896)
FPS = 30


def _stage(track):
    race, rescue = GridRace(track), Dispatch(track)
    session = SimpleNamespace(
        race=race, rescue=rescue, cars=race.cars, hazards=[], post=print
    )
    # Use the same F7 drill as the spectator session.
    while race.elapsed < 80:
        race.step()
        triggered = stage_drill(race)
        rescue.grid_tick(session)
        if triggered:
            return session
    raise RuntimeError("The drill car did not reach East Terrace")


def _scene(gpu, track, movie):
    run = _stage(track)
    race, rescue = run.race, run.rescue
    path = rescue.road, rescue.normal, rescue.walls, gpu.terrain
    (job,) = rescue.medical
    call = job.call
    # Shorten long waits. Keep the actual lift and loading at normal speed.
    shots = (
        ("Fire response", call.nozzle_on - 0.3, call.out + 0.7, 96, 36),
        ("Medical car", job.arrival - 4.9, job.arrival + 0.4, 96, 74),
        ("Ambulance", job.arrival + 0.4, job.ambulance + 1, 108, 86),
        ("Assessment", job.ambulance + 1, job.extract, 135, 87),
        ("Stretcher team", job.extract, job.lift, 111, 73),
        ("Extrication", job.lift, job.lift + 3.1, 93, 66),
        ("Transfer", job.lift + 3.1, job.loaded + 0.4, 129, 27),
        ("Departure", job.loaded + 0.4, job.depart + 3.4, 120, 54),
        ("Recovery", job.end + 4.5, job.end + 9.5, 93, 53),
    )
    for name, first, last, count, key in shots:
        for frame in range(count) if movie else (key,):
            target = first + (last - first) * frame / count
            while race.elapsed < target:
                race.step()
                rescue.grid_tick(run)
            now = race.elapsed
            poses = tuple(
                Pose.sample(i, race.cars[i], gpu.terrain, elapsed=now)
                for i in race.active
            )
            parked = tuple(rescue.parked(run, gpu.terrain, now))
            conditions = Conditions.sample(run, 0)
            patient = next(p for p in parked if p.number == 8)
            view = IncidentCamera(patient, SIZE, conditions, path)
            gpu.draw(view, poses + parked, 0, conditions)
            image = pg.image.frombuffer(gpu.pixels, SIZE, "RGBX")
            if frame == key:
                yield name, image.copy()
            if movie:
                movie.send(pg.image.tobytes(image, "RGB"))


def preview(output, movie=False):
    pg.font.init()
    output.mkdir(parents=True, exist_ok=True)
    track = Track(CIRCUIT)
    gpu = _GPU(
        track, bytearray(4 * SIZE[0] * SIZE[1]), grid_size=26, quality=graphics.HIGH
    )
    video = None
    try:
        if movie:
            import imageio_ffmpeg

            video = imageio_ffmpeg.write_frames(
                str(output / "Adelaide medical response.mp4"),
                SIZE,
                fps=FPS,
                quality=7,
                output_params=["-movflags", "+faststart"],
            )
            video.send(None)
        sheet = pg.Surface((1660, 1670))
        sheet.fill(PAPER)
        text(sheet, "DOWNFORCE", 20, 49, 55, "title", INK)
        text(
            sheet,
            "ADELAIDE    /    MEDICAL RESPONSE",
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
            if name in ("Medical car", "Stretcher team", "Departure"):
                continue
            x, y = 20 + 820 * (index % 2), 102 + 522 * (index // 2)
            sheet.blit(pg.transform.smoothscale(image, (800, 448)), (x, y))
            text(sheet, f"0{index + 1}", x, y + 480, 24, "code", RED)
            text(sheet, name.upper(), x + 54, y + 480, 24, "code", INK, spacing=2)
            index += 1
        pg.image.save(sheet, output / "Adelaide medical response.png")
    finally:
        gpu.close()
        if video:
            video.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--movie", action="store_true", help="Record the incident feed")
    args = parser.parse_args()
    preview(args.output, args.movie)
