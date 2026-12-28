"""Photograph Adelaide's pit boards and optionally film car 07 on successive laps."""

import argparse
import os
import sys
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pygame as pg

from downforce.adelaide import CIRCUIT
from downforce.adelaide_event import Signals
from downforce.adelaide_grid import SIZE as GRID_SIZE
from downforce.adelaide_grid import GridRace
from downforce.cockpit import Cockpit, instruments, panel_1989
from downforce.draw import INK, PAPER, RED, text
from downforce.pit_boards import station
from downforce.renderer3d import _GPU
from downforce.scene3d import Pose
from downforce.track import Track
from tools.preview_marshals import SIZE, _camera

OUTPUT = ROOT / "output/Adelaide 1995/Pit boards"
MOVIE_SIZE = (1920, 1152)


def _poses(gpu, race):
    return tuple(
        Pose.sample(i, entry, gpu.terrain, elapsed=race.elapsed)
        for i, entry in enumerate(race.cars)
    )


def _approach(race, gpu, number, metres, video=None, *, lap=1):
    """Advance the race to the requested distance upstream of the driver's board."""
    boards = gpu.race_control.boards
    model = boards.models[number]
    origin, upstream = model[:2, 3], model[:2, 0]
    marker = lap * race.distance + station(number, GRID_SIZE)
    index = number - 7
    car = race.cars[index]
    while not race.finished:
        # Work starts around the bend, before the car lines up with the wall.
        distance = marker - race.progress[index]
        if distance < 215:
            if distance < 110:
                distance = ((car.x, car.y) - origin) @ upstream
            if distance <= metres:
                if distance < metres - 1:
                    raise RuntimeError(f"Missed the approach of car {number:02}")
                return
            # Even stills need the reading from before the board came up.
            if not video and race.ticks % 4 == 0:
                boards.frame(Signals.sample(race, 0), True, 0)
            stride = 4 if distance > 105 else 1 if abs(distance) < 10 else 2
            if video and race.ticks % stride == 0:
                _film(video, gpu, race, distance, lap)
        race.step()
    raise RuntimeError(f"Car {number:02} never reached its board")


def _render(gpu, race, poses, view):
    view.signals = Signals.sample(race, 0)
    gpu.draw(view, poses, 0)
    w, h = view.size
    pixels = memoryview(gpu.pixels)[: 4 * w * h]
    return pg.image.frombuffer(pixels, view.size, "RGBX").copy()


def _driver(gpu, race, poses, number):
    """Use the actual cockpit and separate rear camera, including the DF-89 mirrors."""
    cam = SimpleNamespace()
    index = number - 7
    rear = Cockpit(cam, poses, index, (768, 160), gpu.terrain, rear=True)
    field = tuple(p for p in poses if p.number != number)
    mirror = _render(gpu, race, field, rear)
    cam.panel_1989 = panel_1989(race.cars[index], 0, number=number)
    forward = Cockpit(cam, poses, index, MOVIE_SIZE, gpu.terrain)
    image = _render(gpu, race, poses, forward)
    instruments(image, race.cars[index], mirror, 0, number=number, view=forward)
    return image


def _close(post, t=1):
    return _camera(
        post, (0, 1.18, 1.37), (6.4, 5.6 - 1.1 * t, 0.65 - 0.25 * t), 3.2 - 0.4 * t
    )


def _passing(post):
    return _camera(post, (1.0, 7.6, 0.25), (10.4, 7.3, 2.7), 11.8)


def _film(video, gpu, race, distance, lap):
    """Cut from the signal to the cockpit, trackside, then the next lap's reading."""
    post = gpu.race_control.boards.posts[7]
    poses = _poses(gpu, race)
    if distance > 92 or distance < -16:
        trays = _camera(post, (-0.49, 0.5, 1.25), (-2, 4.8, 3.4), 2.9)
        image = _render(gpu, race, poses, trays)
    elif lap == 2:
        image = _render(gpu, race, poses, _close(post, (92 - distance) / 84))
    elif distance > 60:
        image = _render(gpu, race, poses, _close(post, (105 - distance) / 45))
    elif distance > 10:
        image = _driver(gpu, race, poses, 7)
    else:
        image = _render(gpu, race, poses, _passing(post))
    crop = pg.Rect((0, 0), MOVIE_SIZE)
    crop.center = image.get_rect().center
    video.send(pg.image.tobytes(image.subsurface(crop), "RGB"))


def _shots(gpu, race, video):
    posts = gpu.race_control.boards.posts
    gpu.race_control.boards.frame(Signals.sample(race, 0), True, 0)
    _approach(race, gpu, 7, 15, video)
    poses = _poses(gpu, race)
    board = _render(gpu, race, poses, _close(posts[7]))
    cockpit = _driver(gpu, race, poses, 7)

    _approach(race, gpu, 7, 2.5, video)
    trackside = _render(gpu, race, _poses(gpu, race), _passing(posts[7]))
    if video:
        _approach(race, gpu, 7, -95, video)

    # Cars 11 and 13 approach their respective teams almost simultaneously.
    _approach(race, gpu, 11, 5)
    wall = _camera(posts[11], (-4, 4.7, 0.18), (27, 11, 6), 16.6)
    straight = _render(gpu, race, _poses(gpu, race), wall)
    if video:
        _approach(race, gpu, 7, 105, lap=2)
        _approach(race, gpu, 7, 8, video, lap=2)
    return (
        ("Wren pit board", board),
        ("Pit straight", straight),
        ("Car 07 approach", cockpit),
        ("Passing the board", trackside),
    )


def preview(output, movie=False):
    pg.font.init()
    output.mkdir(parents=True, exist_ok=True)
    track = Track(CIRCUIT)
    race = GridRace(track)
    gpu = _GPU(track, bytearray(4 * SIZE[0] * SIZE[1]), grid_size=GRID_SIZE)
    video = None
    try:
        if movie:
            import imageio_ffmpeg

            video = imageio_ffmpeg.write_frames(
                str(output / "Adelaide pit boards.mp4"),
                MOVIE_SIZE,
                fps=30,
                quality=8,
                output_params=["-movflags", "+faststart"],
            )
            video.send(None)
        shots = _shots(gpu, race, video)
    finally:
        gpu.close()
        if video:
            video.close()
    sheet = pg.Surface((1980, 1496))
    sheet.fill(PAPER)
    text(sheet, "DOWNFORCE", 20, 42, 54, "title", INK)
    text(sheet, "ADELAIDE    /    PIT BOARDS", 1960, 42, 32, "code", RED, "right")
    for i, (label, image) in enumerate(shots):
        pg.image.save(image, output / f"{label}.png")
        x, y = 20 + 980 * (i % 2), 84 + 778 * (i // 2)
        height = 720 if i < 2 else 576
        region = image.get_rect()
        region.height = 2 * height
        region.centery = image.get_height() // 2
        sheet.blit(
            pg.transform.smoothscale(image.subsurface(region), (960, height)), (x, y)
        )
        text(sheet, label.upper(), x, y + height + 26, 25, "code", INK, spacing=2)
    pg.image.save(sheet, output / "Adelaide pit boards.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument(
        "--movie", action="store_true", help="Film car 07 over two laps"
    )
    args = parser.parse_args()
    preview(args.output, args.movie)
