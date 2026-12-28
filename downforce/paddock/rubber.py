"""Season tyre contracts and the specifications delivered to the GP1 field."""

from dataclasses import dataclass
from random import Random

import pygame as pg

from .records import require

SHITYEAR = "shityear"
SLICK_WILLIES = "slick_willies"
RUBBER_JOHNNY = "rubber_johnny"
JOHNNY_TAGLINE = "Extra protection in the wet."


@dataclass(frozen=True, slots=True)
class Supply:
    name: str
    dry_grip: float
    wet_grip: float
    dry_wear: float
    wet_wear: float
    evacuation: float
    description: str


SUPPLIERS = {
    SHITYEAR: Supply("SHITYEAR", 0, 0, .91, .96, 1, "Low wear over a long dry stint."),
    SLICK_WILLIES: Supply("Slick Willies", .024, .004, 1.14, 1.09, .96, "More dry grip at the cost of wear."),
    RUBBER_JOHNNY: Supply("Rubber Johnny", .006, .018, 1.02, .82, 1.12, "Deeper grooves clear standing water."),
}
ADS_1995 = ("sonitec", "autologic", "monarch", "turfmaster", "cash", "curva", "sotto", "riviera", "toro")


@dataclass
class Rubber:
    supplier: str = SHITYEAR

    def validate(self):
        require(type(self.supplier) is str and self.supplier in SUPPLIERS, "Unknown tyre supplier.")


def active(seed, year):
    """The prospective entrant can arrive from 1976 onward or stay out of GP1."""
    rng = Random(seed ^ 0x426126)
    debut = rng.randrange(1976, 1996)
    if year >= debut and rng.randrange(4) != 0:
        return tuple(SUPPLIERS)
    return SHITYEAR, SLICK_WILLIES


def assignments(c, available):
    # Works contracts cover both cars. When Johnny enters, the incumbent
    # endurance team is the first to take the challenger on trial.
    player = c.world.rubber.supplier
    require(player in available, "Tyre supplier had yet to enter GP1.")
    endurance = RUBBER_JOHNNY if RUBBER_JOHNNY in available else SHITYEAR
    return player, SLICK_WILLIES, endurance


def specification(c):
    """Freeze the tyre contracts and trackside adverts for this weekend."""
    available = active(c.seed, c.year)
    contracts = assignments(c, available)
    owners = c.season.register.filed.owners
    return {
        "tyre_suppliers": [contracts[i] if i < 3 else available[(i - 3) % len(available)] for i in owners],
        "tyre_billboards": [*available, *(ADS_1995 if c.year == 1995 else ())],
    }


def fit(run):
    """Fit the timed run stints and pass the same supply to the GP pit lane."""
    setup = run.world_setup
    if not setup or "tyre_suppliers" not in setup:
        return
    ads = tuple(setup["tyre_billboards"])
    stints = getattr(run, "stints", None)
    for i, (car, supplier) in enumerate(zip(run.cars, setup["tyre_suppliers"], strict=True)):
        car.tyre_supplier = SUPPLIERS[supplier]
        car.tyre_billboards = ads
        if stints is not None:
            stints[i].tyre_supplier = car.tyre_supplier
            stints[i].set_water(stints[i].water, car.speed)


def editable(c):
    return not (c.season.checkpoint or c.season.records or c.season.complete)


def render(b, s, page):
    c = b.career
    available = active(c.seed, c.year)
    contracts = assignments(c, available)
    editable_now = editable(c)
    s.title("Tyre suppliers", f"GP1  /  {c.year} CONTRACTS")
    rivals = "    /    ".join(f"{c.teams[i]} on {SUPPLIERS[contracts[i]].name}" for i in (1, 2))
    s.write(rivals, 317, 250, 18, "body", width=904)
    for i, key in enumerate(available):
        offer = SUPPLIERS[key]
        x = 317 + 306 * i
        signed = key == contracts[0]
        s.metric("Contracted" if signed else "Supplier", offer.name, x, 277, 291)
        s.row("Dry grip", f"{offer.dry_grip:+.3f}", x, 386, 291)
        s.row("Dry wear", f"{offer.dry_wear:.0%} of standard", x, 420, 291)
        s.row("Wet grip", f"{offer.wet_grip:+.3f}", x, 454, 291)
        s.row("Wet wear", f"{offer.wet_wear:.0%} of standard", x, 488, 291)
        s.write(offer.description, x, 527, 16, "body", width=291)
        if key == RUBBER_JOHNNY:
            s.write(JOHNNY_TAGLINE, x, 553, 15, "body", s.theme.accent, width=291)
        s.button(f"tyre-sign-{key}", x, 576, 291, 40, "SIGNED" if signed else "SIGN FOR BOTH CARS",
                 pg.K_RETURN if len(available) == 2 and not signed else None,
                 selected=signed, locked=signed or not editable_now)
    if editable_now:
        message = "Both cars keep the same supplier from the opening weekend until winter."
    else:
        message = "Contracts reopen in winter."
    s.write(message, 317, 641, 16, "body", s.theme.accent, width=904)


def action(b, cmd, page):
    if not cmd.startswith("tyre-sign-"):
        return None
    c = b.career
    key = cmd.removeprefix("tyre-sign-")
    require(editable(c), "The tyre contract runs until winter.")
    require(key in active(c.seed, c.year), "This supplier has yet to enter GP1.")
    if key == c.world.rubber.supplier:
        return None
    c.world.rubber.supplier = key
    announcement = f"{SUPPLIERS[key].name} will supply both cars for {c.year}."
    c.journal.append(announcement)
    return announcement
