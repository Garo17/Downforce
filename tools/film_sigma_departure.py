"""Render the continuation, then append it to the original lossless-timing master.

Run tools/sigma_departure_audio.py first. --take writes departure.npz to
use with tools/sigma_take.py. No edits to the first film's media.
"""

import argparse
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import sigma_departure as act
from tools import sigma_helmet, sigma_props, sigma_roll
from tools.film_sigma import BUILD, OUTPUT, Studio, encode, get_ffmpeg_exe, pg, read_rig
from tools.sigma_car import steering_mesh
from tools.sigma_entry import wheel_pose

STEM = "SIGMA - Pit exit"
FPS = 60
OFF = act.matrix((0, 0, -20))


def location():
    from tools.sigma_exit import circuit

    return circuit()


class Exit:
    camera = staticmethod(act.camera)

    def __init__(self, data, set_mesh):
        self.data = data
        self.props = {
            **sigma_roll.parts(),
            "Steering wheel": steering_mesh(),
            "SIGMA helmet": sigma_helmet.shell(),
            "Visor": sigma_helmet.visor(),
            "Visor rim": sigma_helmet.visor_rim(),
            "Wren mechanic": sigma_props.handoff(),
            "Switch panel": sigma_props.panel(),
            "Starter": sigma_props.starter(),
            "Ignition": sigma_props.lamps(),
            "Rain light": sigma_props.tail_light(),
        }
        self.geometry = [set_mesh, data["vertices"], *self.props.values()]
        # All bob pieces (including the badge and earpiece) lie between
        # the face and neck in the original, ordered bind buffer.
        v = data["vertices"]
        self.begin = np.flatnonzero(v[:, 8] != 1)[0]
        self.end = np.flatnonzero(v[:, 8] == 2)[-1] + 1
        self.centre = data["pivots"][list(data["names"]).index("head")] + (0, 0, 0.105)
        self.last = 0.0

    def transforms(self, t):
        pose, shell, visor = act.perform(self.data, t)
        transforms = sigma_roll.matrices(t)
        model = act.chassis(t)
        transforms["body"] = model
        transforms["Steering wheel"] = model @ sigma_roll.steering(t) @ wheel_pose(t)
        transforms["SIGMA helmet"] = model @ shell if t >= act.FIRST else None
        transforms["Visor"] = model @ visor if t >= act.FIRST else None
        transforms["Visor rim"] = transforms["Visor"]
        transforms["Wren mechanic"] = (
            act.matrix(act.crew_path(t)) if act.FIRST <= t < 14.12 else None
        )
        transforms["Switch panel"] = model
        transforms["Starter"] = model @ act.matrix((0, 0, -0.012 * act.press(t)))
        transforms["Ignition"] = model if t >= 17.17 else None
        transforms["Rain light"] = model if t >= 17.17 and t < 19.81 else None
        return (model @ pose).astype("f4"), transforms

    def sample(self, t, actor):
        f = act.tuck(t)
        if f != self.last:
            v = self.data["vertices"][self.begin : self.end].copy()
            v[:, :3] += (self.centre - v[:, :3]) * (0.75 * f)
            actor.write(v, offset=self.begin * 17 * 4)
            self.last = f
        pose, transforms = self.transforms(t)
        return (
            pose,
            [np.eye(4), np.eye(4), *[transforms[n] for n in self.props]],
            act.face(t),
        )

    def export(self):
        clock = np.arange(round(FPS * act.DURATION)) / FPS
        start = round(FPS * act.FIRST)
        rows = []
        rigid = {k: [] for k in self.props}
        with np.load(BUILD / "take.npz") as previous:
            assert previous["fps"] == FPS and len(previous["pose"]) == start
            orig = previous["pose"]
            wheel = previous["wheel_pose"]
        for i, t in enumerate(clock):
            if i < start:
                pose = orig[i]
                models = {k: np.eye(4) for k in self.props}
                for k in (
                    "SIGMA helmet",
                    "Visor",
                    "Visor rim",
                    "Wren mechanic",
                    "Ignition",
                    "Rain light",
                ):
                    models[k] = None
                models["Steering wheel"] = wheel[i]
            else:
                pose, models = self.transforms(t)
            rows.append(pose)
            for n in self.props:
                m = models[n]
                rigid[n].append(OFF if m is None else m)
        assets = {}
        for i, (name, geo) in enumerate(self.props.items()):
            assets["mesh_" + str(i)] = geo
            assets["xform_" + str(i)] = np.stack(rigid[name])
        data = self.data
        tmp = BUILD / "departure.stage.npz"
        np.savez(
            tmp,
            pose=np.stack(rows),
            camera=np.stack([act.camera(t) for t in clock]),
            face=np.stack([act.face(t) for t in clock]),
            names=data["names"],
            keys=data["keys"],
            tuck=np.array([act.tuck(t) for t in clock]),
            packed_center=self.centre,
            paddock=self.geometry[0],
            labels=list(self.props),
            fps=FPS,
            **assets,
        )
        tmp.replace(BUILD / "departure.npz")
        print("Saved motion", len(clock), flush=True)


def mux():
    (BUILD / "cuts.txt").write_text("file 'picture.mp4'\nfile 'outlap.mp4'\n")
    subprocess.run(
        [
            get_ffmpeg_exe(),
            "-v",
            "error",
            "-y",
            "-f",
            "concat",
            "-safe",
            "1",
            "-i",
            str(BUILD / "cuts.txt"),
            "-i",
            str(BUILD / "departure.wav"),
            "-map",
            "0:v",
            "-map",
            "1:a",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "256k",
            "-movflags",
            "+faststart",
            "-metadata",
            "title=SIGMA | Pit exit",
            str(OUTPUT / (STEM + ".mp4")),
        ],
        check=True,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--take", action="store_true")
    p.add_argument("--movie", action="store_true")
    p.add_argument("--stills", nargs="+", type=float)
    p.add_argument("--width", type=int, default=1920)
    p.add_argument("--draft", action="store_true")
    args = p.parse_args()
    data = read_rig()
    if args.draft:
        from tools.sigma_paddock import paddock

        clip = Exit(data, paddock())
    else:
        clip = Exit(data, location())
    if args.take:
        clip.export()
    if args.movie or args.stills:
        studio = Studio(data, args.width, 4, clip)
        for t in args.stills or ():
            f = pg.image.frombytes(studio.frame(t), studio.size, "RGB", True)
            pg.image.save(f, BUILD / f"exit{t:05.2f}.png")
        if args.movie:
            assert not args.draft and args.width == 1920
            encode(studio, FPS, BUILD / "outlap.mp4", act.FIRST, act.DURATION, act.CUTS)
            mux()
