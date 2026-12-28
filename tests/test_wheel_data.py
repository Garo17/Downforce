"""Audio measurements observe contact forces without participating in them."""

import unittest
from math import pi
from multiprocessing.reduction import ForkingPickler
from types import SimpleNamespace

from downforce.aerodynamics import Wing
from downforce.audio_stream import _Reading
from downforce.damage import Health
from downforce.race_save import CAR
from downforce.stint import WET, Stint
from downforce.vehicle import Car
from downforce.weather import Forecast, Weather
from downforce.wheel_data import Condition, Wheel, conditions


class Road:
    """A single bump under the left front wheel and grass under the right rear."""

    def surface_at(self, x, y):
        return int(x > 0 or y < 0)

    def bump_at(self, x, y):
        return 0.035 if 1.40 < x < 1.48 and y < 0 else 0.0


class WheelMeasurements(unittest.TestCase):
    def test_patch_order_and_height_edges_between_mixer_updates(self):
        car = Car(0, 0, 0)
        self.assertEqual(car.wheels, ())
        car.vx = 30
        car.puncture = "RL"
        car.step(1 / 120, 0, 0, 0, Road())
        fl, fr, rl, rr = car.wheels
        self.assertEqual((fl.bump, fr.bump, rl.bump, rr.bump), (0.035, 0, 0, 0))
        self.assertLess(fl.load, fr.load)
        self.assertEqual((fl.flat, fr.flat, rl.flat, rr.flat), (False, False, True, False))
        self.assertEqual((fl.grass, fr.grass, rl.grass, rr.grass), (False, False, False, True))
        for _ in range(4):
            car.step(1 / 120, 0, 0, 0, Road())
        self.assertEqual(car.wheels[0].bump, 0)
        self.assertAlmostEqual(car.wheels[0].strike, 2 * fl.bump)
        self.assertEqual(fl.strike, fl.bump)
        self.assertFalse(any(w.strike for w in car.wheels[1:]))

    def test_grip_demand_before_clipping_and_effective_brake(self):
        car = Car(10, 0, 0)
        car.vx = 20
        car.step(1 / 120, 1, 0, 1, Road())
        fl, fr, rl, rr = car.wheels
        self.assertGreater(min(rl.longitudinal, rr.longitudinal), 1.05)
        self.assertEqual(fl.longitudinal, 0)
        self.assertGreater(min(fl.lateral, fr.lateral), 0)
        self.assertEqual(rl.lateral, 0)
        car.brake_factor = 0.85
        car.step(1 / 120, 0, 1, 0, Road())
        self.assertTrue(all(w.brake == 0.85 for w in car.wheels))
        self.assertTrue(all(w.longitudinal < 0 for w in car.wheels))

    def test_reverse_speed_and_test_stand_contacts_never_enter_save_state(self):
        car = Car(10, 0, 0)
        car.vx = -7
        car.step(1 / 120, 0, 0, 0, Road())
        self.assertTrue(all(w.speed == -7 for w in car.wheels))
        before = {name: getattr(car, name) for name in CAR}
        stand = tuple(Wheel(load=1200 + i * 80) for i in range(4))
        car.wheels = stand
        self.assertEqual(car.wheels, stand)
        self.assertEqual(before, {name: getattr(car, name) for name in CAR})

    def test_running_cars_get_their_own_weather_damage_and_fitted_set(self):
        a, b, c = (Car(i, 0, 0) for i in range(3))
        run = SimpleNamespace(
            cars=[a, b, c],
            weather=SimpleNamespace(water_at=lambda x, y: x * 0.4),
            stints=[Stint(0, 7), Stint(1, 8), Stint(WET, 9)],
        )
        run.stints[2].wear = 0.67
        run.stints[2].set_water(0.8, 60)
        timed = conditions(run, [0, 2])
        self.assertEqual(set(timed), {a, c})
        clean = (0.0,) * 4
        self.assertEqual(timed[a], Condition(spots=clean))
        self.assertEqual(timed[c], Condition(water=0.8, wet=True, wear=0.67, aquaplaning=True, spots=clean))
        run.health = [Health() for _ in run.cars]
        run.health[0].damage.update(Front=0.21, Rear=0.66, Brakes=0.4)
        run.pits = SimpleNamespace(
            history=[[SimpleNamespace(compound=0), SimpleNamespace(compound=None)], [], []]
        )
        gp = conditions(run, [0, 2])
        self.assertEqual(gp[a], Condition(brakes=0.4, front=0.21, rear=0.66, set_id=1, spots=clean))
        self.assertEqual(gp[c], timed[c])

    def test_clutch_damage_follows_the_car_and_clears_at_service(self):
        a, b = Car(0, 0, 0), Car(6, 0, 0)
        run = SimpleNamespace(
            cars=[a, b],
            health=[Health(), Health()],
            weather=SimpleNamespace(water_at=lambda x, y: 0.0),
        )
        run.health[0].damage["Engine"] = 0.73
        run.health[1].damage["Clutch"] = 0.68
        before = conditions(run, [1, 0])
        self.assertEqual(before, {a: Condition(), b: Condition(clutch=0.68)})
        run.health[1].service(b, ["Clutch"], False, 5)
        self.assertEqual(conditions(run, [1]), {b: Condition()})
        self.assertEqual(before[b].clutch, 0.68)


class AirMeasurements(unittest.TestCase):
    def test_dry_forecast_uses_the_session_clock_in_both_session_types(self):
        car = Car(0, 0, 0)
        forecast = Forecast("dry", 1967, 3, 70)
        forecast.bearing = 0.0
        weather = Weather(SimpleNamespace(route=[(0, 0)]), forecast)
        run = SimpleNamespace(cars=[car], weather=weather, elapsed=0.0)
        first = conditions(run, [0])[car]
        self.assertGreater(first.wind_x, 0)
        self.assertEqual(first.wind_y, 0)
        run.elapsed = 2.0
        later = conditions(run, [0])[car]
        self.assertNotEqual(first.wind_x, later.wind_x)
        gp = SimpleNamespace(cars=[car], weather=weather, race=SimpleNamespace(elapsed=2.0))
        self.assertEqual(conditions(gp, [0])[car], later)
        self.assertEqual(weather.elapsed, 0.0)

    def test_local_rain_strengthens_world_space_wind_without_mutating_weather(self):
        a, b = Car(0, 0, 0), Car(1, 0, pi)
        weather = SimpleNamespace(
            forecast=SimpleNamespace(bearing=pi / 2),
            enabled=True,
            elapsed=4.0,
            rain_at=lambda x, y: x,
            water_at=lambda x, y: 0.25,
        )
        run = SimpleNamespace(cars=[a, b], weather=weather)
        sample = conditions(run, [0, 1])
        self.assertAlmostEqual(sample[a].wind_x, 0)
        self.assertGreater(sample[a].wind_y, 0)
        self.assertGreater(sample[b].wind_y, 2 * sample[a].wind_y)
        self.assertEqual(conditions(run, [1, 0]), sample)
        self.assertEqual(weather.elapsed, 4.0)
        weather.elapsed += 0.25
        self.assertNotEqual(conditions(run, [0])[a].wind_y, sample[a].wind_y)
        self.assertEqual(conditions(SimpleNamespace(cars=[a]), [0])[a], Condition())

    def test_process_snapshot_keeps_heading_height_yaw_and_fitted_wing(self):
        car = Car(0, 0, 1.2)
        car.wing = Wing(2, 1, 3, 104)
        car.yaw_rate = -0.42
        car.road_height = 7.1
        frame = _Reading.capture(car)
        original = {frame: Condition(wind_x=-8.0, wind_y=4.0, wake=0.9)}
        packed = ForkingPickler.dumps(original)
        car.wing = Wing()
        car.heading = car.yaw_rate = car.road_height = 0.0
        result = ForkingPickler.loads(packed)
        old = next(iter(result))
        self.assertEqual(result[_Reading.capture(car)], original[frame])
        self.assertEqual(old.wing, Wing(2, 1, 3, 104))
        self.assertEqual((old.heading, old.yaw_rate, old.road_height), (1.2, -0.42, 7.1))
