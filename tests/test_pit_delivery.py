"""The 3D camera and the shared, seekable tyre preparation clock."""

import unittest
from pathlib import Path
from unittest.mock import Mock

import numpy as np

from downforce.grand_prix import GrandPrix
from downforce.pit3d import PitBox, PitView
from downforce.pit_delivery import HANDOFF, deliveries
from downforce.practice import Practice
from downforce.stint import WET
from downforce.strategy import Stop, Visit
from downforce.track import Track
from downforce.turbo_era import EraGrid
from downforce.tyre_staging import Preparation, Transfer


class DeliveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"))

    def prepare(self, year=1989):
        self.gp = GrandPrix(self.practice, 5, 1967, era=EraGrid(year, False), weather="dry")
        pits = self.gp.pits
        pits.preparations[0] = Preparation(1, WET, "W01", (
            Transfer(1, "S02", "fetch", 0, 4),
            Transfer(1, "S02", "return", 4, 8, wrong="Wrong tyres"),
            Transfer(WET, "W01", "fetch", 8, 12),
        ))
        pits.preparations[1] = Preparation(1, 0, "H01", (Transfer(0, "H01", "fetch", 0, 4),))
        self.gpu = Mock(bodies={}, wheels=(object(), object()))
        self.gpu._mesh.side_effect = lambda data, dynamic=False: (
            (object(), object(), Mock()) if dynamic else object()
        )
        self.box = PitBox(self.gpu)
        return pits

    def view(self, now):
        self.gp.race.elapsed = now
        return PitView(self.gp, 0, 0, (914, 434))

    @staticmethod
    def wheels(view):
        return [p for p in deliveries(view, 0x355070) if p.key[0] == "delivery tyre"]

    def test_two_sets_before_arrival_and_reversing_a_wrong_pick(self):
        self.prepare()
        view = self.view(3)
        self.assertFalse(view.work)
        list(self.box.parts(view, 0))
        going, back = self.wheels(view), self.wheels(self.view(5))
        self.assertEqual(len(going), 8)
        self.assertEqual(len({p.model[0, 3] for p in going}), 4)
        for first, second in zip(going[:4], back[:4], strict=True):
            self.assertIn("07 S02", first.name)
            np.testing.assert_allclose(first.model, second.model)
        later = self.wheels(self.view(7))
        self.assertLess(later[0].model[1, 3], back[0].model[1, 3])
        self.assertTrue(all("07 W01" in p.name and p.key[2] for p in self.wheels(self.view(9))[:4]))

    def test_only_the_matching_set_supplies_the_exchange_without_a_jump(self):
        for year in (1967, 1989):
            with self.subTest(year=year):
                pits = self.prepare(year)
                job = Visit(Stop(1, WET, 0, set_id="W01"), 0, 0, 7, 0, 0, 0, 0, phase="service")
                pits.visits[0] = job
                self.assertEqual(len(self.wheels(self.view(12))), 8)
                job.progress = HANDOFF - 1e-6
                before = self.view(15)
                incoming = [p.model for p in self.wheels(before) if "07 W01" in p.name]
                self.assertEqual(len(incoming), 4)
                list(self.box.parts(before, 0))
                kind = "spare" if before.crew89 else "compact tyre"
                self.assertFalse(any(key[0] == kind for key in self.box.models))
                job.progress = HANDOFF
                after = self.view(15)
                parts = list(self.box.parts(after, 0))
                normal = [obj for key, obj in self.box.models.items() if key[0] == kind]
                models = [m for mesh, m in parts if mesh in normal]
                np.testing.assert_allclose(models, incoming, atol=1e-5)
                waiting = self.wheels(after)
                self.assertEqual(len(waiting), 4)
                self.assertTrue(all("08 H01" in p.name for p in waiting))
