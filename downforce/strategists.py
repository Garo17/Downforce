"""Race strategists and the winter recruitment shortlist."""

from dataclasses import asdict, dataclass, replace
from random import Random

RATINGS = ("tactics", "weather", "tyres", "risk", "composure", "experience", "adaptability")
HOUSE = (
    "Edith Marsh", "Hugo Renn", "Marcelle Blanc", "Lewis Orr", "Sofia Bellini", "Walter Ross",
    "Daniel Nadeau", "Marta Vogt", "Felix Costa", "Emil Moser", "Anne Roussel", "Tomas Berg",
)
FREE_AGENTS = (
    "Rita Grant", "Gabriel Sanz", "Yvonne Caron", "Jan Riedel", "Peter Dunne", "Frida Suter",
    "Ivo Varga", "Lucia Bruno", "Anders Lind", "Ana Duarte", "Eric Novak", "Aline Roche",
    "Sara Beck", "Hideo Arai", "Gordon Mills", "Mara Voss", "Gianni Perri", "Jules Perrin",
)
SPECIALTIES = (
    ("Race tactics", "tactics", "adaptability"),
    ("Weather calls", "weather", "experience"),
    ("Tyre management", "tyres", "adaptability"),
    ("Decisions under pressure", "risk", "composure"),
)


@dataclass(frozen=True)
class Strategist:
    name: str
    tactics: int
    weather: int
    tyres: int
    risk: int
    composure: int
    experience: int
    adaptability: int

    def record(self):
        return asdict(self)

    @classmethod
    def read(cls, raw):
        if type(raw) is not dict or raw.keys() != cls.__dataclass_fields__.keys():
            raise ValueError("Invalid race strategist record.")
        name = raw["name"]
        if (
            type(name) is not str
            or not 1 <= len(name) <= 32
            or name != name.strip()
            or not name.isprintable()
            or any(type(raw[key]) is not int or not 0 <= raw[key] <= 100 for key in RATINGS)
        ):
            raise ValueError("Invalid race strategist record.")
        return cls(**raw)

    def after_rounds(self, rounds):
        return replace(self, experience=min(100, self.experience + rounds))


@dataclass(frozen=True)
class Recruit:
    strategist: Strategist
    specialty: str
    fee: int


def build(seed, team=0):
    """Assign distinct house strategists to the three teams on a grid."""
    rng = Random(seed ^ 67391)
    name = HOUSE[(rng.randrange(len(HOUSE)) + team) % len(HOUSE)]
    skills = Random(seed ^ (90703 * (team + 1)))
    ratings = {key: skills.randint(44, 70) for key in RATINGS}
    ratings["experience"] = skills.randint(22, 41)
    return Strategist(name, **ratings)


def market(seed, year, incumbent):
    """One lead per specialty, with stable ratings whenever a recruit returns."""
    draw = Random(seed ^ (year * 16333))
    count = len(SPECIALTIES)
    offers = []
    for i, (specialty, primary, secondary) in enumerate(SPECIALTIES):
        recruit = draw.choice(range(i, len(FREE_AGENTS), count))
        name = FREE_AGENTS[recruit]
        if name == incumbent.name:
            continue
        skills = Random(seed ^ (21839 * (recruit + 1)))
        ratings = {key: skills.randint(42, 72) for key in RATINGS}
        ratings[primary] = skills.randint(85, 95)
        ratings[secondary] = skills.randint(72, 85)
        fee = 24 + (sum(ratings.values()) - 350) // 8
        offers.append(Recruit(Strategist(name, **ratings), specialty, fee))
    return tuple(offers)
