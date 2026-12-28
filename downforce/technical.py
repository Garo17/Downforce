"""Constructor leadership, recruitment and signed development briefs.

Costs are in thousands of pounds. All ratings and fees are game calibrations.
The staff live with the team, but the performance lives with the delivered car.
"""
from dataclasses import asdict, dataclass, replace
from random import Random

from .brakes import development

TITLES = {"director": "Technical director", "designer": "Chief designer"}
SKILLS = {
    "director": ("Planning", "Budgeting", "Integration", "Leadership"),
    "designer": ("Engine", "Chassis", "Reliability", "Aerodynamics"),
}
PARTS = ("engine", "chassis", "reliability")
METHODS = {"standard": "Standard", "fast": "Fast track", "twin": "Twin step"}
HOUSE = {
    "director": ("Clive Foster", "Anita Kramer", "Carlo Conti", "Peter Holt", "Laurent Gilles", "Stefan Kurz"),
    "designer": ("Isabel Lloyd", "Henri Borel", "Aldo Bardi", "David Rees", "Jan Vos", "Greta Adler"),
}
CANDIDATES = {
    "director": (
        "Sandro Mori", "Sylvia Watts", "Bert Keane", "Bruno Graf", "Morgan Nash", "David Turner",
        "Tessa Wells", "Rene Marchal", "Ruth Stein", "Luciano Riva", "Martin Sloan", "Willem Krol",
    ),
    "designer": (
        "Otto Berg", "Lucie Vidal", "Duncan Carr", "Giorgio Serra", "Jo Carter", "Elsa Conti",
        "Frans Bosch", "Marcus Hill", "Yves Lacroix", "Rita Bruno", "Claus Meyer", "Anna Reid",
    ),
}


def _valid(ok):
    if not ok:
        raise ValueError("Invalid technical office.")


def _number(n, limit=100):
    return type(n) is int and 0 <= n <= limit


@dataclass(frozen=True)
class Specialist:
    name: str
    role: str
    ratings: tuple[int, int, int, int]
    experience: int
    projects: int = 0

    def complete(self):
        return replace(self, projects=self.projects + 1, experience=min(100, self.experience + 1))

    @classmethod
    def read(cls, raw, role):
        _valid(type(raw) is dict and raw.keys() == cls.__dataclass_fields__.keys())
        p = cls(**raw)
        _valid(p.role == role and p.name in HOUSE[role] + CANDIDATES[role])
        _valid(type(p.ratings) in (list, tuple) and len(p.ratings) == 4 and all(map(_number, p.ratings)))
        _valid(_number(p.experience) and _number(p.projects, 5000))
        return replace(p, ratings=tuple(p.ratings))


@dataclass(frozen=True)
class Candidate:
    person: Specialist
    fee: int


@dataclass(frozen=True)
class Office:
    director: Specialist
    designer: Specialist
    cohesion: int = 62

    def record(self):
        return asdict(self)

    @classmethod
    def read(cls, raw):
        _valid(type(raw) is dict and raw.keys() == cls.__dataclass_fields__.keys())
        _valid(_number(raw["cohesion"]))
        return cls(Specialist.read(raw["director"], "director"),
                   Specialist.read(raw["designer"], "designer"), raw["cohesion"])

    def hire(self, person):
        return replace(self, **{person.role: person}, cohesion=max(0, self.cohesion - 12))

    def complete(self):
        teamwork = min(100, self.cohesion + 2 + self.director.ratings[3] // 20)
        return Office(self.director.complete(), self.designer.complete(), teamwork)

    @property
    def planning(self):
        plan, budget, _, _ = self.director.ratings
        return round(0.48 * plan + 0.25 * budget + 0.15 * self.director.experience + 0.12 * self.cohesion)

    def design_skill(self, index):
        return round(0.55 * self.designer.ratings[index] + 0.18 * self.director.ratings[2]
                     + 0.12 * self.designer.experience + 0.15 * self.cohesion)

    @property
    def aero_bonus(self):
        return max(0, min(6, (self.design_skill(3) - 30) // 10))

    def priority(self, design, rng):
        """Balance an underdeveloped department against the designer's strengths."""
        options = [part for part in PARTS if getattr(design, part) < 8]
        if not options:
            return None

        def merit(part):
            return self.design_skill(PARTS.index(part)) - 10 * getattr(design, part) + rng.random() * 14

        return max(options, key=merit)


def offices(seed):
    rng = Random(seed ^ 0xD447)
    staff = {}
    for role in TITLES:
        people = []
        for name in rng.sample(HOUSE[role], 3):
            ratings = tuple(rng.randint(43, 70) for _ in range(4))
            people.append(Specialist(name, role, ratings, rng.randint(24, 49)))
        staff[role] = people
    return [Office(staff["director"][i], staff["designer"][i]) for i in range(3)]


def read_grid(raw):
    _valid(type(raw) is list and len(raw) == 3)
    grid = [Office.read(item) for item in raw]
    for role in TITLES:
        _valid(len({getattr(o, role).name for o in grid}) == 3)
    return grid


def market(seed, year, office, role):
    """Staff retain the same ratings across winters and when the list is refreshed."""
    _valid(role in TITLES)
    pool = CANDIDATES[role]
    index = 1 if role == "director" else 2
    rng = Random(seed ^ (year * 7919) ^ index)
    incumbent = getattr(office, role)
    offers = []
    for speciality in range(4):
        names = [name for name in pool[speciality::4] if name != incumbent.name]
        name = rng.choice(names)
        profile = Random(seed ^ (index * 19391) ^ (pool.index(name) * 513))
        ratings = [profile.randint(46, 75) for _ in range(4)]
        ratings[speciality] = profile.randint(85, 96)
        person = Specialist(name, role, tuple(ratings), profile.randint(46, 82))
        fee = 20 + (sum(ratings) + person.experience - 260) // 5
        offers.append(Candidate(person, fee))
    return offers


@dataclass(frozen=True)
class Quote:
    part: str
    method: str
    levels: int
    rounds: int
    cost: int
    difference: int
    conversion: int


def quote(office, design, year, part, method, winter):
    """Price one order for both cars, including any intervening brake conversion."""
    _valid(part in PARTS and method in METHODS)
    index = PARTS.index(part)
    level = getattr(design, part)
    count = 2 if method == "twin" else 1
    base = (48, 44, 36)[index] + 6 * level
    conversion = 0
    if part == "reliability":
        conversion = sum(development(year, k)[1] for k in range(level, min(8, level + count)))
    difference = 0
    if method == "fast":
        difference = 5 + round((100 - office.planning) * 0.30)
    elif method == "twin":
        efficiency = 0.75 * office.design_skill(index) + 0.25 * office.director.ratings[1]
        difference = -round((base + 6) * (0.08 + efficiency * 0.0038))
        base += base + 6
    rounds = 0 if winter else 1 if method == "fast" else 2
    return Quote(part, method, count, rounds, base + conversion + difference, difference, conversion)
