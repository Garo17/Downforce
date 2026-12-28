"""Measure the real 26-car opening and repeat matched cameras with the cast hidden."""

import os
import sys
from pathlib import Path
from time import perf_counter

import numpy as np
import pygame as pg

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce.adelaide import CIRCUIT
from downforce.adelaide_gp import AdelaideGP
from downforce.draw import H, W
from downforce.grid_walk import DURATION
from downforce.track import Track


def report(label, times):
    median, high = np.percentile(times, (50, 95)) * 1000
    print(
        f"{label}: median {median:.2f} ms, p95 {high:.2f} ms, mean rate {1 / np.mean(times):.1f} fps"
    )


def measure():
    os.environ["SDL_VIDEODRIVER"] = os.environ["SDL_AUDIODRIVER"] = "dummy"
    pg.init()
    screen = pg.display.set_mode((W, H))
    start = perf_counter()
    session = AdelaideGP(Track(CIRCUIT))
    try:
        loaded = perf_counter()
        session.draw(screen, False)
        if session.cam.grid_time is None:
            raise RuntimeError(session.view_error or "Grid walk unavailable")
        renderer = session.render3d
        ready = perf_counter()
        print(renderer.device, renderer.quality.name, screen.get_size())
        print(
            f"First frame {ready - start:.2f} s including {loaded - start:.2f} s session setup",
            flush=True,
        )
        active, alone, complete = [], [], []
        # Synthetic time samples every shot at the same positions on every run.
        # No video encoder, audio mixer, window scaling or frame cap in the loop.
        for i in range(270):
            t0 = perf_counter()
            if i:
                session.tick(DURATION / 270, 0, 0, 0)
            session.draw(screen, False)
            if session.view_error:
                raise RuntimeError(session.view_error)
            complete.append(perf_counter() - t0)
            view = session.view
            if not view.actors or i % 6:
                continue
            cast = view.actors
            for show in (True, False) if i % 12 else (False, True):
                view.actors = cast if show else {}
                before = perf_counter()
                renderer._submit(screen, view, session._parked_poses, 0, None)
                (active if show else alone).append(perf_counter() - before)
            view.actors = cast
        report("3D session including HUD", complete)
        report("Renderer with characters", active)
        report("Renderer without characters", alone)
        session.tick(DURATION / 270, 0, 0, 0)
        session.draw(screen, False)
        if (
            session.cam.grid_time is not None
            or session.countdown != 360
            or session.view_error
        ):
            raise RuntimeError(
                session.view_error or "Start lights did not receive a clean handoff"
            )
        session.tick(3.1, 0, 0, 0)
        session.draw(screen, False)
        if session.view_error or not session.race.ticks:
            raise RuntimeError(session.view_error or "Race did not start")
        print("Cockpit, lights and race start passed")
    finally:
        session.close()
        pg.quit()


if __name__ == "__main__":
    measure()
