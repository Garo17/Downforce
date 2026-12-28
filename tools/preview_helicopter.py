"""Fly alongside the TV helicopter at Adelaide, then cut to its live DF-89 shot."""

import argparse
import os
import sys
import wave
from contextlib import closing
from math import atan2, cos, sin, tau
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

os.environ["SDL_VIDEODRIVER"] = os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pygame as pg

from downforce import graphics, helicopter_mesh
from downforce.acoustics import Listener
from downforce.adelaide import CIRCUIT
from downforce.adelaide_1989 import AttackDriver, Car1989
from downforce.helicopter import Aircraft, Flight, HelicopterView
from downforce.neural import DT, Road
from downforce.renderer3d import _GPU
from downforce.scene3d import Pose, rotation
from downforce.sound import Motor
from downforce.track import Track
from downforce.wheel_data import driving_conditions
from tools.crew_glb import write_animation
from tools.preview_marshals import _camera

OUTPUT = ROOT / "output/Adelaide 1995/Helicopter"
SIZE = (1920, 1080)
FPS = 60
CUT = 6 * FPS
STILLS = {FPS: "Camera helicopter", 4 * FPS: "Flight deck", 7 * FPS: "Helicopter view"}


def _model_frames(fps):
    # Four seconds yields whole turns on both shafts. Interpolate the fast
    # tail rotor at 120 Hz so the shortest quaternion arc goes forward.
    body = rotation(0.89)
    for i in range(4 * fps + 1):
        t = i / fps
        phase = tau * t / 4
        lens = body @ rotation(-0.46 + 0.82 * sin(phase), x=-0.49 + 0.16 * cos(phase))
        lens[:3, 3] = (body @ (*helicopter_mesh.CAMERA_PIVOT, 1))[:3]
        aircraft = Aircraft(body, lens, t)
        _, main, tail, _ = aircraft.transforms()
        yield {
            "VH-DTV/Airframe and crew": (helicopter_mesh.fuselage(), body),
            "VH-DTV/Canopy": (helicopter_mesh.glazing(), body),
            "VH-DTV/Main rotor": (helicopter_mesh.main_rotor(), main),
            "VH-DTV/Tail rotor": (helicopter_mesh.tail_rotor(), tail),
            "VH-DTV/Camera yoke": (helicopter_mesh.yoke(), aircraft.yoke()),
            "VH-DTV/Camera": (helicopter_mesh.camera(), lens),
        }


def export_model(output):
    output.mkdir(parents=True, exist_ok=True)
    write_animation(
        output / "VH-DTV.glb", _model_frames(120), 120,
        name="Camera tracking", glass={"VH-DTV/Canopy"},
    )


def _alongside(aircraft, t):
    """Hold the horizon level as the aircraft banks. Push in towards the lens."""
    body = aircraft.body
    level = rotation(atan2(-body[0, 1], body[1, 1]))
    level[:3, 3] = body[:3, 3]
    u = t * t * (3 - 2 * t)
    aim = (0, -0.64 + 2.28 * u, 0.12 - 0.74 * u**3)
    offset = (19 - 9 * u, 9 + 8 * u, 1.5 - 3.0 * u)
    view = _camera(level.T.tobytes(), aim, offset, 14.7 - 10.0 * u)
    view.matrix[1] *= view.size[1] / view.size[0] * SIZE[0] / SIZE[1]
    view.size = SIZE
    view.aircraft = aircraft
    return view


def _frames(track, terrain, audio=None):
    car = Car1989(*track.spawn)
    driver = AttackDriver(Road(track))
    flight = Flight()
    if audio:
        from tools.benchmark_audio import Recorder

        motor = Motor()
        motor.output = Recorder()
        audio.setparams((2, 2, motor.hz, 0, "NONE", ""))
        engines = {car: car.engine_spec}
    # Run the same lead-in for the stills and film, including the flight path
    # into Brewery Bend. Two 120 Hz physics ticks per frame give real time.
    step = round(1 / (FPS * DT))
    for frame in range(-43 * FPS, 10 * FPS):
        for _ in range(step):
            car.step(DT, *driver.controls(car), track)
        pose = Pose.sample(0, car, terrain, elapsed=driver.ticks * DT)
        aircraft = flight.frame(pose, terrain)
        if frame < 0 or (audio is None and frame not in STILLS):
            continue
        if audio:
            motor.update(
                car,
                driver.gas,
                track.surface_at(car.x, car.y) == 0,
                engines=engines,
                listener=Listener(alongside=frame < CUT),
                conditions=driving_conditions(engines),
                block_ms=1000 / FPS,
            )
            audio.writeframesraw(motor.last_block.tobytes())
        yield frame, pose, aircraft


def _film(gpu, frames, output, video=None):
    cam = SimpleNamespace(zoom=20)
    for frame, pose, aircraft in frames:
        if frame < CUT:
            view = _alongside(aircraft, frame / CUT)
        else:
            view = HelicopterView(cam, (pose,), 0, SIZE, gpu.terrain, aircraft)
        gpu.draw(view, (pose,), 0)
        image = pg.image.frombuffer(gpu.pixels, SIZE, "RGBX")
        if frame in STILLS:
            pg.image.save(image, output / f"{STILLS[frame]}.png")
        if video:
            video.send(pg.image.tobytes(image, "RGB"))


def preview(output, movie=False):
    pg.font.init()
    output.mkdir(parents=True, exist_ok=True)
    track = Track(CIRCUIT)
    gpu = _GPU(
        track, bytearray(4 * SIZE[0] * SIZE[1]), grid_size=1, quality=graphics.HIGH
    )
    try:
        if not movie:
            _film(gpu, _frames(track, gpu.terrain), output)
            return
        import imageio_ffmpeg

        with TemporaryDirectory() as tmp:
            # Keep only the poses while recording. FFmpeg can then mux the
            # finished soundtrack as it receives the rendered frames.
            sound = str(Path(tmp) / "helicopter.wav")
            with wave.open(sound, "wb") as audio:
                frames = list(_frames(track, gpu.terrain, audio))
            video = imageio_ffmpeg.write_frames(
                str(output / "Adelaide helicopter.mp4"),
                SIZE,
                fps=FPS,
                quality=None,
                macro_block_size=8,
                audio_path=sound,
                audio_codec="aac",
                output_params=["-crf", "20", "-b:a", "192k", "-movflags", "+faststart"],
            )
            with closing(video):
                video.send(None)
                _film(gpu, frames, output, video)
    finally:
        gpu.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--movie", action="store_true", help="Film a ten-second pass")
    parser.add_argument("--model", action="store_true", help="Export the animated helicopter as GLB")
    args = parser.parse_args()
    if args.model:
        export_model(args.output)
    if not args.model or args.movie:
        preview(args.output, args.movie)
