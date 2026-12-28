"""Place groups of supporters independently of the circuit's scenery seed."""

from math import cos, sin
from random import Random

from .spectator_flags import FLAGS, aspect

_HAIR = (0x30211C, 0x191718, 0x562E21, 0x985931, 0xD2A05D, 0x8D8378, 0x3E2820)
_YOUTH_HAIR = (0x241916, 0x47291D, 0x874C2B, 0xC38346, 0xE4B868)
_JERSEYS = (0xE03933, 0xFFD445, 0x2471CC, 0x18A999, 0xF77939, 0x934EBB, 0xF45885)
# Each pose has its own clothing, head and arm arrangement. The second set
# uses the same gestures with standing legs. Reserve the last two for flags.
POSES = 16
BEARERS = (14, 15)
CLAPPING = (0, 9)
WAVING = (5, 7, 10)
WAVING_BOTH = (4, 13)
QUIET = tuple(
    pose for pose in range(BEARERS[0]) if pose not in CLAPPING + WAVING + WAVING_BOTH
)
# Non-flag roles share the negative layer codes with ordinary fans (-1)
# and mechanics (-2). Keep the gesture in the usual pose slot.
CHILD, LAP_CHILD, CARER = -3, -4, -5
FAMILY_POSES = {CHILD: (0, 2, 5, 13), LAP_CHILD: (0, 2, 5), CARER: (1, 2, 8, 11)}


def sections(site, rows, blocks, *, local=False):
    """Space flag bearers across blocks and stagger them up the terraces."""
    rng = Random(round(site.ox * 731 + site.oy * 1523))
    flags = {}
    for block in blocks:
        row = rng.randrange(2)
        while row < rows:
            code = "AU" if local and rng.random() < 0.34 else rng.choice(FLAGS)
            flags[row, rng.choice(block)] = code
            row += rng.choice((2, 3, 3))
    return flags


def _child(mesh, rng, centre, axis, size, skin, cap, role):
    # Use the actual seat anchor until the grandstand has been levelled.
    # Children use the spare flag aspect slot for the adult reference scale.
    lap = role == LAP_CHILD
    scale = rng.uniform(0.54, 0.60) if lap else rng.uniform(0.69, 0.82)
    mesh.seats.append(
        (
            len(mesh.faces) - 1,
            *centre,
            size * scale,
            *axis,
            rng.choice((-1, 1)),
            rng.random(),
            skin,
            rng.choice(_YOUTH_HAIR),
            rng.choice(_JERSEYS),
            cap if rng.random() < 0.5 else rng.choice(_JERSEYS),
            rng.uniform(-0.45, 0.45),
            role,
            size,
            rng.choice(FAMILY_POSES[role]),
        )
    )


def fan(
    site,
    x,
    y,
    z,
    shirt,
    skin,
    cap,
    turn,
    size,
    *,
    standing=False,
    flag=None,
    quiet=False,
):
    """Record a seat or pair of feet in world coordinates for the instanced draw."""
    mesh = site.mesh
    if mesh.spectators is None:
        return
    centre = site.p(x, y, z)
    if hasattr(mesh, "world"):  # The kart circuit is authored in plan pixels.
        centre = mesh.world(*centre)
        size *= mesh.unit
    rng = Random(round(centre[0] * 12697 + centre[1] * 1193))
    if flag:
        variant = rng.choice(BEARERS)
    elif quiet:
        variant = rng.choice(QUIET)
    else:
        variant = rng.randrange(BEARERS[0])
    c, s = cos(turn), sin(turn)
    axis = site.vy * c + site.vx * s, site.vy * s - site.vx * c
    # Mirror the whole stance (including the grip) for left-handed fans.
    breadth = rng.uniform(0.88, 1.11) * rng.choice((-1, 1))
    layer = FLAGS.index(flag) if flag else -2 if quiet else -1
    # Distinguish people at the same ground position on different levels.
    phase = (rng.random() + 0.618 * centre[2]) % 1.0
    hair, glance = rng.choice(_HAIR), rng.uniform(-0.45, 0.45)
    if not standing and not quiet and not flag:
        family = rng.random()
        if family < 0.08:
            _child(mesh, rng, centre, axis, size, skin, cap, CHILD)
            return
        if family < 0.115:
            layer = CARER
            variant = rng.choice(FAMILY_POSES[CARER])
    if flag or layer == CARER:
        # Keep the grip aligned with the flagpole or the child's waist.
        breadth = 1 if breadth > 0 else -1
    mesh.seats.append(
        (
            len(mesh.faces) - 1,
            *centre,
            size,
            *axis,
            breadth,
            phase,
            skin,
            hair,
            shirt,
            cap,
            glance,
            layer,
            aspect(flag) if flag else 0.0,
            variant + POSES * standing,
        )
    )
    if layer == CARER:
        _child(mesh, rng, centre, axis, size, skin, cap, LAP_CHILD)
