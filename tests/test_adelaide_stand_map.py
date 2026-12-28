"""Adelaide's software map and its crowd should follow the 3D seating plan."""

import random
import unittest

import numpy as np
import pygame as pg

from downforce.adelaide import CIRCUIT
from downforce.adelaide_grandstands import FRONT, TREAD, gallery_colour, plan
from downforce.adelaide_park import STANDS
from downforce.scenery import _stands
from downforce.track import BARRIER, PX_PER_M, ROAD, Track


class AdelaideStandMapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(CIRCUIT)
        cls.banks = plan(cls.track)
        cls.image = pg.Surface(cls.track.cells.shape[::-1])
        cls.sources = []
        _stands(cls.image, cls.track, PX_PER_M, random.Random(1), cls.sources)

    def test_all_banks_registered_and_road_clear(self):
        self.assertEqual(self.sources, [(b.x, b.y) for b in self.banks] + list(STANDS))
        self.assertFalse(self.image.get_locked())
        painted = pg.surfarray.array2d(self.image) != 0
        protected = np.isin(self.track.cells.T, (ROAD, BARRIER))
        self.assertFalse(painted[protected].any())
        for bank in self.banks:
            point = int(bank.x * PX_PER_M), int(bank.y * PX_PER_M)
            if self.image.get_rect().collidepoint(point):
                self.assertTrue(painted[point], bank.code)
        # The centre of the old racecourse stand is beyond the survey,
        # but its western roof and staircase are visible at the map edge.
        for x, y in ((1118, 794), (1115, 801)):
            self.assertTrue(painted[x * PX_PER_M, y * PX_PER_M])

    def test_roofs_cover_back_rows_only(self):
        # Sample across the width to distinguish canvas from occasional white caps.
        for bank in self.banks:
            for fraction in (0.2, 0.8):
                y = FRONT - fraction * bank.rows * TREAD
                samples = []
                for x in np.linspace(-bank.width * 0.4, bank.width * 0.4, 50):
                    u = int((bank.x + bank.vy * x + bank.vx * y) * PX_PER_M)
                    v = int((bank.y - bank.vx * x + bank.vy * y) * PX_PER_M)
                    if self.image.get_rect().collidepoint(u, v):
                        samples.append(min(self.image.get_at((u, v))[:3]))
                if samples:
                    white = np.median(samples) > 170
                    self.assertEqual(white, bank.style == "corporate" and fraction > 0.4, bank.code)

    def test_main_stand_roof_repeats_the_green_and_gold_sections(self):
        for bank in (b for b in self.banks if b.style == "pit"):
            y = bank.rear + (bank.eave - bank.rear) * 0.25
            for i, (a, b) in enumerate(zip(bank.bays[:-1], bank.bays[1:], strict=True)):
                x = (a + b) / 2 + 0.5
                u = int((bank.x + bank.vy * x + bank.vx * y) * PX_PER_M)
                v = int((bank.y - bank.vx * x + bank.vy * y) * PX_PER_M)
                if self.image.get_rect().collidepoint(u, v):
                    ink = self.image.get_at((u, v))[:3]
                    expected = pg.Color(gallery_colour(bank, i) << 8 | 255)[:3]
                    self.assertLess(max(abs(p - q) for p, q in zip(ink, expected, strict=True)), 24)
