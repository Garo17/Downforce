"""Driver condition reports follow the cars through the shared team radio."""

import unittest
from types import SimpleNamespace

from downforce.radio_clips import clip, duration
from downforce.radio_data import TeamRadio
from downforce.strategy import Stop


class FitnessRadio(unittest.TestCase):
    def setUp(self):
        self.run = SimpleNamespace(
            qualifying=True,
            elapsed=20.0,
            active={0, 1},
            pace=[1, 1],
            status=["FLY", "FLY"],
            times=[[], []],
            cars=[
                SimpleNamespace(physio=SimpleNamespace(fault=""), strikes=[])
                for _ in range(2)
            ],
        )
        self.radio = TeamRadio()
        self.assertIsNone(self.step())

    def step(self, seconds=0.0, muted=False):
        return self.radio.update(self.run, seconds, muted)

    def fault(self, i, condition):
        self.run.cars[i].physio.fault = condition

    def test_condition_phrasebook_uses_the_drivers_and_stops_repeating(self):
        for i, (fault, line) in enumerate(
            (
                ("Heat stress", "TOO HOT IN HERE."),
                ("Dehydration", "NEED A DRINK."),
                ("Heavy arms", "ARMS FEEL HEAVY."),
                ("Heavy legs", "LEGS FEEL HEAVY."),
                ("Neck strain", "NECK HURTS."),
                ("Fatigue", "GETTING TIRED."),
            )
        ):
            with self.subTest(fault=fault):
                side = i % 2
                self.fault(side, fault)
                call = self.step()
                self.assertEqual((call.speaker, call.number), ("driver", 7 + side))
                self.assertTrue(call.text.endswith(line))
                self.assertTrue(clip(call).any())
                self.assertIsNone(self.step(duration(call) + 0.2))
                self.assertIsNone(self.step(20))

    def test_latest_condition_and_recovery_wait_for_cooldown(self):
        self.fault(0, "Heat stress")
        first = self.step()
        self.fault(0, "Heavy legs")
        self.assertEqual(self.step(0.2), first)
        self.fault(0, "Fatigue")
        self.assertEqual(self.step(0.2), first)
        self.assertIsNone(self.step(4))
        self.assertIsNone(self.step(10))
        second = self.step(2)
        self.assertEqual(second.text, "SEVEN, GETTING TIRED.")
        self.fault(0, "")
        self.assertIsNone(self.step(5))
        self.assertIsNone(self.step(10))
        recovery = self.step(1)
        self.assertEqual(recovery.text, "SEVEN, FEELING BETTER.")
        self.assertIsNone(self.step(4))
        self.assertIsNone(self.step(20))

    def test_two_drivers_use_one_channel_and_discard_a_stale_complaint(self):
        self.fault(0, "Dehydration")
        self.fault(1, "Neck strain")
        first = self.step()
        self.assertEqual(first.number, 7)
        self.assertEqual(self.step(duration(first) * 0.5), first)
        self.fault(1, "Heavy arms")
        self.assertIsNone(self.step(duration(first) * 0.51))
        second = self.step(0.18)
        self.assertEqual(second.text, "EIGHT, ARMS FEEL HEAVY.")
        self.assertEqual(second.serial, first.serial + 1)
        self.assertIsNone(self.step(4))

    def test_fault_that_resolves_before_airtime_stays_off_air(self):
        self.fault(0, "Dehydration")
        self.fault(1, "Neck strain")
        first = self.step()
        self.fault(1, "")
        self.assertIsNone(self.step(duration(first) + 0.02))
        self.assertIsNone(self.step(0.18))

    def test_off_track_untuned_and_muted_changes_are_not_replayed(self):
        self.run.active.remove(0)
        self.fault(0, "Heat stress")
        self.assertIsNone(self.step())
        self.run.active.add(0)
        self.assertIsNone(self.step())
        self.radio.cycle()
        self.fault(1, "Neck strain")
        self.assertIsNone(self.step())
        self.radio.cycle()
        self.assertIsNone(self.step())
        self.fault(1, "Fatigue")
        self.assertIsNone(self.step(muted=True))
        self.assertIsNone(self.step())
        del self.run.cars[0].physio
        self.assertIsNone(self.step())

    def test_race_reports_condition_only_away_from_grid_and_pits(self):
        del self.run.qualifying
        self.run.countdown = 20
        self.run.fastest = None
        self.run.laps = 5
        self.run.weather = SimpleNamespace(wet=False, rain=0.0)
        self.run.race = SimpleNamespace(
            active=self.run.active,
            elapsed=0.0,
            timers=[SimpleNamespace(invalid=False, laps=0) for _ in range(2)],
        )
        self.run.pits = SimpleNamespace(
            visits=[None, None],
            plans=[[], []],
            wear_warning=[0, 0],
            fuel_warning=[0, 0],
        )
        self.run.stints = [SimpleNamespace(mixture=1)] * 2
        self.run.tactics = ["race", "race"]
        self.run.warned = self.run.cooling = self.run.sliding_report = [False, False]
        self.run.health = [SimpleNamespace(urgent=False)] * 2
        self.radio = TeamRadio()
        self.assertIsNone(self.step())
        self.fault(0, "Heat stress")
        self.assertIsNone(self.step())
        self.run.countdown = 0
        self.assertEqual(self.step().text, "GREEN FLAG.")
        self.assertIsNone(self.step(5))
        self.run.pits.visits[0] = SimpleNamespace(phase="service", stop=Stop(1, None, 0))
        self.fault(0, "Heavy arms")
        self.assertIsNone(self.step(0.2))
        self.run.pits.visits[0] = None
        self.assertIsNone(self.step())
        self.fault(0, "Heavy legs")
        self.assertEqual(self.step().text, "SEVEN, LEGS FEEL HEAVY.")
