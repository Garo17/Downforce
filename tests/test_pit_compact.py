"""Contact, staging and seek checks for the six-person 3D pit crew."""

import unittest
from dataclasses import replace
from itertools import combinations
from math import hypot, sqrt
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from downforce import crew_rig, damage3d
from downforce.crew_motion import _at, _point
from downforce.pit3d import PitBox, Work
from downforce.pit_compact import _GUN_GRIPS, Corner, lift_at, phase_for
from downforce.pit_compact_attendants import (
    _FUEL_GRIPS,
    _chief,
    _filler,
    _port,
    attendants,
)
from downforce.scene3d import WHEEL_NAMES, Pose
from downforce.vehicle import Car

_VARIANTS = ("standard", "catgirls", "schoolgirls", "maids")


def _kit(choice):
    return 0x22665C, True, choice


def _sample(index, p, *, flat=False, choice="standard", exchanging=True, repair=None):
    corner = Corner(index, p, flat=flat)
    axle = Car.FRONT if corner.front else -Car.REAR
    y = corner.sign * Car.HALF_TRACK
    height = lift_at(p)
    old = _at(axle, y, corner.radius * (0.67 if flat else 1) + height)
    fresh = _at(axle, y, corner.radius + height)
    wheels = corner.wheels(old, fresh)
    contact = (old, fresh, wheels) if exchanging else (None, None, None)
    repair_age = repair_seconds = None
    if repair is not None:
        contact = (old, old, None)
        repair_age, repair_seconds = repair
    parts = {part.name.rpartition("/")[2]: part for part in
             corner.worker(_kit(choice), *contact, repair_age=repair_age, repair_seconds=repair_seconds)}
    return corner, old, fresh, wheels, parts


class CompactPitTests(unittest.TestCase):
    def test_two_parked_sets_are_still_across_the_change_in_draw_order(self):
        for index in range(4):
            with self.subTest(corner=WHEEL_NAMES[index]):
                corner, old, fresh, start, _ = _sample(index, 0.0, flat=index == 2)
                _, _, _, at_pull, _ = _sample(index, 0.341, flat=index == 2)
                _, _, _, before, _ = _sample(index, 0.4999, flat=index == 2)
                _, _, _, after, _ = _sample(index, 0.5001, flat=index == 2)
                _, _, _, at_fit, _ = _sample(index, 0.705, flat=index == 2)
                _, _, fresh_hub, seated, _ = _sample(index, 0.8, flat=index == 2)
                np.testing.assert_array_equal(start[0], old)
                np.testing.assert_array_equal(start[1], before[1])
                self.assertGreater(abs(at_pull[0][1, 3] - old[1, 3]), 0.17)
                self.assertLess(abs(at_pull[0][0, 3] - old[0, 3]), 0.08)
                for a, b in zip(before, after, strict=True):
                    np.testing.assert_array_equal(a, b)
                self.assertGreater(abs(before[0][0, 3] - before[1][0, 3]), 1.25)
                self.assertAlmostEqual(before[0][2, 3], corner.radius * (0.67 if index == 2 else 1))
                np.testing.assert_array_equal(at_fit[0], before[0])
                self.assertGreater(abs(at_fit[1][1, 3] - fresh[1, 3]), 0.15)
                np.testing.assert_array_equal(seated[1], fresh_hub)

    def test_wrench_and_rim_contacts_use_the_actual_wheel_geometry(self):
        for choice in _VARIANTS:
            for index in range(4):
                with self.subTest(crew=choice, corner=WHEEL_NAMES[index]):
                    # Use a flat tyre at one corner to catch hard-coded hub heights.
                    flat = index == 0
                    for p, ref in ((0.176, "old"), (0.836, "new")):
                        corner, old, new, _, parts = _sample(index, p, flat=flat, choice=choice)
                        hub = old if ref == "old" else new
                        tip = hub[:3, 3] + corner.sign * 0.96 * corner.width * hub[:3, 1]
                        wrench = parts["Wrench"].model
                        np.testing.assert_allclose(wrench[:3, 3], tip, atol=1e-6)
                        for hand, grip in zip(("left_hand", "right_hand"), _GUN_GRIPS, strict=True):
                            np.testing.assert_allclose(parts[hand].model[:3, 3],
                                                       _point(wrench, grip), atol=1e-6)
                    for p, ref in ((0.35, 0), (0.638, 1)):
                        station, _, _, wheels, parts = _sample(index, p, flat=flat, choice=choice)
                        rim = station._rim_contacts(wheels[ref], ref == 0)
                        for hand, target in zip(("left_hand", "right_hand"), rim, strict=True):
                            np.testing.assert_allclose(parts[hand].model[:3, 3],
                                                       _point(station.frame, target), atol=1e-6)

    def test_boots_plant_and_a_replay_seek_reproduces_the_whole_worker(self):
        for index in range(4):
            _, _, _, _, vulnerable = _sample(index, .213)
            _, _, _, _, loosen = _sample(index, .158)
            _, _, _, _, step = _sample(index, .363)
            for name in ("left_shoe", "right_shoe"):
                np.testing.assert_array_equal(vulnerable[name].model, loosen[name].model)
            raised = sorted(step[name].model[2, 3] for name in ("left_shoe", "right_shoe"))
            self.assertAlmostEqual(raised[0], 0.0)
            self.assertGreater(raised[1], 0.02)
            _, _, _, _, seek = _sample(index, .213)
            for name, part in vulnerable.items():
                np.testing.assert_array_equal(part.model, seek[name].model)

    def test_fitters_move_continuously_into_service_across_the_bays_and_out(self):
        delta = 1e-6
        for index in range(4):
            midpoint = 0.49
            cross = midpoint + (midpoint - Corner(index, midpoint).phase)
            for phase, exchanging_before, exchanging_after in (
                (0.0, False, True), (cross, True, True), (1.0, True, False)
            ):
                with self.subTest(corner=WHEEL_NAMES[index], phase=phase):
                    _, _, _, _, before = _sample(index, phase - delta, exchanging=exchanging_before)
                    _, _, _, _, after = _sample(index, phase + delta, exchanging=exchanging_after)
                    for name, part in before.items():
                        np.testing.assert_allclose(part.model, after[name].model, atol=0.00015,
                                                   err_msg=name)

    def test_repair_pose_blends_to_idle_or_the_start_of_a_tyre_change(self):
        for phase, exchanging in ((-0.19, False), (0.0, True)):
            for index in range(4):
                with self.subTest(corner=WHEEL_NAMES[index], next_job=exchanging):
                    corner, old, _, _, next_pose = _sample(index, phase, exchanging=exchanging)
                    _, _, _, _, working = _sample(index, phase, repair=(1.0, 8.0))
                    tip = old[:3, 3] + corner.sign * 0.96 * corner.width * old[:3, 1]
                    np.testing.assert_allclose(working["Wrench"].model[:3, 3], tip, atol=0.01)
                    for age in (1e-6, 8.0 - 1e-6):
                        _, _, _, _, boundary = _sample(index, phase, repair=(age, 8.0))
                        for name, part in next_pose.items():
                            np.testing.assert_allclose(part.model, boundary[name].model, atol=1e-6,
                                                       err_msg=name)

    def test_contact_poses_keep_a_bend_on_every_limb_for_all_crews(self):
        phases = (-.20, -.008, .08, .18, .239, .277, .341, .434, .496,
                  .556, .642, .741, .839, .955, 1.20)
        for choice in _VARIANTS:
            size = crew_rig.STANDARD if choice == "standard" else crew_rig.PETITE
            arm = (crew_rig.UPPER_ARM + crew_rig.FOREARM) * size.arm
            leg = (crew_rig.THIGH + crew_rig.SHIN) * size.leg
            for index in range(4):
                for p in phases:
                    _, _, _, _, parts = _sample(index, p, flat=True, choice=choice)
                    for side in ("left", "right"):
                        shoulder = parts[f"{side}_upper_arm"].model[:3, 3]
                        palm = parts[f"{side}_hand"].model[:3, 3]
                        hip = parts[f"{side}_thigh"].model[:3, 3]
                        shin = parts[f"{side}_shin"].model
                        ankle = _point(shin, (0, crew_rig.SHIN * size.leg, 0))
                        self.assertLess(hypot(*(palm - shoulder)), 0.98 * arm,
                                        (choice, index, p, side))
                        self.assertLess(hypot(*(ankle - hip)), 0.98 * leg,
                                        (choice, index, p, side))

    def test_tyres_clear_each_other_during_both_transfers(self):
        track = tuple(Corner(i, 0) for i in range(4))
        for p in np.linspace(0, 1, 101):
            wheels = []
            for i, dimensions in enumerate(track):
                _, _, _, moving, _ = _sample(i, p)
                wheels.extend((m, dimensions.radius, dimensions.width) for m in moving)
            for (a, ra, wa), (b, rb, wb) in combinations(wheels, 2):
                delta = a[:3, 3] - b[:3, 3]
                gap = hypot(*delta)
                direction = delta / gap
                # Compare the support of both oriented tyre envelopes along
                # the line between their centres. Positive space means the
                # solid tyres cannot pass through each other.
                for model, radius, width in ((a, ra, wa), (b, rb, wb)):
                    side = min(1.0, abs(model[:3, 1] @ direction))
                    gap -= side * width + sqrt(1 - side**2) * radius
                self.assertGreater(gap, 0.025, p)

    def test_fuel_nozzle_docks_on_the_body_and_paddle_stays_in_the_hand(self):
        for choice in _VARIANTS:
            for skirt in (None, "Fixed"):
                dock = _port(_at(.08, -.04, .014), skirt)
                off = {p.name: p.model for p in _filler(_kit(choice), .91, dock, None, 7)}
                on = {p.name: p.model for p in _filler(_kit(choice), .52, dock, None, 7)}
                self.assertGreater(np.linalg.norm(off["Nozzle"][:3, 3] - dock[:3, 3]), 0.5)
                np.testing.assert_allclose(on["Nozzle"], dock, atol=1e-6)
                for name, grip in zip(("left_hand", "right_hand"), _FUEL_GRIPS, strict=True):
                    np.testing.assert_allclose(on[f"Fuel/{name}"][:3, 3], _point(dock, grip), atol=1e-6)
            before = {p.name: p.model for p in _chief(_kit(choice), 0, 0, .75, None, 7, 0)}
            after = {p.name: p.model for p in _chief(_kit(choice), 1, 0, 1, None, 7, 0)}
            for snap in before, after:
                np.testing.assert_allclose(snap["Chief/left_hand"][:3, 3], snap["Paddle"][:3, 3])
            self.assertGreater(after["Paddle"][2, 3] - before["Paddle"][2, 3], .4)

    def test_chief_completes_release_during_the_queued_roll_up(self):
        car = Pose.sample(0, Car(0, 0, 0))
        leaving = Work(car, "service", 1.0, 0.0, 1.0, False, None, None, 7.0)
        queue = replace(leaving, progress=0.0, wait=2.0, tyre=0.0, service_age=0.0)

        def chief(visit, handover=False):
            return {p.name: p.model for p in
                    attendants(_kit("standard"), visit, phase_for(visit), None, None, handover)
                    if p.name == "Paddle" or p.name.startswith("Chief/")}

        previous = chief(leaving)
        release = chief(queue, handover=True)
        for name, model in previous.items():
            np.testing.assert_allclose(model, release[name], atol=1e-6, err_msg=name)
        near_mark = chief(replace(queue, service_age=0.749999), handover=True)
        on_mark = chief(replace(queue, service_age=0.75), handover=True)
        for name, model in near_mark.items():
            np.testing.assert_allclose(model, on_mark[name], atol=1e-6, err_msg=name)
        self.assertGreater(release["Paddle"][2, 3] - on_mark["Paddle"][2, 3], 0.4)

    def test_short_queued_fill_starts_at_the_stand_when_the_car_reaches_its_mark(self):
        car = Pose.sample(0, Car(0, 0, 0))
        duration = 1.69
        queue = Work(car, "service", 0.0, 2.0, None, False, 0.0, None, 0.0)

        def sample(age):
            progress = age / duration
            visit = replace(queue, progress=progress, fuel=progress, service_age=age)
            return {p.name: p.model for p in
                    attendants(_kit("standard"), visit, phase_for(visit), _at(0, 0), None)
                    if p.name == "Nozzle" or p.name.startswith("Fuel/")}

        waiting = sample(0.749999)
        at_mark = sample(0.750001)
        pumping = sample((0.75 + duration) / 2)
        for name, model in waiting.items():
            np.testing.assert_allclose(model, at_mark[name], atol=1e-6, err_msg=name)
        np.testing.assert_allclose(pumping["Nozzle"], _port(_at(0, 0), car.skirt), atol=1e-6)

    def test_queued_wheels_roll_into_the_box_before_service(self):
        car = Pose.sample(0, Car(0, 0, 0))
        work = Work(car, "service", .081, 2.0, .081, True, None, None, .567)
        self.assertLess(phase_for(work), 0)
        self.assertEqual(lift_at(phase_for(work)), 0)
        gpu = Mock(bodies={}, wheels=(object(), object()))
        gpu._mesh.side_effect = lambda _, dynamic=False: (
            (object(), object(), Mock()) if dynamic else object()
        )
        box = PitBox(gpu)
        view = SimpleNamespace(
            work=[work], box=work, locations=[work.x], crew89=False,
            wren=False, team=0, crew_variant="standard",
        )
        parts = list(box.parts(view, 0))
        self.assertAlmostEqual(parts[2][1][0, 3], work.x + Car.FRONT)
        self.assertAlmostEqual(parts[2][1][1, 3], -Car.HALF_TRACK)
        # Subsequent service can be sampled directly, with both axles clear
        # while the tyres stand on the apron.
        settled = replace(work, progress=.55, tyre=.55, service_age=3.85)
        view.work, view.box, view.locations = [settled], settled, [settled.x]
        parts = list(box.parts(view, 0))
        # Count the apron and all rendered car parts, including optional
        # cockpit pieces. The loose tyres and workers follow that boundary.
        self.assertEqual(box.car_end, 1 + len(list(damage3d.parts(gpu, car, 0))))
        self.assertGreater(abs(parts[2][1][1, 3]), Car.HALF_TRACK + .32)


if __name__ == "__main__":
    unittest.main()
