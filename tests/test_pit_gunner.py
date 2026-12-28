"""Support and contact through both wheel-gun strokes, without a renderer."""

import unittest

import numpy as np

from downforce.car_1989_mesh import NAVY
from downforce.crew_mesh import SOCKET
from downforce.crew_motion import _LOOSEN, _TIGHTEN, WheelChange, _gun
from downforce.scene3d import rotation


def _frame(corner, p, flat=False):
    frame = {}
    for part in _gun(corner, (NAVY, True), rotation(), WheelChange(p), True, flat):
        name = part.name.split("/")[-1]
        frame[name] = part.model
        if name == "Socket":
            break
    return frame


class PitGunnerTests(unittest.TestCase):
    def test_sight_new_wheel_from_a_planted_crouch(self):
        for i in range(4):
            watching = _frame(i, 0.45)
            ready = _frame(i, 0.67)
            # The feet stay put as the gunner loads the forward leg and
            # swings the socket from beside the old tyre towards the hub.
            for shoe in ("left_shoe", "right_shoe"):
                np.testing.assert_allclose(watching[shoe], ready[shoe], atol=1e-6)
            self.assertLess(watching["torso"][2, 3], 0.77)
            self.assertLess(ready["torso"][2, 3], watching["torso"][2, 3] - 0.04)
            self.assertGreater(ready["torso"][1, 3], watching["torso"][1, 3] + 0.02)
            self.assertLess(abs(ready["Socket"][0, 3]), abs(watching["Socket"][0, 3]) - 0.1)
            self.assertGreater(ready["Socket"][1, 1], watching["Socket"][1, 1])

    def test_left_rear_checks_the_failed_fit_before_committing_the_gun(self):
        ready, correction = _frame(2, 0.67), _frame(2, 0.715)
        # The gunner pulls the muzzle back and looks around the fitter.
        self.assertLess(correction["Socket"][1, 3], ready["Socket"][1, 3] - 0.05)
        self.assertLess(correction["Socket"][2, 3], ready["Socket"][2, 3] - 0.06)
        self.assertGreater(correction["head"][0, 1], ready["head"][0, 1] + 0.2)
        np.testing.assert_allclose(correction["left_shoe"], ready["left_shoe"], atol=1e-6)
        # Until the second seating, the other three guns have a clear lead.
        sockets = [_frame(i, 0.737)["Socket"][1, 3] for i in range(4)]
        for i in (0, 1, 3):
            self.assertGreater(sockets[i], sockets[2] + 0.2)

    def test_gunners_signal_in_turn_and_face_the_chief_through_release(self):
        for i in (0, 1, 3):
            self.assertGreater(_frame(i, 0.93)["right_hand"][2, 3], 1.3)
        self.assertLess(_frame(2, 0.93)["right_hand"][2, 3], 0.7)
        for i in range(4):
            signal = _frame(i, 0.984)
            self.assertGreater(signal["right_hand"][2, 3], 1.4)
            # Car-forward has opposite signs in the two local frames.
            forward = -1 if i % 2 else 1
            self.assertGreater(forward * signal["head"][0, 1], 0.4)

    def test_all_clear_is_visible_before_release_without_a_hand_jump(self):
        for i, tight in enumerate(_TIGHTEN):
            poses = [_frame(i, p) for p in np.arange(tight, 1.0, 1 / 420)]
            hand = np.array([frame["right_hand"][:3, 3] for frame in poses])
            self.assertGreater(hand[-1, 2], 1.4)
            self.assertLess(np.linalg.norm(np.diff(hand, axis=0), axis=1).max(), 0.09)
            self.assertGreater(hand[:, 2].max(), hand[-1, 2] + 0.02)
            reach = [np.linalg.norm(frame["right_upper_arm"][:3, 1]) for frame in poses]
            self.assertLess(max(reach), 1.01)

    def test_right_knee_and_socket_stay_seated_through_last_blow(self):
        for i in range(4):
            z = 0.361 if i < 2 else 0.399
            for strike in (_LOOSEN[i], _TIGHTEN[i]):
                for flat in (False, True):
                    first = _frame(i, strike, flat)
                    for offset in (0.008, 0.0235, 0.039, 0.047):
                        frame = _frame(i, strike + offset, flat)
                        for bone in ("right_shin", "Socket"):
                            np.testing.assert_allclose(
                                frame[bone][:3, 3], first[bone][:3, 3], atol=1e-6
                            )
                        self.assertAlmostEqual(frame["right_shin"][2, 3], 0.103)
                        for hand, x, y, dz in (
                            ("left_hand", -0.028, -0.277, -0.084),
                            ("right_hand", 0.02, -0.14, -0.055),
                        ):
                            grip = frame["Wrench"] @ (x, SOCKET[1] + y, z + dz, 1)
                            np.testing.assert_allclose(frame[hand][:, 3], grip, atol=1e-6)

    def test_one_boot_supports_each_step_even_with_the_heel_raised(self):
        for i in range(4):
            for p in np.arange(-0.22, 1.34, 0.007):
                frame = _frame(i, p)
                toes = [frame[name] @ (0, 0.212, 0, 1) for name in ("left_shoe", "right_shoe")]
                self.assertAlmostEqual(min(toe[2] for toe in toes), 0, places=6)

    def test_gun_clears_the_legs_while_stepping(self):
        for i in range(4):
            z = 0.361 if i < 2 else 0.399
            for p in np.arange(-0.22, 1.34, 0.007):
                frame = _frame(i, p)
                inlet = frame["Wrench"] @ (0, SOCKET[1] - 0.285, z - 0.165, 1)
                for leg in ("left", "right"):
                    hip = frame[leg + "_thigh"][:3, 3]
                    knee = frame[leg + "_shin"][:3, 3]
                    self.assertGreater(np.linalg.norm(frame["Socket"][:3, 3] - knee), 0.13)
                    # Distance from the air fitting to the hip-to-knee segment.
                    axis = knee - hip
                    offset = inlet[:3] - hip
                    along = np.clip((offset @ axis) / (axis @ axis), 0, 1)
                    self.assertGreater(np.linalg.norm(offset - along * axis), 0.125)
