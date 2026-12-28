"""Crowd layout, rigging and the actual race-clock vertex transforms."""

import os
import random
import sys
import unittest
from types import SimpleNamespace

import numpy as np

from downforce import shaders, spectator_shader
from downforce.adelaide_event import _rail_fans
from downforce.adelaide_grandstands import Bank
from downforce.adelaide_stand_mesh import draw_bank
from downforce.adelaide_villages import _pennant
from downforce.goldstone import FLAG_WIDTH, PENNANT_DROP, RED, _Mesh, _Site, _stand
from downforce.spectator_draw import Crowd, _place_fans
from downforce.spectator_flags import FLAGS, aspect
from downforce.spectator_mesh import DROP, GRIP, HOIST, LEGS, model
from downforce.spectators import (
    BEARERS,
    CARER,
    CHILD,
    FAMILY_POSES,
    LAP_CHILD,
    POSES,
    QUIET,
    fan,
)
from downforce.storm import Conditions, scene_elapsed


class CrowdTests(unittest.TestCase):
    def roster(self, terrain=None):
        fans = []
        mesh = _Mesh(spectators=fans)
        _stand(_Site(mesh, (20, 30), (0, -1)), random.Random(2), RED)
        mesh.foundation(0, 20, 30)
        start = len(mesh.faces)
        _rail_fans(_Site(mesh, (12, 5), (0, 1)), random.Random(2))
        mesh.foundation(start, 12, 5)
        mesh.vertices(terrain)
        return np.asarray(fans)

    def test_stands_and_rail_use_a_reproducible_mix_of_people_and_flags(self):
        data = self.roster()
        np.testing.assert_array_equal(data, self.roster())
        self.assertGreater(len(data), 180)
        self.assertEqual(data.shape[1], 16)
        self.assertTrue(np.isfinite(data).all())
        np.testing.assert_allclose(np.linalg.norm(data[:, 4:6], axis=1), 1, atol=1e-6)
        self.assertGreater(len(np.unique(data[:, 15])), 16)
        flags = data[:, 13] >= 0
        np.testing.assert_array_equal(flags, np.isin(data[:, 15] % POSES, BEARERS))
        self.assertGreater(flags[:-9].sum(), 2)
        self.assertEqual(flags[-9:].sum(), 2)
        self.assertIn(FLAGS.index("AU"), data[-9:, 13])
        for row in data[flags]:
            self.assertAlmostEqual(row[14], aspect(FLAGS[int(row[13])]), places=6)
            self.assertEqual(abs(row[6]), 1)

    def test_benches_share_the_plinth_but_feet_follow_the_bank(self):
        class Slope:
            @staticmethod
            def sample(x, y):
                return 4 + x * 0.1

        flat = self.roster()
        elevated = self.roster(Slope())
        dz = elevated[:, 2] - flat[:, 2]
        np.testing.assert_allclose(dz[:-9], 7.5, atol=1e-5)
        np.testing.assert_allclose(dz[-9:], 4 + flat[-9:, 0] * 0.1, atol=1e-5)

    def test_adelaide_pit_stand_has_seated_fans_and_keeps_poles_clear_of_roof(self):
        fans = []
        mesh = _Mesh(spectators=fans)
        bank = Bank("Pit", 75, 30, 0, -1, 48, 10, "pit")
        draw_bank(mesh, bank)
        mesh.vertices()
        seats = np.asarray(fans)
        self.assertGreater(len(seats), 400)
        self.assertTrue((seats[:, 15] < POSES).all())
        flags = seats[seats[:, 13] >= 0]
        self.assertGreater(len(flags), 4)
        self.assertIn(FLAGS.index("AU"), flags[:, 13])
        self.assertLess(flags[:, 2].max(), seats[:, 2].max() - 0.8)

    def test_children_use_seats_or_share_their_carers_facing_and_bench(self):
        fans = []
        mesh = _Mesh(spectators=fans)
        site = _Site(mesh, (20, 30), (0.6, -0.8))
        site.box(0, 0, 0, 20, 12, 0.35, RED)
        for i in range(1000):
            flag = "AU" if i % 10 == 0 else None
            fan(site, i % 50, i // 50, 0.35, RED, 0xB57850, RED, 0.24, 1, flag=flag)
        mesh.vertices()
        seats = np.asarray(fans)
        roles = seats[:, 13]
        adults = np.flatnonzero(roles == CARER)
        laps = np.flatnonzero(roles == LAP_CHILD)
        chairs = seats[roles == CHILD]
        self.assertEqual(len(seats) - len(laps), 1000)
        self.assertEqual((roles >= 0).sum(), 100)
        self.assertGreater(len(chairs), 40)
        self.assertGreater(len(laps), 12)
        for role, poses in FAMILY_POSES.items():
            self.assertEqual(set(seats[roles == role, 15]), set(poses))
        np.testing.assert_allclose(chairs[:, 2], 0.35)
        self.assertTrue(((chairs[:, 3] >= 0.69) & (chairs[:, 3] <= 0.82)).all())
        np.testing.assert_array_equal(laps, adults + 1)
        np.testing.assert_array_equal(seats[adults, :3], seats[laps, :3])
        seats = _place_fans(seats)
        parents, children = seats[adults], seats[laps]
        np.testing.assert_array_equal(parents[:, 4:6], children[:, 4:6])
        np.testing.assert_array_equal(parents[:, 8], children[:, 8])
        self.assertTrue((parents[:, 7] != children[:, 7]).all())
        self.assertTrue((children[:, 3] < chairs[:, 3].min()).all())
        forward = np.column_stack((-parents[:, 5], parents[:, 4]))
        np.testing.assert_allclose(
            children[:, :2] - parents[:, :2], 0.31 * forward, atol=1e-5
        )
        np.testing.assert_allclose(children[:, 2] - parents[:, 2], 0.155, atol=1e-6)

    def test_complete_triangles_and_shared_cloth_edges(self):
        for index in range(2 * POSES + 2):
            data = model(index)
            self.assertEqual(len(data) % 3, 0)
            self.assertTrue(np.isfinite(data).all())
            np.testing.assert_allclose(
                np.linalg.norm(data[:, 3:6], axis=1), 1, atol=1e-6
            )
            cloth = data[data[:, 9] == 5]
            if index % POSES not in BEARERS:
                self.assertFalse(len(cloth))
                continue
            self.assertGreater(len(cloth), 0)
            np.testing.assert_allclose(cloth[:, 0], GRIP[0] + cloth[:, 6], atol=1e-6)
            np.testing.assert_allclose(
                cloth[:, 2], GRIP[2] + HOIST - DROP * cloth[:, 7], atol=1e-6
            )

    def test_quiet_standing_people_have_team_colours_and_relaxed_poses(self):
        data = []
        mesh = _Mesh(spectators=data)
        site = _Site(mesh, (20, 30), (0, -1))
        shirt, skin, cap = 0x2250FF, 0x91634B, 0xF42222
        site.box(0, 0, 0, 1, 1, 0.05, shirt)
        for x in range(32):
            fan(site, x * 0.6, 0, 0, shirt, skin, cap, 0, 1, standing=True, quiet=True)
        mesh.vertices()
        seats = np.asarray(data)
        self.assertEqual(len(seats), 32)
        self.assertTrue(np.isin(seats[:, 15] - POSES, QUIET).all())
        self.assertTrue((seats[:, 13] < 0).all())
        self.assertTrue((seats[:, (8, 10, 11)] == (skin, shirt, cap)).all())
        self.assertGreater(len(np.unique(seats[:, 7])), 30)

    def test_scene_clock_preserves_prestart_and_empty_rear_view(self):
        view = SimpleNamespace(prestart=-28.6, elapsed=-12.0)
        poses = (SimpleNamespace(elapsed=-11.8),)
        conditions = Conditions(-11.75)
        self.assertEqual(scene_elapsed(view, poses, conditions), -28.6)
        view.prestart = None
        self.assertEqual(scene_elapsed(view, poses, conditions), -11.75)
        self.assertEqual(scene_elapsed(view, (), None), -12.0)
        self.assertEqual(scene_elapsed(SimpleNamespace(), poses, None), -11.8)
        view.exposed_scene = SimpleNamespace(elapsed=-28.6)
        self.assertEqual(scene_elapsed(view, poses, conditions), -28.6)

    def _context(self):
        import moderngl as gl

        options = (
            {"backend": "egl"}
            if sys.platform.startswith("linux") and not os.getenv("DISPLAY")
            else {}
        )
        ctx = gl.create_standalone_context(require=330, **options)
        self.addCleanup(ctx.release)
        ctx.simple_framebuffer((1, 1)).use()
        return ctx

    @staticmethod
    def _pass(program, pole, speed=60, age=0, lateral=5):
        """Place the closest approach `age` seconds past the wake's arrival."""
        source = np.zeros((program["wakeCars"].array_length, 4), "f4")
        velocity = np.zeros((len(source), 2), "f4")
        distance = np.hypot(lateral, 1.35 * 1.2)
        delay = 0.035 + 0.028 * distance
        source[0] = (
            pole[0] + speed * (delay + age),
            pole[1] - lateral,
            pole[2] - 1.2,
            speed,
        )
        velocity[0, 0] = speed
        program["wakeCars"].write(source)
        program["wakeVelocity"].write(velocity)
        program["wakeCount"].value = 1

    @unittest.skipUnless(
        os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required"
    )
    def test_family_poses_share_the_seated_silhouette_at_distance(self):
        import moderngl as gl

        ctx = self._context()
        gpu = SimpleNamespace(
            gl=gl,
            ctx=ctx,
            main=ctx.program(
                vertex_shader=shaders.VERTEX, varyings=["world", "n", "paint", "leafUV"]
            ),
            anisotropy=1,
            _keep=lambda obj: obj,
        )
        variants = [(role, v) for role, poses in FAMILY_POSES.items() for v in poses]
        seats = np.zeros((len(variants), 16), "f4")
        seats[:, 3:7] = (1, 1, 0, 1)
        seats[:, (13, 15)] = variants
        seats[:, 14] = 1
        crowd = Crowd(gpu, seats)
        matrix = np.eye(4)
        near = dict(crowd.visible(matrix, 100))
        self.assertEqual(len(near), len(variants))
        self.assertTrue(near.keys() <= crowd.batches.keys())
        far = dict(crowd.visible(matrix, 24))
        self.assertEqual(far.keys(), {2 * POSES})
        np.testing.assert_array_equal(far[2 * POSES], crowd.seats)
        self.assertTrue(crowd.shadows[2 * POSES][0].all())

    @unittest.skipUnless(
        os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required"
    )
    def test_gpu_grip_and_cloth_stay_attached_in_rain_and_mirror(self):
        import moderngl as gl

        ctx = self._context()
        # Transform feedback runs the actual scenery shader without reading pixels.
        prog = ctx.program(
            vertex_shader=shaders.VERTEX, varyings=["world", "paint", "leafUV", "n"]
        )
        prog["camera"].write(np.eye(4, dtype="f4"))
        prog["model"].write(np.eye(4, dtype="f4"))
        prog["audience"].value = True
        prog["wind"].value = (0, 1)
        seat = self.roster()[-7]
        data = model(int(seat[15]))
        # Sample both sides of the hand/shaft joint, two points on the shaft
        # and the matching cloth seam, plus a point at the free end.
        vertices = np.zeros((7, 10), "f4")
        vertices[:, :3] = GRIP
        vertices[:, 4] = 1
        vertices[:, 9] = (2, 4, 4, 4, 5, 5, 5)
        vertices[2:4, 2] += (HOIST, HOIST - DROP)
        for i, (u, v) in enumerate(((0, 0), (0, 1), (1, 0)), 4):
            vertices[i] = data[
                (data[:, 9] == 5) & (data[:, 6] == u) & (data[:, 7] == v)
            ][0]
        vao = ctx.vertex_array(
            prog,
            [
                (
                    ctx.buffer(vertices),
                    "3f 3f 3f 1f",
                    "position",
                    "normal",
                    "colour",
                    "polish",
                ),
                (
                    ctx.buffer(seat),
                    "4f 4f 4f 4f /i",
                    "seat",
                    "stance",
                    "wardrobe",
                    "look",
                ),
            ],
        )
        result = ctx.buffer(reserve=7 * 12 * 4)

        def sample(t, surface=1):
            prog["surface"].value = surface
            prog["storm"].value = (0.6, 1.0, 0.0, t)
            vao.transform(result, mode=gl.POINTS, vertices=7, instances=1)
            return np.frombuffer(result.read(), "f4").reshape(7, 12)[:, :3]

        frames = np.stack([sample(t) for t in np.linspace(0, 3, 24)])
        np.testing.assert_allclose(frames[:, 0], frames[:, 1], atol=1e-5)
        np.testing.assert_allclose(frames[:, 2:4], frames[:, 4:6], atol=1e-5)
        self.assertGreater(np.ptp(frames[:, 0, 0]), 0.10)
        self.assertGreater(np.ptp(frames[:, 2, 0]), 0.50)
        self.assertGreater(np.ptp(frames[:, 6, 1] - frames[:, 4, 1]), 0.1)
        np.testing.assert_array_equal(frames[0], sample(0, surface=3))
        np.testing.assert_array_equal(frames[0], sample(0))

        prog["wind"].value = (0.0, 0.0)
        calm = sample(0)
        pole = calm[4:6].mean(axis=0)
        self._pass(prog, pole)
        wake = sample(0)
        np.testing.assert_array_equal(wake[:6], calm[:6])
        self.assertGreater(np.linalg.norm(wake[-1] - calm[-1]), 0.05)
        np.testing.assert_array_equal(wake, sample(0, surface=3))

    @unittest.skipUnless(
        os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required"
    )
    def test_gpu_fixed_cloth_responds_to_air_and_keeps_its_seams(self):
        import moderngl as gl

        ctx = self._context()
        prog = ctx.program(vertex_shader=shaders.VERTEX, varyings=["world", "n", "paint"])
        prog["camera"].write(np.eye(4, dtype="f4"))
        prog["model"].write(np.eye(4, dtype="f4"))
        prog["storm"].value = (0.4, 0.2, 0.0, 6230.0)

        for hanging, length in ((False, FLAG_WIDTH), (True, PENNANT_DROP)):
            with self.subTest(hanging=hanging):
                mesh = _Mesh()
                site = _Site(mesh, (15, 30), (0, 1))
                if hanging:
                    _pennant(site, 0, RED)
                else:
                    site.flag(0, 0, 6, RED)
                mesh = mesh.vertices()
                cloth = mesh[(mesh[:, 9] >= 3 / 1024) & (mesh[:, 9] <= 4 / 1024)]
                vao = ctx.vertex_array(
                    prog,
                    [(
                        ctx.buffer(cloth), "3f 3f 3f 1f", "position", "normal", "colour", "polish"
                    )],
                )
                result = ctx.buffer(reserve=len(cloth) * 9 * 4)
                _, first, mapping = np.unique(
                    cloth[:, :3], axis=0, return_index=True, return_inverse=True
                )
                pinned = cloth[:, 9] == 3 / 1024
                leech = cloth[:, 9] == 4 / 1024
                same_height = cloth[:, 5] == cloth[pinned, 5][0]

                def sample(wind, surface=1, vao=vao, result=result, cloth=cloth):
                    prog["wind"].value = wind
                    prog["surface"].value = surface
                    vao.transform(result, mode=gl.POINTS, vertices=len(cloth))
                    return np.frombuffer(result.read(), "f4").reshape(-1, 9)

                north = sample((0, 1))
                south = sample((0, -1))
                calm = sample((0, 0))
                np.testing.assert_array_equal(north, sample((0, 1), surface=3))
                np.testing.assert_allclose(north[:, :6], north[first[mapping], :6], atol=2e-5)
                np.testing.assert_array_equal(north[:, 6:], cloth[:, 6:9])
                np.testing.assert_allclose(np.linalg.norm(north[:, 3:6], axis=1), 1, atol=1e-5)
                np.testing.assert_array_equal(north[pinned, :3], cloth[pinned, :3])
                self.assertGreater(north[leech, 1].mean(), cloth[leech, 1].mean() + 0.2)
                self.assertLess(south[leech, 1].mean(), cloth[leech, 1].mean() - 0.2)
                edge = north[leech & same_height, :3][0]
                hoist = north[pinned & same_height, :3][0]
                self.assertLessEqual(np.linalg.norm(edge - hoist), length + 1e-5)
                if not hanging:
                    self.assertGreater(north[leech, 2].mean(), calm[leech, 2].mean() + 0.15)

                pole = calm[pinned, :3].mean(axis=0)
                self._pass(prog, pole, lateral=26)
                np.testing.assert_array_equal(sample((0, 0)), calm)
                self._pass(prog, pole, speed=25)
                slower = sample((0, 0))[leech, :3]
                self._pass(prog, pole)
                faster = sample((0, 0))[leech, :3]
                self.assertGreater(np.linalg.norm(faster - calm[leech, :3]), 0.15)
                self.assertGreater(
                    np.linalg.norm(faster - calm[leech, :3]),
                    np.linalg.norm(slower - calm[leech, :3]),
                )
                self._pass(prog, pole, age=1.4)
                np.testing.assert_array_equal(sample((0, 0)), calm)
                prog["wakeCount"].value = 0

    @unittest.skipUnless(
        os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required"
    )
    def test_gpu_individual_actions_keep_contacts_and_match_shadow_time(self):
        import moderngl as gl

        ctx = self._context()
        main = ctx.program(vertex_shader=shaders.VERTEX, varyings=["world"])
        shadow = ctx.program(
            vertex_shader=spectator_shader.SHADOW, varyings=["gl_Position"]
        )
        identity = np.eye(4, dtype="f4")
        main["camera"].write(identity)
        main["model"].write(identity)
        main["audience"].value = True
        shadow["camera"].write(identity)

        # Torso, head, right palm, leg above the ankle, planted shoe.
        vertices = np.zeros((5, 10), "f4")
        vertices[:, :3] = (
            (0, 0.17, 0.41),
            (0, 0.15, 0.81),
            (0.228, 0.108, -0.115),
            (0.19, 0, -0.39),
            (0.16, 0.05, -0.87),
        )
        vertices[:, 9] = (0, 1, 2, LEGS, LEGS)
        seats = np.tile(self.roster()[0], (32, 1)).astype("f4")
        seats[:, :7] = (0, 0, 0, 1, 1, 0, 1)
        seats[:, 7] = np.random.default_rng(19).random(len(seats))
        seats[:, 12:15] = (0, -1, 0)
        seats[:16, 15] = 5 + POSES
        seats[16:24, 15] = 5
        seats[24:, 15] = QUIET[0] + POSES
        mesh, instances = ctx.buffer(vertices), ctx.buffer(seats)
        instance_data = (instances, "4f 4f 16x 4f /i", "seat", "stance", "look")
        positions = (mesh, "3f 24x 1f", "position", "polish")
        view_vao = ctx.vertex_array(main, [positions, instance_data])
        shadow_vao = ctx.vertex_array(shadow, [positions, instance_data])

        def sample(vao, components):
            vao.transform(
                result, mode=gl.POINTS, vertices=len(vertices), instances=len(seats)
            )
            return np.frombuffer(
                result.read(), "f4", count=len(seats) * len(vertices) * components
            ).reshape(len(seats), len(vertices), components)[..., :3]

        result = ctx.buffer(reserve=len(seats) * len(vertices) * 4 * 4)
        frames = []
        for elapsed in np.linspace(-30, 30, 241):
            main["storm"].value = (0.0, 0.0, 0.0, elapsed)
            frames.append(sample(view_vao, 3))
        frames = np.stack(frames)
        np.testing.assert_allclose(np.ptp(frames[:, :, 4], axis=0), 0)
        np.testing.assert_allclose(np.ptp(frames[:, 16:24, 3], axis=0), 0)
        self.assertGreater(np.ptp(frames[:, :16, 3, 0], axis=0).min(), 0.015)
        self.assertGreater(np.ptp(frames[:, :, 1, 0], axis=0).min(), 0.025)
        # Some fans lift a hand, with pauses and different timing for neighbours.
        raised = frames[:, :16, 2, 2] > 1.1
        self.assertTrue(raised.any(axis=0).all())
        self.assertTrue((raised.mean(axis=0) < 0.45).all())
        self.assertGreater(len(np.unique(raised.T, axis=0)), 12)
        self.assertLess(frames[:, 24:, 2, 2].max(), 0.98)

        for index, elapsed in ((0, -30.0), (120, 0.0), (240, 30.0)):
            main["storm"].value = (0.0, 0.0, 0.0, elapsed)
            shadow["fan_time"].value = elapsed
            np.testing.assert_array_equal(sample(view_vao, 3), frames[index])
            np.testing.assert_allclose(
                sample(shadow_vao, 4)[:, (0, 1, 3, 4)],
                frames[index][:, (0, 1, 3, 4)],
                atol=1e-6,
            )
