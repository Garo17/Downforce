"""Recorded classifications for testing the campaign ledger without rerunning a race."""

from pathlib import Path

from downforce.career import Career
from downforce.paddock.series import Meeting
from tests.test_championship import race

ASSETS = Path(__file__).resolve().parents[1] / "circuits"


def heat(c, cup, order=(0, 1, 2, 3, 4, 5)):
    meet = Meeting(cup.year, cup.venue(c.season.calendar), [d.name for d in cup.active],
                   [t.name for t in cup.clubs], list(order),
                   [50.0 + order.index(i) for i in range(6)],
                   [[9, 6, 4, 3, 2, 1][order.index(i)] for i in range(6)],
                   [1] * 6, 6600, cup.race_seed, 0)
    cup.bank(meet, c, c.world.config)
    return meet


def campaign(home=None, seed=23198, *, origin=0, base=0, ironman=False, sign=True, register=True):
    c = Career(seed, "Team Eclipse", origin=origin, laps=1)
    c.start_campaign(home, base=base, ironman=ironman)
    cup = c.world.past
    while not cup.done:
        heat(c, cup)
    cup.legacy(c, c.world.config)
    c.world.founded = True
    c.world.open_season(c)
    c._bind()
    if sign:
        drivers = c.world.invitation.candidates(c)
        for i, d in enumerate(drivers[:2]):
            c.sign(i, d.id, max(30, d.ask), 0, 1)
        if register:
            c.register()
    return c


def result(c, order=(5, 3, 0, 2, 1, 4), retired=(), prepare=None):
    s = c.season
    while c.world.due(c):
        heat(c, c.world.academy)
    gp, q = race(s, order, retired)
    gp.track.path = Path(s.calendar[len(s.records)] + ".png")
    if prepare:
        prepare(gp)
    return c.record(gp, q)
