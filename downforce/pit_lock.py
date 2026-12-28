"""The four DF-89 centre nuts stay captive in the sockets between hammer blows."""

from functools import lru_cache
from itertools import pairwise

from .car_mesh import _circle, _Mesh
from .crew_motion import _LOOSEN, _TIGHTEN, Part, ease
from .scene3d import WHEEL_NAMES, tyre_half_width
from .wheel_1989_mesh import rim_for


@lru_cache(maxsize=4)
def _nut(front, finish):
    """Flanged hex nut in the socket's frame, +Y inwards from its mouth."""
    m = _Mesh()
    seat = (0.91 - 0.76) * tyre_half_width(front, True)
    # Split the six flats so the flange and bore can be turned on 24 sides.
    corners = _circle(6)
    flats = [
        ((1 - t) * x + t * u, (1 - t) * z + t * v)
        for (x, z), (u, v) in pairwise((*corners, corners[0]))
        for t in (0, 0.25, 0.5, 0.75)
    ]
    circle = _circle(24)
    rings = (
        (-0.012, 0.015, circle, 0x383B3D),
        (-0.016, 0.017, circle, 0x847B6B),
        (-0.016, 0.024, flats, finish),
        (-0.012, 0.027, flats, 0xE7D8BE),
        (seat - 0.008, 0.027, flats, finish),
        (seat - 0.008, 0.034, circle, finish),
        (seat - 0.006, 0.037, circle, 0xDED5C3),
        (seat - 0.001, 0.037, circle, finish),
        (seat, 0.035, circle, 0x7B7469),
        (seat, 0.015, circle, 0x47494F),
    )
    previous = None
    for y, r, outline, colour in (*rings, rings[0]):
        row = [(r * x, y, r * z) for x, z in outline]
        if previous:
            for i in range(24):
                m.face(colour, (previous[i - 1], row[i - 1], row[i], previous[i]), 0.68)
        previous = row
    # A paint dab across one corner makes rotation visible from the pit wall.
    m.box((0.020, -0.0161, 0), (0.006, 0.0004, 0.005), 0xD62A16)
    m.box((0.037, seat - 0.0035, 0), (0.0005, 0.005, 0.008), 0xD62A16)
    return m.finish()


def centre_lock(i, change, wheel_matrix, gun_socket_matrix, number=7):
    """Return one nut per corner, driven by the same clock as the impact gun.

    The wheel model can include packed contact data. Only its rigid part
    belongs to the nut. The 26 mm socket recess allows 6 mm of thread travel.
    """
    front = i < 2
    finish = rim_for(number).nut
    seated = wheel_matrix.copy()
    seated[3] = (0, 0, 0, 1)
    if i % 2:
        seated[:3, :2] *= -1
    seated[:3, 3] -= 0.91 * tyre_half_width(front, True) * seated[:3, 1]
    p = change.phase
    loose, tight = _LOOSEN[i], _TIGHTEN[i]
    stuck = change.jam and change.jam.corner == WHEEL_NAMES[i]
    if not stuck and loose <= p <= tight + 0.047:
        travel = ease(p, loose, loose + 0.047) - ease(p, tight, tight + 0.047)
        model = gun_socket_matrix.copy()
        model[:3, 3] = (1 - travel) * seated[:3, 3] + travel * (model[:3, 3] - 0.006 * model[:3, 1])
    else:
        model = seated
    key = ("centre lock", front, finish)
    return Part(f"{WHEEL_NAMES[i]} centre lock", key, _nut(front, finish), model)
