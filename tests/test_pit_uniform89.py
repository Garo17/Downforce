"""The pit stop and the turnaround studies use the same 1989 summer kit."""

import unittest

import numpy as np

from downforce import crew_heads, crew_rig
from downforce.car_1989_mesh import GOLD, NAVY
from downforce.crew_mesh import worker
from downforce.crew_motion import WheelChange, crew
from downforce.human_mesh import IVORY


def has_colour(vertices, colour):
    rgb = np.array([(colour >> shift) & 255 for shift in (16, 8, 0)], dtype="f4") / 255
    return np.any(np.all(vertices[:, 6:9] == rgb, axis=1))


class PitUniformTests(unittest.TestCase):
    def test_studies_and_animated_crew_share_team_panels_and_short_sleeves(self):
        colour = 0xC82217
        frame = {p.name: p.vertices for p in crew(WheelChange(0.45), colour, False, True)}
        body, head = worker("gun", colour, branded=False)
        for gunner in (frame["FL gun/head"], head):
            self.assertTrue(has_colour(gunner, colour))
        for shirt in (frame["FL gun/torso"], body):
            self.assertTrue(has_colour(shirt, colour))
            self.assertTrue(has_colour(shirt, crew_rig.pit_uniform("gun", colour, GOLD).shirt))
        for role in ("FL gun", "Chief", "Front jack", "FL fitter"):
            self.assertTrue(has_colour(frame[role + "/right_shoe"], colour))
            self.assertTrue(has_colour(frame[role + "/left_hand"], colour))
        for corner, variant in (("FL", "fresh"), ("FR", "fresh_alt")):
            skin = crew_heads.profile("carrier", colour, GOLD, variant, pit=True).skin
            self.assertTrue(has_colour(frame[corner + " fitter/left_upper_arm"], skin))
            self.assertTrue(has_colour(frame[corner + " fitter/left_forearm"], skin))

    def test_kneeling_pad_tracks_the_right_shin_clear_of_the_concrete(self):
        for phase in (0.15, 0.85):
            frame = {p.name: p for p in crew(WheelChange(phase), NAVY, True, True)}
            for wheel in ("FL", "RR"):
                shin = frame[wheel + " gun/right_shin"]
                self.assertTrue(has_colour(shin.vertices, crew_heads.skin("gun")))
                self.assertTrue(has_colour(shin.vertices, IVORY))
                self.assertGreater(
                    len(shin.vertices), len(frame[wheel + " gun/left_shin"].vertices)
                )
                z = shin.vertices[:, :3] @ shin.model[2, :3] + shin.model[2, 3]
                self.assertGreaterEqual(z.min(), 0)
                self.assertLess(z.min(), 0.012)
            # The other pair work in full-length trousers.
            for wheel in ("FR", "RL"):
                skin = crew_heads.profile("gun", NAVY, GOLD, "alternate", pit=True).skin
                self.assertFalse(has_colour(frame[wheel + " gun/right_shin"].vertices, skin))

    def test_fitters_have_different_profiles_and_wear_ear_defenders(self):
        capped = crew_heads.profile("carrier", NAVY, GOLD, "fresh", pit=True)
        bare = crew_heads.profile("carrier", NAVY, GOLD, "fresh_alt", pit=True)
        self.assertTrue(capped.cap)
        self.assertFalse(bare.cap)
        self.assertTrue(capped.headset and bare.headset)
        self.assertNotEqual(capped.skin, bare.skin)

    def test_grid_and_cleanup_keep_their_long_sleeved_rig(self):
        normal = crew_rig.rig("carrier", NAVY, False, "fresh")
        summer = crew_rig.rig("carrier", NAVY, False, "fresh", pit=True)
        self.assertEqual(list(normal), list(summer))
        skin = crew_heads.profile("carrier", NAVY, GOLD, "fresh").skin
        for part in ("left_upper_arm", "right_forearm", "left_shin", "right_thigh"):
            self.assertFalse(has_colour(normal[part], skin))
            self.assertTrue(has_colour(summer[part], skin))
        self.assertTrue(crew_heads.profile("jack", NAVY, GOLD).headset)
        self.assertFalse(crew_heads.profile("jack", NAVY, GOLD, pit=True).headset)
        self.assertTrue(crew_heads.profile("chief", NAVY, GOLD, pit=True).microphone)
