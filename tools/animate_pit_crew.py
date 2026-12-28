"""Export Wren's full slick-to-wet stop with python tools/animate_pit_crew.py."""

import argparse
import os
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce.adelaide_1989 import Car1989
from downforce.car_1989_mesh import NAVY, chassis
from downforce.car_mesh import suspension_mesh, wheel_mesh
from downforce.crew_motion import WheelChange, crew
from downforce.driver_1989_mesh import steering_mesh
from downforce.pit_approach import distance, lane_pose, rolling_wheel
from downforce.pit_apron import apron89
from downforce.pit_background import background
from downforce.pit_lock import centre_lock
from downforce.pit_traffic import traffic
from downforce.scene3d import WHEEL_NAMES, Pose, transforms
from downforce.stint import WET
from downforce.strategy import ENTRY, EXIT, tyre_seconds
from tools.crew_glb import write_animation

OUTPUT = ROOT / "output/Adelaide 1995/1989/Pit crew v9/Wren DF-89 animated pit stop.glb"
CATGIRLS_OUTPUT = OUTPUT.parent.with_name("Catgirls") / OUTPUT.name
SCHOOLGIRLS_OUTPUT = OUTPUT.parent.with_name("Schoolgirls") / OUTPUT.name
MAIDS_OUTPUT = OUTPUT.parent.with_name("Maids") / OUTPUT.name
FPS = 60
SERVICE = tyre_seconds(WET, False)


def _driver():
    """Bake #7's OpenGL atlas to vertex colours in its original row order."""
    with np.load(ROOT / "downforce/data/sigma_1989.npz") as model:
        data = np.pad(model["vertices"], ((0, 0), (0, 2)))
        atlas = model["rgb"]
        u, v = (data[:, 6:8] * atlas.shape[1::-1]).astype(int).T
        data[:, 6:9] = atlas[v, u] / 255
        return data[model["indices"]]


def frames(*, catgirls=False, schoolgirls=False, maids=False):
    """Include both endpoints, with time zero at the moment the car stops."""
    parked = Pose.sample(0, Car1989(0, 0, 0))
    body, *hubs = transforms(parked)
    fixed = {
        "DF-89/Chassis": chassis(7),
        "DF-89/Driver": _driver(),
        "DF-89/Steering": steering_mesh(),
        "DF-89/Suspension": suspension_mesh(body, hubs, 0, vintage=True, number=7, servicing=True),
    }
    ground = apron89(NAVY), np.eye(4)
    for tick in range(-round(ENTRY * FPS), round((SERVICE + EXIT) * FPS) + 1):
        seconds = tick / FPS
        change = WheelChange(seconds / SERVICE)
        travel = min(0, seconds) + max(0, seconds - SERVICE)
        car = lane_pose(replace(parked, z=change.lift), distance(travel), travel, seconds)
        car = replace(car, heave=car.heave + change.settling)
        body, *wheels = transforms(car)
        frame = {name: (vertices, body) for name, vertices in fixed.items()}
        for i, label in enumerate(WHEEL_NAMES):
            front = i < 2
            side = 1 if i % 2 else -1
            radius = hubs[i][2, 3]
            _, (sx, sy), _ = change.positions(front)
            active = wheels[i]
            if travel:
                rolling_wheel(active, car, i)
            else:
                change.position_wheel(active, i)
            spare = np.eye(4)
            spare[:3, 3] = sx, side * sy, radius
            change.position_spare(spare, i)
            # Keep each physical wheel on one node as the active set changes.
            old, new = (active, spare) if change.outgoing else (spare, active)
            for name, wet, model in (("slick", False, old), ("wet", True, new)):
                tyre = wheel_mesh(front, wet, vintage=True, number=7, servicing=True)
                frame[f"DF-89/{label} {name}"] = tyre, model
        for part in crew(
            change, NAVY, True, True, catgirls=catgirls, schoolgirls=schoolgirls, maids=maids
        ):
            frame[part.name] = part.vertices, part.model
        for i, label in enumerate(WHEEL_NAMES):
            lock = centre_lock(i, change, wheels[i], frame[label + " gun/Socket"][1])
            frame["DF-89/" + label + " lock"] = lock.vertices, lock.model
        for part in background(NAVY, seconds):
            frame[part.name] = part.vertices, part.model
        for part in traffic(seconds, export=True):
            frame[part.name] = part.vertices, part.model
        frame["Pit box/Apron"] = ground
        yield frame


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    variants = parser.add_mutually_exclusive_group()
    variants.add_argument("--catgirls", action="store_true", help="use the Wren catgirl crew")
    variants.add_argument("--schoolgirls", action="store_true", help="use the Wren School Motor Club")
    variants.add_argument("--maids", action="store_true", help="use Wren Maid Service")
    args = parser.parse_args()
    output = OUTPUT
    if args.maids:
        output = MAIDS_OUTPUT
    elif args.schoolgirls:
        output = SCHOOLGIRLS_OUTPUT
    elif args.catgirls:
        output = CATGIRLS_OUTPUT
    output.parent.mkdir(exist_ok=True, parents=True)
    sequence = frames(maids=True) if args.maids else frames(
        catgirls=args.catgirls, schoolgirls=args.schoolgirls
    )
    write_animation(output, sequence, FPS)
    print(output)


if __name__ == "__main__":
    main()
