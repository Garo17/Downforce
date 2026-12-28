"""Contacts and clearance in the DF-89 service clock, without a GL context."""

import unittest

import numpy as np

from downforce.car_1989_mesh import NAVY
from downforce.crew_mesh import PAD, POLE
from downforce.crew_motion import WheelChange, crew
from downforce.crew_rig import FOREARM
from downforce.pit_audio import _WHEELS
from downforce.scene3d import WHEEL_NAMES
from downforce.vehicle import Car


def snapshot(change, puncture=None):
    return {part.name: part.model for part in crew(change, NAVY, True, True, puncture=puncture)}


def palm(frame, who, side):
    return frame[f"{who}/{side}_forearm"] @ (0, FOREARM, 0, 1)


class CrewMotionTests(unittest.TestCase):
    def test_grip_tracks_each_rim_on_both_passes(self):
        samples = [0] * 4
        for p in np.arange(0.26, 0.75, 0.005):
            change = WheelChange(p)
            frame = snapshot(change, "FL")
            for i, wheel in enumerate(WHEEL_NAMES):
                local = change.corner(i)
                if not (0 < local.withdraw and local.across < 1):
                    continue
                samples[i] += 1
                radius = 0.306 if i < 2 else 0.344
                if wheel == "FL" and local.outgoing:
                    radius *= 0.67
                hub = np.eye(4)
                hub[2, 3] = radius + change.lift
                change.position_wheel(hub, i)
                worker = wheel + (" remover" if local.outgoing else " fitter")
                hands = np.array([palm(frame, worker, side)[:3] for side in ("left", "right")])
                # Check contact in the moving tyre's frame, including the tilt.
                grip = (hands - hub[:3, 3]) @ local.tilt(i)[:3, :3]
                np.testing.assert_allclose(grip.mean(0)[:2], 0, atol=1e-6)
                np.testing.assert_allclose(grip[:, 1], 0, atol=1e-6)
                np.testing.assert_allclose(np.linalg.norm(grip, axis=1), 1.026 * radius, atol=1e-6)
                self.assertGreater(abs(grip[1, 0] - grip[0, 0]), radius)
                self.assertGreater(min(grip[:, 2]), 0.46 * radius)
        self.assertGreater(min(samples), 48)

    def test_fifteen_people_and_a_supporting_foot_through_each_step(self):
        for p in np.arange(0.13, 0.88, 0.008):
            frame = snapshot(WheelChange(p))
            self.assertEqual(sum(key.endswith("/head") for key in frame), 15)
            for wheel in WHEEL_NAMES:
                for role in (" remover", " fitter"):
                    soles = [frame[f"{wheel}{role}/{s}_shoe"][2, 3] for s in ("left", "right")]
                    self.assertAlmostEqual(min(soles), 0, places=6)

    def test_fresh_wheels_roll_on_the_floor_until_lifted(self):
        for i, radius in enumerate((0.306, 0.306, 0.344, 0.344)):
            parked = WheelChange.roll(i, 1)
            for phase in np.linspace(0.56, 0.61, 13):
                change = WheelChange(phase)
                local = change.corner(i)
                if local.hoist:
                    continue
                wheel = np.eye(4)
                wheel[2, 3] = change.lift + radius
                change.position_wheel(wheel, i)
                self.assertAlmostEqual(wheel[2, 3], radius)
                motion = wheel @ parked.T
                angle = np.arctan2(motion[0, 2], motion[0, 0])
                axle = Car.FRONT if i < 2 else -Car.REAR
                bay = axle + (-1 if i < 2 else 1) * change.bay
                self.assertAlmostEqual(angle * radius, wheel[0, 3] - bay, places=6)

            # No free spin through a closed grip. The wheel can still turn
            # with the wrists as the fitter aligns it to the hub.
            for phase in np.linspace(0.62, 0.72, 31):
                local = WheelChange(phase).corner(i)
                if local.across <= local.pickup_at - local.catch_span:
                    np.testing.assert_allclose(local.carry(i), local.tilt(i), atol=1e-6)

    def test_left_rear_reseats_and_signals_last(self):
        samples = np.linspace(0.69, 0.745, 90)
        for i in range(4):
            offset = [WheelChange(p).corner(i).withdraw for p in samples]
            self.assertEqual(bool(np.any(np.diff(offset) > 0.001)), i == 2)
            self.assertEqual(offset[-1], 0)
        frame = snapshot(WheelChange(0.918))
        for wheel in WHEEL_NAMES:
            glove = frame[wheel + " gun/right_hand"]
            self.assertEqual(bool(glove[2, 3] < 0.6), wheel == "RL")

    def test_rotating_socket_seats_and_hose_stays_connected(self):
        # The stereo mix pans the front axle right and the near side wider.
        for event, sound, pan in _WHEELS:
            if sound not in ("loosen", "tighten"):
                continue
            front = pan > 0
            near = abs(pan) > 0.5
            base = WHEEL_NAMES[(0 if front else 2) + near] + " gun/"
            x = Car.FRONT if front else -Car.REAR
            y = (1 if near else -1) * (Car.HALF_TRACK + 0.91 * (0.15 if front else 0.20))
            z = 0.361 if front else 0.399
            for offset in (0, 0.01):
                frame = snapshot(WheelChange(event + offset))
                tip = frame[base + "Socket"]
                np.testing.assert_allclose(tip[:3, 3], (x, y, z), atol=1e-6)
                m = frame[base + "Wrench"]
                if offset:
                    self.assertFalse(np.allclose(m[:3, :3], tip[:3, :3]))
                outlet = m @ (0, 0.89 - 0.285, z - 0.165, 1)
                for j in range(16):
                    hose = frame[base + f"Hose {j:02}"]
                    np.testing.assert_allclose(outlet, hose[:, 3], atol=1e-6)
                    outlet = hose @ (0, 0, 1, 1)

    def test_jack_and_stop_paddle_stay_in_hand(self):
        for p in (-0.03, 0, 0.077, 0.24, 0.92, 0.966, 1.05, 1.13):
            change = WheelChange(p)
            frame = snapshot(change)
            lever = frame["Front jack/Lever"]
            for sign, side in ((-1, "left"), (1, "right")):
                np.testing.assert_allclose(
                    palm(frame, "Front jack", side),
                    lever @ (0.115 * sign, -1.11, 0.86, 1),
                    atol=1e-6,
                )
            saddle = frame["Front jack/Saddle"] @ (*PAD, 1)
            self.assertAlmostEqual(saddle[2], change.lift, places=6)
            if p > 1.12:
                self.assertGreater(saddle[1], 1.1)
            pole = frame["Chief/Paddle"] @ (POLE[0], POLE[1], 1.25, 1)
            np.testing.assert_allclose(pole, palm(frame, "Chief", "left"), atol=1e-6)

    def test_replay_seek_and_limb_reach(self):
        first = snapshot(WheelChange(0.272))
        for p in np.arange(-0.1, 1.16, 0.01):
            frame = snapshot(WheelChange(p))
            self.assertEqual(frame.keys(), first.keys())
            links = np.array(
                [m[:3, 1] for name, m in frame.items() if name.endswith(("arm", "thigh", "shin"))]
            )
            np.testing.assert_allclose(np.linalg.norm(links, axis=1), 1, atol=0.02)
            for wheel in WHEEL_NAMES:
                a = frame[wheel + " gun/head"][:3, 3]
                for role in (" remover", " fitter"):
                    b = frame[wheel + role + "/head"][:3, 3]
                    self.assertGreater(np.linalg.norm(a - b), 0.33)
        repeat = snapshot(WheelChange(0.272))
        for name, value in first.items():
            np.testing.assert_array_equal(repeat[name], value)
