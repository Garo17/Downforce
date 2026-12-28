"""Contact, signalling and handover in the DF-89 pit box."""

import unittest

import numpy as np

from downforce.car_1989_mesh import NAVY
from downforce.crew_mesh import PADDLE_GRIP, PADDLE_LENGTH
from downforce.crew_motion import WheelChange
from downforce.crew_rig import FOREARM
from downforce.pit_chief import _chief


def pose(phase, **clocks):
    parts = _chief((NAVY, True), WheelChange(phase, **clocks))
    return {part.name.split("/")[-1]: part.model for part in parts}


class ChiefTests(unittest.TestCase):
    def test_beckon_becomes_a_high_stop_before_the_mark(self):
        guide, stop = (pose(p)["right_hand"] for p in (-0.142, -0.046))
        self.assertLess(guide[2, 1], 0.4)
        self.assertGreater(stop[2, 1], 0.97)
        self.assertGreater(stop[2, 3] - guide[2, 3], 0.3)
        self.assertGreater(pose(0)["right_hand"][2, 3], 1.75)

    def test_open_hand_tracks_the_moving_earcup_during_the_pass(self):
        for p in np.linspace(0.32, 0.46, 22):
            frame = pose(p)
            cup = frame["head"] @ (0.18, -0.002, 0.11, 1)
            palm = frame["right_hand"][:, 3]
            np.testing.assert_allclose(palm, cup, atol=1e-6)
            np.testing.assert_allclose(palm, frame["right_forearm"] @ (0, FOREARM, 0, 1), atol=1e-6)
        self.assertLess(pose(0.59)["right_hand"][2, 3], 1.2)

    def test_radio_hand_reaches_belt_before_raising_the_release_signal(self):
        for p in np.linspace(0.62, 0.70, 9):
            frame = pose(p)
            torso = frame["torso"]
            hand = frame["right_hand"][:, 3]
            local = torso[:3, :3].T @ (hand[:3] - torso[:3, 3])
            # The palm stays on the outer face of the radio as the chief turns.
            np.testing.assert_allclose(local, (0.169, 0.249, 0.101), atol=1e-5)
            np.testing.assert_allclose(hand, frame["right_forearm"] @ (0, FOREARM, 0, 1), atol=1e-6)
        self.assertGreater(pose(0.86)["right_hand"][2, 3], 1.55)
        for edge in (0.55, 0.76):
            before, after = (pose(edge + t)["right_hand"] for t in (-1e-5, 1e-5))
            np.testing.assert_allclose(before, after, atol=0.001)

    def test_grip_follows_paddle_with_one_foot_always_planted(self):
        previous = pose(-4 / 7)
        for p in np.linspace(-4 / 7, 11 / 7, 151):
            frame = pose(p)
            axes = np.array(list(frame.values()))[:, :3, :3]
            np.testing.assert_allclose(np.linalg.det(axes), 1, atol=2e-6)
            palm = frame["left_hand"][:, 3]
            grip = frame["Paddle"] @ (*PADDLE_GRIP, 1)
            np.testing.assert_allclose(palm, grip, atol=1e-6)
            np.testing.assert_allclose(palm, frame["left_forearm"] @ (0, FOREARM, 0, 1), atol=1e-6)
            # The fingers encircle the shaft, with its butt clear of the forearm.
            shaft = frame["Paddle"][:3, 0]
            np.testing.assert_allclose(frame["left_hand"][:3, 2], shaft, atol=1e-6)
            self.assertLess(abs(frame["left_forearm"][:3, 1] @ shaft), 0.86)
            self.assertTrue(
                any(
                    frame[shoe][2, 3] < 1e-6 and np.array_equal(frame[shoe], previous[shoe])
                    for shoe in ("left_shoe", "right_shoe")
                )
            )
            previous = frame

    def test_driver_sees_stop_then_a_clear_signal_down_the_lane(self):
        def disc(frame):
            pole = frame["Paddle"]
            centre = (pole @ (*PADDLE_GRIP, 1))[:3] + PADDLE_LENGTH * pole[:3, 0]
            sight = (-0.18, 0, 0.955) - centre
            return centre, pole[:3, 1] @ sight / np.linalg.norm(sight)

        # The board spans the nose at eye level until the last wheel signal.
        for p in np.linspace(-0.2, 0.934, 61):
            centre, alignment = disc(pose(p))
            self.assertLess(abs(centre[1]), 0.07)
            self.assertTrue(1.12 < centre[2] < 1.25)
            self.assertGreater(alignment, 0.98)
        self.assertGreater(pose(0.91)["right_hand"][2, 1], 0.95)
        # The palm still faces the driver as the jack starts to withdraw.
        self.assertGreater(pose(0.953)["right_hand"][2, 1], 0.97)
        self.assertGreater(disc(pose(0.953))[0][2], 1.6)
        sweep = np.array([disc(pose(p))[0] for p in np.arange(392, 419) / 420])
        self.assertTrue(np.all(np.diff(sweep[:, 2]) > 0))
        self.assertLess(np.linalg.norm(np.diff(sweep, axis=0), axis=1).max(), 0.13)
        released = pose(1)
        centre, alignment = disc(released)
        self.assertGreater(centre[2], 2.5)
        self.assertLess(centre[1], -1.2)
        self.assertLess(abs(alignment), 0.15)
        self.assertGreater(released["right_hand"][0, 1], 0.8)

    def test_queued_teammate_starts_from_previous_release(self):
        last, first = pose(1), pose(0, handover=0)
        for name in last:
            np.testing.assert_allclose(last[name], first[name], atol=1e-6)
        np.testing.assert_allclose(pose(0, handover=0.72)["Paddle"], pose(0)["Paddle"])
