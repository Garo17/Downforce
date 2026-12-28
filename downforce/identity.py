"""Race programme and paint choices for the screen currently being drawn.

A past season, the current roster and standalone racing can be opened in
succession. Keep their artwork and captions separate even inside a nested
screen change. Race simulation always takes explicit entrants.
"""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

from .aerodynamics import Wing
from .grand_prix import FIELD, TEAMS, Entry

PAINTS = (
    ("Racing green", (15, 84, 76)),
    ("Royal plum", (93, 48, 112)),
    ("Burnt orange", (157, 77, 12)),
    ("Graphite", (54, 65, 73)),
)
_TINTS = ((216, 229, 204), (233, 218, 230), (244, 221, 187), (222, 224, 221))
_DARK = ((22, 72, 65), (59, 35, 74), (94, 49, 14), (38, 50, 58))
_LIGHT = ((130, 234, 184), (232, 188, 252), (255, 207, 135), (197, 223, 244))
_BARE = (Wing(),) * len(FIELD)


@dataclass(frozen=True)
class Identity:
    year: int = 1967
    teams: tuple[str, ...] = TEAMS
    field: tuple[Entry, ...] = FIELD
    paint: int = 0
    wings: tuple[Wing, ...] = _BARE
    paints: tuple = ()
    owners: tuple = ()

    @property
    def colours(self):
        return self.paints or (PAINTS[self.paint][1], (175, 54, 29), (33, 79, 148))

    def owner(self, i):
        return self.owners[i] if self.owners else i // 2

    def colour(self, i):
        return self.colours[self.owner(i)]

    @property
    def tint(self):
        return _TINTS[self.paint]

    @property
    def tower(self):
        return _DARK[self.paint], _LIGHT[self.paint]


_default = Identity()
_active = ContextVar("gp1_programme", default=_default)


def current() -> Identity:
    return _active.get()


@contextmanager
def identity(year=1967, teams=TEAMS, field=FIELD, paint=0, wings=None, *, paints=(), owners=()):
    """Use this particular season's participants, then restore the enclosing view."""
    if type(paint) is not int or paint not in range(len(PAINTS)):
        raise ValueError("Unknown livery.")
    wings = _BARE if wings is None else tuple(wings)
    if len(wings) != len(FIELD) or not all(isinstance(w, Wing) for w in wings):
        raise ValueError("Supply one wing setup per car.")
    view = Identity(year, tuple(teams), tuple(field), paint, wings, tuple(map(tuple, paints)), tuple(owners))
    token = _active.set(view)
    try:
        yield view
    finally:
        _active.reset(token)
