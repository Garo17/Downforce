"""The DF-89 TV treatment must leave race data and timing legible."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

import pygame as pg

from downforce import adelaide_gp, media_panel, tv89
from downforce.draw import H, W, font
from downforce.media_feed import PIT


class TelevisionTests(unittest.TestCase):
    def setUp(self):
        pg.font.init()
        self.addCleanup(font.cache_clear)
        self.addCleanup(tv89._face.cache_clear)
        self.addCleanup(tv89._key.cache_clear)
        self.canvas = pg.Surface((W, H))

    def test_clock_alignment_and_cache(self):
        before = tv89._key.cache_info()
        for value in ("00:00.000", "01:33.410", "10:10.011"):
            box = tv89.text(self.canvas, value, 1246, 36, 21, align="right", max_w=116, cache=False)
            self.assertEqual(box.midright, (1246, 36))
            self.assertLessEqual(box.width, 116)
        self.assertEqual(tv89._key.cache_info(), before)

    def test_focus_in_middle_of_grid_and_status_values(self):
        gp = adelaide_gp.AdelaideGP.__new__(adelaide_gp.AdelaideGP)
        gp.focus = 12
        gp.timer = SimpleNamespace(laps=1)
        gp.race = SimpleNamespace(
            order=list(range(26)), progress=[3600 - 11*i for i in range(26)],
            finish=[None] * 26, retired={14}, reasons={14: "Engine failure"},
            laps=3, distance=3780,
        )
        gp.race.finish[10] = 93
        with patch.object(adelaide_gp, "text", wraps=tv89.text) as write:
            gp._tower(self.canvas)
        values = [call.args[1] for call in write.call_args_list]
        self.assertEqual([v for v in values if v.startswith("#")],
                         ["#17", "#18", "#19", "#20", "#21"])
        for required in ("LAP 2/3", "FLAG", "+132 m", "OUT ENGINE"):
            self.assertIn(required, values)

    def test_pit_report_keeps_speaker_and_words_without_controls(self):
        broadcast = SimpleNamespace(
            feed=SimpleNamespace(channel=PIT, number=7, status="YELLOW"),
            line=SimpleNamespace(presenter=SimpleNamespace(name="Test presenter"),
                                 text="We have the crew ready with fresh slicks."),
        )
        with patch.object(media_panel, "text", wraps=tv89.text) as write:
            media_panel.draw(self.canvas, broadcast, True, controls=False)
        labels = [c.args[1] for c in write.call_args_list]
        for value in ("PIT LANE   /   #07", "YELLOW", "MUTED", "TEST PRESENTER", broadcast.line.text):
            self.assertIn(value, labels)
        self.assertFalse(any("F10" in value for value in labels))

    def test_font_restart_preserves_new_captions(self):
        tv89.text(self.canvas, "RACE", 150, 30, 17, spacing=1)
        pg.font.quit()
        pg.font.init()
        box = tv89.text(self.canvas, "CONTACTS", 150, 30, 17, spacing=1)
        self.assertTrue(box.width > 0)
