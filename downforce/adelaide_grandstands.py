"""Temporary seating for the November 1995 Adelaide GP.

The programme shows groups of seats, not the dimensions of individual
structures. Split long runs into level decks, each with its own footing.
The same plan drives the 3D buildings, classic map and crowd microphones.
"""

import math
from dataclasses import dataclass
from itertools import pairwise

from .adelaide import cross_sections

FRONT = 4.80
TREAD = 0.96
STAIR_RUN = 2.70
GALLERY_GREEN = 0x208750
GALLERY_GOLD = 0xE5AE28
_GREEN_FIRST = {"Pit AA-B", "Pit E-F", "Pit J-K", "Pit N-P"}
PETUNIA = (0xCF3F79, 0xEA72A3, 0xE44887, 0xEEF0DB)
PLANTER_FRONT = FRONT + 0.33
CLUB_GREEN = 0x106052
CLUB_BLUE = 0x1B4176


@dataclass(frozen=True, slots=True)
class Bank:
    code: str
    x: float
    y: float
    vx: float
    vy: float
    width: float
    rows: int
    style: str

    @property
    def roof(self):
        return self.style in ("pit", "corporate")

    @property
    def rear(self):
        return FRONT - self.rows * TREAD

    @property
    def eave(self):
        cover = {"pit": 0.36, "corporate": 0.60}.get(self.style, 0)
        return self.rear + cover * self.rows * TREAD

    @property
    def back_eave(self):
        return self.rear - 0.28

    @property
    def bays(self):
        blocks = round(self.width / 16)
        return tuple(self.width * (i / blocks - 0.5) for i in range(blocks + 1))

    @property
    def awnings(self):
        """Two peaks over each block, with a valley above every gangway."""
        for a, b in pairwise(self.bays):
            mid = (a + b) / 2
            yield a, mid
            yield mid, b

    @property
    def trim(self):
        return CLUB_BLUE if self.code.startswith(("Chicane", "Wakefield", "Britannia")) else CLUB_GREEN


# Station on the original survey, signed distance to the right, frontage,
# number of rows, seating type. These are fixed sites, including short
# sections between the TV towers, paddock compound and access stairs.
_STRAIGHTS = (
    ("Pit entry", -248, -25, 46, 12, "gold"),
    ("Pit AA-B", -198, -25, 49, 14, "pit"),
    ("Pit C-D", -148, -25, 49, 14, "pit"),
    ("Pit E-F", -98, -25, 49, 14, "pit"),
    ("Pit G-H", -48, -25, 49, 14, "pit"),
    ("Pit J-K", 2, -25, 49, 14, "pit"),
    ("Pit L-M", 52, -25, 49, 14, "pit"),
    ("Pit N-P", 102, -25, 49, 14, "pit"),
    ("Pit Q", 152, -25, 42, 12, "gold"),
    ("Pit exit", 113, 26, 44, 8, "corporate"),
    ("Chicane A-B", 166, 25, 46, 12, "chicane"),
    ("Chicane entry", 222, -28, 26, 8, "corporate"),
    ("Chicane outside", 257, -26, 48, 8, "corporate"),
    ("Chicane inside", 263, 25, 48, 10, "corporate"),
    ("Chicane exit", 308, -26, 44, 8, "corporate"),
    ("Wakefield 2", 328, 28, 32, 10, "gold"),
    ("Wakefield east", 368, -27, 32, 8, "corporate"),
    ("Wakefield south", 416, -25, 48, 8, "corporate"),
    ("Wakefield 3", 450, 25, 48, 10, "gold"),
    ("Wakefield north", 510, 25, 48, 8, "corporate"),
    ("Wakefield west", 560, 25, 48, 8, "corporate"),
    ("East Terrace", 710, 29, 46, 8, "corporate"),
    ("Flinders", 880, 25, 48, 8, "corporate"),
    ("Pirie", 1050, 25, 48, 8, "corporate"),
    ("Bartels", 1110, 25, 46, 8, "corporate"),
    ("Banana Bend", 1200, 26, 44, 8, "corporate"),
    ("Grenfell", 1260, 26, 36, 8, "corporate"),
    ("East End", 1318, 28, 38, 8, "corporate"),
    ("Stag approach", 1384, 29, 48, 9, "corporate"),
    ("Stag exit", 1490, -26, 38, 10, "gold"),
    ("Jones A-B", 1540, -25, 48, 10, "silver"),
    ("Jones E-F", 1630, -25, 46, 10, "silver"),
    ("Jones G-H", 1680, -25, 48, 10, "silver"),
    ("Malthouse A1-A2", 1730, -25, 48, 11, "gold"),
    ("Malthouse A", 1775, -26, 36, 11, "gold"),
    ("Brewery Bend", 1840, 27, 32, 8, "corporate"),
    ("Brabham north", 1930, -25, 48, 7, "bronze"),
    ("Brabham creek", 2000, -25, 48, 7, "bronze"),
    ("Brabham college", 2100, -25, 48, 7, "bronze"),
    ("Brabham bridge", 2160, -25, 48, 7, "bronze"),
    ("Brabham south", 2265, -25, 48, 7, "bronze"),
    ("Brabham upgrade", 2316, -25, 48, 9, "upgrade"),
    ("Brabham silver A", 2478, -25, 48, 10, "silver"),
    ("Brabham silver B", 2529, -25, 48, 10, "silver"),
    ("Brabham silver C", 2580, -25, 48, 10, "silver"),
    ("Brabham gold J-K", 2630, -25, 48, 12, "gold"),
    ("Brabham gold L-M", 2680, -28, 34, 12, "gold"),
    ("Britannia inside", 2770, 23, 26, 7, "corporate"),
    ("Britannia exit", 2770, -26, 42, 8, "corporate"),
    ("Wakefield 1", 2832, 26, 44, 10, "gold"),
    ("Wakefield return", 2839, -27, 44, 8, "corporate"),
    ("Victoria Park", 3012, 25, 42, 8, "corporate"),
    ("Paddock", 3152, 19.7, 24, 6, "corporate"),
    ("Hairpin north", 3350, -25, 48, 11, "gold"),
    ("Hairpin 1", 3400, -25, 46, 12, "gold"),
)

# On the outside of the tight turns, decks follow the perimeter of the
# escape road. Their normals are independent of the racing line.
_CORNERS = (
    ("Stag", 43, 27, 79, 40, 11),
    ("Britannia approach", 1118, 594, 166, 38, 11),
    ("Roundabout", 1121, 650, 202, 44, 12),
    ("Glen Dix", 1105, 1138, 235, 42, 11),
    ("Hairpin 2", 1060, 1155, 270, 44, 12),
    ("Hairpin exit", 1010, 1145, 295, 44, 11),
)


def plan(track):
    road, normal, _ = cross_sections(track)
    banks = []
    for code, station, offset, width, rows, style in _STRAIGHTS:
        x, y = road[station] + offset * normal[station]
        vx, vy = normal[station] if offset < 0 else -normal[station]
        banks.append(Bank(code, float(x), float(y), float(vx), float(vy), width, rows, style))
    for code, x, y, bearing, width, rows in _CORNERS:
        a = math.radians(bearing)
        banks.append(Bank(code, x, y, math.cos(a), math.sin(a), width, rows, "gold"))
    return tuple(banks)


def seats_per_block(span):
    return int((span - 1.3) / 0.76)


def gallery_colour(bank, bay):
    """The lime-green and amber bands followed the main stand's sections."""
    return GALLERY_GREEN if (bay % 2 == 0) == (bank.code in _GREEN_FIRST) else GALLERY_GOLD


def seat_colour(bank, bay, row):
    if bank.style == "pit":
        return gallery_colour(bank, bay)
    if bank.style == "gold":
        return 0x256343 if row % 4 == 0 else 0xEBB831
    return {
        "silver": 0x81949C,
        "bronze": 0xAC7858,
        "corporate": 0x325E75,
        "chicane": 0x2673B2,
        "upgrade": 0x50426D,
    }[bank.style]
