"""Exercise a complete wet championship weekend and replay a saved pit queue."""

import argparse
import os
import sys
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
import pygame as pg

from downforce.app import ASSETS, App
from downforce.career import Career
from downforce.championship import CALENDAR, Season
from downforce.delegation import Delegation
from downforce.draw import H, W
from downforce.identity import PAINTS
from downforce.race_save import snapshot
from downforce.stint import WET
from downforce.storm import Conditions
from downforce.technology import BARE, trim
from downforce.weather import Weather

OUTPUT = ROOT / "output/qa/weekend3d"


def check(condition, problem):
    if not condition:
        raise RuntimeError(problem)


def action(app, *commands):
    for command in commands:
        app.action(command)
        check(not app.ttl, f"{command} failed. {app.notice}")


def launch(home, gpu, career=False):
    app = App(pg.display.get_surface(), home)
    app.muted = True
    app.want_3d = gpu
    app.key(pg.K_k if career else pg.K_c)
    if career:
        action(app, "calendar")
    action(app, "enter-round")
    check(app.state == "gp", app.notice)
    return app


def capture(app, folder, label, gpu=None):
    app.draw()
    app.present()
    if gpu is not None:
        d = app.desk
        active = d.render3d is not None and not d.classic
        check(active == gpu, f"Unexpected renderer in {label}. {d.view_error}")
    pg.image.save(app.canvas, folder / f"{label}.png")


def chase(app, folder, name):
    """Exercise both camera controls before returning to the pit wall."""
    d = app.desk
    for _ in range(3):
        if d.view_mode != 1:
            app.key(pg.K_v)
    app.key(pg.K_z)
    capture(app, folder, name, True)
    check(d.wide_view and d.view_mode == 1, "No expanded chase camera")
    app.key(pg.K_z)


def timed(app, folder, gpu, wings=BARE):
    d = app.desk
    for session in ("practice", "qualify"):
        action(app, session, "session-rain")
        if session == "practice":
            action(app, "laps-1")
        action(app, "launch")
        run = d.weekend.run
        check(d.phase == "timed" and run.weather.wet, f"No wet {session}")
        check(run.wings == wings and all(s.compound == WET for s in run.stints), "Setup lost")
        app.update(26 if session == "practice" else 70, {})
        check(d.focus in run.active, "No active car to follow")
        capture(app, folder, session, gpu)
        if gpu:
            before = run.elapsed
            for key in (pg.K_v, pg.K_z):
                app.key(key)
            capture(app, folder, f"{session} expanded", True)
            check(d.wide_view and run.elapsed == before, "Timed camera changed the clock")
            for key in (pg.K_z, pg.K_x):
                app.key(key)
            capture(app, folder, f"{session} software", False)
            app.key(pg.K_x)
            capture(app, folder, f"{session} resumed", True)
        app.update(300, {})
        check(d.phase == "times" and all(run.best), f"Missing {session} times")
        capture(app, folder, f"{session} times")
    check(d.weekend.learned == [1] * 6, "Missing practice credit")
    grid = d.weekend.grid
    check(all(len(row) == 3 for row in grid.times), "Incomplete qualifying")
    action(app, "to-grid", "lights")
    gp = d.gp
    check(gp.start == grid.order and gp.wings == wings, "Lost grid order or wings")
    check(gp.field == grid.field and gp.teams == grid.teams, "Entrants changed")
    check(all(s.compound == WET for s in gp.stints), "Grid lost its wet tyres")
    capture(app, folder, "Grid", gpu)
    if gpu:
        chase(app, folder, "Starting line")
    return grid


def queue_save(home, root, gpu):
    # This ordinary season seed contains a latent engine fault in car 07.
    # All damage and retirement events come from normal race simulation.
    Season(1079, 5, "rain", "normal").save(home / "season.json")
    app = launch(home, gpu)
    grid = timed(app, root, gpu)
    gp = app.desk.gp
    action(app, "pace-0-2")
    app.update(9, {})
    capture(app, root, "Spray", gpu)
    if gpu:
        chase(app, root, "Spray expanded")
    for i in (0, 1):
        action(app, f"box-{i}", "now", "tyre-3", "commit")
    for _ in range(170):
        app.update(0.5, {})
        if any(v and v.phase == "queue" for v in gp.pits.visits[:2]):
            break
    else:
        raise RuntimeError("Neither team car queued at the shared stall.")
    queued = next(i for i, v in enumerate(gp.pits.visits[:2]) if v and v.phase == "queue")
    action(app, f"watch-{1 - queued}")
    capture(app, root, "Pit service", gpu)
    action(app, f"watch-{queued}")
    capture(app, root, "Pit queue", gpu)
    device = app.desk.render3d.device if gpu else None
    before = snapshot(gp)
    action(app, "menu", "garage", "quit")
    saved = Season.load(home / "season.json")
    check(saved.checkpoint["race"] == before, "Pit queue did not survive save")
    return saved, grid, device


def resume(saved, grid, home, root, gpu):
    # Both launches start from separate copies of one on-disk championship.
    saved.save(home / "season.json")
    app = launch(home, gpu)
    d, gp = app.desk, app.desk.gp
    check(d.paused and d.phase == "live", "Save did not reopen paused")
    check(d.weekend.grid.times == grid.times and gp.start == grid.order, "Grid changed on reload")
    check(d.weekend.learned == [1] * 6, "Practice credit changed on reload")
    app.update(2, {})
    check(snapshot(gp) == saved.checkpoint["race"], "Queue state changed on reload")
    label = "3D" if gpu else "Software"
    capture(app, root, f"{label} suspended", gpu)
    action(app, "freeze")
    checks = []
    for i in range(1, 101):
        app.update(2, {})
        if d.phase == "result":
            break
        if i == 10:
            action(app, "watch-0")
            capture(app, root, f"{label} rejoined", gpu)
            if gpu and d.view_mode == 0:
                app.key(pg.K_v)
        if i == 25:
            check(gp.health[0].leaking and gp.hazards, "No oil from the worn engine")
            capture(app, root, f"{label} oil leak", gpu)
            if gpu:
                app.key(pg.K_z)
                capture(app, root, "Engine trouble", True)
                app.key(pg.K_z)
        if i == 35:
            check(0 in gp.race.retired, "Engine failure did not retire car 07")
            capture(app, root, f"{label} retirement", gpu)
        if i % 5 == 0:
            checks.append(snapshot(gp))
    check(d.phase == "result", "Race failed to finish")
    checks.append(snapshot(gp))
    check(gp.reasons[0] == "Engine failure", "Unexpected retirement")
    check(all(gp.pits.history[:2]) and gp.pits.history[1][0].wait > 0, "Pit history lost")
    capture(app, root, f"{label} classification")
    action(app, "drivers")
    capture(app, root, f"{label} drivers")
    action(app, "teams")
    capture(app, root, f"{label} teams")
    action(app, "quit")
    season = Season.load(home / "season.json")
    check(len(season.records) == 1 and season.checkpoint is None, "Round did not score once")
    record = season.records[0]
    check(record.grid == tuple(grid.order) and record.qualifying == tuple(grid.best), "Wrong grid")
    drivers = season.standings()
    teams = season.standings(True)
    check(all(row.points == record.points[row.index] for row in drivers), "Driver score mismatch")
    for row in teams:
        j = row.index * 2
        check(row.points == sum(record.points[j : j + 2]), "Constructor score mismatch")
    return checks, season, gp


def showers(home, root, gpu):
    """Measure the wet front and compare with the same road without passing cars."""
    print("Tracking the drying line", flush=True)
    root.mkdir(exist_ok=True)
    Season(128, 3, "showers", "off").save(home / "season.json")
    app = launch(home, gpu)
    action(app, "fast-q")
    app.update(20, {})
    action(app, "to-grid", "lights")
    gp = app.desk.gp
    water = gp.weather
    control = Weather(gp.track, water.forecast)
    app.update(3, {})
    reports = [
        "",
        "Goldstone showers    /    Three laps, seed 128",
        "Mean line water with traffic compared with the same forecast and drainage on an empty circuit.",
        "Seconds    Rain    Line    Empty    Advice",
    ]
    samples = {}
    last = 0
    for seconds in (0, 20, 40, 70, 85, 100):
        app.update(seconds - last, {})
        last = seconds
        check(not gp.race.done and abs(gp.race.elapsed - seconds) < 1e-6, "Showers clock mismatch")
        # Match the simulation's four updates per second, without any traffic.
        while control.elapsed + 0.25 < water.elapsed + 1e-7:
            control.update(control.elapsed + 0.25)
        check(abs(control.elapsed - water.elapsed) < 1e-6, "Unsynchronised control weather")
        focus = next(i for i in gp.race.order if i in gp.race.active and not gp.pits.visits[i])
        action(app, f"watch-{focus}")
        data = Conditions.sample(gp, focus)
        if seconds:
            film = np.frombuffer(data.film, dtype="u1").reshape(water.grid.shape)
            check(
                np.max(np.abs(film / 255 - water.grid)) <= 0.5 / 255 + 1e-7,
                "Water texture lost drainage or traffic",
            )
        samples[seconds] = water.rain, water.water, control.water, water.wet
        reports.append(
            f"{seconds:>7}   {water.rain:>5.1%}   {water.water:>5.1%}    "
            f"{control.water:>5.1%}    {'Wet' if water.wet else 'Dry'}"
        )
        before = snapshot(gp)
        capture(app, root, f"{seconds:03} wall", gpu)
        if gpu:
            chase(app, root, f"{seconds:03} chase")
        check(snapshot(gp) == before, "Drawing weather changed the race")
    check(samples[0][1] == 0 and samples[40][0] > 0.8, "Rain failed to arrive")
    check(samples[70][0] == 0 and samples[70][3], "Wet road lost when rain stopped")
    check(samples[85][1] < samples[85][2] - 0.01, "No traffic-dependent drying line")
    check(samples[100][1] < 0.2 and not samples[100][3], "Slick crossover missing")
    action(app, "quit")
    return reports


def make_career(home):
    career = Career(1967, "Amber Works", 2, laps=1, weather="rain", reliability="off")
    for seat in (0, 1):
        career.sign(seat, seat, 30, 0, 3)
    career.register()
    for name in CALENDAR:
        job = Delegation(career, ASSETS)
        print("Delegating", name, flush=True)
        if not job.practice.done.wait(90) or not job.run_slice(240):
            raise RuntimeError(f"Delegated season stalled at {name}.")
        career.record(job.gp, job.qualifying)
    career.advance()
    career.aero.commission(career, "aero-rig")
    career.aero.commission(career, "aero")
    left, right = career.aero.wings[:2]
    career.aero.apply(career, [replace(left, front=3, rear=3), replace(right, front=1, rear=1)])
    career.register()
    career.save(home / "career.json")


def career_weekend(home, root, gpu):
    career = Career.load(home / "career.json")
    wings = career.aero.wings
    check(career.year == 1968 and wings[0] != wings[1], "Expected two different wing trims")
    app = launch(home, gpu, True)
    grid = timed(app, root, gpu, wings)
    app.update(10, {})
    capture(app, root, "Career wet start", gpu)
    if gpu:
        for index in (0, 1):
            action(app, f"watch-{index}")
            chase(app, root, f"Wing trim 0{7 + index}")
    state = snapshot(app.desk.gp)
    action(app, "quit")
    app = launch(home, gpu, True)
    gp = app.desk.gp
    check(app.desk.paused and snapshot(gp) == state, "Career restore changed race state")
    check(gp.wings == wings and gp.field == career.market.entries, "Changed roster or wings")
    check(app.book.career.paint == career.paint, "Career paint changed")
    check(tuple(c.wing for c in gp.cars) == wings and gp.start == grid.order, "Race setup changed")
    capture(app, root, "Career restored", gpu)
    action(app, "freeze")
    app.update(160, {})
    check(app.desk.phase == "result", "Career race did not finish")
    capture(app, root, "Career result")
    action(app, "quit")
    result = Career.load(home / "career.json")
    check(len(result.season.records) == 1 and result.aero.rounds[0] == wings, "Bad career archive")
    return (
        f"Career passed    /    {career.year} {career.teams[0]}    /    {PAINTS[career.paint][0]}    /    "
        f"07 {trim(wings[0])}    /    08 {trim(wings[1])}"
    )


def benchmark(home, root, gpu, career):
    root.mkdir(parents=True, exist_ok=True)
    print("Running championship sessions", flush=True)
    saved, grid, device = queue_save(home / "race", root, gpu)
    baseline, standings, gp = resume(saved, grid, home / "software", root, False)
    lines = [
        "DOWNFORCE    /    Wet weekend check    /    1967 Goldstone    /    Seed 1079",
        "One wet practice lap, three qualifying attempts, five wet race laps, normal reliability.",
        "Both drivers called in for wet tyres on lap one. Car 07 pushed from the start.",
        "All faults and incidents arose during the simulation. No injected failures.",
        f"Saved while car 08 queued at tick {saved.checkpoint['race']['director']['steps']:,}.",
        f"Car 08 waited {gp.pits.history[1][0].wait:.3f} s at the shared pit stall.",
        f"Car 07 retired after {next(t for t, i, msg in gp.reliability.log if i == 0 and msg == 'Engine failure'):.3f} s with engine failure.",
    ]
    if gpu:
        print("Replaying checkpoint in 3D", flush=True)
        replay, table, _ = resume(saved, grid, home / "graphics", root, True)
        check(replay == baseline, "Race state differs between displays")
        check(table.to_dict() == standings.to_dict(), "Official race reports differ")
        for teams in (False, True):
            check(table.standings(teams) == standings.standings(teams), "Standings differ")
        lines.append(f"Renderer    /    {device}")
        lines.append(
            f"Software and 3D matched at reload and {len(replay)} subsequent snapshots including the flag."
        )
    else:
        lines.append("Software-only pass. No GPU comparison.")
    race = standings.records[0]
    lines.extend(["", "No   Driver             Best Q (s)    Grid    Result               Points"])
    for i in race.order:
        result = f"{race.finish[i]:.6f} s" if race.finish[i] else race.reasons[i]
        lines.append(
            f"{7 + i:02}   {gp.field[i].name:<16} {race.qualifying[i]:10.6f}    "
            f"{race.grid.index(i) + 1:4}    {result:<20} {race.points[i]:>4}"
        )
    lines.extend(["", "Constructors"])
    for row in standings.standings(True):
        lines.append(f"{gp.teams[row.index]:<20} {row.points:>3} points")
    lines.extend(showers(home / "showers", root / "Showers", gpu))
    if career:
        make_career(home / "career")
        (root / "Career").mkdir(exist_ok=True)
        lines.extend(["", career_weekend(home / "career", root / "Career", gpu)])
    report = "\n".join([*lines, "", "PASS", ""])
    (root / ("Comparison.txt" if gpu else "Software.txt")).write_text(report, encoding="utf8")
    print(report, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--software-only", action="store_true", help="Omit all OpenGL checks.")
    parser.add_argument(
        "--career", action="store_true", help="Delegate 1967 then resume a winged 1968 race."
    )
    args = parser.parse_args()
    if args.software_only:
        os.environ["DOWNFORCE_SOFTWARE"] = "1"
    pg.init()
    try:
        pg.display.set_mode((W, H))
        scratch = ROOT / "build/weekendqa"
        scratch.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=scratch) as temp:
            benchmark(Path(temp), args.output, not args.software_only, args.career)
    finally:
        pg.quit()


if __name__ == "__main__":
    main()
