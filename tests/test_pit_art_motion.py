"""Contact and timing regressions in the overhead pit animation."""

import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import pygame as pg

from downforce import pit_art, wheel_jam
from downforce.aerodynamics import Wing
from downforce.damage import REPAIR_TIME, WING_JOBS, repair_time
from downforce.draw import font
from downforce.strategy import service_time, tyre_seconds
from downforce.tyre_staging import Reading

V = pg.Vector2


class PitMotionTests(unittest.TestCase):
    def test_each_step_leaves_a_shoe_at_its_mark(self):
        ready, finished, facing = V(0, 0), V(100, 21), V(0, -1)
        marks = ((0, ready, 0), (1, finished, 4))
        for crew in ("standard", "catgirls", "schoolgirls", "maids"):
            start = pit_art._footwork(0, marks, facing, crew)[1]
            first_swing = pit_art._footwork(0.125, marks, facing, crew)[1]
            next_swing = pit_art._footwork(0.375, marks, facing, crew)[1]
            first_landing = pit_art._footwork(0.25, marks, facing, crew)[1]
            end = pit_art._footwork(1, marks, facing, crew)[1]
            with self.subTest(crew=crew):
                self.assertEqual(first_swing[0], start[0])
                self.assertGreater(first_swing[1].lift, 0.9)
                self.assertEqual(next_swing[1], first_landing[1])
                self.assertGreater(next_swing[0].lift, 0.9)
                self.assertGreater(next_swing[1].heel.x, next_swing[0].heel.x)
                self.assertEqual(tuple(end), pit_art._stance(finished, facing, crew))

    def test_socket_and_both_palms_hold_contact_at_each_corner(self):
        for front in (False, True):
            for sign in (-1, 1):
                with self.subTest(front=front, sign=sign):
                    x = pit_art.CX + (142 if front else -103)
                    y = pit_art.CY + 72 * sign
                    radius, edge, spread = (14, 11, 22) if front else (18, 15, 25)
                    inward = V(0, -sign)
                    body_samples = [pit_art._wheel_work(front, sign, p, "maids") for p in (
                        0.245, 0.399, 0.508, 0.731, 0.911, 0.931,
                    )]
                    loosening, pull, transfer, carry, first_fit, second_fit = body_samples
                    for work in (loosening, first_fit, second_fit):
                        self.assertEqual(work.socket, V(x, y + sign * radius))
                        self.assertEqual(work.palms, pit_art._gun_grips(work.socket, inward, work.socket_turn))
                    for work, wheel, yaw in (
                        (pull, pull.spent, pull.spent_yaw),
                        (transfer, transfer.spent, transfer.spent_yaw),
                        (carry, carry.fresh, carry.fresh_yaw),
                    ):
                        for index, palm in zip((-1, 1), work.palms):
                            relative = (palm - wheel).rotate(yaw)
                            self.assertAlmostEqual(relative.x, sign * spread * index)
                            self.assertAlmostEqual(relative.y, sign * edge)
                    self.assertEqual(first_fit.shoes, second_fit.shoes)
                    self.assertEqual(pull.spent.x, x)
                    self.assertEqual(first_fit.fresh, V(x, y))

    def test_nozzle_and_shoes_stay_fixed_during_delivery(self):
        first = pit_art._fuel_work(0.31, "standard")
        later = pit_art._fuel_work(0.73, "standard")
        self.assertEqual(first, later)
        self.assertEqual(first[2], V(407, pit_art.CY - 30))
        self.assertNotEqual(pit_art._fuel_work(0.99, "standard")[2], first[2])


class PitServiceOrderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        drivers = patch.dict(os.environ, {"SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy"})
        drivers.start()
        cls.addClassCleanup(drivers.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        pg.display.set_mode((1, 1))

    def test_staged_sets_hand_off_independently_to_the_wheel_crew(self):
        image = pg.Surface((pit_art.W, pit_art.H))
        first = Reading(0, 1, "S02", "ready", 1.0, "", 0, 1, "S02")
        mate = Reading(1, 3, "W02", "ready", 1.0, "", 1, 3, "W02")
        with (patch.object(pit_art, "_tyre_staging") as stage,
              patch.object(pit_art, "_wheel_job") as wheels):
            pit_art.draw_pit(image, 7, "in", 0.75, 1.2, 0, 1, 4, 4, staging=(first, mate))
            self.assertEqual([call.args[1] for call in stage.call_args_list], [first, mate])
            wheels.assert_not_called()
            stage.reset_mock()
            pit_art.draw_pit(image, 7, "service", 0.1, 5, 0, 1, 4, 4, staging=(mate,))
            self.assertEqual(stage.call_count, 1)
            self.assertEqual(stage.call_args.args[1], mate)
            self.assertEqual(wheels.call_count, 4)

    def test_wrong_tyre_return_holds_repairs_until_the_set_is_ready(self):
        image = pg.Surface((pit_art.W, pit_art.H))
        wrong_set = Reading(0, 2, "SS01", "return", 0.6, "Wrong tyres", 0, 1, "S02")
        with (patch.object(pit_art, "_workshop") as workshop,
              patch.object(pit_art, "_wheel_job") as wheels):
            pit_art.draw_pit(image, 7, "service", 0, 8, 0, 1, 4, 4, repairs=("Brakes",),
                             repair_seconds=repair_time(("Brakes",)), staging=(wrong_set,))
            workshop.assert_not_called()
            wheels.assert_not_called()

    def test_real_camera_services_repairs_tyres_then_hose_and_honours_hold(self):
        image = pg.Surface((pit_art.W, pit_art.H))
        jobs = ("Engine", "Brakes")
        repairs = repair_time(jobs)
        total = repairs + service_time(1, 12)
        handover = repairs + tyre_seconds(1, True)

        def draw(elapsed, hold=None):
            pit_art.draw_pit(image, 7, "service", elapsed / total, total - elapsed, 0, 1, 4, 16,
                             repairs=jobs, repair_seconds=repairs, hold=hold)

        with patch.multiple(pit_art, _workshop=unittest.mock.DEFAULT, _wheel_job=unittest.mock.DEFAULT,
                            _filler=unittest.mock.DEFAULT, _marshal=unittest.mock.DEFAULT) as art:
            draw(0.5)
            self.assertEqual(art["_workshop"].call_args.args[2], "Engine")
            art["_wheel_job"].assert_not_called()
            art["_filler"].assert_not_called()
            draw(repairs - 0.5)
            self.assertEqual(art["_workshop"].call_args.args[2], "Brakes")
            draw(handover - 0.1)
            self.assertLess(art["_wheel_job"].call_args.args[4], 1)
            self.assertEqual(art["_filler"].call_args.args[1], 0)
            draw(handover + 0.1)
            self.assertEqual(art["_wheel_job"].call_args.args[4], 1)
            self.assertGreater(art["_filler"].call_args.args[1], 0)
            draw(total, hold=SimpleNamespace(error="Hose latch", mechanic="Mechanic", delay=1))
            self.assertTrue(art["_marshal"].call_args.args[3])

    def test_jam_holds_all_wheels_in_place_and_only_animates_the_affected_gun(self):
        image = pg.Surface((pit_art.W, pit_art.H))
        wheel_centres = [(pit_art.CX + axle, pit_art.CY + side)
                         for axle in (-103, 142) for side in (-72, 72)]

        def treads():
            return [pg.image.tobytes(image.subsurface((x - 17, y - 8, 34, 16)), "RGB")
                    for x, y in wheel_centres]

        pit_art.draw_pit(image, 7, "service", 0.21, 5, 0, None, 4, 4)
        mounted = treads()
        with (patch.object(pit_art, "_jammed_gunner", wraps=pit_art._jammed_gunner) as gunner,
              patch.object(pit_art, "_backup_runner", wraps=pit_art._backup_runner) as runner):
            for corner, front, side in (("FL", True, -1), ("FR", True, 1), ("RL", False, -1), ("RR", False, 1)):
                for phase in ("retry", "decision", "fetch", "backup"):
                    with self.subTest(corner=corner, phase=phase):
                        jam = wheel_jam.Reading(corner, phase, 0.52, True)
                        pit_art.draw_pit(image, 7, "service", 0.60, 5, 0, 1, 4, 4, jam=jam)
                        self.assertEqual(treads(), mounted)
                        gunner.assert_called_once()
                        self.assertEqual(gunner.call_args.args[2:], (front, side, jam))
                        self.assertEqual(runner.call_count, int(phase in ("fetch", "backup")))
                        gunner.reset_mock()
                        runner.reset_mock()

    def test_releasing_clears_the_wheel_crew_and_keeps_the_original_fuel_split(self):
        image = pg.Surface((pit_art.W, pit_art.H))
        total = service_time(1, 12)
        split = tyre_seconds(1, True)
        jam = wheel_jam.Reading("FR", "release", 0.4, True)

        with (patch.object(pit_art, "_draw_spare") as spare,
              patch.object(pit_art, "_wheel_job", wraps=pit_art._wheel_job) as wheels,
              patch.object(pit_art, "_filler") as filler):
            pit_art.draw_pit(image, 7, "service", (split - 0.2) / total, 3, 0, 1, 4, 16,
                             jam=jam, skip_tyres=True)
            self.assertEqual(wheels.call_count, 4)
            self.assertEqual(filler.call_args.args[1], 0)
            wheels.reset_mock()
            pit_art.draw_pit(image, 7, "service", (split + 0.2) / total, 3, 0, 1, 4, 16,
                             skip_tyres=True)
            wheels.assert_not_called()
            spare.assert_not_called()
            self.assertAlmostEqual(filler.call_args.args[1], 0.2 / (total - split))

    def test_rendered_camera_footer_prompts_for_the_decision(self):
        image = pg.Surface((pit_art.W, pit_art.H))
        jam = wheel_jam.Reading("FR", "decision", 1, True)
        with patch.object(pit_art, "text") as label:
            pit_art.draw_pit(image, 7, "service", 0.21, 3, 0, 1, 4, 4, rendered=True, jam=jam)
        self.assertEqual([call.args[1] for call in label.call_args_list],
                         ["07", "JAMMED WHEEL", "FR  WHEEL NUT", "PRESS 8 FOR CREW", "HOLD"])

    def test_wing_jobs_remove_only_the_active_assembly_and_restore_it_before_the_next_job(self):
        image = pg.Surface((pit_art.W, pit_art.H))
        wing = Wing(3, 3, 3)
        damage = (0.82, 1.0)
        repairs = repair_time(WING_JOBS)
        duration = repairs + service_time(None, 0)

        def draw(elapsed):
            pit_art.draw_pit(image, 7, "service", elapsed / duration, duration - elapsed,
                             0, None, 4, 4, wing=wing, wing_damage=damage,
                             repairs=WING_JOBS, repair_seconds=repairs)

        with patch.object(pit_art, "draw_car") as car, patch.object(pit_art, "draw_wing_assembly") as part:
            draw(0.05 * REPAIR_TIME[WING_JOBS[0]])
            self.assertEqual(tuple(car.call_args.kwargs["wing_damage"]), damage)
            self.assertEqual([call.kwargs["damage"] for call in part.call_args_list], [0])
            part.reset_mock()
            draw(0.35 * REPAIR_TIME[WING_JOBS[0]])
            self.assertEqual(tuple(car.call_args.kwargs["wing_damage"]), (1, 1))
            self.assertEqual([call.kwargs["damage"] for call in part.call_args_list], [damage[0], 0])
            part.reset_mock()
            draw(REPAIR_TIME[WING_JOBS[0]] + 0.72 * REPAIR_TIME[WING_JOBS[1]])
            self.assertEqual(tuple(car.call_args.kwargs["wing_damage"]), (0, 1))
            self.assertEqual([call.kwargs["damage"] for call in part.call_args_list], [0])
            self.assertFalse(part.call_args.args[-1])
            draw(repairs + 0.25)
            self.assertEqual(tuple(car.call_args.kwargs["wing_damage"]), (0, 0))
