"""Film the 1989 stop with the game renderer and optional stereo pit mix.

Use --detail for the half-speed replay. Use --sample to check framing.
"""

import argparse
import os
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.update(SDL_AUDIODRIVER="dummy", SDL_VIDEODRIVER="dummy", PYGAME_HIDE_SUPPORT_PROMPT="1")

import numpy as np
import pygame as pg
from imageio_ffmpeg import get_ffmpeg_exe

from downforce.adelaide_1989 import Car1989
from downforce.crew_motion import WheelChange, ease
from downforce.grand_prix import GrandPrix
from downforce.pit3d import PitView
from downforce.pit_approach import distance, lane_y
from downforce.practice import Practice
from downforce.renderer3d import _GPU
from downforce.stint import WET
from downforce.strategy import ENTRY, EXIT, Stop
from downforce.track import Track
from downforce.turbo_era import EraGrid

FPS = 60
OUTPUT = ROOT / "output/Adelaide 1995/1989/Pit crew v9"
CATGIRLS_OUTPUT = OUTPUT.with_name("Catgirls")
SCHOOLGIRLS_OUTPUT = OUTPUT.with_name("Schoolgirls")
MAIDS_OUTPUT = OUTPUT.with_name("Maids")
AUDIO = ROOT / "tmp/1989-pit-capture/refine/df89-v8.wav"


def setup():
    gp = GrandPrix(
        Practice(Track(ROOT / "circuits/Goldstone.png")),
        5,
        1967,
        weather="dry",
        era=EraGrid(1989, False),
    )
    gp.cars[0].wing = Car1989.wing
    gp.pits.schedule(0, [Stop(1, WET, 0)])
    gp.race.timers[0].laps = 1
    gp.pits.crossing(0)
    assert gp.pits.visits[0].service == 7
    return gp


def lens(view, eye, target, width):
    """Level horizon and a specified horizontal framing at the point of interest."""
    eye = np.asarray(eye, dtype=float)
    v = np.asarray(target) - eye
    distance = np.linalg.norm(v)
    v /= distance
    right = np.array([-v[1], v[0], 0])
    right /= np.linalg.norm(right)
    down = np.cross(right, v)
    near, far = 0.044, 128
    w, h = view.size
    zoom = 2 * distance / width
    matrix = view.matrix
    matrix[:, :3] = [zoom * right, zoom * w / h * down, (far + near) / (far - near) * v, v]
    matrix[:, 3] = -matrix[:, :3] @ eye
    matrix[2, 3] -= 2 * far * near / (far - near)
    view.mode = 4
    view.origin = target[:2]
    view.altitude = target[2]
    view.ppm = w / width
    view.eye = tuple(-v)


def cockpit(view, t):
    view.onboard = True
    change = WheelChange((t - ENTRY) / 7)
    # The driver's head follows the tub with a slight delay on touchdown.
    eye = 0.955 + change.lift + change.settling
    nod = ease(t, 10.423, 10.574) - ease(t, 10.574, 10.742)
    lane = ease(t, 10.72, 11.2)
    lens(view, (-0.18, 0, eye), (3.20, -0.72 + 0.27 * lane, 1.19 - 0.052 * nod), 5.5)


def _high_camera(view):
    return getattr(view, "schoolgirls", False) or getattr(view, "maids", False)


def _chief_release(view):
    # Look across the nose to see the paddle lift and the chief wave the car out.
    lens(view, (0.64, -2.47, 2.40), (2.77, -1.18, 1.68), 4.77)


def shot(view, t):
    x = view.locations[0]
    if t < 5.78:
        # Come down from the long lens to the crew's level on arrival.
        arrive = ease(t, 0.64, 3.66)
        work = ease(t, 3.76, 5.86)
        lens(
            view,
            (3.11, 7.76, 9.58 - 4.05 * ease(t, 0.49, 2.82)),
            (x + 0.34 + 0.17 * arrive, view.origin[1] - 0.31 * work, 0.59),
            5.76 + 4.83 * arrive - 1.45 * work,
        )
    elif t < 8.26:
        # The tyre bays and all four spindles stay in frame as the crews
        # pass each other. Move closer as the replacements come in.
        track = ease(t, 6.36, 8.43)
        lens(view, (0.39, -0.12, 14.38), (0.39, 0, 0.55), 12.42 - 0.36 * track)
    elif t < 10.575:
        # From the lane side, keep the rear jack, the bracing fitters and
        # the chief's board visible together as the corners clear.
        pan = ease(t, 8.26, 10.41)
        lens(view, (-4.9, 2.20, 1.85), (0.18 + 0.21 * pan, 0, 0.73 + 0.06 * pan), 8.65 - 0.52 * pan)
    elif t < 11.10:
        if _high_camera(view):
            _chief_release(view)
        else:
            cockpit(view, t)
    elif t < 12.75:
        follow = ease(t, 11.10, 12.92)
        lens(
            view,
            (x - 4.1 - 2.3 * follow, 9.93, 5.54 - 2.52 * follow),
            (x + 0.67, view.origin[1], 0.61),
            10.23 - 2.49 * follow,
        )
    else:
        # One continuous pan through the merge. Let the car run away
        # from the lens under power as the driver grabs second.
        away = ease(t, 13.87, 15.0)
        lens(view, (34.0, 12.23, 6.35), (x + 0.58, view.origin[1], 0.55), 8.05 + 1.18 * away)


def _high_arrival_detail(view, t):
    if t < 2.79:
        x = view.locations[0]
        side = view.origin[1]
        brake = ease(t, 1.29, 2.71)
        lens(view, (x + 2.05, 6.89, 2.6), (x + 0.47 - 0.42 * brake, side, 0.62), 6.4)
    elif t < 3.68:
        # See the chief's raised glove and brake paddle at the mark.
        lens(view, (0.65, -0.91, 2.08), (2.92, -1.23, 1.38), 3.37)
    elif t < 4.67:
        # Make room for the nose, the jack operator and the lifting handle.
        lens(view, (2.50, 2.94, 2.45), (2.58, 0.04, 0.74), 3.60)
    else:
        # Frame the gunner from the open side of the front wheel.
        lens(view, (0.17, -0.91, 1.96), (1.43, -1.13, 0.80), 2.50)


def detail(view, t):
    x = view.locations[0]
    high_camera = _high_camera(view)
    if high_camera and t < 5.55:
        _high_arrival_detail(view, t)
    elif t < 2.79:
        # A low, broadside tracking shot picks up the spring travel as
        # the nose drops. Let the car gain a little ground on the lens.
        brake = ease(t, 1.29, 2.71)
        side = view.origin[1]
        lens(
            view, (x + 2.05, 6.89, 1.28 - 0.51 * brake), (x + 0.47 - 0.42 * brake, side, 0.54), 6.18
        )
    elif t < 3.68:
        lens(view, (1.1, 1.06, 1.24), (3.16, -1.39, 1.33), 3.26)
    elif t < 4.67:
        lens(view, (3.49, 1.21, 0.50), (1.68, -0.38, 0.39), 3.46)
    elif t < 5.55:
        lens(view, (0.76, -1.08, 0.315), (1.40, -1.00, 0.39), 1.18)
    elif t < 8.35:
        # Continue through the hand-off in a single shot. The camera picks
        # up the mechanics' faces before following the two loaded tyres.
        travel = ease(t, 5.93, 7.52)
        lens(
            view,
            (0.37, 0.63, 2.14),
            (-0.95 + 1.09 * travel, -1.32 - 0.15 * travel, 0.70),
            3.77 + 1.77 * travel,
        )
    elif t < 9.24:
        lens(view, (-0.61, -0.37, 1.97), (-1.06, -1.24 + 0.34 * ease(t, 8.55, 9.18), 0.55), 2.82)
    elif t < 10.36:
        # The fitters take a hand off the hubs and brace either side of
        # the cockpit. Open out to catch both front signals.
        wide = ease(t, 9.64, 10.53)
        lens(view, (3.19, -0.085, 2.45), (0.18 + 0.22 * wide, 0, 0.71), 5.36 + 1.62 * wide)
    elif t < 11.079:
        # Keep the last glove and the chief's answer in the same frame.
        if high_camera:
            _chief_release(view)
        else:
            lens(view, (-2.71, -1.14, 1.72), (0.84, -0.45, 1.02), 5.67)
    elif t < 12.86:
        # Stay wide enough to see the rear jack duck and the mechanics
        # turn away from the exhaust, then close up as the tyres bite.
        sweep = ease(t, 11.32, 12.59)
        height = 2.35 - 0.22 * sweep if high_camera else 2.11 - 0.67 * sweep
        lens(
            view,
            (x - 5.83 + 1.12 * sweep, -0.79 + sweep, height),
            (x + 0.1, view.origin[1], 0.74 - 0.15 * sweep),
            7.0 - 1.90 * sweep,
        )
    else:
        follow = ease(t, 12.86, 14.95)
        side = view.origin[1]
        height = 2.93 - (0.95 if high_camera else 1.84) * follow
        lens(
            view,
            (x - 4.29 - 2.2 * follow, side - 4.35, height),
            (x + 0.38, side, 0.52),
            6.22 + 0.99 * follow,
        )


@lru_cache(maxsize=12)
def _font(points, italic):
    return pg.font.SysFont("Arial", points, bold=True, italic=italic)


@lru_cache(maxsize=100)
def _caption(label, points, colour, italic=True):
    return _font(points, italic).render(label, True, colour)


def title(screen, t, replay):
    """Compact, keyed TV captions. The stopwatch is driven by the pit clock."""
    navy = (10, 23, 52)
    yellow = (255, 208, 55)
    white = (253, 252, 241)
    red = (215, 45, 34)
    shadow = (6, 10, 20)

    def lettering(x, y, label, points=26, colour=white):
        screen.blit(_caption(label, points, shadow), (x + 2, y + 2))
        screen.blit(_caption(label, points, colour), (x, y))

    if replay:
        pg.draw.rect(screen, shadow, (58, 43, 148, 34))
        pg.draw.rect(screen, navy, (55, 40, 148, 34))
        pg.draw.rect(screen, red, (55, 40, 7, 34))
        for x in [74, 85]:
            pg.draw.polygon(screen, yellow, ((x, 49), (x + 10, 57), (x, 65)))
        lettering(102, 43, "REPLAY", 22)
        if t < ENTRY + 0.67 or t >= ENTRY + 7 - 0.3:
            # Use the distance covered in a full-speed frame, including
            # the lateral move off the fast lane, even on the slow replay.
            def travel(at):
                return distance(min(0, at - ENTRY) + max(0, at - ENTRY - 7))

            x0 = travel(t - 0.5 / FPS)
            x1 = travel(t + 0.5 / FPS)
            speed = np.hypot(x1 - x0, lane_y(x1) - lane_y(x0)) * FPS * 3.6
            pg.draw.rect(screen, shadow, (206, 43, 115, 34))
            pg.draw.rect(screen, navy, (203, 40, 115, 34))
            pg.draw.line(screen, (145, 166, 185), (204, 46), (204, 68))
            label = str(round(speed))
            lettering(252 - _font(24, True).size(label)[0], 42, label, 24, yellow)
            lettering(258, 47, "km/h", 17)
        return
    if t < 0.42 or t >= 14.28:
        return
    elapsed = min(7, max(0, t - ENTRY))
    stamp = f"{int(10 * elapsed + 1e-4) * 0.1:.1f}"
    # Hard edges, a colour keyline and a single short wipe on and off.
    reveal = ease(t, 0.42, 0.61) - ease(t, 14.10, 14.28)
    x, y = 56, 620
    screen.set_clip((54, y - 25, round(430 * reveal), 88))
    for dx, dy, colour in [(4, 4, shadow), (0, 0, navy)]:
        pg.draw.polygon(
            screen,
            colour,
            [
                (x + dx + 14, y + dy),
                (x + dx + 389, y + dy),
                (x + dx + 375, y + dy + 48),
                (x + dx, y + dy + 48),
            ],
        )
    pg.draw.polygon(screen, yellow, [(70, y), (138, y), (124, y + 48), (56, y + 48)])
    pg.draw.polygon(screen, red, [(142, y), (151, y), (137, y + 48), (128, y + 48)])
    pg.draw.line(screen, (158, 173, 193), (154, y + 1), (443, y + 1), 2)
    screen.blit(_caption("07", 33, navy), (78, y + 4))
    lettering(155, y + 10, "WREN RACING", 23)
    pg.draw.line(screen, (153, 169, 188), (343, y + 8), (334, y + 39), 2)
    lettering(355, y + 6, stamp, 30, yellow)
    lettering(402, y + 13, "s", 21)
    screen.set_clip(None)


def record(sample=False, replay=False, *, catgirls=False, schoolgirls=False, maids=False):
    pg.font.init()
    size = (1280, 720)
    w, h = size
    pixels = bytearray(w * h * 4)
    gp = setup()
    gpu = _GPU(None, pixels)
    print(gpu.device, flush=True)
    stream = None
    start, speed, seconds = (1.0, 0.5, 28) if replay else (0, 1, ENTRY + 7 + EXIT)
    name = "Wren DF-89 pit crew close-ups" if replay else "Wren DF-89 animated pit stop"
    output = OUTPUT
    options = {"catgirls": catgirls, "schoolgirls": schoolgirls}
    if maids:
        output = MAIDS_OUTPUT
        options = {"maids": True}
    elif schoolgirls:
        output = SCHOOLGIRLS_OUTPUT
    elif catgirls:
        output = CATGIRLS_OUTPUT
    sample_dir = ROOT / "tmp" if output == OUTPUT else output
    output.mkdir(exist_ok=True, parents=True)
    try:
        if sample:
            frames = [
                0,
                1.6,
                2.29,
                2.84,
                3.13,
                3.47,
                3.65,
                4.03,
                4.46,
                4.73,
                5.11,
                5.53,
                5.77,
                6.14,
                6.51,
                6.94,
                7.27,
                7.88,
                8.26,
                8.53,
                8.88,
                9.22,
                9.71,
                9.96,
                10.28,
                10.63,
                10.99,
                11.19,
                11.54,
                11.79,
                12.35,
                12.55,
                13.24,
                14.96,
            ]
            frames = [t for t in frames if start <= t <= start + seconds * speed]
        else:
            frames = start + speed * np.arange(int(seconds * FPS)) / FPS
            command = [
                get_ffmpeg_exe(),
                "-v",
                "error",
                "-y",
                "-f",
                "rawvideo",
                "-pix_fmt",
                "rgb0",
                "-s",
                f"{w}x{h}",
                "-r",
                str(FPS),
                "-i",
                "pipe:0",
            ]
            if AUDIO.is_file():
                effects = "asetrate=24000,aresample=48000," if replay else ""
                effects += f"afade=t=in:d=0.04,afade=t=out:st={seconds - 0.18}:d=0.18"
                command.extend(
                    [
                        "-ss",
                        str(start),
                        "-t",
                        str(seconds * speed),
                        "-i",
                        str(AUDIO),
                        "-c:a",
                        "aac",
                        "-b:a",
                        "224k",
                        "-af",
                        effects,
                    ]
                )
            command.extend(
                [
                    "-c:v",
                    "libx264",
                    "-preset",
                    "medium",
                    "-threads",
                    "3",
                    "-x264-params",
                    "rc-lookahead=18",
                    "-crf",
                    "21",
                    "-pix_fmt",
                    "yuv420p",
                    "-movflags",
                    "+faststart",
                    str(output / (name + " 720p60 CRF21.mp4")),
                ]
            )
            stream = subprocess.Popen(command, stdin=subprocess.PIPE)
        # Sample fast hands as well as passing lane markings. A short
        # shutter keeps the glove edges legible when the gun recoils.
        source = np.frombuffer(pixels, dtype=np.uint8)
        exposure = np.empty(len(source), dtype=np.uint16)
        for index, t in enumerate(frames):
            if not sample and index % 180 == 0:
                print(f"{name}  {index}/{len(frames)}", flush=True)
            travel = max(0, ENTRY - t, t - ENTRY - 7)
            working = 3.4 < t < 11.76 and not replay
            samples = 1 if sample else 1 + max(working, round(2 * speed * min(1, travel / 1.8)))
            for j in range(samples):
                offset = ((j + 0.5) / samples - 0.5) * 0.29 * speed / FPS
                gp.race.elapsed = max(0, float(t + offset))
                gp.pits.tick()
                view = PitView(gp, 0, 0, size, **options)
                (detail if replay else shot)(view, gp.race.elapsed)
                gpu.draw(view, None, 0)
                if samples > 1:
                    if j == 0:
                        exposure[:] = source
                    else:
                        exposure += source
            if samples > 1:
                exposure += samples // 2
                np.floor_divide(exposure, samples, out=source, casting="unsafe")
            surface = pg.image.frombuffer(pixels, size, "RGBX")
            title(surface, t, replay)
            if sample:
                pg.image.save(
                    surface,
                    sample_dir / f"v9-{'close' if replay else 'lane'}{t:05.2f}.png",
                )
            else:
                stream.stdin.write(pixels)
    finally:
        gpu.close()
        if stream:
            stream.stdin.close()
            if stream.wait():
                raise ValueError("FFmpeg failed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample", action="store_true")
    parser.add_argument("--detail", action="store_true")
    variants = parser.add_mutually_exclusive_group()
    variants.add_argument("--catgirls", action="store_true", help="use the Wren catgirl crew")
    variants.add_argument("--schoolgirls", action="store_true", help="use the Wren School Motor Club")
    variants.add_argument("--maids", action="store_true", help="use Wren Maid Service")
    args = parser.parse_args()
    if args.maids:
        record(args.sample, args.detail, maids=True)
    else:
        record(args.sample, args.detail, catgirls=args.catgirls, schoolgirls=args.schoolgirls)


if __name__ == "__main__":
    main()
