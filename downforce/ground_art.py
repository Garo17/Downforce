"""Tunnel sidepods in chassis coordinates. The shell includes the inverted wing."""

from itertools import pairwise

from .car_art import CREAM, GOLD, INK, NICKEL, STEEL
from .car_mesh import _Mesh, _roundel, _transfer, _unit

_LINER = 0x253136
_SEAL = 0x151A1D


def measuring_grid():
    """A half-metre grid below the inverted assembly on the inspection bench."""
    mesh = _Mesh()
    mesh.box((0, 0, -0.05), (48, 48, 0.1), 0x203C43, 0.04)
    for i in range(-36, 37):
        colour = 0x45656A if i % 4 == 0 else 0x2E5158
        mesh.box((i / 2, 0, 0), (0.008, 36, 0.004), colour, 0.05)
        mesh.box((0, i / 2, 0), (36, 0.008, 0.004), colour, 0.05)
    return mesh.finish()


def _duct(mesh, face, side, x, width, colour):
    """Rolled inlet lip with a recessed radiator matrix."""

    def rim(u, inset):
        a, b = 0.365 + inset, width - 0.045 - inset
        lo, hi = 0.224 + inset, 0.417 - inset
        r = 0.029 - inset * 0.5
        return [
            (x + u, y * side, z)
            for y, z in (
                (a, lo + r),
                (a + r, lo),
                (b - r, lo),
                (b, lo + r),
                (b, hi - r),
                (b - r, hi),
                (a + r, hi),
                (a, hi - r),
            )
        ]

    rings = rim(0, 0), rim(0.035, 0.009), rim(0.035, 0.025), rim(0.003, 0.038)
    for (a, b), paint in zip(pairwise(rings), (colour, NICKEL, _LINER)):
        for i in range(8):
            face(paint, (a[i - 1], a[i], b[i], b[i - 1]))
    face(INK, rings[-1], 0.04)
    for i in range(5):
        z = 0.277 + i * 0.022
        mesh.box(
            (x + 0.008, side * (width + 0.32) / 2, z),
            (0.006, width - 0.51, 0.004),
            STEEL,
        )


def _seal(mesh, side, skirt, width, tail, nose):
    """Split flexible strips, vertical sliding guides or a rigid bolted edge."""
    length = nose - tail
    mid = (nose + tail) / 2
    y = side * width
    # The 32 mm datum is translated by Pose.heave, including aero compression.
    mesh.box((mid, y, 0.097), (length, 0.018, 0.13), _SEAL, 0.11)
    mesh.box((mid, y + side * 0.01, 0.16), (length, 0.014, 0.023), NICKEL)
    if skirt == "Flexible":
        for i in range(26):
            x = tail + (i + 0.5) * length / 26
            mesh.box((x, y + side * 0.009, 0.089), (length / 32, 0.006, 0.112), _LINER)
    elif skirt == "Sliding":
        mesh.box((mid, y + side * 0.01, 0.044), (length, 0.013, 0.024), CREAM)
        for i in range(4):
            x = tail + (i + 0.5) * length / 4
            mesh.box((x, y + side * 0.018, 0.143), (0.042, 0.011, 0.128), STEEL)
            mesh.box((x, y + side * 0.025, 0.139), (0.019, 0.009, 0.112), NICKEL)
    else:
        mesh.box((mid, y + side * 0.01, 0.068), (length, 0.008, 0.072), _LINER)
        for i in range(10):
            x = tail + (i + 0.5) * length / 10
            mesh.box((x, y + side * 0.012, 0.122), (0.016, 0.008, 0.016), NICKEL)


def _pod(mesh, side, number, colour, stripe, skirt, sponsor):
    def face(paint, points, shine=0.42):
        mesh.face(paint, points if side > 0 else points[::-1], shine)

    width = {"Flexible": 0.722, "Sliding": 0.813, "Fixed": 0.852}[skirt]
    nose = 0.821 if skirt == "Flexible" else 0.994
    tail = -0.589 if skirt == "Flexible" else -0.642
    # x, crown, tunnel roof. Below the radiator the passage contracts to
    # a throat just behind the driver, then opens into the rear diffuser.
    stations = (
        (tail, 0.416, 0.123),
        (-0.46, 0.495, 0.082),
        (-0.32, 0.521, 0.054),
        (-0.16, 0.521, 0.042),
        (0.035, 0.521, 0.046),
        (0.35, 0.521, 0.067),
        (0.59, 0.521, 0.098),
        (nose, 0.462, 0.155),
    )
    inner = 0.232

    def section(x, h, z):
        return [
            (x, side * y, v)
            for y, v in (
                (inner, h),
                (width - 0.055, h),
                (width - 0.019, h - 0.012),
                (width, h - 0.046),
                (width, z),
                (inner, z),
            )
        ]

    sections = [section(*station) for station in stations]
    for ring in (sections[0], sections[-1][::-1]):
        face(colour, ring)
    for a, b in pairwise(sections):
        for j, paint in enumerate((colour, stripe, colour, colour, STEEL, _LINER)):
            k = (j + 1) % len(a)
            face(paint, (a[j], b[j], b[k], a[k]))
        # Two flush reinforcement strips trace the contour on either side
        # of the throat. Keep them tangent to each underside panel.
        for y in (inner + 0.037, width - 0.063):
            face(
                NICKEL,
                [
                    (x, side * v, z - 0.002)
                    for (x, _, z), v in (
                        (a[-1], y),
                        (a[-1], y + 0.016),
                        (b[-1], y + 0.016),
                        (b[-1], y),
                    )
                ],
            )

    # Carry the rising tunnel between the exhausts and the inboard tyre faces.
    end = -1.232 if skirt == "Flexible" else -1.578
    rows = ((end, 0.498, 0.255), (-0.97, 0.47, 0.162), (tail, 0.515, 0.123))
    for (x, w, h), (u, v, k) in pairwise(rows):
        a, b = (x, side * w, h), (u, side * v, k)
        face(STEEL, (a, b, (u, side * inner, k), (x, side * inner, h)))
        face(_LINER, (a, b, (u, side * v, 0.054), (x, side * w, 0.054)))
        face(
            _LINER,
            (
                (x, side * inner, h),
                (x, side * inner, 0.058),
                (u, side * inner, 0.058),
                (u, side * inner, k),
            ),
        )
    mesh.box((end, side * 0.365, 0.255), (0.022, 0.267, 0.013), NICKEL)
    _duct(mesh, face, side, nose, width, colour)
    _seal(mesh, side, skirt, width, tail, nose)

    # Recessed cooling exits and raked louvres on the horizontal deck.
    y = side * (width - 0.226)
    mesh.box((0.218, y, 0.522), (0.49, 0.227, 0.005), INK)
    for j in range(8):
        x = j * 0.058
        a, b = y - 0.106, y + 0.106
        mesh.face(
            colour,
            (
                (x, a, 0.548),
                (x + 0.044, a, 0.524),
                (x + 0.044, b, 0.524),
                (x, b, 0.548),
            ),
        )
        mesh.box((x, y, 0.547), (0.007, 0.21, 0.006), NICKEL)
    # Team flash and fine contrasting coachline carried out to the new flanks.
    y = side * (width + 0.002)
    for z, thick, paint in (
        (0.294, 0.066, stripe),
        (0.238, 0.012, GOLD if stripe == CREAM else CREAM),
    ):
        face(
            paint,
            (
                (tail, y, z),
                (tail, y, z + thick),
                (nose, y, z + thick + 0.057),
                (nose, y, z + 0.057),
            ),
        )

    def flank(u, v, offset):
        return (
            0.192 + side * v * 0.58,
            y + side * offset * 0.55,
            0.32 + (u - 1.033) * 0.58,
        ), (0, side, 0)

    def decal(paint, vertices):
        points, normals = zip(*vertices)
        mesh.face(paint, points, 0.3, normals)

    _roundel(number, flank, decal, small=True, flat=True)
    if sponsor:
        def deck(u, v, lift):
            x = -0.243 + side * 0.43 * u
            slope = 0.026 / 0.14 if x < -0.32 else 0.0
            height = 0.521 + (x + 0.32) * slope
            return (x, side * (width - 0.24 + 0.144 * v), height + lift), _unit((-slope, 0, 1))

        _transfer(mesh, sponsor, deck, limit=8, curvature=(10, 1))


def sidepods(mesh, number, colour, stripe, skirt, *, sponsor=""):
    # Central spine isolates the two air channels under the driver's tub.
    mesh.box((0.045, 0, 0.069), (1.836, 0.468, 0.064), _LINER)
    for side in (-1, 1):
        mesh.box((0.045, side * 0.218, 0.038), (1.836, 0.027, 0.008), NICKEL)
        for i in range(7):
            mesh.box((-0.75 + i * 0.26, side * 0.182, 0.037), (0.027, 0.027, 0.006), GOLD)
        _pod(mesh, side, number, colour, stripe, skirt, sponsor)
