"""Record one live F7 intervention from all the emergency specialist cameras."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pygame as pg

from downforce.adelaide import CIRCUIT
from downforce.adelaide_gp import AdelaideGP
from downforce.draw import INK, PAPER, RED, WHITE, H, W, text
from downforce.medical import DRILL_DRIVER
from downforce.sound import Motor
from downforce.track import Track
from tools.benchmark_audio import Recorder
from tools.preview_grid_crew import FPS, _record, record_preview

OUTPUT = ROOT / "output/Adelaide 1995/Emergency specialists"
TITLE = "Adelaide emergency specialists"


def _shots(job):
    # All times are linked to the actual radio call rather than the lap time.
    call = job.call
    yield (
        call.started + 1.01,
        14,
        (
            (1.15, "Fire engine", 0),
            (3.18, "Pump team", None),
            (5.14, "Incident commander", 1),
            (7.27, "Air crew", 2),
            (8.86, "Flight medic", None),
            (12.69, "Medical helicopter", 3),
        ),
    )
    yield call.nozzle_on - 0.17, 4.1, ((1.29, "Fire suppression", None),)
    yield job.ambulance - 0.98, 2, ((1.5, "Medical response", None),)
    yield (
        job.extract - 1.24,
        11.1,
        (
            (0.6, "Assessment", None),
            (2.71, "Extraction team", 4),
            (6.51, "Driver lift", 5),
            (7.86, "Stretcher handover", None),
            (10.0, "Transfer", None),
        ),
    )
    yield job.depart - 0.57, 3.1, ((1.65, "Ambulance", None),)
    yield (
        job.end + 0.01,
        14.7,
        (
            (2.31, "Winch operator", 6),
            (4.34, "Recovery driver", 7),
            (6.37, "Heavy recovery", 8),
            (7.97, "Medical centre", 9),
            (10.55, "Monitor nurse", 10),
            (13.17, "Doctor and nurse", 11),
        ),
    )


def _take(output, video=None, audio=None):
    if video:
        motor = Motor()
        motor.output = Recorder()
        audio.setparams((2, 2, motor.hz, 0, "NONE", ""))
    screen = pg.Surface((W, H))
    sheet = pg.Surface((1504, 3092))
    sheet.fill(PAPER)
    text(sheet, "DOWNFORCE", 24, 50, 52, "title", INK)
    text(
        sheet,
        "ADELAIDE   /   EMERGENCY SPECIALISTS",
        1480,
        50,
        26,
        "code",
        RED,
        "right",
    )
    run = AdelaideGP(Track(CIRCUIT))
    try:
        run.key(pg.K_F7)
        run.key(pg.K_SPACE)
        while run.elapsed < 80 and run.cam.incident is None:
            run.tick(0.25, 0, 0, 0)
        job = next((j for j in run.rescue.medical if j.driver == DRILL_DRIVER), None)
        if not job:
            raise RuntimeError(
                "The F7 medical drill requires the 3D Adelaide exhibition"
            )
        print("Incident", job.call, flush=True)
        for start, duration, marks in _shots(job):
            moments = {round(t * FPS): (title, index) for t, title, index in marks}
            for k in range(round(duration * FPS)) if video else moments:
                run.tick(max(0, start + k / FPS - run.elapsed), 0, 0, 0)
                run.view = run._circuit(screen, 0)
                if run.view is None or run.cam.incident != DRILL_DRIVER:
                    raise RuntimeError(
                        run.view_error or "Incident camera lost the drill car"
                    )
                if k in moments:
                    name, i = moments[k]
                    print(name, round(run.elapsed, 2), run.view.stage, flush=True)
                    pg.image.save(screen, output / (name + ".png"))
                    if i is not None:
                        x, y = 24 + 736 * (i % 2), 100 + 498 * (i // 2)
                        sheet.blit(pg.transform.smoothscale(screen, (720, 432)), (x, y))
                        text(sheet, f"{i + 1:02}", x, y + 460, 23, "code", RED)
                        text(
                            sheet,
                            name.upper(),
                            x + 54,
                            y + 460,
                            23,
                            "code",
                            INK,
                            spacing=2,
                        )
                if video:
                    audio.writeframesraw(_record(run, motor))
                    pg.draw.rect(screen, RED, (24, 22, 80, 38))
                    text(
                        screen,
                        f"#{DRILL_DRIVER + 7:02}",
                        64,
                        41,
                        21,
                        "code",
                        WHITE,
                        "center",
                    )
                    pg.draw.rect(screen, INK, (104, 22, 273, 38))
                    text(
                        screen,
                        run.view.stage,
                        121,
                        41,
                        18,
                        "code",
                        WHITE,
                        max_w=241,
                        spacing=1,
                    )
                    video.send(pg.image.tobytes(screen, "RGB"))
        pg.image.save(sheet, output / (TITLE + ".png"))
    finally:
        run.close()


def preview(output, movie=False):
    record_preview(output, movie, _take, TITLE + ".mp4")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--movie", action="store_true")
    args = parser.parse_args()
    preview(args.output, args.movie)
