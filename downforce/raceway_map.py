"""Landmarks measured on the supplied Peardian overhead map, in source pixels."""

from typing import NamedTuple
from zlib import crc32

from .track import PX_PER_M


class Layout(NamedTuple):
    scale: float
    offset: tuple[float, float]

    def world(self, x, y):
        return (
            (x * self.scale + self.offset[0]) / PX_PER_M,
            (y * self.scale + self.offset[1]) / PX_PER_M,
        )


GP = Layout(0.3092309337, (-0.299, 0.136))
SOLO = Layout(0.1548940993, (-0.266, -0.432))


def layout(track):
    """Identify the two collision plans, even after a rename or grid change.

    A repainted road or wall must fall back to generic scenery. Never put
    a tunnel or grandstand on an unrelated import with a matching filename.
    """
    cells = track.cells
    if cells.shape == (742, 742) and crc32(cells.tobytes()) == 2836351630:
        return GP
    if cells.shape == (372, 372) and crc32(cells.tobytes()) == 690235722:
        return SOLO
    return None


# Measurements on the supplied overhead view, in pixels from the top left.
ITEM_ROWS = (
    ((668, 311), (688, 285), (682, 331), (712, 292), (712, 314)),
    ((1990, 911), (1993, 927), (2009, 925), (2011, 941), (2025, 940)),
    ((1630, 1541), (1646, 1528), (1657, 1545), (1670, 1533), (1689, 1547)),
)
SIGN = (2154, 1925)

# Follow the foot of the hill where it replaces the chequered perimeter.
PERIMETER = [
    (204, 73),
    (663, 73),
    (678, 144),
    (746, 166),
    (813, 161),
    (902, 186),
    (978, 246),
    (1021, 318),
    (1051, 404),
    (1030, 492),
    (967, 620),
    (969, 667),
    (990, 700),
    (1114, 757),
    (1338, 862),
    (1506, 868),
    (1551, 844),
    (1802, 505),
    (1900, 442),
    (2012, 433),
    (2114, 472),
    (2207, 590),
    (2230, 737),
    (2195, 814),
    (2222, 867),
    (2340, 738),
    (2340, 2112),
    (2137, 2318),
    (1582, 2318),
    (1382, 2109),
    (1382, 1754),
    (1483, 1641),
    (1463, 1619),
    (302, 1619),
    (56, 1373),
    (56, 1102),
    (204, 1102),
]
INFIELD = [
    (818, 412),
    (450, 536),
    (389, 598),
    (389, 1190),
    (484, 1287),
    (1573, 1287),
    (1994, 680),
]
DIVIDER = [(1720, 1108), (1898, 1334), (1898, 1969)]
SAND = [
    (1392, 1453),
    (1574, 1461),
    (1654, 1505),
    (1701, 1652),
    (1696, 1709),
    (1612, 1830),
    (1600, 1936),
    (1660, 2019),
    (1870, 2094),
    (2050, 2043),
    (2340, 2112),
    (2137, 2318),
    (1582, 2318),
    (1382, 2109),
    (1382, 1754),
    (1483, 1641),
    (1463, 1619),
]
