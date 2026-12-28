"""Check one dry, six-car race per circuit, plus a hilly import in both directions."""

import argparse
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ["OPENBLAS_NUM_THREADS"] = "1"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
import pygame as pg

from downforce.aero_desk import AeroDesk
from downforce.app import ASSETS, App
from downforce.car_mesh import wheel_mesh
from downforce.championship import CALENDAR
from downforce.draw import H, W
from downforce.identity import identity
from downforce.neural import DT
from downforce.pit_wall import CAMERAS, PitWall
from downforce.practice import Practice
from downforce.race_save import snapshot
from downforce.scene3d import Pose, transforms
from downforce.terrain import Terrain
from downforce.track import ROAD, Track
from tools.make_hill import build

CASES = (*CALENDAR, "Import", "Reverse")
OUTPUT = ROOT / "output" / "qa" / "circuits3d"
INTERVAL = round(4 / DT)


def load(app, folder, name):
    if name in CALENDAR:
        return Track(ASSETS / (name + ".png"))
    # Exercise the real PNG importer. Move the starting line and redraw the
    # centreline by hand on the reverse run to catch stale route assumptions.
    app.import_png(build(folder))
    reverse = name == "Reverse"
    if reverse:
        editor = app.editor
        route = editor.track.route
        app.action("manual")
        editor.points.extend((route[50:] + route[:50])[::8])
        app.action("trace")
        app.action("reverse")
    app.action("confirm")
    track = app.current
    if track.reverse != reverse or set(track.layers) != {"height", "surface"}:
        raise RuntimeError("Lost circuit direction or imported layers")
    return track


def survey(track, terrain):
    if any(track.surface_at(*gate.center) != ROAD for gate in track.gates):
        raise RuntimeError("Gate off the painted road")
    levels = terrain.sample(*np.asarray(track.route).T)
    spread = float(np.ptp(levels))
    if "height" in track.layers and spread < 20:
        raise RuntimeError("Missing hill on the imported circuit")
    return spread


def contact_error(gp, terrain):
    """Distance between the lowest point of each transformed tyre and the road below."""
    worst = 0
    for i, car in enumerate(gp.cars):
        pose = Pose.sample(i, car, terrain)
        body, *wheels = transforms(pose)
        if not np.isfinite(body).all():
            raise RuntimeError("Invalid body transform")
        for j, wheel in enumerate(wheels):
            tyre = wheel_mesh(j < 2)[:, :3]
            x, y, z = (tyre @ wheel[:3, :3].T + wheel[:3, 3]).T
            gap = float((z - terrain.sample(x, y)).min())
            if not abs(gap) < 0.02:
                raise RuntimeError(f"Wheel {j} on car {i + 7} misses the surface by {gap:.4f} m")
            worst = max(worst, abs(gap))
    return worst


def render(app, path, index):
    desk = app.desk
    mode = tuple(CAMERAS)[index % len(CAMERAS)]
    if index:
        app.key(pg.K_v)
    if index in (1, 3):
        app.key(pg.K_z)
    app.draw()
    if desk.render3d is None:
        raise RuntimeError(desk.view_error or "3D did not initialise")
    if desk.view_mode != mode or desk.classic:
        raise RuntimeError("Camera switch failed")
    if index <= 3:
        pg.image.save(app.canvas, path / f"{index} {CAMERAS[mode]}.png")


def run(app, practice, wings, terrain, folder, reference):
    """The reference steps physics directly. The replay uses normal app controls."""
    desk = PitWall(practice, 1, 1968, "dry", "off", exhibition=(1968, wings))
    app.desk, app.state = desk, "gp"
    rendered = reference is not None
    states = []
    device, error = "", 0
    try:
        desk.start()
        gp = desk.gp
        if rendered:
            folder.mkdir(parents=True, exist_ok=True)
            if not desk.enable_3d():
                raise RuntimeError(desk.view_error)
            device = f"{desk.render3d.device} / {desk.render3d.version}"
        while True:
            index = len(states)
            if not gp.race.done:
                if rendered:
                    render(app, folder, index)
                else:
                    error = max(error, contact_error(gp, terrain))
            state = snapshot(gp)
            if rendered and (index >= len(reference) or state != reference[index]):
                raise RuntimeError(f"Replay mismatch after tick {gp.steps}")
            states.append(state)
            if gp.race.done:
                break
            count = gp.countdown or INTERVAL
            if rendered:
                app.update(count * DT, {})
            else:
                for _ in range(count):
                    gp.step()
                    if gp.race.done:
                        break
            if index > 50:
                raise RuntimeError("Race stalled")
        if rendered and len(states) != len(reference):
            raise RuntimeError("Finish checkpoint mismatch")
        if any(t.laps != 1 for t in gp.race.timers) or any(t is None for t in gp.race.finish):
            raise RuntimeError(f"Incomplete race {gp.reasons}")
        if any(len(row) != 1 + len(gp.track.gates) for row in gp.race._stamps):
            raise RuntimeError("Missed timing gate")
        return gp, states, device, error
    finally:
        desk.disable_3d()
        app.state, app.desk = "garage", None


def benchmark(app, root, cases, headless):
    wings = AeroDesk(ASSETS).grid
    lines = [
        "DOWNFORCE / 1968 / Circuit checks",
        "Dry, six neural drivers, one lap, seed 1968, reliability off.",
        "Import = High Tor. Reverse = High Tor with a hand-traced route and new start.",
        "Rise is the height range along the centreline. Gap is the largest absolute",
        "tyre contact error sampling all 24 wheels at the grid, green and every 4 s.",
        "Headless checks only."
        if headless
        else "3D compared against headless race state at each sample and at the flag.",
        "",
        "Circuit           Metres  Rise(m)  Gap(mm)  Gates  Checks   Ticks  Winner(s)  Order",
    ]
    device = ""
    for name in cases:
        print(f"Checking {name}...", flush=True)
        track = load(app, root / "Imported", name)
        terrain = Terrain(track)
        rise = survey(track, terrain)
        practice = Practice(track)
        practice.run()
        with identity(1968, wings=wings):
            gp, states, _, error = run(app, practice, wings, terrain, root / name, None)
            if not headless:
                _, _, device, _ = run(app, practice, wings, terrain, root / name, states)
        order = " ".join(f"{i + 7:02}" for i in gp.race.order)
        winner = gp.race.finish[gp.race.winner]
        row = (
            f"{name:<16} {track.length:7.1f} {rise:8.2f} {error * 1000:8.2f}"
            f" {len(track.gates):6} {len(states):7} {gp.steps:7} {winner:10.3f}  {order}"
        )
        print(row, flush=True)
        lines.append(row)
    lines.append(f"\nPASS  {len(cases)} races / {6 * len(cases)} finishers")
    if device:
        lines.append(device)
    output = root / ("Headless.txt" if headless else "Comparison.txt")
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--headless", action="store_true", help="Skip OpenGL replay")
    parser.add_argument("--only", nargs="+", choices=CASES, default=CASES)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    pg.init()
    try:
        with TemporaryDirectory() as home:
            app = App(pg.display.set_mode((W, H)), Path(home))
            app.muted = True
            benchmark(app, args.output, args.only, args.headless)
    finally:
        pg.quit()


if __name__ == "__main__":
    main()
