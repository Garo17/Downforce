"""Positions and sources passed to the real-time engine mixer."""

import math
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from downforce.acoustics import Listener, listen
from downforce.damage import Health
from downforce.engine_specs import ENGINES
from downforce.pit_wall import PitWall
from downforce.scene3d import Pose
from downforce.trackside import Trackside
from downforce.vehicle import Car
from downforce.weekend import Weekend


class AcousticsTests(unittest.TestCase):
    def test_moving_listener_and_rival(self):
        car, rival = Car(0, 0, 0), Car(12, 0, 0)
        car.vx = rival.vx = 63
        self.assertEqual(listen(car, car), (1, 1, 1))
        left, right, pitch = listen(car, rival)
        self.assertGreater(right, left)
        self.assertEqual(pitch, 1)
        self.assertEqual(listen(car, rival, math.pi), (right, left, pitch))
        rival.vx = 42
        self.assertAlmostEqual(listen(car, rival)[2], (343 + 63) / (343 + 42))
        rival.x = -12
        self.assertLess(listen(car, rival)[2], 1)
        rival.x = 90
        self.assertEqual(listen(car, rival)[:2], (0, 0))

    def test_fixed_microphone_follows_the_camera_station_but_not_the_pan(self):
        # Along this straight a camera points up the screen from the right rail.
        track = SimpleNamespace(
            route=[(x, 0) for x in range(300)], length=300, decks=(), _direction=lambda i: (1, 0)
        )
        cam = SimpleNamespace(track=track, zoom=19, overview=False)
        session = SimpleNamespace(cam=cam, classic=False, render3d=True, view_mode=4)
        terrain = SimpleNamespace(flat=True, sample=lambda x, y: 0)
        car = Car(60, 0, 0)
        car.vx = 70

        def fly_by(x):
            car.x = x
            view = Trackside(cam, [Pose.sample(0, car)], 0, (640, 360), terrain)
            return listen(car, car, view.angle, Listener.from_view(session))

        before = fly_by(65)
        station_x = cam.tv_mic.station[0]
        self.assertLess(before[1], before[0])
        self.assertGreater(before[2], 1.1)
        middle = fly_by(station_x)
        self.assertEqual(middle[0], middle[1])
        self.assertEqual(middle[2], 1)
        after = fly_by(station_x + 20)
        self.assertGreater(after[1], after[0])
        self.assertLess(after[2], 0.9)
        self.assertGreater(math.hypot(*middle[:2]), math.hypot(*after[:2]))
        for target, attr in (
            (cam, "overview"),
            (session, "classic"),
            (session, "overview"),
        ):
            setattr(target, attr, True)
            self.assertEqual(Listener.from_view(session), Listener("broadcast"))
            setattr(target, attr, False)
        session.view_mode = 3
        self.assertEqual(Listener.from_view(session), Listener("cockpit"))
        session.view_mode = 1
        self.assertEqual(Listener.from_view(session), Listener("chase"))
        session.render3d = None
        self.assertEqual(Listener.from_view(session), Listener("broadcast"))

    def test_pits_retirements_and_timed_releases_change_the_audible_field(self):
        # Zero elapsed time samples an existing field without advancing physics.
        cars = [Car(i * 6, 0, 0) for i in range(6)]
        gp = SimpleNamespace(
            cars=cars,
            countdown=0,
            race=SimpleNamespace(active=(0, 1, 2, 3, 4)),
            pits=SimpleNamespace(visits=[None, True, None, None, None, None]),
            pack=SimpleNamespace(
                drivers=[SimpleNamespace(gas=i / 10) for i in range(6)]
            ),
            health=[Health() for _ in cars],
            incidents={},
            weather=Mock(),
        )
        gp.health[3].damage["Engine"] = 0.89
        desk = SimpleNamespace(
            phase="live",
            gp=gp,
            focus=0,
            track=Mock(),
            rate=1,
            accum=0,
            paused=False,
            menu=False,
            classic=True,
            render3d=None,
            overview=False,
            cam=SimpleNamespace(angle=0, overview=False),
        )
        motor = Mock()
        PitWall.update(desk, 0, motor, False)
        args, kwargs = motor.update.call_args
        self.assertIs(args[0], cars[0])
        self.assertIs(args[3], cars[2])
        self.assertEqual(kwargs["traffic"], ((cars[3], 0.3), (cars[4], 0.4)))
        self.assertEqual(
            kwargs["engine_damage"],
            {cars[k]: (0.89 if k == 3 else 0) for k in (0, 2, 3, 4)},
        )
        self.assertEqual(
            {c: spec.code for c, spec in kwargs["engines"].items()},
            {cars[0]: "V12", cars[2]: "V8", cars[3]: "V8", cars[4]: "I6"},
        )
        weekend = Weekend(desk)
        weekend.run = SimpleNamespace(
            human=None, active={0, 4}, cars=cars, pack=gp.pack, weather=gp.weather
        )
        motor.team_engine = ENGINES["H16"]
        weekend.update(0, motor, False, None)
        self.assertEqual(motor.update.call_args.kwargs["traffic"], ((cars[4], 0.4),))
        self.assertEqual(
            motor.update.call_args.kwargs["engines"],
            {cars[0]: motor.team_engine, cars[4]: ENGINES["I6"]},
        )
