"""Campaign sponsor rights reach the two live car renderers."""

import unittest

import numpy as np
import pygame as pg

from downforce.aerodynamics import Wing
from downforce.car_art import draw_car
from downforce.car_mesh import body_mesh
from downforce.grand_prix import GrandPrix
from downforce.paddock.entries import Invitation
from downforce.practice import Practice
from downforce.scene3d import Pose
from downforce.timed_runs import TimedRun
from tests.campaign_fixture import ASSETS, campaign

NAMES = ("Sonitec", "Riviera", "Turfmaster")
COLOUR = (74, 36, 132)


class CampaignPaintTests(unittest.TestCase):
    def test_sponsor_rights_follow_team_ownership_in_every_session(self):
        c = campaign()
        c.world.invitation = Invitation("Guest", Invitation.candidates(c)[0].id)
        contracts = c.world.sponsors
        for panel, sponsor in enumerate((0, 3, 1)):
            contracts.sign(c, contracts.quote(c, sponsor, panel, False, 0))
        c._bind()
        options = c.season.race_options()
        practice = Practice(c.season.circuit(ASSETS))
        seed = c.season.round_seed()
        for run in (
            TimedRun(practice, seed, **options),
            TimedRun(practice, seed, qualifying=True, **options),
            GrandPrix(practice, 1, seed, **options),
        ):
            poses = [Pose.sample(i, car) for i, car in enumerate(run.cars)]
            self.assertEqual([p.sponsors for p in poses], [NAMES, NAMES, (), (), (), NAMES])
            self.assertEqual(poses[5].pigment, poses[0].pigment)

    def test_software_projects_each_transfer_inside_its_panel(self):
        def pixels(names):
            surface = pg.Surface((450, 240))
            draw_car(surface, (180, 120), 86, 0, number=12, pigment=COLOUR, sponsors=names)
            return pg.surfarray.array3d(surface)

        empty = pixels(())
        np.testing.assert_array_equal(empty, pixels(("", "", "")))
        for i, (lo, hi) in enumerate(((291, 309), (220, 262), (43, 57))):
            names = [name if j == i else "" for j, name in enumerate(NAMES)]
            with self.subTest(panel=i):
                x, _ = np.where(np.any(pixels(names) != empty, axis=2))
                self.assertGreater(len(x), 40)
                self.assertGreaterEqual(x.min(), lo)
                self.assertLessEqual(x.max(), hi)

    def test_mesh_transfers_follow_the_body_foil_and_tunnel_deck(self):
        wing = Wing()
        empty = body_mesh(12, COLOUR, wing)
        for i, (lo, hi) in enumerate(((1.30, 1.47), (0.49, 0.92), (-1.55, -1.42))):
            names = tuple(name if j == i else "" for j, name in enumerate(NAMES))
            with self.subTest(panel=i):
                body = body_mesh(12, COLOUR, wing, sponsors=names)
                np.testing.assert_array_equal(body[:len(empty)], empty)
                x, y, z = body[len(empty):, :3].T
                self.assertTrue(np.isfinite(body).all())
                self.assertGreaterEqual(x.min(), lo)
                self.assertLessEqual(x.max(), hi)
                if i == 1:
                    self.assertGreater(y.max(), 0.29)
                    self.assertLess(y.min(), -0.29)
                self.assertGreater(z.min(), (0.43, 0.34, 0.40)[i])

        wing = Wing(3, 2, 2)
        marked = body_mesh(12, COLOUR, wing, "Sliding", sponsors=NAMES)
        for rgb, height, min_y in ((0xD4E455, 0.69, 0.07), (0xFFE3A5, 0.49, 0.50)):
            colour = [(rgb >> shift & 255) / 255 for shift in (16, 8, 0)]
            x, y, z = marked[np.isclose(marked[:, 6:9], colour).all(axis=1), :3].T
            self.assertGreater(len(x), 0)
            self.assertTrue((np.abs(y) > min_y).all())
            self.assertTrue((z > height).all())
