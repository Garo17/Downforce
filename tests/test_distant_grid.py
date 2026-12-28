"""Follow the real Adelaide field into range of a fixed rail microphone."""

import os
import tempfile
import unittest
from collections import defaultdict
from math import atan2, hypot
from multiprocessing.reduction import ForkingPickler
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pygame as pg

from downforce.acoustics import Listener
from downforce.adelaide import CIRCUIT
from downforce.app import App
from downforce.audio_stream import LiveAudio
from downforce.distant_audio import DistantCar
from downforce.draw import H, W, font
from downforce.engine_specs import rpm_for
from downforce.ignition_audio import CRASH_STOP_TIME, Switch
from downforce.incidents import HARD_CRASH_SPEED
from downforce.vehicle import Impact


class DistantGridTests(unittest.TestCase):
    def test_grid_approaches_fixed_mic_across_worker_pipe(self):
        self.enterContext(
            patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        )
        pg.init()
        self.addCleanup(pg.quit)
        self.addCleanup(font.cache_clear)
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        app = App(pg.display.set_mode((W, H)), home)
        app._load(CIRCUIT)
        # Fix the launch variation when comparing handover blocks at a fixed time.
        with patch("downforce.adelaide_gp.randbits", return_value=1989):
            app.key(pg.K_8)
        app.key(pg.K_v)
        session = app.session
        # Hold a single camera 16 m off the starting straight as the field approaches.
        x, y = session.track.route[175]
        dx, dy = session.track._direction(175)
        station = x - 16 * dy, y + 16 * dx, 6
        session.render3d = SimpleNamespace(grandstands=())
        session.cam.tv_mic = Listener("trackside", station, atan2(-dy, dx))

        # Keep the real worker packing and mixer, replacing just the pipe and SDL queue.
        mixer = app.motor
        mixer.output = Mock()
        mixer.output.get_queue.return_value = None
        live = app.motor = LiveAudio.__new__(LiveAudio)
        live.local, live.pipe = None, Mock()
        live.levels = dict.fromkeys(mixer.levels, 0.0)
        live.levels.update(exhaust=1.0, direct=1.0)

        def sample(seconds):
            live.pipe.send.reset_mock()
            app.update(seconds, defaultdict(bool))
            live.pipe.send.assert_called_once()
            message = live.pipe.send.call_args.args[0]
            args, options, mixer.levels = ForkingPickler.loads(ForkingPickler.dumps(message))
            mixer.update(*args, **options)
            return options

        self.assertFalse(sample(0.1).get("distant"))
        far = sample(5.2)
        cars = session.race.cars
        self.assertGreater(min(hypot(c.x - station[0], c.y - station[1]) for c in cars), 140)
        self.assertFalse(far["traffic"])
        self.assertFalse(mixer.voices)
        self.assertGreater(mixer.last_block.std(), 10)
        self.assertEqual(set(mixer.distant.previous), {id(c) for c in cars})
        distant = {c.identity: c for c in far["distant"]}
        self.assertEqual(len(far["distant"]), len(cars) - 1)
        self.assertEqual(len({c.pipes for c in far["distant"]}), 13)
        self.assertEqual(set(distant), {id(c) for c in cars if c is not session.car})
        for car, pilot in zip(cars, session.race.pilots, strict=True):
            if car is session.car:
                continue
            reading = distant[id(car)]
            self.assertEqual((reading.x, reading.y, reading.gas), (car.x, car.y, pilot.gas))
            spec = car.engine_spec
            self.assertAlmostEqual(reading.firing, spec.firing_hz(rpm_for(spec, car.rpm)))

        # The leaders enter the detailed mixer with the same identities.
        # The rest keep their own exhaust without sending another whole car.
        # Four cars are in range after the current standing-start sequence.
        near = sample(2.5)
        leaders = {c.identity for c, _ in near["traffic"]}
        eligible = sorted(
            (hypot(c.x - station[0], c.y - station[1]), id(c))
            for c in cars if c is not session.car
        )
        self.assertEqual(leaders, {key for d, key in eligible[:6] if d < 140})
        self.assertGreater(len(leaders), 3)
        self.assertTrue(leaders <= distant.keys())
        self.assertCountEqual((c.identity for c in near["distant"]), distant.keys() - leaders)
        self.assertEqual(len(near["engines"]), len(leaders) + 1)
        for source, spec in near["engines"].items():
            self.assertEqual(spec, next(c.engine_spec for c in cars if id(c) == source.identity))
            if source.identity in leaders:
                # The worker reconstructs this car's exhaust during handover.
                reading = DistantCar.sample(source, 1, spec)
                self.assertEqual(reading.pipes, distant[reading.identity].pipes)
        self.assertTrue(mixer.voices)
        self.assertLessEqual(len(mixer.voices), 7)
        self.assertEqual(set(mixer.distant.previous), {id(c) for c in cars})

        # Pack the entire field into the old 65 m silent zone. Even cars
        # outside the six detailed opponent slots must now reach the rail.
        for i, c in enumerate(cars):
            c.x, c.y = station[0] + 4 * (i - 13), station[1] + 16
            c.vx, c.vy = 55, 0
        packed = sample(0)
        self.assertEqual(len(packed["traffic"]), 6)
        self.assertEqual(len(packed["distant"]), 19)
        self.assertTrue(all(c.pass_by == 1 for c in packed["distant"]))
        detailed = {source.identity for source in mixer.voices}
        self.assertEqual(len(detailed), 7)
        self.assertEqual(detailed | mixer.distant.previous.keys(), {id(c) for c in cars})

        # Retire a nearby opponent and carry its rundown through the worker.
        i = next(i for i, car in enumerate(cars) if id(car) in detailed and car is not session.car)
        car = cars[i]
        car.impact = Impact(HARD_CRASH_SPEED, "front", "left")
        session.race.retire(i, "Accident")
        stopped = sample(0)
        (source,) = stopped["ignitions"]
        self.assertEqual((source.identity, source.rpm), (id(car), 0))
        self.assertEqual(stopped["ignitions"][source], Switch(0, off=True))
        self.assertEqual(mixer.voices[source].ignition.last, Switch(0, off=True))
        self.assertEqual(set(mixer.distant.previous), {id(c) for c in cars if c is not car})
        session.elapsed += CRASH_STOP_TIME + 0.01
        self.assertFalse(sample(0)["ignitions"])
        self.assertNotIn(source, mixer.voices)
