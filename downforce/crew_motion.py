"""DF-89 tyre service. Sample in any order, including after a replay seek.

The car faces +X. A corner is animated in a local frame at the axle, +Y
toward the car. Only the final placement changes between sides of the box.
"""

from functools import lru_cache
from math import atan2, exp, hypot, pi, sin, tau
from typing import NamedTuple

import numpy as np

from . import crew_rig, crew_tools
from .car_mesh import _Mesh
from .crew_mesh import INK, SOCKET
from .human_mesh import move
from .scene3d import WHEEL_NAMES, rotation
from .staff_conversation import exchange
from .vehicle import Car


def ease(t, a, b):
    k = min(1.0, max(0.0, (t - a) / (b - a)))
    return k * k * (3 - 2 * k)


def _at(x, y, z=0, yaw=0, pitch=0):
    m = rotation(yaw, x=pitch)
    m[:3, 3] = x, y, z
    return m


def _pivot(point, angle):
    m = rotation(x=angle)
    m[:3, 3] = point - m[:3, :3] @ point
    return m


def _point(m, p):
    return m[:3, :3] @ p + m[:3, 3]


def _shoe(x, y, yaw=0, heel=0, rise=0):
    return _at(x, y, rise + 0.212 * sin(heel), yaw, -heel)


class WheelChange:
    """Each used wheel and its replacement have their own place on the apron.

    The car renderer owns the mounted wheel. At halfway both sets are
    motionless and the renderer can exchange them without a visible jump.
    """

    bay = 0.86
    depth = 1.31
    # Last part of the traverse is carried. Arrest the spin over the
    # first 86 mm of that lift, well before lining up the drive pegs.
    pickup_at = 0.32
    catch_span = 0.10
    # Room beyond each bay for the used tyre. Keep the chief's boots
    # and both trolley exit paths clear.
    runoff = (0.124, 0.26, 0.30, 0.19)

    @staticmethod
    def corner_signal(index):
        """The left rear needs an extra beat to check the fit before signalling."""
        return _TIGHTEN[index] + (0.072 if index == 2 else 0.048)

    def __init__(self, phase, *, jack=None, signal=None, handover=None):
        self.phase = phase
        self.outgoing = phase <= 0.5
        t = min(phase, 1 - phase)
        # Keep the first pull axial until the bore clears the spindle. Then
        # round the corner, without stopping the wheel in mid-air to turn.
        self.withdraw = ease(t, 0.28, 0.373 if self.outgoing else 0.367)
        self.across = ease(t, 0.341 if self.outgoing else 0.348, 0.44)
        self.pickup = ease(t, 0.207 if self.outgoing else 0.216, 0.28)
        self.approach = ease(t, 0.144, 0.216)
        self.exchange = ease(phase, 0.45, 0.55)
        self.step_back = ease(t, 0.44, 0.477)
        self.grip = ease(t, 0.222, 0.278) * (1 - self.step_back)
        self.jack = phase if jack is None else jack
        self.handover = handover
        self.next_car = False
        self.jam = None
        self.previous_flat = None
        self.lift = 0.055 * (ease(self.jack, 0.052, 0.104) - ease(self.jack, 0.905, 0.929))
        self.release = ease(phase if signal is None else signal, _RELEASE, 0.995)

    def corner(self, index):
        """Stagger the four exchanges while sharing lift, cutoff and handover.

        The left front gets clear first. A late rear pull has to make up
        time carrying the wheel out, before the next set comes in.
        """
        p = self.phase
        if p <= 0.19 or p >= 0.95:
            return self
        pull = (-0.015, 0.004, 0.017, 0.012)[index]
        park = (0.018, -0.023, -0.015, 0.009)[index]
        fit = (-0.012, -0.006, 0.017, 0.007)[index]
        lag = pull * ease(p, 0.198, 0.308)
        lag += (park - pull) * ease(p, 0.294, 0.437)
        lag += (fit - park) * ease(p, 0.46, 0.59)
        lag -= fit * ease(p, 0.72, 0.95)
        # Bring the replacement across as soon as the old rim is clear.
        # Spend the time gained lining up the drive pegs, retaining the
        # original tool and seating cues. Both tyres are parked at 0.5.
        lead = (0.031, 0.030, 0.036, 0.042)[index]
        lag -= lead * (ease(p, 0.446, 0.528) - ease(p, 0.563, 0.68))
        local = WheelChange(p - lag, jack=self.jack)
        # The car renderer swaps the identities of all four tyres together.
        # At halfway the carriers are moving but both sets stay in their bays.
        local.outgoing = self.outgoing
        # The left rear needs a second push to find the drive pegs.
        if index == 2 and 0.633 < local.phase < 0.720:
            # Hold the bore just short of the hub, rock the rim back 65 mm,
            # then finish the push. The forearms absorb the reversal.
            u = local.phase
            local.withdraw = (
                1
                - 0.956 * ease(u, 0.639, 0.691)
                + 0.110 * ease(u, 0.691, 0.704)
                - 0.154 * ease(u, 0.704, 0.720)
            )
        return local

    @property
    def settling(self):
        """Suspension compression after the jacks drop. The tyres stay put."""
        seconds = (self.jack - 0.929) * 7
        if not 0 < seconds < 0.43:
            return 0.0
        damp = (1 - exp(-58 * seconds)) * exp(-13 * seconds)
        return -0.018 * sin(25 * seconds) * damp * (1 - ease(seconds, 0.28, 0.43))

    def tilt(self, corner):
        """Orientation of the loose wheel. Tip the tread towards the chest."""
        free = self.withdraw * (1 - self.across)
        side = 1 if corner % 2 == 0 else -1
        travel = 1 if corner < 2 else -1
        if self.outgoing:
            # The shoulders turn first, then the tread follows the outside
            # hand. Square the wheel to the ground before it touches down.
            swing = sin(pi * self.across)
            free *= 1 - ease(self.across, 0.59, 0.975)
        else:
            swing = 0.56 * sin(pi * self.hoist)
        rock = 0
        if not self.outgoing:
            rock = sin(tau * ease(self.phase, 0.653, 0.718)) * (0.175 if corner == 2 else 0.049)
            free *= self.hoist
        return rotation(
            z=side * travel * (0.19 * swing + 0.25 * rock),
            y=travel * (0.23 if corner < 2 else 0.18) * swing + rock,
            x=side * (0.139 * free + 0.044 * swing),
        )

    @property
    def hoist(self):
        return 1 - ease(self.across, 0, self.pickup_at)

    def carry(self, corner):
        tilt = self.tilt(corner)
        if self.outgoing:
            return tilt
        # Roll towards the hub until the fitter lifts the tyre off the apron.
        return tilt @ self.roll(corner, self.across)

    @classmethod
    def roll(cls, corner, across):
        # Integrate a linearly decreasing spin as the gloves take the load.
        # Set the initial spoke angle in the bay so the rim arrives indexed.
        remaining = across - cls.pickup_at
        if remaining >= 0:
            run = remaining + 0.5 * cls.catch_span
        else:
            run = max(0, remaining + cls.catch_span) ** 2 / (2 * cls.catch_span)
        return rotation(y=cls.bay * run / (-0.306 if corner < 2 else 0.344))

    @classmethod
    def roll_clear(cls, phase, corner):
        """Distance from the bay as the remover rolls the slick clear by hand."""
        start = (0.566, 0.557, 0.563, 0.57)[corner]
        return cls.runoff[corner] * ease(phase, start, start + 0.116)

    def position_spare(self, model, corner):
        if self.outgoing:
            model[:3, :3] = self.roll(corner, 1)[:3, :3]
        else:
            run = self.roll_clear(self.corner(corner).phase, corner)
            dx = run if corner < 2 else -run
            model[0, 3] += dx
            # The centre height also accounts for a deflated carcass.
            model[:3, :3] = rotation(y=dx / model[2, 3])[:3, :3]

    def position_wheel(self, model, corner):
        """Apply the same motion to the game and exported car's wheel."""
        local = self.corner(corner)
        (x, y), _, _ = local.positions(corner < 2)
        model[0, 3] = x
        model[1, 3] = y if corner % 2 else -y
        model[2, 3] += local.height - self.lift
        if local.withdraw:
            # The disc stays on the upright. Strip its through-spoke glow
            # from the loose wheel, preserving the fractional tyre deflection.
            if model[3, 3] >= 2:
                model[3, 3] = model[3, 3] % 1 if model[3, 2] else 1
            model[:3, :3] = local.carry(corner)[:3, :3] @ model[:3, :3]

    def positions(self, front):
        """Wheel, spare and carrier palm positions on the positive side."""
        x = Car.FRONT if front else -Car.REAR
        outside = self.bay if front else -self.bay
        delta = outside if self.outgoing else -outside
        y = Car.HALF_TRACK + self.withdraw * (self.depth - Car.HALF_TRACK)
        if self.outgoing:
            # Pull past the bay a little, then guide the tyre down in a
            # shallow arc. Heavier rear wheels stay closer to the body.
            y += (0.038 if front else 0.054) * sin(pi * self.across)
        dx = delta * self.across
        spare = (x - delta, self.depth)
        if self.across == 1:
            dx = outside * (1 - 2 * self.exchange)
        hand = (
            x + dx + delta * (1 - self.pickup),
            y + 0.58 * (1 - self.approach),
        )
        return (x + delta * self.across, y), spare, hand

    @property
    def height(self):
        # Lift clear of the spindle and set the tyre gently on the ground.
        if not self.outgoing:
            return (self.lift + 0.044 * sin(pi * self.withdraw / 2)) * self.hoist
        clear = self.lift + 0.045 * ease(self.withdraw, 0.05, 0.95)
        # Hold the load through the turn. Let gravity take the last
        # part of the descent, braking with the arms just above the apron.
        return clear * (1 - self.across**2)


class Part(NamedTuple):
    name: str
    key: tuple
    vertices: np.ndarray
    model: np.ndarray


def watch_head(name, model, attention, available, *, number=None):
    """Layer a glance on a posed head while keeping its neck joint in place."""
    if attention is None or available <= 0:
        return model
    x, y = model[:2, 1]
    base = _at(*model[:2, 3], yaw=atan2(-x, y))
    cue = attention.watch(f"Pit box/{name}", base, number=number)
    return _turn_head(model, cue.yaw, cue.pitch, cue.weight * available)


def _turn_head(model, yaw, pitch, weight):
    if weight <= 0:
        return model
    x, y, z = model[:3, 1]
    current_pitch = atan2(z, hypot(x, y))
    head = model.copy()
    head[:3, :3] = (
        rotation(yaw * weight)[:3, :3]
        @ model[:3, :3]
        @ rotation(x=(pitch - current_pitch) * weight)[:3, :3]
    )
    return head


def _watch_parts(parts, attention, available, number):
    for part in parts:
        if part.name.endswith("/head"):
            name = part.name.removesuffix("/head")
            model = watch_head(name, part.model, attention, available, number=number)
            part = part._replace(model=model)
        yield part


def _proportions(kit):
    if "catgirls" in kit or "schoolgirls" in kit or "maids" in kit:
        return crew_rig.PETITE
    return crew_rig.STANDARD


def _body(name, role, kit, base, joints, variant=None):
    colour, branded, *skin = kit
    if "maids" in skin:
        from .maid_dress import skirt_pose
        from .maid_rig import rig

        meshes = rig(role, colour, branded, variant=variant)
        joints = {**joints, "skirt": skirt_pose(joints)}
    elif "catgirls" in skin:
        from .catgirl_rig import rig

        meshes = rig(role, colour, branded, variant=variant)
    elif "schoolgirls" in skin:
        from .schoolgirl_rig import rig

        meshes = rig(role, colour, branded, variant=variant)
    else:
        meshes = crew_rig.rig(role, colour, branded, variant=variant, pit=True)
    for bone, matrix in joints.items():
        yield Part(f"{name}/{bone}", (role, *kit, variant, bone), meshes[bone], base @ matrix)


@lru_cache(maxsize=1)
def _tools():
    gun, socket, hose, trolley, lever = (_Mesh() for _ in range(5))
    crew_tools.wheel_gun(gun, socket=False)
    crew_tools.gun_socket(socket)
    hose.rod((0, 0, 0), (0, 0, 1), 0.011, INK, n=7, shine=0.2, caps=True)
    crew_tools.front_jack(trolley, handle=False)
    crew_tools.jack_handle(lever)
    # Retain the gun's original local coordinates for its grip and socket.
    wrench = gun.finish()
    return (
        tuple(move(wrench, (0, SOCKET[1], z)) for z in (0.399, 0.361)),
        socket.finish(),
        hose.finish(),
        trolley.finish(),
        lever.finish(),
    )


# First hammer blow per corner (FL, FR, RL, RR) in the recorded pit mix.
_LOOSEN = (0.134, 0.178, 0.159, 0.119)
_TIGHTEN = (0.790, 0.831, 0.845, 0.806)
_RELEASE = max(WheelChange.corner_signal(i) for i in range(4)) + 0.017


def _gun(corner, kit, base, change, vintage, flat):
    from .pit_gunner import _gun as gunner

    yield from gunner(corner, kit, base, change, vintage, flat)


def _jack(kit, change):
    from .front_jack import front_jack

    yield from front_jack(kit, change)


def _chief(kit, change, attention=None, number=None):
    from .pit_chief import _chief as chief

    yield from chief(kit, change, attention, number)


def _wheel_workers(kit, change, vintage, tyres, puncture, pods):
    from .pit_carrier import carrier

    for corner, label in enumerate(WHEEL_NAMES):
        x = Car.FRONT if corner < 2 else -Car.REAR
        base = _at(x, 0, 0, pi if corner % 2 else 0)
        flat = puncture == label
        yield from _gun(corner, kit, base, change, vintage, flat)
        if tyres:
            local = change.corner(corner)
            for fresh in (False, True):
                yield from carrier(corner, kit, base, local, flat, fresh, pods)


def _watch_wheel_workers(parts, attention, idle, number):
    if attention is None or idle <= 0:
        yield from parts
        return

    parts = tuple(parts)
    bases = {}
    for part in parts:
        if part.name.endswith("/torso"):
            name = part.name.removesuffix("/torso")
            x, y = part.model[:2, 0]
            bases[name] = _at(*part.model[:2, 3], yaw=atan2(y, x))

    exchanges = {}
    # The fitters face across the gap between axles. The gunners can turn
    # along the same side of the box without lifting their guns.
    for front, rear in zip(WHEEL_NAMES[:2], WHEEL_NAMES[2:], strict=True):
        for role in ("gun", "fitter"):
            first, second = f"{front} {role}", f"{rear} {role}"
            if first not in bases:
                continue
            exchanges[first], exchanges[second] = exchange(
                f"Pit box/{number}/{first}/{second}",
                attention.now,
                attention,
                bases[first],
                bases[second],
                numbers=(number, number),
                point_hands=(False, False),
            )

    availability = {"gun": 0.78, "remover": 0.70, "fitter": 0.59}
    for part in parts:
        if part.name.endswith("/head"):
            name = part.name.removesuffix("/head")
            role = name.split(" ", 1)[1]
            model = watch_head(
                name, part.model, attention, availability[role] * idle, number=number
            )
            gesture = exchanges.get(name)
            if gesture is not None and gesture.weight > 0:
                base = bases[name]
                yaw = atan2(base[1, 0], base[0, 0]) + gesture.yaw
                yaw -= atan2(-model[0, 1], model[1, 1])
                model = _turn_head(
                    model, (yaw + pi) % tau - pi, gesture.pitch, gesture.weight * idle
                )
            part = part._replace(model=model)
        yield part


def crew(
    change,
    colour,
    branded,
    vintage,
    tyres=True,
    puncture=None,
    number=7,
    *,
    catgirls=False,
    schoolgirls=False,
    maids=False,
    attention=None,
):
    """Yield cached geometry and absolute model matrices in pit-box space."""
    from .car_1989_mesh import team_for
    from .rear_jack import rear_jack

    # The kit also forms part of the renderer's geometry cache key.
    kit = (colour, branded)
    if maids:
        kit += ("maids",)
    elif schoolgirls:
        kit += ("schoolgirls",)
    elif catgirls:
        kit += ("catgirls",)
    pods = team_for(number).pods
    # Leave the approach and departure poses at the wheel intact while the
    # mechanics lean into the lane or still have their hands on equipment.
    idle = 1 - ease(change.phase, -0.34, -0.21) + ease(change.phase, 1.20, 1.38)
    jack_idle = 1 - ease(change.jack, -0.39, -0.23) + ease(change.jack, 1.25, 1.44)
    wheels = _wheel_workers(kit, change, vintage, tyres, puncture, pods)
    yield from _watch_wheel_workers(wheels, attention, idle, number)
    yield from _watch_parts(_jack(kit, change), attention, 0.61 * jack_idle, number)
    yield from _watch_parts(rear_jack(kit, change), attention, 0.72 * jack_idle, number)
    yield from _chief(kit, change, attention, number)
