"""Check that the pit crew sheet reflects the orders and the published stop clock."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import pygame as pg

from downforce import crew_board, mechanics
from downforce.draw import H, W
from downforce.pit_wall import PitWall
from downforce.strategy import ENTRY, EXIT, Receipt, Stop, Visit
from downforce.tyre_staging import TyreMismatch


class CrewBoardTests(unittest.TestCase):
    def setUp(self):
        self.crew = mechanics.build(42)
        self.wall = SimpleNamespace(
            phase="entry", crew=self.crew, gp=None, name="Goldstone Grand Prix",
            crew_test=True, season=None,
        )

    def start_race(self):
        race = SimpleNamespace(elapsed=0.0, active={0, 1})
        pits = SimpleNamespace(visits=[None, None], history=[[], []], tyre_mismatches=[None] * 6)
        self.wall.gp = SimpleNamespace(race=race, pits=pits, crews=[self.crew], post=lambda *_: None)
        self.wall.phase = "live"
        return pits

    def test_mode_buttons_use_mechanics_rules(self):
        buttons = {cmd: box for cmd, box, _ in crew_board.buttons(self.wall)}
        self.assertIn("crew-close", buttons)
        self.assertIn("engineers", buttons)
        mode_boxes = [pg.Rect(buttons[f"crew-mode-{mode}"]) for mode in mechanics.MODES]
        for i, box in enumerate(mode_boxes):
            self.assertTrue(pg.Rect(0, 0, W, H).contains(box))
            self.assertEqual(box.collidelist(mode_boxes[i + 1:]), -1)
        self.assertFalse(crew_board.action(self.wall, "attack"))
        self.assertFalse(crew_board.action(self.wall, "crew-mode-unused"))
        self.assertTrue(crew_board.action(self.wall, "crew-mode-attack"))
        self.assertEqual(self.crew.mode, "attack")
        self.start_race()
        self.assertTrue(crew_board.action(self.wall, "crew-mode-careful"))
        self.wall.phase = "result"
        self.assertFalse(crew_board.action(self.wall, "crew-mode-attack"))
        self.assertEqual({cmd for cmd, *_ in crew_board.buttons(self.wall)}, {"crew-close", "engineers"})

    def test_active_error_and_delay_only_appear_when_detected(self):
        pits = self.start_race()
        report = mechanics.StopReport(
            0, 1, "attack", ENTRY, 0.0, 7.0, 9.0, 0.3, [1, 2, 3, 5],
            delay=3.0, error="Front wheel nut", mechanic=self.crew.members[1].name, trigger=2.0,
        )
        self.crew.history.append(report)
        pits.visits[0] = Visit(Stop(1, 1, 0), 0.0, 0.0, 9.0, 0.0, 0.1, 1, 10.0, phase="service")
        self.wall.gp.race.elapsed = ENTRY + 1.0
        hidden, last = crew_board._readings(self.wall, self.crew, 0)
        self.assertIsNone(last)
        self.assertIsNone(hidden.delay)
        self.assertFalse(hidden.incident)
        self.assertNotIn(report.mechanic, hidden.detail)
        self.assertNotIn(report.error, hidden.detail)
        self.assertEqual((hidden.service, hidden.loss), (6.0, ENTRY + EXIT + 6.0))

        self.wall.gp.race.elapsed = ENTRY + 3.0
        report.revealed = True
        visible, _ = crew_board._readings(self.wall, self.crew, 0)
        self.assertTrue(visible.incident)
        self.assertEqual(visible.status, "CORRECTING")
        self.assertIn(report.mechanic, visible.detail)
        self.assertIn(report.error, visible.detail)
        self.assertEqual((visible.service, visible.delay, visible.loss), (9.0, 3.0, ENTRY + EXIT + 9.0))

    def test_queue_reading_keeps_the_previous_stop_and_its_actual_loss(self):
        pits = self.start_race()
        pits.history[1].append(Receipt(1, 1, 0, 1.5, 19.5, 10, 0.1))
        self.crew.history.extend((
            mechanics.StopReport(1, 1, "normal", ENTRY + 1.5, 1.5, 7.0, 7.0, 0.05,
                                 [1, 2, 3, 5], done=True),
            mechanics.StopReport(1, 4, "careful", 120.0, 2.0, 7.0, 8.0, 0.02, [1, 2, 3, 5]),
        ))
        pits.visits[1] = Visit(Stop(4, 1, 0), 114.0, 2.0, 8.0, 0.0, 0.1, 1, 10.0,
                               phase="queue", progress=0.5)
        queued, completed = crew_board._readings(self.wall, self.crew, 1)
        self.assertEqual((queued.lap, queued.status, queued.mode), (4, "QUEUED", "careful"))
        self.assertEqual((queued.service, queued.wait, queued.progress), (8.0, 2.0, 0.5))
        self.assertEqual((completed.lap, completed.mode, completed.service, completed.loss),
                         (1, "normal", 7.0, 19.5))
        self.assertEqual(crew_board._readings(self.wall, self.crew, 0), (None, None))

    def test_older_receipt_preserves_measured_queue_and_total(self):
        pits = self.start_race()
        pits.history[0].append(Receipt(1, 1, 0, 2.5, 19.8, 10, 0.1))
        self.wall.phase = "result"
        live, last = crew_board._readings(self.wall, self.crew, 0)
        self.assertIsNone(live)
        self.assertIsNone(last.service)
        self.assertIsNone(last.delay)
        self.assertEqual((last.wait, last.loss), (2.5, 19.8))

    def test_tyre_wait_is_added_to_loss_and_keeps_the_team_queue_separate(self):
        pits = self.start_race()
        pits.visits[0] = Visit(Stop(1, 1, 0), 0, 2, 7, 0, 0.1, 1, 10,
                               phase="service", tyre_wait=3)
        live, last = crew_board._readings(self.wall, self.crew, 0)
        self.assertIsNone(last)
        self.assertEqual(live.status, "WAITING FOR TYRES")
        self.assertEqual((live.wait, live.tyre_wait, live.delay), (2, 3, None))
        self.assertEqual(live.loss, ENTRY + EXIT + 2 + 3 + 7)

    def test_wrong_car_has_its_own_visible_stop_status_and_receipt(self):
        pits = self.start_race()
        pits.visits[1] = Visit(Stop(1, None, 0), 0, 0, 1.5, 0, 0.1, 1, 10,
                               phase="service", wrong_car=True)
        live, _ = crew_board._readings(self.wall, self.crew, 1)
        self.assertEqual(live.status, "WRONG CAR")
        self.assertTrue(live.incident)
        self.assertIsNone(live.delay)
        pits.history[1].append(Receipt(1, None, 0, 0, 9.5, 10, 0.1, wrong_car=True))
        pits.visits[1] = None
        _, last = crew_board._readings(self.wall, self.crew, 1)
        self.assertEqual(last.detail, "Wrong car boxed")
        self.assertEqual(last.loss, 9.5)

    def test_wrong_set_choices_and_receipt_only_appear_after_release(self):
        pits = self.start_race()
        issue = TyreMismatch(1, 1, "S02", 0, "H02")
        pits.visits[1] = Visit(Stop(1, 0, 0, set_id="H02"), 0, 0, 7, 0, 0.1, 1, 10,
                               phase="out", intended_tyres=(1, "S02"))
        live, last = crew_board._readings(self.wall, self.crew, 1)
        self.assertFalse(live.incident)
        self.assertIsNone(last)
        self.assertFalse(any(cmd.startswith(crew_board.TYRE_PREFIX)
                             for cmd, *_ in crew_board.buttons(self.wall)))

        pits.visits[1] = None
        pits.history[1].append(Receipt(1, 0, 0, 0, 15, 10, 0.1,
                                       set_id="H02", intended_tyres=(1, "S02")))
        pits.tyre_mismatches[1] = issue
        _, last = crew_board._readings(self.wall, self.crew, 1)
        self.assertTrue(last.incident)
        self.assertEqual(last.tyre_report, "Ordered Soft S02  /  Fitted Hard H02")
        buttons = {cmd: (pg.Rect(box), label) for cmd, box, label in crew_board.buttons(self.wall)}
        self.assertNotIn("crew-tyres-stay-0", buttons)
        self.assertNotIn("crew-tyres-box-0", buttons)
        stay, stay_label = buttons["crew-tyres-stay-1"]
        box, box_label = buttons["crew-tyres-box-1"]
        self.assertEqual((stay_label, box_label), ("STAY OUT", "BOX FOR CORRECT TYRES"))
        self.assertTrue(pg.Rect(650, 495, 582, 187).contains(stay.union(box)))
        self.assertFalse(stay.colliderect(box))
        self.assertIn("crew-mode-attack", buttons)

    def test_pit_wall_routes_choices_and_preserves_failed_retry(self):
        pg.font.init()
        pits = self.start_race()
        self.wall.menu = "crew"
        pits.tyre_mismatches[0] = TyreMismatch(1, 1, "S02", 0, "H02")

        def resolve(car, box):
            if box:
                return "Pit entry is closed before the finish."
            pits.tyre_mismatches[car] = None
            return "Staying out on the fitted set."

        pits.resolve_tyres = Mock(side_effect=resolve)
        PitWall.action(self.wall, "crew-tyres-box-0")
        pits.resolve_tyres.assert_called_once_with(0, box=True)
        self.assertIn("Pit entry is closed", self.wall.crew_tyre_feedback)
        self.assertIn("crew-tyres-box-0", {cmd for cmd, *_ in crew_board.buttons(self.wall)})
        PitWall.action(self.wall, "crew-tyres-stay-0")
        pits.resolve_tyres.assert_called_with(0, box=False)
        self.assertIn("Staying out", self.wall.crew_tyre_feedback)
        self.assertNotIn("crew-tyres-box-0", {cmd for cmd, *_ in crew_board.buttons(self.wall)})

    def test_drawing_and_hover_do_not_change_the_crew(self):
        pg.font.init()
        before = self.crew.record()
        image = crew_board.report(self.wall)
        self.assertEqual(image.get_size(), (W, H))
        x, y, *_ = crew_board.MODE_BOXES["attack"]
        shade = image.get_at((x + 8, y + 8))
        crew_board.control(image, self.wall, "crew-mode-attack", True)
        self.assertNotEqual(image.get_at((x + 8, y + 8)), shade)
        self.assertEqual(self.crew.record(), before)
