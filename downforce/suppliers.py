"""Annual two-car supply contracts. Prices are in thousands of game pounds."""

from dataclasses import dataclass, replace
from functools import lru_cache
from random import Random

from .turbo_era import rival_turbos, rules


@dataclass(frozen=True, slots=True)
class Offer:
    key: str
    name: str
    layout: str
    turbo: bool
    works: bool
    fee: int
    power: float
    wear: float
    price: int
    days: int

    def factory(self):
        # Priority manufacture and a more highly tuned specification. Factory
        # support cuts the unit price but the extra power costs some endurance.
        return replace(
            self, key=self.key + "-w", works=True, fee=self.fee + 30,
            power=round(self.power + 0.035, 3), wear=round(self.wear + 0.08, 2),
            price=self.price - 4, days=self.days - 7,
        )


# Fictional catalogue. Dates refer to the engine family's availability.
# The registered formula independently controls induction, capacity and boost.
_CATALOGUE = (
    (1967, 1999, Offer("hartwell", "Hartwell", "V8", False, False, 16, 0.985, 0.76, 12, 14)),
    (1967, 1995, Offer("bellini", "Bellini", "V12", False, False, 49, 1.055, 1.15, 21, 16)),
    (1967, 1982, Offer("adler", "Adler", "F12", False, False, 34, 1.025, 0.94, 17, 14)),
    (1967, 1969, Offer("westbrook", "Westbrook", "H16", False, False, 25, 1.040, 1.32, 18, 18)),
    (1977, 1988, Offer("durand", "Durand", "V6", True, False, 44, 1.010, 0.93, 19, 14)),
    (1982, 1988, Offer("kessler", "Kessler", "I4", True, False, 51, 1.060, 1.24, 22, 17)),
    (1989, 1999, Offer("lenoir", "Lenoir", "V10", False, False, 46, 1.045, 0.98, 20, 15)),
)


@lru_cache(maxsize=66, typed=True)
def offers(year, turbo):
    law = rules(year)
    if type(turbo) is not bool:
        raise ValueError("Choose an engine formula.")
    if (turbo and not law.allowed) or (not turbo and law.mandatory):
        return ()
    return tuple(
        deal
        for first, last, motor in _CATALOGUE
        if first <= year <= last and motor.turbo == turbo
        for deal in (motor, motor.factory())
    )


def lookup(year, key):
    for turbo in (False, True):
        for deal in offers(year, turbo):
            if deal.key == key:
                return deal
    raise ValueError("No such engine contract is available this year.")


def rivals(year, seed):
    """The first rival targets power, the other values price and durability."""
    rng = Random(seed ^ (year * 100003))
    choices = []
    for i, turbo in enumerate(rival_turbos(year)):
        budget = rng.randint(55, 85) if i == 0 else rng.randint(32, 62)
        bids = offers(year, turbo)
        # A sole pioneer in the first turbo seasons can dictate its price.
        budget = max(budget, min(bid.fee for bid in bids))
        eligible = (bid for bid in bids if bid.fee <= budget)
        wear_weight = 3 if i == 0 else 12
        best = max(
            eligible,
            key=lambda bid: 100 * bid.power - wear_weight * bid.wear + rng.uniform(-3, 3),
        )
        choices.append(best.key)
    return tuple(choices)
