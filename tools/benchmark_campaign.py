"""Replay a full GP1 campaign race with no frames, software frames and OpenGL frames.

The default run generates 40 historical heats from scratch. To reuse earlier
results, pass a GP1 career save or a JSON object with the completed historical
cup (``cup``) and its per-driver learning snapshots (``profiles``).
"""

import argparse
import json
import os
import platform
import sys
from contextlib import ExitStack
from dataclasses import dataclass
from hashlib import blake2b
from pathlib import Path
from shutil import copyfile
from struct import Struct
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ["OPENBLAS_NUM_THREADS"] = "1"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pygame as pg

from downforce import race_learning
from downforce.app import ASSETS, App
from downforce.career import Career
from downforce.draw import H, W
from downforce.driver_learning import DriverLearning
from downforce.grand_prix import DISTANCES
from downforce.neural import DT, weights
from downforce.paddock.records import load
from downforce.paddock.series import Cup
from downforce.race_save import snapshot

HZ = round(1 / DT)
COMMAND = Struct("<IB3d")


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def progress(message):
    print(message, file=sys.stderr, flush=True)


def peak_rss():
    """Peak resident process memory in bytes, including native allocations."""
    if sys.platform == "win32":
        import ctypes as ct
        from ctypes import wintypes as wt

        class MemoryCounters(ct.Structure):
            _fields_ = [
                ("cb", wt.DWORD),
                ("PageFaultCount", wt.DWORD),
                *[
                    (name, ct.c_size_t)
                    for name in (
                        "PeakWorkingSetSize",
                        "WorkingSetSize",
                        "QuotaPeakPagedPoolUsage",
                        "QuotaPagedPoolUsage",
                        "QuotaPeakNonPagedPoolUsage",
                        "QuotaNonPagedPoolUsage",
                        "PagefileUsage",
                        "PeakPagefileUsage",
                    )
                ],
            ]

        kernel = ct.WinDLL("kernel32", use_last_error=True)
        psapi = ct.WinDLL("psapi", use_last_error=True)
        kernel.GetCurrentProcess.restype = wt.HANDLE
        process_memory = psapi.GetProcessMemoryInfo
        process_memory.argtypes = [wt.HANDLE, ct.POINTER(MemoryCounters), wt.DWORD]
        process_memory.restype = wt.BOOL
        data = MemoryCounters(cb=ct.sizeof(MemoryCounters))
        if not process_memory(kernel.GetCurrentProcess(), ct.byref(data), data.cb):
            raise ct.WinError(ct.get_last_error())
        return data.PeakWorkingSetSize
    if sys.platform.startswith("linux"):
        from resource import RUSAGE_SELF, getrusage

        return getrusage(RUSAGE_SELF).ru_maxrss * 1024
    return None


def time_support(career, path):
    """Bank the actual championship or junior heats using the production race worker."""
    world = career.world
    ticks = count = 0
    start = perf_counter()
    while world.due(career):
        job = world.support_race(career, ASSETS)
        job.run()
        world.classify(career, job)
        career.save(path)
        ticks += job.entry.clocks
        count += 1
        progress(
            f"  {job.year} {job.track} | {job.entry.winner} | {perf_counter() - start:.1f} s elapsed"
        )
    return count, ticks * DT, perf_counter() - start


def import_prehistory(career, path):
    """Reuse a completed support cup and its learned policies from a previous run."""
    world = career.world
    saved = json.loads(path.read_bytes())
    past = load(Cup, saved["cup"])
    require(
        past.seed == world.past.seed and past.done and not past.junior,
        "Prehistory must be a completed GP1 support cup for the same seed.",
    )
    world.past = past
    world.memories.update(
        {name: DriverLearning.from_dict(data).to_dict() for name, data in saved["profiles"].items()}
    )
    past.legacy(career, world.config)
    world.founded = True
    world.open_season(career)


def start_career(args, home):
    path = home / "career.json"
    if args.career_save:
        career = Career.load(args.career_save)
        require(
            career.world
            and career.world.founded
            and not career.winter
            and not career.season.complete,
            "Use a registered GP1 campaign with an open round.",
        )
        career.world.locate(career, args.career_save.parent)
        career.save(path, fresh=True)
        print("Founding history loaded from a GP1 save. Generation time is unavailable.")
    else:
        start = perf_counter()
        career = Career(args.seed, "Team Eclipse", laps=args.laps)
        career.start_campaign(home)
        career.save(path, fresh=True)
        if args.prehistory:
            import_prehistory(career, args.prehistory)
            sim = sum(meeting.clocks for meeting in career.world.past.races) * DT
            print(
                f"Loaded {len(career.world.past.races)} historical heats ({sim:.3f} simulated s). "
                "Generation time is unavailable."
            )
        else:
            progress("Generating GP1 prehistory")
            count, sim, elapsed = time_support(career, path)
            print(
                f"Prehistory | {count} heats, {sim:.3f} simulated s in {elapsed:.3f} elapsed s "
                f"({sim / elapsed:.3f} simulated h/elapsed h)."
            )
        candidates = career.world.invitation.candidates(career)
        for i, driver in enumerate(candidates[:2]):
            career.sign(i, driver.id, max(30, driver.ask), 0, 1)
        career.register()
        career.save(path)
        print(f"Career creation through registration took {perf_counter() - start:.3f} s.")
    if career.world.due(career):
        progress("Running the actual junior programme before the GP1 round")
        count, sim, elapsed = time_support(career, path)
        print(
            f"Junior programme | {count} heats, {sim:.3f} simulated s in {elapsed:.3f} elapsed s."
        )
    return path


def open_round(home, content_home=None):
    app = App(pg.display.get_surface(), home)
    app.muted = True
    app.want_3d = False
    app.key(pg.K_k)
    require(app.book.career and not app.book.issue, app.book.issue or "Career did not open.")
    if content_home is not None:
        app.book.career.world.locate(app.book.career, content_home)
    # Enter through the career book, without presenting the loading card in headless runs.
    with app.book.context():
        app.desk = app.book.enter(team_engine=app.motor.team_engine)
    app.state = "gp"
    return app


def prepare_grid(home, content_home):
    start = perf_counter()
    app = open_round(home, content_home)
    desk = app.desk
    practice = desk.practice
    require(practice.route_policy is not None, "No competitive circuit policy was trained.")
    print(
        f"Round preparation took {perf_counter() - start:.3f} s, "
        f"including {practice.training_seconds:.3f} s in circuit policy training/cache lookup."
    )
    start = perf_counter()
    if desk.phase == "entry" and not desk.weekend.grid:
        progress(f"Qualifying six GP1 cars at {desk.track.path.stem}")
        learning = LearningTimer()
        app.action("fast-q")
        with patch.object(race_learning, "score", learning):
            while desk.phase == "timed" and not desk.paused and not desk.menu:
                app.update(10, {})
        require(
            desk.phase == "times" and desk.weekend.grid, app.notice or "Qualifying did not finish."
        )
        grid = desk.weekend.grid
        require(
            grid.done and all(
                status == "DONE" and len(times) == 3 or status == "STOP" and len(times) < 3 and reason
                for times, status, reason in zip(grid.times, grid.status, grid.reasons, strict=True)
            ), "Incomplete qualifying.",
        )
        for i, reason in enumerate(grid.reasons):
            if reason:
                print(f"Car {i + 7:02} stopped in qualifying after {len(grid.times[i])} laps. {reason}")
        print(
            f"GP1 qualifying took {perf_counter() - start:.3f} s, "
            f"including {learning.elapsed:.3f} s scoring experience."
        )
    if desk.phase != "live":
        require(
            desk.phase != "timed" and desk.weekend.grid is not None,
            "Use a weekend save before qualifying, after qualifying, or on the starting grid.",
        )
        app.action("to-grid")
        app.action("lights")
    gp = desk.gp
    require(
        desk.phase == "live" and not gp.steps and gp.countdown == 3 * HZ and not gp.driving,
        "The benchmark needs the entire race, starting before the lights.",
    )
    require(
        not gp.formation or not gp.formation.active,
        "Use a save before the formation lap is enabled.",
    )
    require(
        len(gp.cars) == 6 and gp.training is not None and gp.world_setup,
        "Expected six GP1 cars with individual learned policies.",
    )
    app.book.save_weekend(desk)
    return gp, app.book.career.seed, app.book.career.year, desk.round_no


def race_fingerprints(gp):
    return {
        field: blake2b(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()
        for field, value in snapshot(gp).items()
    }


class LearningTimer:
    """Time the live reinforcement updates inside the ordinary pack simulation."""

    def __init__(self):
        self.elapsed = 0.0
        self.score = race_learning.score

    def __call__(self, *args):
        start = perf_counter()
        self.score(*args)
        self.elapsed += perf_counter() - start


class InputTrace:
    """Fingerprint every controller output before the car physics consumes it."""

    def __init__(self, gp):
        self.gp = gp
        self.fingerprint = blake2b()
        self.count = 0

    def capture(self, i, controls):
        def record(*args):
            output = controls(*args)
            self.fingerprint.update(COMMAND.pack(self.gp.steps, i, *output))
            self.count += 1
            return output

        return record


@dataclass
class Replay:
    ticks: int
    frames: int
    gl_frames: int
    elapsed: float
    draw_seconds: float
    setup: float
    score_seconds: float
    windows: int
    commands: int
    device: str
    checks: dict
    finish: dict


def replay(app, mode, frame_ticks, reference=None, *, require_3d=False):
    desk, gp = app.desk, app.desk.gp
    require(snapshot(gp) == desk.season.checkpoint["race"], "The starting grid changed on reload.")
    setup = 0.0
    device = ""
    # A 1967 paper-timing desk opens on the map. Follow the same active car in all modes.
    desk.action(f"watch-{desk.focus}")
    if mode == "OpenGL":
        start = perf_counter()
        if not desk.enable_3d():
            require(not require_3d, f"OpenGL unavailable. {desk.view_error}")
            print(f"OpenGL unavailable. {desk.view_error}")
            return None
        require(desk.view_mode == 2 and not desk.overview, "Expected the overhead GP1 camera.")
        setup = perf_counter() - start
        device = f"{desk.render3d.device} (OpenGL {desk.render3d.version})"
    renderer = desk.render3d
    reference_checks = reference.checks if reference else {}
    checks = {}
    trace = InputTrace(gp)
    initial_windows = sum(profile.windows for profile in gp.training)
    learning = LearningTimer()
    frames = gl_frames = ticks = 0
    elapsed = draw_time = 0.0

    def verify():
        state = race_fingerprints(gp)
        state["controller trace"] = (trace.count, trace.fingerprint.hexdigest())
        if reference:
            require(
                ticks in reference_checks,
                f"{mode} reached an unexpected checkpoint at tick {ticks}.",
            )
            expected = reference_checks[ticks]
            changed = sorted(
                key for key in state.keys() | expected.keys() if state.get(key) != expected.get(key)
            )
            require(not changed, f"{mode} mismatch at tick {ticks}: {', '.join(changed)}.")
        checks[ticks] = state

    desk.action("freeze")  # A restored live save always opens paused.
    require(not desk.paused and not desk.menu, "Could not unpause the starting grid.")
    verify()
    checkpoint_ticks = 5 * HZ
    with ExitStack() as stack:
        stack.enter_context(patch.object(race_learning, "score", learning))
        for i, driver in enumerate(gp.pack.drivers):
            stack.enter_context(patch.object(driver, "controls", trace.capture(i, driver.controls)))
        while not gp.race.done:
            batch = min(frame_ticks, checkpoint_ticks - ticks % checkpoint_ticks)
            before = gp.steps - gp.countdown
            start = perf_counter()
            app.update(batch * DT, {})
            advanced = gp.steps - gp.countdown - before
            ticks += advanced
            official_stop = desk.menu == "officials"
            if official_stop:
                if gp.control.objectors and not gp.control.extended:
                    app.action("official-dispute")
                app.action("official-release")
            require(
                not (app.ttl or desk.paused or desk.menu), app.notice or "Race paused unexpectedly."
            )
            require(
                0 < advanced <= batch and (advanced == batch or gp.race.done or official_stop),
                f"{mode} skipped physics ticks at {ticks}.",
            )
            if mode == "Unrendered":
                elapsed += perf_counter() - start
            else:
                draw_start = perf_counter()
                last_timings = renderer.timings if renderer else None
                app.draw()
                app.present()
                end = perf_counter()
                frames += 1
                draw_time += end - draw_start
                elapsed += end - start
                if renderer:
                    require(
                        desk.render3d is renderer and not desk.classic and not desk.view_error,
                        f"OpenGL rendering fell back to software. {desk.view_error}",
                    )
                    gl_frames += renderer.timings is not last_timings
            if gp.race.done or ticks % checkpoint_ticks == 0:
                verify()
    require(not renderer or gl_frames, "OpenGL initialised but produced no race frames.")
    require(
        trace.count and gp.steps == gp.pack.ticks and gp.countdown == 0,
        "Expected a complete 120 Hz race with neural controller inputs.",
    )
    require(
        not reference or checks.keys() == reference_checks.keys(),
        f"{mode} missed race checkpoints.",
    )
    career = Career.load(app.book.path)
    require(
        not career.recovered
        and len(career.season.records) == desk.round_no
        and career.season.checkpoint is None,
        "The GP1 classification was not signed off and saved exactly once.",
    )
    finish = career.to_dict()
    if reference:
        require(finish == reference.finish, f"{mode} saved GP1 career state differs at the finish.")
    windows = sum(profile.windows for profile in gp.training) - initial_windows
    return Replay(
        ticks,
        frames,
        gl_frames,
        elapsed,
        draw_time,
        setup,
        learning.elapsed,
        windows,
        trace.count,
        device,
        checks,
        finish,
    )


def benchmark(args, scratch):
    start = perf_counter()
    weights()
    print(f"Bundled shared imitation model loaded in {perf_counter() - start:.3f} s.")
    grid_home = scratch / "grid"
    content_home = args.career_save.parent if args.career_save else None
    startup = perf_counter()
    path = start_career(args, grid_home)
    gp, seed, year, round_no = prepare_grid(grid_home, content_home)
    startup_seconds = perf_counter() - startup
    print(f"Startup through the saved starting grid took {startup_seconds:.3f} s in this run.")
    print(
        f"\n{year} GP1 round {round_no} at {gp.track.path.stem}, campaign seed {seed}, race seed {gp.seed}, "
        f"six cars, {gp.laps} laps, {gp.reliability.mode} reliability."
    )
    print(f"Forecast | {gp.weather.forecast.outlook()}.")
    del gp
    print(
        f"{platform.system()} {platform.release()}, Python {platform.python_version()}, "
        f"pygame-ce {pg.version.ver}, {W}x{H}, SDL {pg.display.get_driver()}, one OpenBLAS thread."
    )
    print(
        f"Fixed {HZ} Hz physics. One update and at most one frame every {args.frame_ticks} ticks, "
        "with an update boundary every five simulated seconds. Muted and uncapped."
    )
    print(
        "Replay timings include update, controller tracing, learning, normal race saves and presentation. "
        "Loading, renderer setup and checkpoint comparisons run outside the replay clock."
    )
    baseline = None
    passed = []
    modes = ["Unrendered", "Software"]
    if not args.software_only:
        modes.append("OpenGL")
    for mode in modes:
        progress(f"Replaying {mode}")
        home = scratch / mode
        home.mkdir()
        copyfile(path, home / path.name)
        app = open_round(home, content_home)
        try:
            result = replay(app, mode, args.frame_ticks, baseline, require_3d=args.require_3d)
            if result is None:
                continue
            sim = result.ticks * DT
            print(
                f"{mode} | {sim:.3f} simulated s in {result.elapsed:.3f} elapsed s, "
                f"{sim / result.elapsed:.3f} simulated h/elapsed h | {result.frames} frames, "
                f"{result.draw_seconds:.3f} s draw and present."
            )
            print(
                f"  Learning took {result.score_seconds:.3f} s to score race experience, "
                f"{result.windows} completed experience windows."
            )
            if result.device:
                print(
                    f"  {result.device}, {result.setup:.3f} s setup, {result.gl_frames} overhead OpenGL frames."
                )
            if baseline is None:
                baseline = result
                gp = app.desk.gp
                classification = [
                    (i, gp.field[i].name, gp.race.timers[i].laps, gp.race.finish[i], gp.reasons[i])
                    for i in gp.race.order
                ]
                del gp
            passed.append(mode)
        finally:
            app.desk.disable_3d()
    print(
        f"PASS ({' / '.join(passed)}) | {baseline.ticks:,} physics ticks including lights, "
        f"{baseline.commands:,} driver commands, "
        f"{len(baseline.checks)} race-save checkpoints and the saved career classification matched."
    )
    print("Pos  No  Driver                 Laps  Finish (s) / retirement")
    for pos, (i, name, laps, finish, reason) in enumerate(classification, 1):
        outcome = f"{finish:.6f}" if finish is not None else reason
        print(f"{pos:>3}  {i + 7:>02}  {name:<22}  {laps:>4}  {outcome}")
    peak = peak_rss()
    if peak is not None:
        print(
            f"Process resident memory peaked at {peak / 2**20:.1f} MiB across startup and all replays."
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument(
        "--prehistory", type=Path, help="Reuse an exported support cup and its driver profiles"
    )
    source.add_argument("--career-save", type=Path, help="Start from a registered GP1 career save")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--software-only", action="store_true", help="Skip the OpenGL replay")
    modes.add_argument(
        "--require-3d", action="store_true", help="Fail if a real OpenGL replay cannot run"
    )
    parser.add_argument("--seed", type=int, default=23198, help="New career seed (default 23198)")
    parser.add_argument(
        "--laps", type=int, choices=DISTANCES, default=3, help="New career distance (default 3)"
    )
    parser.add_argument(
        "--frame-ticks", type=int, default=30, help="Physics ticks per rendered frame (default 30)"
    )
    parser.add_argument(
        "--scratch-dir", type=Path, help="Parent for temporary saves (default system temp)"
    )
    args = parser.parse_args()
    if not 1 <= args.frame_ticks <= 5 * HZ:
        parser.error("--frame-ticks must be between 1 and 600")
    if not 0 <= args.seed < 2**32:
        parser.error("--seed must be a 32-bit unsigned integer")
    if args.scratch_dir:
        args.scratch_dir.mkdir(parents=True, exist_ok=True)
    pg.init()
    try:
        pg.display.set_mode((W, H))
        with TemporaryDirectory(prefix="downforce-gp1-", dir=args.scratch_dir) as home:
            benchmark(args, Path(home))
    finally:
        pg.quit()


if __name__ == "__main__":
    main()
