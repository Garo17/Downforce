"""Neural pair decisions independent of vehicle physics and rendering."""

import unittest

from downforce.grid_racecraft import challenge, challenges, hold, weights


class RacecraftTests(unittest.TestCase):
    def test_shared_weights_are_read_only(self):
        self.assertIs(weights(), weights())
        for head in weights():
            self.assertTrue(all(not param.flags.writeable for param in head))

    def test_room_to_pass_and_close_speed(self):
        examples = [
            (550, 10, 4, 35, True),
            (550, 10, 4, 35, False),
            (550, 10, 4, 8, True),
            (1322, 15, 2.5, 35, True),
            (1322, 14, 6, 30, True),
            (2000, 15, 2, 35, False),
            (2000, 26, 2, 35, False),
            (2000, 15, 1, 35, True),
            (3360, 12, 3, 35, True),
            (3360, 12, 0, 35, True),
            (200, 9, 4, 30, True),
        ]
        expected = [1, None, None, 2, None, 3, None, None, 4, None, None]
        self.assertEqual([challenge(*row) for row in examples], expected)
        self.assertEqual(challenges(examples), expected)
        self.assertEqual(challenges([]), [])

    def test_city_pairs_release_or_ease_off(self):
        for mode, apex in ((1, 651), (2, 1437)):
            with self.subTest(mode=mode):
                self.assertEqual(hold(apex - 30, 12, mode), (True, 0, 0))
                self.assertEqual(hold(apex - 10, 12, mode), (False, 0, 0))
                self.assertEqual(hold(apex + 10, -2, mode), (True, 0, 0.12))
                self.assertEqual(hold(apex + 10, 2, mode), (True, 0.12, 0))
                self.assertEqual(hold(apex + 30, -2, mode), (True, 0, 0.23))
                self.assertEqual(hold(apex + 30, -10, mode), (False, 0, 0))

    def test_straight_and_final_hairpin(self):
        self.assertEqual(hold(2060, 10, 3), (True, 0, 0))
        self.assertEqual(hold(2071, -2, 3), (True, 0, 0))
        self.assertEqual(hold(2090, -40, 3), (False, 0, 0))
        self.assertEqual(hold(2610, 8, 3), (False, 0, 0))
        self.assertEqual(hold(2750, 2, 3), (False, 0, 0))
        self.assertEqual(hold(3650, 4, 4), (True, 0.13, 0))
        self.assertEqual(hold(3650, -4, 4), (True, 0, 0.13))
        self.assertEqual(hold(12, 4, 4), (False, 0, 0))
