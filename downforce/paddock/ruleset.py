"""Fictional UBV geography and editable championship specifications."""

import json
import math
import re
from dataclasses import dataclass
from pathlib import Path

from .records import label, load, require

DEFAULTS = Path(__file__).parents[1] / "data" / "campaign.json"
AMBITIONS = ("Independent champion", "Win with our own engine", "Junior to world champion", "Safety pioneer",
             "Stay independent", "Grand Prix victories", "Engineering firsts")
TARGETS = ("Power", "Corners", "Endurance")


@dataclass(frozen=True)
class Country:
    name: str
    capital: str
    east: int
    north: int
    industry: int
    tradition: int
    bloc: str

    def validate(self):
        require(all(label(s, 20) for s in (self.name, self.capital, self.bloc)))
        require(max(abs(self.east), abs(self.north)) <= 20000)
        require(1 <= self.industry <= 5 and 1 <= self.tradition <= 5)


@dataclass(frozen=True)
class Backer:
    name: str
    trade: str
    nation: int
    retainer: int
    condition: str

    def validate(self):
        require(label(self.name, 20) and label(self.trade, 16) and 5 <= self.retainer <= 80)
        require(self.condition in ("driver", "appearance", "entry", "supplier", "person"))


@dataclass(frozen=True)
class Device:
    name: str
    target: str
    hp: int
    kg: int
    grip: int
    wear: int

    def validate(self):
        require(label(self.name, 24) and self.target in TARGETS)
        require(all(-35 <= x <= 35 for x in (self.hp, self.kg, self.grip, self.wear)))


@dataclass(frozen=True)
class Rules:
    refuelling: str
    safety: int
    testing_limit: int
    points: list[int]
    drop: int

    def validate(self):
        require(self.refuelling in ("period", "allowed", "banned"))
        require(1 <= self.safety <= 5 and 1 <= self.testing_limit <= 20)
        require(len(self.points) == 6 and self.points == sorted(self.points, reverse=True))
        require(0 <= self.points[-1] and 1 <= self.points[0] <= 50 and 0 <= self.drop < 12)


@dataclass(frozen=True)
class Config:
    countries: list[Country]
    calendar: list[str]
    venues: dict[str, int]
    roster: list[str]
    rivals: list[str]
    liveries: list[list[int]]
    portraits: dict[str, str]
    sponsors: list[Backer]
    engines: dict[str, int]
    components: dict[str, int]
    technology: list[Device]
    rules: Rules

    def validate(self):
        require(4 <= len(self.countries) <= 24 and len({n.name for n in self.countries}) == len(self.countries))
        require(12 <= len(self.venues) <= 36 and len(set(self.calendar)) == len(self.calendar) == 12)
        require(set(self.calendar) <= self.venues.keys())
        require(all(label(k, 36) and re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9 _-]{0,35}", k) for k in self.venues))
        require(all(i in range(len(self.countries)) for i in self.venues.values()))
        require(1 <= len(self.sponsors) <= 24 and all(s.nation in range(len(self.countries)) for s in self.sponsors))
        require(len({s.name for s in self.sponsors}) == len(self.sponsors))
        require(3 <= len(self.technology) <= 48 and {d.target for d in self.technology} == set(TARGETS))
        require(len({d.name for d in self.technology}) == len(self.technology))
        require(len(self.rivals) in (0, 2) and len(set(self.rivals)) == len(self.rivals))
        require(all(re.fullmatch("[A-Za-z0-9][A-Za-z0-9 &'.,-]{1,13}", t) and label(t) for t in self.rivals))
        require(len(self.roster) in (0, 12) and all(label(s, 30) and len(s.split()) >= 2 for s in self.roster))
        require(len({n.split()[-1].upper() for n in self.roster}) == len(self.roster))
        require(len(self.liveries) in (0, 3) and all(len(row) == 3 and all(0 <= x <= 255 for x in row)
                                                     for row in self.liveries))
        require(all(label(k) and re.fullmatch(r"[A-Za-z0-9 _-]{1,48}\.png", v)
                    for k, v in self.portraits.items()))
        require(self.engines.keys() == {"works_hp", "lease_cost", "factory_cost", "customer_fee", "wear_percent"})
        require(0 <= self.engines["works_hp"] <= 40 and 65 <= self.engines["wear_percent"] <= 150)
        require(all(1 <= self.engines[k] <= 120 for k in ("lease_cost", "factory_cost", "customer_fee")))
        require(self.components.keys() == {"mass_kg", "grip_per_mille", "batch_risk"})
        require(abs(self.components["mass_kg"]) <= 100 and abs(self.components["grip_per_mille"]) <= 100)
        require(0 <= self.components["batch_risk"] <= 100)

    def distance(self, a, b):
        first, second = self.countries[a], self.countries[b]
        return round(math.hypot(first.east - second.east, first.north - second.north))

    def neighbours(self, a, b):
        return self.countries[a].bloc == self.countries[b].bloc

    def nation(self, seed, person):
        # Permanent nationality independent of the driver's team or current seat.
        return (seed * 89 + (person + 1) * 31 + person // 7) % len(self.countries)


def _unique_fields(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "Duplicate campaign data fields.")
    return result


def configure(home=None):
    """Apply a local mod once. Saves embed its complete specification."""
    data = json.loads(DEFAULTS.read_text("utf8"))
    if home is not None:
        path = Path(home) / "gp1.json"
        if path.exists():
            try:
                require(path.is_file() and path.stat().st_size < 512000)
                overrides = json.loads(path.read_text("utf-8-sig"), object_pairs_hook=_unique_fields)
                require(isinstance(overrides, dict))
                for key, value in overrides.items():
                    if key in ("rules", "engines", "components"):
                        require(isinstance(value, dict))
                        data[key].update(value)
                    else:
                        data[key] = value
                return load(Config, data)
            except (KeyError, RecursionError, TypeError, ValueError, OverflowError) as exc:
                raise ValueError("Invalid gp1.json. Check the campaign data guide.") from exc
    return load(Config, data)


def circuit_path(assets, stem, home=None):
    """Accept circuits from the game or local mod folder only."""
    require(re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9 _-]{0,35}", stem))
    for folder in ([Path(home) / "circuits", Path(assets)] if home else [Path(assets)]):
        for ext in (".png", ".json"):
            candidate = folder / (stem + ext)
            if candidate.is_file() and candidate.resolve().parent == folder.resolve():
                return candidate
    raise ValueError(f"Missing circuit {stem}. Check the campaign circuits folder.")
