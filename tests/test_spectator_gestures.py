"""Exercise race-driven spectator tracking in the actual OpenGL vertex programs."""

import os
import sys
import unittest

import numpy as np

from downforce import shaders, spectator_shader
from downforce.spectator_family_mesh import CLAP_PALM, KNEE, LAP_PALM, PALM
from downforce.spectator_mesh import (
    CHIN,
    DROP,
    ELBOW,
    ELBOW_SEATED,
    ELBOW_STANDING,
    GRIP,
    HOIST,
    LEGS,
    PALMS_SEATED,
    PALMS_STANDING,
    SHOULDER,
    model,
)
from downforce.spectators import BEARERS, CARER, CHILD, LAP_CHILD, POSES


def _points(positions, joints):
    vertices = np.zeros((len(positions), 10), "f4")
    vertices[:, :3] = positions
    vertices[:, 4] = 1
    vertices[:, 9] = joints
    return vertices


def _seats(variants, watch=(0, 0, 0), reaction=(0, 0, 0)):
    rows = np.zeros((len(variants), 29), "f4")
    rows[:, 3:7] = (1, 1, 0, 1)
    rows[:, 7] = np.random.default_rng(31).random(len(rows))
    rows[:, 13] = -1
    rows[:, 15] = variants
    rows[:, 16:19] = watch
    rows[:, 19:22] = reaction
    return rows


@unittest.skipUnless(os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required")
class SpectatorGestureTests(unittest.TestCase):
    def setUp(self):
        import moderngl as gl

        options = (
            {"backend": "egl"}
            if sys.platform.startswith("linux") and not os.getenv("DISPLAY")
            else {}
        )
        ctx = gl.create_standalone_context(require=330, **options)
        self.ctx = ctx
        self.addCleanup(ctx.release)
        ctx.gc_mode = "auto"
        ctx.simple_framebuffer((1, 1)).use()
        self.view = ctx.program(vertex_shader=shaders.VERTEX, varyings=["world", "n"])
        self.shadow = ctx.program(
            vertex_shader=spectator_shader.SHADOW, varyings=["gl_Position"]
        )
        identity = np.eye(4, dtype="f4")
        self.view["camera"].write(identity)
        self.view["model"].write(identity)
        self.view["audience"].value = True
        self.view["wind"].value = (0, 1)
        self.shadow["camera"].write(identity)

    def _sample(self, vertices, seats, *, shadow=False, bind=True, t=3.4, surface=1):
        import moderngl as gl

        program = self.shadow if shadow else self.view
        attrs = (
            ("seat", "stance", "look")
            if shadow
            else ("seat", "stance", "wardrobe", "look")
        )
        layout = "4f 4f 16x 4f" if shadow else "4f 4f 4f 4f"
        if bind:
            layout += " 3f 3f 3f 4f /i"
            attrs += ("watch", "reaction", "pointing", "exchange")
        else:
            layout += " 52x /i"
        vertex_data = (
            ("3f 24x 1f", "position", "polish")
            if shadow
            else ("3f 3f 3f 1f", "position", "normal", "colour", "polish")
        )
        components = 4 if shadow else 6
        if shadow:
            program["fan_time"].value = t
        else:
            program["storm"].value = (0.6, 1, 0, t)
            program["surface"].value = surface
        mesh = self.ctx.buffer(vertices)
        instances = self.ctx.buffer(seats)
        result = self.ctx.buffer(reserve=len(vertices) * len(seats) * components * 4)
        vao = self.ctx.vertex_array(
            program, [(mesh, *vertex_data), (instances, layout, *attrs)]
        )
        vao.transform(
            result, mode=gl.POINTS, vertices=len(vertices), instances=len(seats)
        )
        return np.frombuffer(result.read(), "f4").reshape(len(seats), len(vertices), -1)

    def test_head_leads_torso_in_a_mirrored_stance(self):
        vertices = _points(((0, 0.1, 0.8), (0, 0.1, 0.42)), (1, 0))
        seats = _seats([POSES + 2] * 4)
        seats[:, 6:8] = ((1, 0.45), (1, 0.45), (-1, 0.45), (-1, 0.45))
        seats[:, 16:19] = ((1.12, -0.34, 1), (-1.12, -0.34, 1)) * 2
        view = self._sample(vertices, seats)
        heads, torsos = view[:, 0, 3:], view[:, 1, 3:]
        self.assertTrue((heads[:, 0] * (-1, 1, 1, -1) > 0.76).all())
        self.assertTrue((heads[:, 1] > 0.3).all())
        self.assertTrue((heads[:, 2] < -0.21).all())
        self.assertTrue((torsos[:, 0] * (-1, 1, 1, -1) > 0.29).all())
        self.assertTrue((np.abs(torsos[:, 0]) < np.abs(heads[:, 0])).all())
        np.testing.assert_allclose(view[:2, :, 0], -view[2:, :, 0])
        np.testing.assert_allclose(view[:2, :, 1:3], view[2:, :, 1:3])

        seats[:, 18] = 0
        idle = self._sample(vertices, seats)
        np.testing.assert_array_equal(idle, self._sample(vertices, seats, bind=False))
        seats[:, 18] = 0.5
        half = self._sample(vertices, seats)
        self.assertTrue(
            (
                np.linalg.norm(half[:, 0] - idle[:, 0], axis=1)
                < np.linalg.norm(view[:, 0] - idle[:, 0], axis=1)
            ).all()
        )

    def test_battle_lean_celebration_and_recoil_have_different_silhouettes(self):
        shoulder = np.asarray(SHOULDER)
        elbow = np.asarray(ELBOW_STANDING)
        palm = (0.228, 0.108, -0.115)
        vertices = _points(
            (
                (0, 0.17, 0.46),
                palm,
                (-palm[0], *palm[1:]),
                elbow,
                elbow,
                shoulder,
                shoulder,
                (0.16, 0.05, -0.87),
            ),
            (0, 2, 3, 2, 6, 0, 6, LEGS),
        )
        seats = _seats([POSES + 2] * 64, watch=(0.35, -0.22, 0.8))
        frames = []
        for reaction in ((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 1, 1)):
            seats[:, 19:22] = reaction
            frames.append(self._sample(vertices, seats, t=3.7))
        idle, duel, passed, crash, overlap = frames
        self.assertTrue((duel[:, 0, 1] - idle[:, 0, 1] > 0.11).all())
        self.assertTrue((idle[:, 0, 1] - crash[:, 0, 1] > 0.15).all())
        self.assertGreater(np.median(passed[:, 1:3, 2].max(axis=1)), 1.47)
        self.assertGreater(np.ptp(passed[:, 1:3, 2].max(axis=1)), 0.27)
        self.assertGreater(np.ptp(crash[:, 1:3, 2].max(axis=1)), 0.23)
        np.testing.assert_allclose(crash, overlap, atol=1e-6)
        for frame in (duel, passed, crash):
            np.testing.assert_allclose(frame[:, 3, :3], frame[:, 4, :3], atol=1e-6)
            np.testing.assert_allclose(frame[:, 5, :3], frame[:, 6, :3], atol=1e-6)
            np.testing.assert_array_equal(frame[:, 7, :3], idle[:, 7, :3])

    def test_seated_and_standing_lod_match_the_reactive_sun_silhouette(self):
        for standing in (False, True):
            vertices = model(2 * POSES + standing)
            seats = _seats([int(standing) * POSES + 2] * 4)
            seats[:, 6] = (1, -1, 1, -1)
            seats[:, 16:19] = ((-1, -0.27, 1), (1, -0.35, 1)) * 2
            seats[1:, 19:22] = np.eye(3, dtype="f4")
            positions = self._sample(vertices, seats)[..., :3]
            shadow = self._sample(vertices, seats, shadow=True)[..., :3]
            np.testing.assert_allclose(positions, shadow, atol=1e-6)

    def test_children_swing_their_feet_independently_from_fixed_knees(self):
        x, y, z = KNEE
        vertices = _points(
            (KNEE, KNEE, (x, y, z - 0.3), (-x, y, z - 0.3)), (LEGS, 9, 9, 10)
        )
        seats = _seats([2] * 16, watch=(0.9, -0.21, 1), reaction=(0, 1, 0))
        seats[:, 13] = [CHILD, LAP_CHILD] * 8
        frames = np.stack([self._sample(vertices, seats, t=t) for t in range(16)])
        np.testing.assert_allclose(frames[:, :, 0, :3], frames[:, :, 1, :3], atol=1e-6)
        shins = frames[:, :, 2, :3] - frames[:, :, 1, :3]
        np.testing.assert_allclose(np.linalg.norm(shins, axis=2), 0.3, atol=1e-6)
        feet = frames[:, :, 2:, 1]
        self.assertGreater(np.median(np.ptp(feet, axis=0)), 0.09)
        self.assertGreater(np.max(np.abs(feet[:, :, 0] - feet[:, :, 1])), 0.09)
        self.assertGreater(np.ptp(feet[:, :, 0], axis=1).max(), 0.1)

    def test_adult_keeps_hold_of_child_while_tracking_and_reacting(self):
        elbow = (0.247, 0.19, 0.172)
        vertices = _points(
            (elbow, elbow, (0.12, 0.36, 0.16), (0, 0.15, 0.81)), (0, LEGS, LEGS, 1)
        )
        seats = _seats([2] * 6)
        seats[:, 13] = CARER
        seats[:, 16:19] = ((-1.3, -0.45, 1), (1.3, -0.45, 1)) * 3
        seats[:, 19:22] = np.repeat(np.eye(3), 2, axis=0)
        view = self._sample(vertices, seats)
        np.testing.assert_allclose(np.ptp(view[:, 2, :3], axis=0), 0)
        separation = np.linalg.norm(view[:, 0, :3] - view[:, 1, :3], axis=1)
        self.assertLess(separation.max(), 0.055)
        self.assertGreater(np.ptp(view[:, 3, 0]), 0.17)

    def test_child_waves_clear_of_the_larger_head(self):
        seats = _seats([5] * 64, reaction=(0, 1, 0))
        for role, palm in (
            (CHILD, (0.143, 0.31, 0.078)),
            (LAP_CHILD, (0.13, 0.316, 0.096)),
        ):
            seats[:, 13] = role
            vertices = _points(((0, 0.045, 0.72), palm), (1, 2))
            view = self._sample(vertices, seats)
            raised = view[:, 1, 2] > 0.67
            self.assertTrue(raised.any())
            offset = view[raised, 1, :3] - view[raised, 0, :3]
            self.assertGreater(np.linalg.norm(offset, axis=1).min(), 0.19)

    def test_pointing_follows_car_on_either_side_without_separating_joints(self):
        for role, variant, palm in (
            (CHILD, 0, CLAP_PALM),
            (CHILD, 5, PALM),
            (LAP_CHILD, 2, LAP_PALM),
            (-1, 1, PALMS_SEATED[0]),
            (-1, 0, PALMS_SEATED[1]),
            (-1, 6, PALMS_SEATED[2]),
            (-1, POSES + 1, PALMS_STANDING[0]),
            (-1, POSES + 9, PALMS_STANDING[1]),
            (-1, POSES + 3, PALMS_STANDING[2]),
        ):
            elbow = ELBOW_STANDING if variant >= POSES else ELBOW_SEATED
            extension = 0.078 if role == -1 else 0.065
            for hand in (1, -1):
                side = int(hand < 0)
                points = [SHOULDER, SHOULDER, elbow, elbow, palm, palm]
                mesh = _points(
                    points, (0, 6 + side, 6 + side, 2 + side, 2 + side, 11 + side)
                )
                mesh[:, 0] *= hand
                rows = _seats([variant] * 16)
                rows[:, 13] = role
                rows[:, 6] = [1, -1] * 8
                rows[:, 16] = np.linspace(-0.95, 0.95, len(rows))
                rows[:, 17:19] = (-0.18, 1)
                rows[:, 22:24] = rows[:, 16:18]
                for lift in (0, 0.42, 1):
                    rows[:, 24] = hand * lift
                    frame = self._sample(mesh, rows)[..., :3]
                    np.testing.assert_allclose(frame[:, 0], frame[:, 1], atol=1e-6)
                    np.testing.assert_allclose(frame[:, 2], frame[:, 3], atol=1e-6)
                    finger = frame[:, 5] - frame[:, 4]
                    np.testing.assert_allclose(
                        np.linalg.norm(finger, axis=1), extension * lift, atol=1e-6
                    )
                    forearm = frame[:, 4] - frame[:, 3]
                    np.testing.assert_allclose(np.cross(finger, forearm), 0, atol=1e-6)
                x, y, z = finger.T
                np.testing.assert_allclose(
                    np.arctan2(-x * rows[:, 6], y), rows[:, 16], atol=0.05
                )
                np.testing.assert_allclose(
                    np.arctan2(z, np.hypot(x, y)), rows[:, 17], atol=0.07
                )

    def test_speaker_moves_jaw_and_inside_hand_while_listener_holds_still(self):
        palm = PALMS_SEATED[0]
        mesh = _points(
            [
                np.add(CHIN, (0, 0.095, 0.040)),
                np.add(CHIN, (0, 0.100, 0.051)),
                np.add(CHIN, (0, 0.102, 0.124)),
                palm,
                (-palm[0], *palm[1:]),
            ],
            (1, 1, 1, 2, 3),
        )
        rows = _seats([1] * 2)
        rows[:, 25:28] = ((-1.5, 0, 1), (1.5, 0, 1))
        still = self._sample(mesh, rows)[..., :3]
        rows[:, 28] = 1
        speaking = self._sample(mesh, rows)[..., :3]
        change = np.linalg.norm(speaking - still, axis=2)
        self.assertTrue((change[:, 0] > 0).all())
        np.testing.assert_array_equal(change[:, 1:3], 0)
        self.assertGreater(min(change[0, 3], change[1, 4]), 0.05)
        self.assertEqual(max(change[0, 4], change[1, 3]), 0)
        # Measure the mouth relative to the upper lip through the phrase.
        frames = np.stack(
            [self._sample(mesh, rows, t=t) for t in np.arange(0, 1, 0.04)]
        )
        opening = np.linalg.norm(frames[:, :, 0, :3] - frames[:, :, 1, :3], axis=2)
        self.assertGreater(np.ptp(opening, axis=0).min(), 0.009)

    def test_child_looks_up_and_parent_looks_down_in_both_draws(self):
        mesh = _points(((0, 0.08, 0.76), (0.12, 0.36, 0.16)), (1, LEGS))
        rows = _seats([2] * 4, watch=(0.93, -0.22, 1))
        rows[:, 13] = (CARER, LAP_CHILD, -1, CHILD)
        rows[:, 25:28] = (
            (0.32, -0.68, 1),
            (1.75, 0.60, 1),
            (1.48, -0.34, 1),
            (-1.48, 0.34, 1),
        )
        frame = self._sample(mesh, rows)
        self.assertTrue((frame[[1, 3], 0, 5] > 0.23).all())
        self.assertTrue((frame[[0, 2], 0, 5] < -0.23).all())
        self.assertLess(frame[2, 0, 3], -0.8)
        self.assertGreater(frame[3, 0, 3], 0.8)
        shadow = self._sample(mesh, rows, shadow=True)
        np.testing.assert_allclose(frame[..., :3], shadow[..., :3], atol=1e-6)
        rows[:, 25:] = 0
        np.testing.assert_array_equal(self._sample(mesh, rows)[:, 1], frame[:, 1])

    def test_overtake_opens_and_closes_the_palms_for_clappers(self):
        for variant, palm in (
            (0, (0.087, 0.343, 0.176)),
            (POSES, (0.095, 0.227, -0.036)),
        ):
            vertices = _points((palm, (-palm[0], *palm[1:])), (2, 3))
            seats = _seats([variant] * 16, reaction=(0, 1, 0))
            spans = []
            for t in np.linspace(0, 1.15, 18):
                frame = self._sample(vertices, seats, t=t)
                spans.append(np.linalg.norm(frame[:, 0, :3] - frame[:, 1, :3], axis=1))
            self.assertTrue((np.min(spans, axis=0) < 0.10).all())
            self.assertTrue((np.min(spans, axis=0) > 0.06).all())
            self.assertTrue((np.max(spans, axis=0) > 0.17).all())

    def test_reaction_preserves_flag_grip_and_hoist_on_both_sides(self):
        x, y, z = GRIP
        finger = (x + 0.012, y, z + 0.042)
        vertices = _points(
            (
                GRIP,
                GRIP,
                (x, y, z + HOIST),
                (x, y, z + HOIST - DROP),
                (x, y, z + HOIST),
                (x, y, z + HOIST - DROP),
                finger,
                finger,
                ELBOW,
                ELBOW,
                SHOULDER,
                SHOULDER,
            ),
            (2, 4, 4, 4, 5, 5, 2, 4, 6, 2, 0, 6),
        )
        vertices[5, 7] = 1
        seats = _seats([BEARERS[0] + POSES] * 6, watch=(1.1, -0.28, 0.9))
        seats[:, 6] = (1, -1, 1, -1, 1, -1)
        seats[:, 13:15] = (0, 1.5)
        seats[:2, 19:22] = (0.65, 0.75, 0)
        seats[2:4, 19:22] = (0.4, 1, 0.65)
        seats[4:, 19:22] = (1, 1, 1)
        for t in (0, 0.42, 1.3, 3.1):
            frame = self._sample(vertices, seats, t=t)
            np.testing.assert_allclose(frame[:, 0, :3], frame[:, 1, :3], atol=1e-6)
            np.testing.assert_allclose(frame[:, 2:4, :3], frame[:, 4:6, :3], atol=1e-6)
            np.testing.assert_allclose(frame[:, 6, :3], frame[:, 7, :3], atol=1e-6)
            np.testing.assert_allclose(frame[:, 8, :3], frame[:, 9, :3], atol=1e-6)
            np.testing.assert_allclose(frame[:, 10, :3], frame[:, 11, :3], atol=1e-6)
            for a, b, start, end in ((0, 8, GRIP, ELBOW), (8, 10, ELBOW, SHOULDER)):
                length = np.linalg.norm(np.subtract(start, end))
                np.testing.assert_allclose(
                    np.linalg.norm(frame[:, a, :3] - frame[:, b, :3], axis=1),
                    length,
                    atol=1e-6,
                )
            np.testing.assert_array_equal(
                frame, self._sample(vertices, seats, t=t, surface=3)
            )

    def test_flyby_raises_the_grip_and_speeds_up_the_sweep(self):
        top = (*GRIP[:2], GRIP[2] + HOIST)
        vertices = _points((SHOULDER, GRIP, top), (6, 2, 4))
        seats = _seats([BEARERS[0], BEARERS[1] + POSES] * 6)
        seats[:, 13:15] = (0, 1.5)
        # Pair each bearer with their quiet self at exactly the same time.
        seats = np.vstack((seats, seats))
        seats[12:, 20] = 1
        samples = np.array(
            [self._sample(vertices, seats, t=t)[..., :3] for t in np.arange(43, 47, 1 / 30)]
        )
        quiet, cheering = np.split(samples, 2, axis=1)
        rise = cheering[:, :, 1, 2] - cheering[:, :, 0, 2]
        self.assertGreater(rise.mean(), 0.36)
        self.assertGreater((cheering[:, :, 1, 2] - quiet[:, :, 1, 2]).mean(), 0.12)

        def sweep(frame):
            pole = frame[:, :, 2] - frame[:, :, 1]
            return np.linalg.norm(np.diff(pole, axis=0), axis=-1).mean(axis=0)

        self.assertTrue((sweep(cheering) > 1.4 * sweep(quiet)).all())

    def test_flag_bearers_pause_and_raise_their_poles_at_different_times(self):
        top = (*GRIP[:2], GRIP[2] + HOIST)
        vertices = _points((SHOULDER, GRIP, top), (6, 2, 4))
        seats = _seats([BEARERS[0], BEARERS[1] + POSES] * 4)
        seats[:, 13:15] = (0, 1.5)
        sampled = np.array(
            [self._sample(vertices, seats, t=t)[..., :3] for t in np.arange(0, 20, .125)]
        )
        grip_rise = sampled[:, :, 1, 2] - sampled[:, :, 0, 2]
        shaft_side = sampled[:, :, 2, 0] - sampled[:, :, 1, 0]
        resting = grip_rise < .22
        raised = grip_rise > .37
        self.assertTrue((resting.sum(axis=0) > 20).all())
        self.assertTrue((raised.sum(axis=0) > 5).all())
        self.assertTrue((np.ptp(shaft_side, axis=0) > .45).all())
        self.assertTrue((resting.any(axis=1) & raised.any(axis=1)).any())
