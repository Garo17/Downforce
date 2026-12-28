"""Projection, animation samples and baked data for the Adelaide grid walk."""

import pickle
import unittest
from math import pi
from types import SimpleNamespace

import numpy as np

from downforce.grid_walk import CAST, DURATION, GridWalk, asset
from downforce.skinning import sample


class GridWalkTests(unittest.TestCase):
    def shot(self, time):
        poses = [
            SimpleNamespace(number=n, x=910.0 + n, y=951.0, heading=-0.7 * pi, z=49.0)
            for n in (14, 7, 9)
        ]
        terrain = SimpleNamespace(sample=lambda x, y: 49 + (x - 917.0) * 0.01)
        return GridWalk(poses, (1280, 768), terrain, time)

    def test_projection_and_slope(self):
        for t in (0, 2.85, 4.52, 6.98, 9.2, DURATION - 0.01):
            view = pickle.loads(pickle.dumps(self.shot(t)))
            self.assertIsNone(view._terrain)
            self.assertEqual(view.origin, (917, 951))
            self.assertTrue(np.all(np.isfinite(view.matrix)))
            self.assertEqual(bool(view.actors), t < 9.75)
            for _, model in view.actors.values():
                x, _, z, _ = model[:, 3]
                self.assertAlmostEqual(z, 49 + (x - 917.0) * 0.01, places=4)
                self.assertLess(np.linalg.det(model), 0)
        # A mirrored camera or a second handedness change would reverse '07'.
        view = self.shot(5.2)
        _, model = view.actors["07"]
        left, right = [view.matrix @ model @ (x, 0, 1.72, 1) for x in (-0.45, -0.15)]
        self.assertLess(left[0] / left[3], right[0] / right[3])
        for p in (left, right):
            self.assertLess(max(abs(p[:2])), p[3])

    def test_baked_walk(self):
        for name in CAST:
            with self.subTest(name=name), np.load(asset(name)) as data:
                v = data["vertices"]
                weights, joints = data["weights"], data["joints"]
                skin, lids = data["skin"], data["lids"]
                self.assertEqual(v.shape, (len(weights), 10))
                self.assertEqual(joints.shape, (len(weights), 4))
                self.assertLess(data["indices"].max(), len(v))
                self.assertLess(joints.max(), skin.shape[1])
                self.assertLessEqual(skin.shape[1], 32)
                self.assertEqual(skin.shape[2:], (4, 3))
                np.testing.assert_allclose(weights.sum(axis=1), 1.0, atol=1e-5)
                self.assertTrue(np.isfinite(skin).all())
                np.testing.assert_allclose(
                    np.linalg.norm(v[:, 3:6], axis=1), 1.0, atol=1e-4
                )
                self.assertTrue(np.any(data["blink"][:, :3]))
                self.assertEqual(lids.max(), 1.0)
                early, lid = sample(skin, lids, 1 / 48)
                np.testing.assert_allclose(early, (skin[0] + skin[1]) * 0.5, atol=1e-6)
                self.assertEqual(lid, 0)
                # A foot may leave the ground. The entire character must leave
                # the starting mark before the cut to the onboard camera.
                end, _ = sample(skin, lids, 9.7)
                travel = np.linalg.norm(end[:, 3, :2] - skin[0, :, 3, :2], axis=1)
                self.assertGreater(np.median(travel), 2.0)

    def test_expressions_and_secondary_motion(self):
        for name in CAST:
            with self.subTest(name=name), np.load(asset(name)) as data:
                skin, lids, acting = data["skin"], data["lids"], data["acting"]
                zones, targets = data["group"], data["morph"].astype("f4")
                self.assertEqual(acting.shape, (len(skin), 3, 3))
                self.assertEqual(targets.shape, (len(data["vertices"]), 3, 6))
                extra = {"red": {7, 8, 9}, "pearl": {6, 8}}
                self.assertEqual(set(np.unique(zones)), set(range(6)) | extra.get(name, set()))
                self.assertTrue(np.isfinite(targets).all())
                self.assertTrue(np.isfinite(acting).all())
                # The head, eyes and hair should all move in the broadcast.
                # Catch a misaligned eye surface or an accidental metre/cm mix.
                for i, limit in enumerate((0.010, 0.006, 0.080)):
                    motion = np.linalg.norm(targets[zones == i, :, :3], axis=2)
                    self.assertLess(motion.max(), limit)
                    self.assertTrue((motion.max(axis=0) > 0.001).all())
                    self.assertTrue((np.ptp(acting[:144, i], axis=0) > 0.2).all())
                np.testing.assert_allclose(acting[lids == 1, 1], 0, atol=1e-6)
                _, _, halfway = sample(skin, lids, 90.5 / 24, acting)
                np.testing.assert_allclose(
                    halfway, (acting[90] + acting[91]) * 0.5, atol=1e-6
                )
                self.assertTrue((np.ptp(acting[160:220, 2], axis=0) > 0.18).all())

    def test_amber_waves_and_returns_to_rest(self):
        self.assertIn("amber", CAST)
        with np.load(asset("amber")) as data:
            v = data["vertices"]
            # Follow the right fingertips from the neutral stance. Check the
            # baked hand including the IK gesture, independent of bone order.
            fingers = (v[:, 0] < -0.21) & (v[:, 2] > 0.81) & (v[:, 2] < 0.87)
            self.assertTrue(fingers.any())
            p = np.column_stack((v[fingers, :3], np.ones(fingers.sum())))
            joints = data["joints"][fingers]
            hand = np.einsum(
                "vi,fvijk,vj->fvk", data["weights"][fingers], data["skin"][:139, joints], p
            ).mean(axis=1)
            self.assertGreater(hand[42:68, 2].min(), 1.56)
            self.assertGreater(np.ptp(hand[42:68, 0]), 0.065)
            self.assertLess(np.linalg.norm(hand[136] - hand[0]), 0.025)
            # Her raised hand and the top of the ponytail must both fit
            # inside the brief left-rear camera shot.
            hair = data["group"] == 2
            crown = hair & (v[:, 2] > 1.79)
            self.assertTrue(crown.any())
            points = np.column_stack((v[crown, :3], np.ones(crown.sum())))
            bones, weights = data["joints"][crown], data["weights"][crown]
            skin = data["skin"]
            car = SimpleNamespace(number=7, x=0, y=0, heading=0, z=0)
            terrain = SimpleNamespace(sample=lambda x, y: 0)
            for f in (36, 48, 60, 65):
                view = GridWalk([car], (1920, 1080), terrain, f / 24 + CAST["amber"][-1])
                model = view.actors["amber"][1]
                hairline = np.einsum("vi,vijk,vj->vk", weights, skin[f, bones], points)
                sample_points = np.vstack((hand[f], hairline))
                clip = (view.matrix @ model) @ np.column_stack(
                    (sample_points, np.ones(len(sample_points)))
                ).T
                self.assertTrue((np.abs(clip[:2]) < clip[3]).all())

    def test_hair_follows_through_on_exit(self):
        for name in CAST:
            with self.subTest(name=name), np.load(asset(name)) as data:
                hair = data["group"] == 2
                # Only hair uses the transverse fibre coordinate. In particular
                # it must never interpolate into the driver atlas material.
                np.testing.assert_array_equal(data["vertices"][:, 9] >= 4, hair)
                strands = data["strand"].astype("f4")
                self.assertEqual(strands.shape, (len(hair), 4))
                self.assertFalse(strands[~hair].any())
                axes = strands[hair, :3]
                np.testing.assert_allclose(np.linalg.norm(axes, axis=1), 1, atol=.001)
                index = strands[hair, 3]
                self.assertTrue(((index >= 0) & (index <= 4)).all())
                # The part is anchored, the tips can bend at least a centimetre.
                sway = np.linalg.norm(data["morph"][hair, 0, :3].astype("f4"), axis=1)
                self.assertLess(sway[index == 0].max(), .003)
                self.assertGreater(np.median(sway[index > 3.5]), .01)
                follow = data["follow"]
                self.assertEqual(follow.shape, (len(data["skin"]), 5, 3))
                np.testing.assert_array_equal(follow[:, 2], data["acting"][:, 2])
                self.assertTrue(np.isfinite(follow).all())
                self.assertLessEqual(np.max(np.abs(follow)), 1.25)
                # Catch a rigid hairstyle or discontinuities in the 24 Hz curves.
                relative = follow[144:, -1] - follow[144:, 0]
                self.assertTrue((np.ptp(relative, axis=0) > .2).all())
                self.assertLess(np.max(np.abs(np.diff(follow, axis=0))), .5)

    def test_garments_flex_without_pulling_the_anchors(self):
        for name in CAST:
            with self.subTest(name=name), np.load(asset(name)) as data:
                zones, cloth = data["group"], data["cloth"]
                self.assertEqual(cloth.shape, (len(data["skin"]), 7, 3))
                self.assertTrue(np.isfinite(cloth).all())
                self.assertLessEqual(np.max(np.abs(cloth)), 1.25)
                shape = data["morph"][:, :, :3].astype("f4")
                z = data["vertices"][:, 2]
                for region in np.unique(zones[zones >= 3]):
                    # Apply the same three contributions as the skinning shader.
                    field = shape[zones == region]
                    basis = field.transpose(1, 0, 2).reshape(3, -1)
                    delta = (cloth[144:, region - 3] @ basis).reshape(96, -1, 3)
                    travel = np.linalg.norm(np.ptp(delta, axis=0), axis=1)
                    self.assertGreater(travel.max(), .001)
                    self.assertLess(np.linalg.norm(delta, axis=2).max(), .032)
                    step = np.linalg.norm(np.diff(delta, axis=0), axis=2)
                    self.assertLess(step.max(), .012)
                if name == "red":
                    collar = (zones == 7) & (z > 1.50)
                    self.assertTrue(collar.any())
                    self.assertFalse(shape[collar].any())
                    # Left and right cuffs respond to different arm swings.
                    self.assertGreater(np.ptp(cloth[160:, 5, 2] - cloth[160:, 6, 2]), .5)

    def test_jacket_stripes_stay_attached(self):
        with np.load(asset("red")) as data:
            # The renderer duplicates points at the boundaries between the
            # ivory sleeves, coloured stripes, cuff bands and zip tape.
            jacket = data["group"] >= 7
            p = data["vertices"][jacket, :3]
            _, first, remap = np.unique(
                p, axis=0, return_index=True, return_inverse=True
            )
            self.assertLess(len(first), len(p))
            matches = first[remap.ravel()]
            for channel in ("group", "joints", "weights", "morph"):
                values = data[channel][jacket]
                np.testing.assert_array_equal(values, values[matches])

    def test_contact_during_turn_and_walk(self):
        # Test the actual shoes in game space. The camera applies a reflected
        # turn on top of the baked skeleton, including the departure delay.
        car = SimpleNamespace(number=7, x=0, y=0, heading=0, z=0)
        terrain = SimpleNamespace(sample=lambda x, y: 0)
        for name, (*_, delay) in CAST.items():
            with self.subTest(name=name), np.load(asset(name)) as data:
                v = data["vertices"]
                # Exclude the bottom of 07's pole in the original stance.
                sole = (v[:, 2] < 0.01) & (v[:, 0] > -0.245)
                p = np.column_stack((v[sole, :3], np.ones(sole.sum())))
                weights, joints = data["weights"][sole], data["joints"][sole]
                # Include the interpolated poses between the 24 Hz keys.
                frames = np.arange(144, 222, 0.5)
                skin, lids = data["skin"], data["lids"]
                poses = np.array([sample(skin, lids, f / 24)[0] for f in frames])
                matrices = np.array(
                    [
                        GridWalk([car], (1280, 768), terrain, f / 24 + delay).actors[
                            name
                        ][1]
                        for f in frames
                    ]
                )
                feet = np.einsum(
                    "vi,fvijk,vj->fvk", weights, poses[:, joints], p
                )
                world = feet @ matrices[:, :3, :3].transpose(0, 2, 1)
                height = world[:, :, 2].min(axis=1)
                self.assertGreater(height.min(), -0.0005)
                self.assertLess(height.max(), 0.003)
                # 07 starts with crossed legs. Red steps out on her right
                # as she releases her hip. All others start on the left.
                left = p[:, 0] < -0.07 if name == "07" else p[:, 0] > 0.05
                for is_left, mask in ((True, left), (False, ~left)):
                    with self.subTest(foot="left" if is_left else "right"):
                        foot = world[:, mask]
                        low = foot[:, :, 2].min(axis=1)
                        first = low[frames < 155].max()
                        if is_left == (name != "red"):
                            self.assertGreater(first, 0.02)
                        else:
                            self.assertLess(first, 0.003)
                        # Both shoes must clear the track on repeated swings
                        # and stay put during the flat part of each footfall.
                        lifted = low > 0.03
                        self.assertGreaterEqual(np.count_nonzero(lifted[1:] & ~lifted[:-1]), 2)
                        flat = (np.ptp(foot[:, :, 2], axis=1) < 0.012) & (low < 0.003)
                        planted = flat[1:] & flat[:-1]
                        travel = np.diff(foot.mean(axis=1), axis=0)
                        self.assertGreater(planted.sum(), 24)
                        self.assertLess(np.linalg.norm(travel[planted], axis=1).max(), 0.002)

                # Flat contacts stay on the tarmac as the other leg swings.
                # Allow rolling heel/toe contacts between flat steps.
                world = world[::2]
                static = np.linalg.norm(np.diff(world, axis=0), axis=2) < 0.0001
                planted = (static & (world[1:, :, 2] < 0.003)).sum(axis=1)
                self.assertGreater(np.count_nonzero(planted[:12] > 5), 6)
                self.assertGreater(np.count_nonzero(planted[22:] > 5), 16)
