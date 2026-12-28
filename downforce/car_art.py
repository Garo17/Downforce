"""The DF-01. Metre-scale, orthographic, software-rendered single seater.

The camera looks down the z-axis. The model is built in visible layers from
the chassis up, so it needs no depth buffer. The sprung body rolls and pitches
about the centre of mass. Uprights follow the ground and steer independently.
"""

import itertools
from functools import lru_cache
from math import atan2, ceil, cos, hypot, pi, sin, sqrt, tau

import numpy as np
import pygame as pg

from . import npc_contact, wheel_loss
from .driver_head import HeadPose
from .engine_specs import is_1989
from .identity import current
from .incidents import CORNERS
from .marshal_medical import MarshalAid
from .paddock import insignia
from .scene3d import head_rotation

INK = 0x091A1D
RUBBER = 0x141A1D
NICKEL = 0xB9C3B8
STEEL = 0x5C6A69
CREAM = 0xFFF1CC
GOLD = 0xD39B46

_AXLES = ((1.42, 0.112), (-1.03, 0.16))  # Centre and half-width of the tyres.
_HALF_TRACK = 0.72
_NECK = np.array((0.031, 0.0, 0.63), dtype=np.float32)

# Shell shade, paint, sunlit crown, and optional centre flash.
_HELMETS = {
    7: (0x8D241C, 0xDA3016, 0xF65421, None),
    8: (0xAF6316, 0xFFBE18, 0xFFE25E, 0x143731),
    9: (0x0E2152, 0x174BA0, 0x4392DF, 0xFFCF33),
    10: (0xB1B2A7, 0xF8F5DF, 0xFFFDF0, 0xA51917),
    11: (0x662B10, 0xF37213, 0xFFA536, 0x202334),
    12: (0x0D534A, 0x24B3A0, 0x98F4D7, None),
}


class _Mesh:
    """Precomputed lit faces in car space, projected afresh for each pose."""

    def __init__(self, fine):
        self.fine = fine
        self.faces = []

    def face(self, color, points):
        self.faces.append((0xFF000000 | color, points))

    def panel(self, color, x0, x1, y0, y1, z):
        self.face(color, [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)])

    def oval(self, color, x, y, z, rx, ry=None, n=14):
        if not self.fine:
            n = min(n, 10)
        self.face(
            color,
            [(x + rx * cos(tau * i / n), y + (ry or rx) * sin(tau * i / n), z) for i in range(n)],
        )

    def rod(self, a, b, r, color=NICKEL, edge=INK):
        """Three strips approximate the visible half of a polished tube."""
        dx, dy = b[0] - a[0], b[1] - a[1]
        norm = (dx * dx + dy * dy) ** 0.5
        u, v = -dy * r / norm, dx * r / norm
        bands = [(1, 0, edge), (0.56, 0.6, color)]
        if self.fine and r > 0.014:
            bands.append((0.22, 0.9, 0xF4F1DA))
        for w, h, shade in bands:
            self.face(
                shade,
                [
                    (x + u * f, y + v * f, z + h * r)
                    for (x, y, z), f in [(a, -w), (a, w), (b, w), (b, -w)]
                ],
            )

    def finish(self):
        colors, faces = zip(*self.faces)
        self.colors = list(colors)
        self.vertices = np.asarray([v for face in faces for v in face], dtype=np.float32)
        ends = np.cumsum([len(f) for f in faces]).tolist()
        self.slices = list(zip([0] + ends, ends))
        del self.faces
        return self

    def draw(self, target, matrix, origin):
        points = (self.vertices @ matrix + origin).astype(np.int32).tolist()
        draw = pg.draw.polygon
        for color, (a, b) in zip(self.colors, self.slices):
            draw(target, color, points[a:b])


def _suspension(mesh):
    for s in (-1, 1):
        for x, side in ((1.42, 0.61), (-1.03, 0.56)):
            # Steering link, lower wishbones and a narrower upper pair.
            for dx, z, off in [
                (-0.37, 0.18, -0.06),
                (0.31, 0.18, 0.06),
                (-0.13, 0.31, -0.095),
                (0.21, 0.42, 0.023),
                (-0.34, 0.42, -0.023),
            ]:
                mesh.rod((x + dx, (0.20 if x > 0 else 0.117) * s, z), (x + off, side * s, 0.30), 0.017)
            # Inboard spring with red collars.
            end = 0.54 if x > 0 else 0.50
            mesh.rod((x, 0.22 * s, 0.22), (x, s * end, 0.32), 0.034, STEEL)
            if mesh.fine:
                for i in range(8):
                    y = s * (0.32 + i * 0.02)
                    mesh.rod((x - 0.034, y, 0.33), (x + 0.034, y + 0.009 * s, 0.33), 0.008, NICKEL)
            mesh.panel(0xB6341F, x - 0.04, x + 0.04, s * (end - 0.05), s * (end - 0.025), 0.34)
            mesh.rod((x - 0.07, s * (side - 0.038), 0.33), (x + 0.07, s * (side - 0.038), 0.33), 0.031)
            # Caliper and the visible rims of the wheel hub and brake disc.
            mesh.panel(INK, x - 0.136, x + 0.136, s * (side - 0.033), s * (side + 0.08), 0.36)
            mesh.panel(NICKEL, x - 0.116, x + 0.116, s * (side - 0.022), s * (side - 0.007), 0.37)
            mesh.panel(GOLD, x - 0.03, x + 0.043, s * (side - 0.055), s * (side - 0.006), 0.38)
            mesh.oval(INK, x, s * (side - 0.033), 0.38, 0.014)


def _engine(mesh):
    """Twelve trumpets, ignition harness, cast transaxle and four collectors."""
    mesh.panel(INK, -1.3, -0.23, -0.21, 0.21, 0.36)
    for s in (-1, 1):
        mesh.rod((-0.42, 0.29 * s, 0.26), (-1.22, 0.16 * s, 0.22), 0.035)
        mesh.rod((-0.39, 0.22 * s, 0.25), (-0.96, 0.34 * s, 0.17), 0.03)
        for y in (0.277, 0.36):
            mesh.rod((-1.68, y * s, 0.33), (-0.92, y * s, 0.32), 0.042, 0xD5C6AB)
            mesh.panel(INK, -1.7, -1.64, (y - 0.041) * s, (y + 0.041) * s, 0.34)
            mesh.panel(STEEL, -1.686, -1.641, (y - 0.029) * s, (y + 0.016) * s, 0.35)
        for i in reversed(range(6)):
            x = -0.355 - i * 0.119
            y = (0.44 - i * 0.036) * s
            end = (0.36 if i < 3 else 0.277) * s
            path = [
                (x, 0.20 * s, 0.48),
                (x - 0.031, y * 0.89, 0.43),
                (x - 0.08, y, 0.36),
                (x - 0.19, y, 0.35),
                (-1.19, end, 0.33),
            ]
            if not mesh.fine:
                path = [path[0], path[2], path[-1]]
            for a, b in itertools.pairwise(path):
                mesh.rod(a, b, 0.029, NICKEL)
        mesh.panel(INK, -1.05, -0.24, 0.057 * s, 0.257 * s, 0.51)
        mesh.panel(STEEL, -1.02, -0.28, 0.075 * s, 0.237 * s, 0.52)
        mesh.panel(INK, -1.005, -0.29, 0.079 * s, 0.219 * s, 0.54)
        mesh.panel(GOLD, -0.98, -0.31, 0.230 * s, 0.241 * s, 0.55)
        for i in range(6):
            x, y = -0.36 - i * 0.118, 0.151 * s
            if mesh.fine:
                mesh.rod((x, y, 0.54), (-0.643, 0.02 * s, 0.55), 0.008, 0xC16438)
                mesh.oval(NICKEL, x, s * 0.216, 0.54, 0.008)
            mesh.oval(INK, x, y, 0.56, 0.062)
            mesh.oval(NICKEL, x, y, 0.63, 0.055)
            if mesh.fine:
                mesh.oval(0xF9E7BF, x + 0.006, y - 0.006, 0.633, 0.047)
                mesh.oval(0x766C52, x, y, 0.636, 0.039)
            mesh.oval(0x101719, x - 0.002, y + 0.003, 0.637, 0.033)
    mesh.panel(0x2C4145, -1.06, -0.25, -0.05, 0.05, 0.57)
    mesh.rod((-0.95, 0, 0.60), (-0.34, 0, 0.60), 0.016, GOLD)
    mesh.oval(INK, -0.65, 0, 0.61, 0.053)
    mesh.oval(0xCB562B, -0.65, 0, 0.62, 0.035)
    mesh.panel(INK, -1.53, -1.04, -0.147, 0.147, 0.32)
    mesh.panel(STEEL, -1.50, -1.07, -0.128, 0.128, 0.36)
    mesh.panel(NICKEL, -1.45, -1.09, -0.104, 0.055, 0.4)
    for i in range(5):
        x = -1.44 + i * 0.078
        mesh.panel(INK, x, x + 0.031, -0.13, 0.13, 0.41)
        mesh.panel(0xAFB6A9, x, x + 0.013, -0.127, 0.13, 0.43)
    mesh.panel(INK, -1.57, -1.49, -0.07, 0.07, 0.36)
    mesh.panel(0xA02F1F, -1.575, -1.53, -0.052, 0.052, 0.38)


def _nose_bands(mesh, stations, point, number):
    """Team red wears gold or ivory chevrons around the curved nose."""
    # Use the fairing's cross-section so the paint follows body roll. The
    # darker edge bands preserve the cylindrical highlight across each flash.
    xs, widths, heights = np.asarray(stations).T
    shades = (0xA8691F, 0xE1A52E, 0xFFDF6A, 0xFFE474, 0xFFCC36, 0xFFA720, 0xE89D17, 0xA55715)
    if number == 10:
        shades = (0xBBA896, 0xD6C4AC, 0xF2E7D7, 0xFFFBEE, 0xFDF4DD, 0xECD9BF, 0xCAB79F, 0xA99D8B)
    for x0, x1 in ((1.87, 1.911), (1.945, 2.084)):
        for i, color in enumerate(shades):
            lo, hi = (i / len(shades) - 0.5) * pi, ((i + 1) / len(shades) - 0.5) * pi
            # The tip of the chevron leads its ends by 11 cm.
            strip = []
            for u, angle in ((x0, lo), (x1, lo), (x1, hi), (x0, hi)):
                x = u + 0.115 * (1 - abs(sin(angle)))
                strip.append(point((x, np.interp(x, xs, widths), np.interp(x, xs, heights)), angle))
            mesh.face(color, strip)


# Hand-picked reflections for the founder's lacquer, from the far lip
# through the sunlit flank to the underside. Both scales share these stops.
_LACQUER = {
    1: (
        0x1E122B,
        0x422452,
        0x643576,
        0x9150AA,
        0xD39EE7,
        0xA75FBF,
        0x85459C,
        0x72388B,
        0x632C79,
        0x532463,
        0x411E56,
        0x381947,
        0x2F1539,
        0x1B1124,
    ),
    2: (
        0x472008,
        0x9D4209,
        0xDC6509,
        0xFD9619,
        0xFFDF93,
        0xFFB135,
        0xF68B12,
        0xE7790A,
        0xD6690A,
        0xBE5807,
        0x974409,
        0x7C370E,
        0x602A08,
        0x391607,
    ),
    3: (
        0x12191C,
        0x29333A,
        0x435059,
        0x788792,
        0xD4DDDF,
        0xA1ADB1,
        0x647079,
        0x4B5662,
        0x3B4751,
        0x343C44,
        0x252F39,
        0x1F272D,
        0x171C21,
        0x0D1317,
    ),
}


def _reflect(rgb, light):
    """The same base pigment in the dorsal reflection and under the side of the tub."""
    channels = (min(255, round(x * light)) if light <= 1 else
                round(x + (255-x) * (light-1)) for x in rgb)
    r, g, b = channels
    return (r << 16) | (g << 8) | b


def _body(mesh, number, paint, sponsors):
    # Elliptical body stations. Each ring tapers in both width and height.
    stations = [
        (-0.31, 0.257, 0.21),
        (-0.19, 0.343, 0.28),
        (0.40, 0.367, 0.28),
        (0.76, 0.335, 0.25),
        (1.18, 0.302, 0.214),
        (1.62, 0.282, 0.193),
        (2.00, 0.258, 0.166),
        (2.22, 0.236, 0.15),
        (2.33, 0.193, 0.123),
        (2.4, 0.127, 0.091),
    ]
    palette = [
        0x0A201F,
        0x12413D,
        0x17675D,
        0x238376,
        0x6AADA1,
        0x348979,
        0x157261,
        0x09604F,
        0x095649,
        0x064639,
        0x063A34,
        0x083530,
        0x0A2827,
        0x0C1D1D,
    ]
    highlight, rim = 0x75AD94, 0x104C46
    centre, edge = (CREAM, GOLD) if number == 7 else (0xF1BC42, CREAM)
    stripes = ((0, 0.064, centre), (0.083, 0.008, edge), (-0.083, 0.008, edge))
    if isinstance(paint, tuple):
        palette = [_reflect(paint, v) for v in
                   (.30, .64, 1.04, 1.23, 1.58, 1.28, 1.09, 1, .89, .76, .65, .55, .42, .25)]
        highlight, rim = palette[4], palette[10]
    elif number in (9, 10):
        highlight, rim = 0xFFAB75, 0x912522
        stripes = ()
        palette = [
            0x441515,
            0x902019,
            0xDB3322,
            0xFC5934,
            0xFFA77B,
            0xFF663A,
            0xF64423,
            0xED2A15,
            0xD51D10,
            0xC01711,
            0xA21410,
            0x801411,
            0x591518,
            0x311119,
        ]
    elif number in (11, 12):
        highlight, rim = 0xA2C7E5, 0x172A57
        stripes = (
            ((0, 0.074, CREAM),) if number == 11 else ((-0.052, 0.036, CREAM), (0.052, 0.036, CREAM))
        )
        palette = [
            0x081638,
            0x173667,
            0x23569E,
            0x357BCC,
            0x8CBAE6,
            0x4883D3,
            0x1F62B7,
            0x154999,
            0x153E8B,
            0x14397A,
            0x132E61,
            0x102853,
            0x101C3B,
            0x0A122B,
        ]
    elif paint:
        palette = _LACQUER[paint]
        highlight, rim = palette[4], palette[9]
    if mesh.fine:
        # Interpolate the metallic reflections along the curved nose.
        rgb = np.array([[(c >> b) & 255 for b in (16, 8, 0)] for c in palette])
        steps = np.linspace(0, len(palette) - 1, 48)
        gradient = np.column_stack(
            [np.interp(steps, np.arange(len(rgb)), row) for row in rgb.T]
        ).astype(int)
        palette = (gradient @ [65536, 256, 1]).tolist()

    def point(station, theta):
        x, w, h = station
        return x, w * sin(theta), 0.32 + h * cos(theta)

    # One strip per highlight, from cowling to nose and back down the next
    # meridian. This cuts the number of polygon draws on a full grid.
    for i, color in enumerate(palette):
        lo, hi = (i / len(palette) - 0.5) * pi, ((i + 1) / len(palette) - 0.5) * pi
        mesh.face(
            color,
            [point(station, lo) for station in stations]
            + [point(station, hi) for station in reversed(stations)],
        )
    for y, w, color in stripes:
        mesh.face(
            color,
            [(x, y - w, 0.32 + h) for x, _, h in stations]
            + [(x, y + w, 0.32 + h) for x, _, h in reversed(stations)],
        )
    if number in (9, 10):
        _nose_bands(mesh, stations, point, number)
    # Nose air intake, little rows of cooling louvres, body seams.
    mesh.oval(INK, 2.308, 0, 0.463, 0.067, 0.128)
    mesh.oval(NICKEL, 2.309, 0, 0.47, 0.057, 0.118)
    mesh.oval(INK, 2.316, 0, 0.478, 0.049, 0.109)
    if mesh.fine:
        for j in range(-3, 4):
            mesh.panel(STEEL, 2.28, 2.349, j * 0.025 - 0.003, j * 0.025 + 0.003, 0.48)
    for sign in (1, -1):
        for j in range(6):
            x = 1.49 + j * 0.049
            mesh.panel(INK, x, x + 0.024, sign * 0.12, sign * 0.206, 0.477)
            if mesh.fine:
                mesh.panel(highlight, x, x + 0.009, sign * 0.12, sign * 0.206, 0.482)
        if mesh.fine:
            # The rim's light line breaks at the front hatches.
            for a, b in itertools.pairwise(stations):
                mesh.rod(
                    point(a, 1.245 * sign),
                    point(b, 1.245 * sign),
                    0.004,
                    NICKEL,
                    rim,
                )
            for x, w, h in stations[2:-1:2]:
                mesh.rod(
                    (x, 0.095 * sign, 0.32 + h), (x, 0.94 * w * sign, 0.32 + 0.4 * h), 0.006, STEEL
                )
                mesh.oval(CREAM, x, 0.82 * w * sign, 0.34 + 0.67 * h, 0.010)
            for x in (-0.1, 0.065, 0.23, 0.39, 0.56, 0.7):
                mesh.oval(NICKEL, x, sign * 0.308, 0.451, 0.008)
    _roundel(mesh, number)
    if any(sponsors[:2]):
        _body_transfers(mesh, stations, sponsors[:2])


def _transfer(mesh, name, point, *, limit, curvature=(1, 1)):
    def face(colour, corners, _layer):
        mesh.face(colour, [point(u, v) for u, v in corners])

    insignia.transfer(name, face, limit=limit, curvature=curvature)


def _body_transfers(mesh, stations, sponsors):
    nose, flank = sponsors
    xs, widths, heights = np.asarray(stations).T

    def on_nose(u, v):
        x, y = insignia.nose(u, v)
        w, h = np.interp(x, xs, widths), np.interp(x, xs, heights)
        return x, y, 0.323 + h * sqrt(1 - (y / w) ** 2)

    if nose:
        _transfer(mesh, nose, on_nose, limit=7, curvature=(6, 2))
    if flank:
        for side in (-1, 1):

            def shoulder(u, v, side=side):
                x, theta = insignia.flank(side, u, v)
                w, h = np.interp(x, xs, widths), np.interp(x, xs, heights)
                return x, w * sin(theta), 0.323 + h * cos(theta)

            _transfer(mesh, flank, shoulder, limit=7, curvature=(2, 6))


def _one(mesh, y):
    """Narrow hand-cut numeral, upright when the car points up the screen."""
    mesh.face(
        INK,
        [
            (1.17, y - 0.008, 0.56),
            (1.17, y + 0.034, 0.56),
            (0.897, y + 0.034, 0.56),
            (0.897, y - 0.024, 0.56),
            (1.095, y - 0.024, 0.56),
            (1.067, y - 0.064, 0.56),
            (1.124, y - 0.064, 0.56),
        ],
    )


def _roundel(mesh, number):
    # Give the two-digit numbers wider backgrounds on the same nose.
    radius = 0.24 if number >= 10 else 0.216
    mesh.oval(INK, 1.033, 0, 0.555, radius + 0.011, n=40)
    mesh.oval(CREAM, 1.033, 0, 0.556, radius, n=40)
    if number >= 10:
        _one(mesh, -0.093 if number != 11 else -0.05)
        if number == 10:
            mesh.oval(INK, 1.034, 0.059, 0.56, 0.143, 0.082, n=28)
            mesh.oval(CREAM, 1.034, 0.059, 0.562, 0.089, 0.029, n=20)
        elif number == 11:
            _one(mesh, 0.074)
        else:
            mesh.face(
                INK,
                [
                    (1.086, -0.022, 0.56),
                    (1.138, -0.013, 0.56),
                    (1.168, 0.020, 0.56),
                    (1.176, 0.066, 0.56),
                    (1.160, 0.113, 0.56),
                    (1.122, 0.137, 0.56),
                    (1.077, 0.137, 0.56),
                    (1.029, 0.112, 0.56),
                    (0.945, 0.040, 0.56),
                    (0.945, 0.137, 0.56),
                    (0.894, 0.137, 0.56),
                    (0.894, -0.022, 0.56),
                    (0.945, -0.022, 0.56),
                    (1.061, 0.070, 0.56),
                    (1.092, 0.082, 0.56),
                    (1.119, 0.072, 0.56),
                    (1.121, 0.044, 0.56),
                    (1.086, 0.031, 0.56),
                ],
            )
        return
    if number == 8:
        for x, w in ((1.098, 0.091), (0.969, 0.1)):
            mesh.oval(INK, x, 0, 0.56, 0.084, w, n=24)
            mesh.oval(CREAM, x, 0, 0.563, 0.033, w - 0.059, n=16)
        return
    if number == 9:
        mesh.oval(INK, 1.09, -0.005, 0.56, 0.099, 0.101, n=26)
        mesh.oval(CREAM, 1.09, -0.005, 0.56, 0.045, 0.041, n=18)
        mesh.face(
            INK,
            [
                (1.09, 0.096, 0.56),
                (0.985, 0.084, 0.56),
                (0.925, 0.05, 0.56),
                (0.89, -0.022, 0.56),
                (0.892, -0.082, 0.56),
                (0.946, -0.082, 0.56),
                (0.948, -0.035, 0.56),
                (0.977, 0.005, 0.56),
                (1.027, 0.024, 0.56),
                (1.075, 0.041, 0.56),
            ],
        )
        return
    mesh.face(
        INK,
        [
            (1.17, -0.093, 0.56),
            (1.17, 0.092, 0.56),
            (1.126, 0.092, 0.56),
            (0.895, 0.002, 0.56),
            (0.895, -0.071, 0.56),
            (1.112, 0.022, 0.56),
            (1.112, -0.093, 0.56),
        ],
    )


def _cockpit(mesh):
    # Chrome mirrors, windscreen and leather cockpit rim.
    for s in (-1, 1):
        mesh.rod((0.49, 0.27 * s, 0.51), (0.395, 0.434 * s, 0.61), 0.013, NICKEL)
        mesh.oval(INK, 0.395, 0.43 * s, 0.62, 0.052, 0.078)
        mesh.oval(0xD9D6B3, 0.394, 0.43 * s, 0.624, 0.04, 0.065)
        mesh.oval(0x50716E, 0.405, 0.43 * s, 0.628, 0.027, 0.061)
    mesh.oval(INK, 0.281, 0, 0.587, 0.46, 0.244, 42)
    mesh.oval(0x91BBB3, 0.287, 0, 0.603, 0.437, 0.226, 42)
    mesh.oval(0xBD9760, 0.198, 0, 0.62, 0.399, 0.237, 40)
    mesh.oval(0x361D18, 0.195, 0, 0.624, 0.384, 0.224, 40)
    mesh.oval(0x081414, 0.193, 0, 0.627, 0.369, 0.208, 40)
    mesh.oval(0x65402E, 0.03, 0, 0.631, 0.149, 0.178)
    mesh.oval(0x222827, 0.078, 0, 0.632, 0.137, 0.165)
    for s in (-1, 1):
        mesh.rod((0.05, 0.109 * s, 0.64), (0.217, 0.152 * s, 0.58), 0.049, 0xE2D7BA)
        mesh.rod((0.217, 0.152 * s, 0.58), (0.353, 0.107 * s, 0.653), 0.039, 0xE2D7BA)
        mesh.oval(INK, 0.345, 0.112 * s, 0.657, 0.044)
        mesh.oval(0x93512F, 0.365, 0.112 * s, 0.669, 0.023)
    mesh.oval(0xA5663C, 0.394, 0, 0.681, 0.044, 0.141)
    mesh.oval(INK, 0.397, 0, 0.69, 0.026, 0.124)
    mesh.rod((0.39, -0.101, 0.694), (0.39, 0.101, 0.694), 0.009, NICKEL)
    mesh.oval(GOLD, 0.392, 0, 0.705, 0.017)
    # Roll hoop.
    mesh.rod((-0.228, -0.217, 0.716), (-0.228, 0.217, 0.716), 0.028, NICKEL)
    mesh.rod((-0.17, -0.155, 0.82), (-0.17, 0.155, 0.82), 0.023, STEEL)


@lru_cache(maxsize=12)
def _helmet(fine, number):
    """Painted crown and smoked visor in their neutral position."""
    mesh = _Mesh(fine)
    shade, paint, crown, stripe = _HELMETS[number]
    for color, x, y, z, r in [
        (INK, 0.031, 0, 0.69, 0.147),
        (CREAM, 0.031, 0, 0.721, 0.135),
        (shade, 0.032, 0, 0.748, 0.122),
        (paint, 0.038, -0.012, 0.789, 0.103),
        (crown, 0.053, -0.035, 0.845, 0.067),
    ]:
        mesh.oval(color, x, y, z, r, n=24)
    if stripe:
        mesh.panel(stripe, -0.085, 0.11, -0.027, 0.027, 0.848)
        mesh.panel(CREAM, -0.078, 0.11, -0.027, -0.018, 0.849)
    mesh.oval(INK, 0.134, 0, 0.825, 0.048, 0.093, 18)
    mesh.oval(0x406269, 0.138, -0.016, 0.83, 0.029, 0.063)
    mesh.oval(0xFFE2A6, 0.054, -0.058, 0.863, 0.025, 0.020)
    return mesh.finish()


@lru_cache(maxsize=24)
def _model(fine, number, paint, sponsors):
    mesh = _Mesh(fine)
    _suspension(mesh)
    _engine(mesh)
    if sponsors[2]:
        mesh.panel(STEEL, -1.544, -1.429, -0.125, 0.125, 0.438)
        _transfer(mesh, sponsors[2], lambda u, v: (*insignia.tail(u, v), 0.44), limit=4)
    _body(mesh, number, paint, sponsors)
    _cockpit(mesh)
    return mesh.finish()


@lru_cache(maxsize=48)
def _wheel(front, fine, phase):
    mesh = _Mesh(fine)
    radius = 0.306 if front else 0.344
    _, half = _AXLES[0 if front else 1]

    def vertex(a, y):
        r = radius * (1 - 0.08 * abs(y) ** 8)
        return r * sin(a), y * half, radius + r * cos(a)

    # Curved shoulders with longitudinal grooves and revolving tread cuts.
    for width, color in ((1, RUBBER), (0.9, 0x282E30), (0.85, 0x383D3F)):
        mesh.face(
            color,
            [
                vertex(a * pi / 2, y * width)
                for a, y in [
                    (-1, -0.8),
                    (-0.72, -1),
                    (0.72, -1),
                    (1, -0.8),
                    (1, 0.8),
                    (0.72, 1),
                    (-0.72, 1),
                    (-1, 0.8),
                ]
            ],
        )
    for j in range(-4, 4):
        a, b = j * pi / 8, (j + 1) * pi / 8
        color = [0x181C20, 0x24282B, 0x343A3D, 0x434A4C, 0x4C5252, 0x444947, 0x323737, 0x1A2225][j + 4]
        mesh.face(color, [vertex(a, -0.79), vertex(a, 0.79), vertex(b, 0.79), vertex(b, -0.79)])
    for y in (-0.68, -0.26, 0.26, 0.68):
        mesh.face(
            RUBBER,
            [
                vertex(-pi / 2, y - 0.05),
                vertex(pi / 2, y - 0.05),
                vertex(pi / 2, y + 0.05),
                vertex(-pi / 2, y + 0.05),
            ],
        )
    for j in range(-5, 5):
        a = (j + phase / 12) * pi / 10
        for s in (-1, 1):
            mesh.face(
                0x202526,
                [
                    vertex(a, 0.32 * s),
                    vertex(a + 0.06, 0.84 * s),
                    vertex(a + 0.118, 0.84 * s),
                    vertex(a + 0.048, 0.32 * s),
                ],
            )
    return mesh.finish()


def _yaw(a):
    return np.array([[cos(a), sin(a)], [-sin(a), cos(a)], [0, 0]], dtype=np.float32)


# Highlight stops along a wing from its sharp trailing edge to the rolled lip.
# The first rear foil is polished aluminium, with only the tips in team paint.
_ALLOY = (0x354541, 0x889D9D, 0xC2CEC3, 0xE1E7D8, 0xFFFBDE, 0xB8CAC8, 0x677677)
_WING_PAINT = {
    0: (0x062329, 0x064238, 0x0D6459, 0x217D70, 0x72B9A2, 0x288674, 0x05463C),
    1: (0x29142D, 0x532662, 0x703784, 0x9A54B0, 0xD39EE7, 0x9555AE, 0x472452),
    2: (0x482208, 0xB14706, 0xE46906, 0xFD9218, 0xFFDE83, 0xF99213, 0xA04B09),
    3: (0x101619, 0x2A3440, 0x485866, 0x758492, 0xCFD9DB, 0x687D85, 0x202E34),
    4: (0x471319, 0xA41915, 0xDE2514, 0xF7451D, 0xFFA36C, 0xF64D22, 0xA61614),
    5: (0x05112C, 0x123781, 0x1D5499, 0x387CCC, 0x8BB9F4, 0x376FB2, 0x152F68),
}

# Reference points shared by the installed mesh and the detached pit props.
FRONT_WING_CENTRE = 2.11
REAR_WING_CENTRE = -1.64


def _wing_paint(number, paint):
    livery = paint if number < 9 or isinstance(paint, tuple) else 4 if number < 11 else 5
    return livery, GOLD if number in (8, 9) else CREAM


def _damage_level(amount):
    # Bin visible bends for the sprite cache. Only a completely lost wing
    # uses the last level, even if the part is almost broken.
    return 9 if amount >= 1 else ceil(8 * max(0, amount))


def _blade(mesh, paint, stripe, angle, inner, outer, height, *, alloy=False, sponsor=""):
    """One half-span. Inner and outer give span station, leading x and chord.

    Tilt about the quarter-chord, lowering the leading edge as incidence rises.
    This also changes the chord visible to the overhead camera.
    """
    incidence = (0.08, 0.20, 0.34)[angle - 1]
    c, s = cos(incidence), sin(incidence)

    def point(v, u, h=0):
        y, lead, chord = (a + (b - a) * v for a, b in zip(inner, outer))
        x = lead - chord * (0.25 + (0.75 - u) * c)
        return x, y, height + chord * ((0.75 - u) * s + h)

    def skin(col, u1, u2, v1=0, v2=1, h=0):
        mesh.face(
            col,
            [point(v1, u1, h), point(v2, u1, h), point(v2, u2, h), point(v1, u2, h)],
        )

    mesh.shadows.append(
        np.asarray([point(0, 0), point(0, 1), point(1, 1), point(1, 0)], dtype=np.float32)
    )
    skin(INK, -0.025, 1.025)
    # As the foil is trimmed, the chordwise specular highlight moves.
    glint = 0.82 - 0.05 * angle
    stops = [0.015, 0.085, 0.24, glint - 0.13, glint - 0.035, glint + 0.028, 0.94, 0.985]
    for i, (a, b) in enumerate(itertools.pairwise(stops)):
        skin((_ALLOY if alloy else paint)[i], a, b)
        if alloy:
            skin(paint[i], a, b, 0.78, 1)
    # Team flash, a fine keyline and a dark return fold at the very tip.
    skin(stripe, 0.01, 0.985, 0.76, 0.81)
    skin(INK, -0.02, 1.02, 0.975, 1.015)
    if mesh.fine:
        if alloy:
            # The aluminium prototype catches a streak of sky across the bow.
            for v, width in ((0.32, 0.085), (0.44, 0.023)):
                mesh.face(
                    0xF3F1D9,
                    [
                        point(v, 0.23),
                        point(v + width, 0.23),
                        point(v + width + 0.155, glint),
                        point(v + 0.155, glint),
                    ],
                )
        skin(GOLD, 0.01, 0.985, 0.724, 0.738)
        skin(NICKEL, 0.025, 0.965, 0.966, 0.978, 0.022)
        skin(CREAM, 0.952, 0.97, 0.01, 0.965)
        for v in (0.085, 0.94):
            for u in (0.16, 0.855):
                x, y, z = point(v, u)
                mesh.oval(INK, x, y, z, 0.012, n=8)
                mesh.oval(CREAM, x, y, z, 0.007, n=8)
    if sponsor:
        side = 1 if outer[0] > 0 else -1
        _transfer(mesh, sponsor, lambda u, v: point(*insignia.foil(side, u, v), 0.016), limit=10)


@lru_cache(maxsize=72)
def _foils(fine, livery, stripe, stage, front, rear, sponsor="", damage=0):
    """High braced struts and nose tabs give way to a low, wide-chord package."""
    mesh = _Mesh(fine)
    mesh.shadows = []
    paint = ([_reflect(livery, v) for v in (.62, .86, 1.16, 1.41, 1.21, .91, .67)]
             if isinstance(livery, tuple) else _WING_PAINT[livery])
    low = stage >= 3
    if rear:
        z = 0.69 if low else 1.33
        for sign in (-1, 1):
            root = (-1.18, 0.128 * sign, 0.43)
            foot = (-1.05, 0.536 * sign, 0.34)
            tip = (-1.66, 0.272 * sign, z) if low else (-1.56, 0.477 * sign, z)
            # The tall version triangulates to the suspension uprights. The low
            # assembly picks up directly from the rear of the gearbox instead.
            if not low:
                mesh.rod(foot, tip, 0.027)
                mesh.rod((-1.27, 0.12 * sign, 0.44), tip, 0.013, STEEL)
                mesh.oval(GOLD, *foot, 0.031)
            else:
                mesh.rod((-1.45, 0.113 * sign, 0.365), tip, 0.036, STEEL)
            mesh.rod(root, tip, 0.027, NICKEL)
            mesh.oval(INK, *root, 0.04)
            mesh.oval(NICKEL, *root, 0.023)
            mesh.oval(INK, *root, 0.011)
        for sign in (-1, 1):
            root = (0, -1.45, 0.46) if low else (0, -1.415, 0.405)
            end = (0.765 * sign, -1.49, 0.42) if low else (0.975 * sign, -1.415, 0.405)
            _blade(mesh, paint, stripe, rear, root, end, z, alloy=stage == 1, sponsor=sponsor)
            if fine:
                # Rivet pairs where the support brackets meet the main spar.
                for x in (-0.063, 0.063):
                    mesh.oval(INK, tip[0] + x, tip[1], z, 0.014, n=8)
                    mesh.oval(NICKEL, tip[0] + x, tip[1], z, 0.008, n=8)
            if low:
                # Vertical end plate, viewed almost edge-on from above.
                y = 0.772 * sign
                mesh.panel(INK, -1.945, -1.437, y - 0.025, y + 0.025, z + 0.065)
                mesh.panel(NICKEL, -1.926, -1.46, y - 0.01, y + 0.01, z + 0.072)
    if front:
        for sign in (-1, 1):
            root = (0.248 * sign, 2.278, 0.397)
            end = (0.876 * sign, 2.19, 0.34) if low else (0.804 * sign, 2.115, 0.252)
            _blade(mesh, paint, stripe, front, root, end, 0.265)
            mesh.rod((1.90, 0.26 * sign, 0.33), (2.238, 0.248 * sign, 0.34), 0.022, STEEL)
            if fine:
                a, b = (1.83, 0.22 * sign, 0.41), (2.02, 0.49 * sign, 0.30)
                mesh.rod(a, b, 0.014, NICKEL)
                for joint in (a, b):
                    mesh.oval(INK, *joint, 0.022)
                    mesh.oval(NICKEL, *joint, 0.014)
    mesh.finish()
    if damage:
        def bend(points):
            span = points[:, 1]
            twist = np.maximum(0, np.abs(span) - 0.24) * (damage / 8)
            twist *= np.where(span > 0, 1, 0.26)
            points[:, 0] -= twist * 0.67
            points[:, 1] *= 1 - 0.23 * twist
            points[:, 2] -= twist * 0.4

        bend(mesh.vertices)
        for contour in mesh.shadows:
            bend(contour)
    return mesh


def draw_wing_assembly(target, center, ppm, number, wing, front, *, angle=0, lift=0,
                       damage=0, pigment=None, sponsors=()):
    """Draw an isolated assembly at its own centre, including the mounting hardware."""
    front_trim, rear_trim = (wing.front, 0) if front else (0, wing.rear)
    if damage >= 1 or not (front_trim or rear_trim):
        return
    paint = _car_paint(number, pigment)
    livery, stripe = _wing_paint(number, paint)
    mesh = _foils(
        ppm >= 55, livery, stripe, wing.stage, front_trim, rear_trim,
        "" if front else insignia.panels(sponsors)[2], _damage_level(damage),
    )
    axes = _yaw(angle) * ppm
    # Raising the assembly exposes the support hardware in the overhead view.
    axes[2] = np.array((-0.075, -0.055), dtype=np.float32) * ppm * lift
    pivot = FRONT_WING_CENTRE if front else REAR_WING_CENTRE
    origin = np.asarray(center, dtype=np.float32) - pivot * axes[0]
    if front:
        # The mounting bridge is hidden in the nose when the assembly is fitted.
        for colour, span, width in ((INK, 0.28, 0.054), (NICKEL, 0.25, 0.025)):
            ends = np.array(((2.21, -span, 0.33), (2.21, span, 0.33))) @ axes + origin
            pg.draw.line(target, 0xFF000000 | colour, *ends.tolist(), max(1, round(width * ppm)))
    mesh.draw(target, axes, origin)


def _ground_shadow(target, body, origin, wheels, ppm, foils):
    """Project the main volumes in the sunlight and soften on a coarse grid."""
    # Grounded volumes are enough to show scale. Tiny details project into
    # the same area, so there is no need for a second pass of the entire car.
    size = target.get_width()
    # At driving scale the enlargement filter already softens the edges.
    # Only the large garage drawings need a separate blur pass.
    coarse = min(208, max(12, size // 4))
    shadow = pg.Surface((coarse, coarse), pg.SRCALPHA, 32)
    offset = np.array([0.16, 0.21], dtype=np.float32) * ppm

    def project(contour, axes, location):
        light = axes.copy()
        light[2] += offset
        pts = ((contour @ light + location) * (coarse / size)).astype(int).tolist()
        pg.draw.polygon(shadow, (4, 5, 6, 102), pts)

    side = [
        (2.4, 0.14, 0.37),
        (2.15, 0.255, 0.43),
        (0.38, 0.381, 0.55),
        (-0.26, 0.36, 0.52),
        (-0.69, 0.43, 0.36),
        (-1.68, 0.4, 0.34),
        (-1.68, 0.241, 0.34),
        (-1.54, 0.14, 0.31),
    ]
    shell = side + [(x, -y, z) for x, y, z in reversed(side)]
    project(np.array(shell, dtype=np.float32), body, origin)
    for foil in foils:
        for contour in foil.shadows:
            project(contour, body, origin)
    for i, (_, axes, position) in enumerate(wheels):
        radius, half = (0.302, 0.111) if i < 2 else (0.338, 0.161)
        contour = [
            (radius * x, half * y, radius)
            for x, y in [
                (1, 0.8),
                (0.88, 1),
                (-0.88, 1),
                (-1, 0.8),
                (-1, -0.8),
                (-0.88, -1),
                (0.88, -1),
                (1, -0.8),
            ]
        ]
        project(np.array(contour, dtype=np.float32), axes, position)
        a = (position + offset * 0.3) * (coarse / size)
        b = a + body[1] * (0.46 if i % 2 == 0 else -0.46) * (coarse / size)
        pg.draw.line(shadow, (4, 5, 6, 76), a.tolist(), b.tolist(), max(1, coarse // 54))
    if coarse >= 140:
        shadow = pg.transform.box_blur(shadow, 1)
    pg.transform.smoothscale(shadow, target.get_size(), target)


@lru_cache(maxsize=12)
def _render(
    ppm, angle, steering, roll, pitch, wheel_phase, number, paint, stage, front, rear, sponsors,
    head=None, missing=None, wing_damage=(0, 0),
):
    fine = ppm >= 55
    aa = 2 if fine else (3 if ppm < 35 else 2)
    half = int(2.64 * ppm + 1)
    size = half * 2
    buf = pg.Surface((size * aa, size * aa), pg.SRCALPHA, 32)
    pivot = np.full(2, half * aa + 0.5, dtype=np.float32)
    yaw = _yaw(angle) * (ppm * aa)
    sr, cr, sp, cp = sin(roll), cos(roll), sin(pitch), cos(pitch)
    attitude = np.array(
        [[cp, 0, sp], [-sr * sp, cr, sr * cp], [-cr * sp, -sr, cr * cp]], dtype=np.float32
    )
    body = attitude @ yaw
    origin = pivot - 0.32 * body[2]
    wheels = []
    for i, (x, _) in enumerate(_AXLES):
        steerable = i == 0
        axis = _yaw(angle + (steering if steerable else 0)) * (ppm * aa)
        wheel = _wheel(steerable, fine, int((wheel_phase * 120 / pi) % 12))
        for j, y in enumerate((-_HALF_TRACK, _HALF_TRACK)):
            if missing != CORNERS[2 * i + j]:
                wheels.append((wheel, axis, pivot + yaw[0] * x + yaw[1] * y))
    nose, flank, tail = sponsors
    car = _model(fine, number, paint, (nose, flank, "" if rear else tail))
    foils = ()
    if front or rear:
        livery, stripe = _wing_paint(number, paint)
        if any(wing_damage):
            foils = tuple(
                _foils(fine, livery, stripe, stage, f, r, tail if r else "", damage)
                for f, r, damage in ((0, rear, wing_damage[1]), (front, 0, wing_damage[0]))
                if f or r
            )
        else:
            foils = (_foils(fine, livery, stripe, stage, front, rear, tail if rear else ""),)
    _ground_shadow(buf, body, origin, wheels, aa * ppm, foils)
    car.draw(buf, body, origin)
    helmet = _helmet(fine, number)
    if head is None:
        helmet.draw(buf, body, origin)
    else:
        axes = head_rotation(head)[:3, :3].T @ body
        helmet.draw(buf, axes, origin + _NECK @ (body - axes) + head.heave * body[2])
    for wheel, axes, location in wheels:
        wheel.draw(buf, axes, location)
    for foil in foils:
        foil.draw(buf, body, origin)
    return pg.transform.smoothscale(buf, (size, size))


def classic_disc_glow(car):
    """Sample the four 1989 discs, using the race brake model when fitted."""
    if getattr(car.wing, "year", None) == 1989 or is_1989(car.engine_spec):
        brakes = car.brakes if car.brakes is not None else car.disc_heat
        if brakes is not None:
            return brakes.glow
    return None


def draw_loose_wheels(target, cam, cars, elapsed):
    bounds = target.get_rect().inflate(2 * cam.ppm, 2 * cam.ppm)
    for car in cars:
        loss = getattr(car, "wheel_loss", None)
        if not wheel_loss.active(loss, elapsed):
            continue
        age = wheel_loss.motion_age(loss, elapsed)
        xy = wheel_loss.position(loss, age)
        point = cam.screen(xy)
        if not bounds.collidepoint(point):
            continue
        front = loss.corner[0] == "F"
        radius = 0.306 if front else 0.344
        phase = loss.spin + hypot(xy[0] - loss.x, xy[1] - loss.y) / radius
        direction = atan2(loss.vy, loss.vx)
        axes = _yaw(direction + cam.angle) * cam.ppm
        rise = wheel_loss.height(loss, age) * cam.ppm
        pg.draw.circle(target, (34, 35, 34), point, max(1, round(radius * cam.ppm * 0.56)))
        _wheel(front, cam.ppm >= 55, int((phase * 120 / pi) % 12)).draw(
            target, axes, point - pg.Vector2(0, 0.38 * rise),
        )


def _draw_marshal(target, cam, bounds, pose, carrying=False, jacket=(237, 156, 50)):
    xy = cam.screen((pose.x, pose.y))
    if not bounds.collidepoint(xy):
        return
    ppm = cam.ppm
    angle = pose.heading + cam.angle
    front = pg.Vector2(cos(angle), sin(angle)) * ppm
    side = front.rotate(90)
    stride = 0.26 * sin(pose.distance * 8) if pose.walking else 0.0
    width = max(1, round(ppm * 0.13))
    for sign in (-1, 1):
        foot = xy + sign * (side * 0.13 + front * stride) - front * 0.60 * pose.fallen
        pg.draw.line(target, (28, 37, 42), xy, foot, width)
    torso = xy + 0.22 * front * pose.fallen
    pg.draw.line(target, jacket, torso - side * 0.23, torso + side * 0.23, width + 1)
    pg.draw.circle(target, (244, 224, 166), xy + front * (0.11 + 0.43 * pose.fallen), max(1, round(ppm * 0.105)))
    if carrying:
        rim = xy + front * 0.42
        pg.draw.circle(target, (20, 26, 29), rim, max(2, round(ppm * 0.26)))
        pg.draw.circle(target, (128, 132, 114), rim, max(1, round(ppm * 0.10)))


def _draw_medics(target, cam, bounds, aid):
    dx, dy = cos(aid.heading), sin(aid.heading)
    if aid.carrying:
        centre = cam.screen((aid.x, aid.y))
        front = pg.Vector2(cos(aid.heading + cam.angle), sin(aid.heading + cam.angle)) * cam.ppm
        side = front.rotate(90) * 0.31
        pg.draw.polygon(target, (221, 225, 215), [
            centre - front - side, centre + front - side, centre + front + side, centre - front + side,
        ])
        pg.draw.line(target, (191, 109, 37), centre - front * 0.62, centre + front * 0.63,
                     max(2, round(cam.ppm * 0.32)))
    for sign in (-1, 1):
        lateral = 0.68 * aid.assess
        x = aid.x + sign * (1.34 * dx - lateral * dy)
        y = aid.y + sign * (1.34 * dy + lateral * dx)
        pose = npc_contact.NpcPose(x, y, aid.z, aid.heading, aid.distance, aid.walking, 0)
        _draw_marshal(target, cam, bounds, pose, jacket=(224, 233, 224))


def draw_wheel_pickups(target, cam, jobs, elapsed, hits=()):
    """Read the marshal's same pickup and return path in the software view."""
    bounds = target.get_rect().inflate(2 * cam.ppm, 2 * cam.ppm)
    struck = {hit.key: hit for hit in hits if hit.elapsed <= elapsed < hit.end}
    for job in jobs:
        if not job.started <= elapsed < job.end:
            continue
        if npc_contact.pickup_key(job) not in struck:
            pose = job.pose(elapsed)
            picker = npc_contact.NpcPose(pose.x, pose.y, pose.z, pose.heading, pose.distance, pose.walking, 0)
            _draw_marshal(target, cam, bounds, picker, carrying=job.carrying(elapsed))
        if npc_contact.pickup_key(job, True) not in struck:
            x, y = npc_contact.lookout_xy(job, cam.track.adelaide)
            heading = atan2(job.path[1][1] - y, job.path[1][0] - x)
            lookout = npc_contact.NpcPose(x, y, job.path[0][2], heading, 0, False, 0)
            _draw_marshal(target, cam, bounds, lookout)
    for hit in struck.values():
        aid = MarshalAid(hit) if hit.treatment else None
        pose = aid.pose(elapsed) if aid and aid.active(elapsed) else None
        if pose is None or not pose.carrying:
            _draw_marshal(target, cam, bounds, hit.pose(elapsed))
        if pose is not None:
            _draw_medics(target, cam, bounds, pose)


def draw_disc_glow(
    target, center, ppm, angle, glow, steering=0.0, *, axles=_AXLES, half_track=_HALF_TRACK
):
    """Project the exposed inboard disc edges over the cached Classic car."""
    if glow is None or ppm < 8 or not any(glow):
        return
    center = pg.Vector2(center)
    thickness = max(1, round(0.042 * ppm))
    for axle, (x, half_width) in enumerate(axles):
        wheel_angle = angle + (steering if axle == 0 else 0.0)
        along = pg.Vector2(0.13, 0).rotate_rad(wheel_angle) * ppm
        for side, sign in enumerate((-1, 1)):
            heat = glow[2 * axle + side]
            if heat <= 0.0:
                continue
            wheel = center + pg.Vector2(x, sign * half_track).rotate_rad(angle) * ppm
            inside = pg.Vector2(0, -sign * (half_width + 0.01)).rotate_rad(wheel_angle) * ppm
            edge = wheel + inside
            color = (round(71 + 184 * heat), round(25 + 111 * heat**2), round(23 + 36 * heat**2))
            pg.draw.line(target, color, edge - along, edge + along, thickness)


def _car_paint(number, pigment):
    if pigment is None and current().paints:
        pigment = current().colour(number - 7)
    return tuple(pigment) if pigment is not None else current().paint if number in (7, 8) else 0


def draw_car(
    target,
    center,
    ppm,
    angle,
    steering=0.0,
    roll=0.0,
    pitch=0.0,
    wheel_phase=0.0,
    *,
    rival=False,
    number=None,
    wing=None,
    brake_glow=None,
    pigment=None,
    sponsors=(),
    head: HeadPose | None = None,
    missing=None,
    wing_damage=(0, 0),
):
    """Draw around the car's centre of mass. Angles are clockwise radians.

    Projecting positive pitch raises the nose; positive roll dips the left
    side. The shadow colours use premultiplied alpha so smooth edges merge
    cleanly with the road and the light backgrounds of the technical drawings.
    Pick a GP entry by number (7-12). The solo and duel defaults remain the
    green number 7 and, with rival=True, the red number 9. A wing override
    lets the design office preview a proposal without changing the grid.
    Sponsor names occupy the nose, both side panels and the tail, in order.
    A live head pose rotates the helmet relative to the sprung body.
    Wing damage gives the front and rear damage fractions, with one for a lost assembly.
    """
    if number is None:
        number = 9 if rival else 7
    if number not in _HELMETS:
        raise ValueError("DF-01 car number must be one of 7, 8, 9, 10, 11, 12")
    paint = _car_paint(number, pigment)
    if wing is None:
        wing = current().wings[number - 7]
    if missing:
        roll += 0.11 if missing[1] == "L" else -0.11
        pitch += -0.06 if missing[0] == "F" else 0.06
    front_damage, rear_damage = map(_damage_level, wing_damage)
    image = _render(
        float(ppm),
        angle,
        steering,
        roll,
        pitch,
        wheel_phase,
        number,
        paint,
        wing.stage,
        wing.front if front_damage < 9 else 0,
        wing.rear if rear_damage < 9 else 0,
        insignia.panels(sponsors),
        head if head is not None and any(head) else None,
        missing,
        (front_damage if wing.front and front_damage < 9 else 0,
         rear_damage if wing.rear and rear_damage < 9 else 0),
    )
    rect = image.get_rect(center=(round(center[0]), round(center[1])))
    dirty = target.blit(image, rect, special_flags=pg.BLEND_PREMULTIPLIED)
    draw_disc_glow(target, rect.center, ppm, angle, brake_glow, steering)
    return dirty
