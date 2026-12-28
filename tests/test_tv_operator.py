import unittest
from math import atan2, hypot
from types import SimpleNamespace

import numpy as np

from downforce import tv_mesh, tv_operator
from downforce.scene3d import rotation


class OperatorPoseTests(unittest.TestCase):
    def fixture(self, remote, key, target, attention=0):
        base = rotation(0.53)
        base[:3, 3] = (16, -35, 4)
        parts = tv_mesh.crane_parts if remote else tv_mesh.tower_parts
        neck = parts(0)[-1]
        lens_position = (-1.03, 7.12, 6.42, 1) if remote else (0, 0, tv_mesh.AXIS, 1)
        eye = (base @ lens_position)[:3]
        x, y, z = target - eye
        yaw = atan2(-x, y)
        pitch = atan2(z, hypot(x, y))
        lens = rotation(yaw, x=pitch)
        lens[:3, 3] = eye
        post = SimpleNamespace(
            idle_key=key,
            remote=remote,
            number=None if attention else 27,
            standby_motion=lambda distances, now: (None, 0),
            standby=(0.3, 0),
            return_pan=None,
            yaw=yaw,
            pitch=pitch,
            eye=eye,
            lens=lens,
            subject=target if not attention else None,
            incident=target if attention else None,
            attention=attention,
        )
        return post, base, neck

    def assert_grips(self, body, base, remote):
        _, y, z = tv_mesh.grip_axis(remote)
        half_span = 0.205 if remote else 0.31
        for x in (-half_span, half_span):
            grip = np.array((x, y, z, 1))
            np.testing.assert_allclose(body @ grip, base @ grip, atol=1e-6)

    def gaze(self, head, neck, remote):
        baked = rotation(x=-0.61 if remote else -0.13)[:3, :3]
        eye = neck + baked @ (0, 0.097, 0.119)
        return (head @ (*eye, 1))[:3], head[:3, :3] @ baked[:, 1]

    def test_tower_watches_crt_and_leans_without_moving_its_grip_or_lens(self):
        key = "tv:982:tower"
        car = np.array((-16, 28, 0.54))
        for level in (0, 0.5, 1):
            post, base, neck = self.fixture(False, key, car, attention=level)
            lens = post.lens.copy()
            body, head = tv_operator.pose(post, base, neck, (0,), 2.45)
            self.assert_grips(body, base, remote=False)
            np.testing.assert_array_equal(post.lens, lens)
            eye, direction = self.gaze(head, neck, remote=False)
            monitor = (base @ (0, -0.547, 1.557, 1))[:3]
            self.assertLess(np.linalg.norm(np.cross(monitor - eye, direction)), 0.033)
            if not level:
                following = body
        self.assertGreater(np.linalg.norm(body - following), 0.05)

    def test_crane_looks_to_each_subject_and_checks_its_console(self):
        for target, alert in (
            (np.array((-13, 1, 0.54)), 0),
            (np.array((17, 7, 0.54)), 1),
        ):
            post, base, neck = self.fixture(
                True, "tv:643:crane", target, attention=alert
            )
            target_errors = []
            monitor_errors = []
            monitor = (base @ (0, 0.500, 1.30, 1))[:3]
            lens = post.lens.copy()
            for now in np.arange(0, 7, 0.1):
                body, head = tv_operator.pose(post, base, neck, (0,), float(now))
                self.assert_grips(body, base, remote=True)
                eye, direction = self.gaze(head, neck, remote=True)
                to_subject = target - eye
                target_errors.append(np.linalg.norm(np.cross(to_subject, direction)))
                self.assertGreater(to_subject @ direction, 0)
                monitor_errors.append(
                    np.linalg.norm(np.cross(monitor - eye, direction))
                )
            self.assertLess(min(target_errors), 0.001)
            self.assertLess(min(monitor_errors), 0.08)
            self.assertGreater(max(monitor_errors), 0.20)
            np.testing.assert_array_equal(post.lens, lens)

    def test_seeking_reproduces_each_operators_independent_motion(self):
        target = np.array((-13, 1, 0.54))
        first, base, neck = self.fixture(True, "tv:643:crane", target)
        second, _, _ = self.fixture(True, "tv:1432:crane", target)
        times = np.arange(0, 7, 0.25)
        original = [tv_operator.pose(first, base, neck, (0,), now) for now in times]
        replay = [tv_operator.pose(first, base, neck, (0,), now) for now in times[::-1]]
        other = [tv_operator.pose(second, base, neck, (0,), now) for now in times]
        np.testing.assert_array_equal(original, replay[::-1])
        self.assertFalse(np.allclose(original, other))


if __name__ == "__main__":
    unittest.main()
