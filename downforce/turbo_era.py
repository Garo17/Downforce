"""GP1 engine formulae for the championship and historic exhibitions.

The rule limits are manifold pressures. Car and mixer gauges show boost
above a reference atmosphere of 1 bar. Team adoption, lag, operating
targets, off-boost output and durability are simulation calibrations.
"""

from dataclasses import dataclass, replace
from functools import lru_cache

from .boost import TurboSpec, torque_factor
from .engine_specs import ENGINES, tune

DEBUT, BAN = 1977, 1989


@dataclass(frozen=True, slots=True)
class Formula:
    year: int
    allowed: bool
    mandatory: bool
    na_litres: float
    fuel_litres: int | None
    manifold_bar: float | None
    can_refuel: bool | None = None

    @property
    def boost_cap(self):
        return self.manifold_bar - 1.0 if self.manifold_bar is not None else None

    @property
    def refuelling(self):
        return not 1984 <= self.year <= 1993 if self.can_refuel is None else self.can_refuel

    def tank(self, turbo):
        return None if self.year == 1988 and not turbo else self.fuel_litres


@lru_cache(maxsize=33, typed=True)
def rules(year):
    if type(year) is not int or not 1967 <= year <= 1999:
        raise ValueError("Year outside GP1 calendar.")
    fuel = None
    if 1984 <= year <= 1985:
        fuel = 220
    elif year in (1986, 1987):
        fuel = 195
    elif year == 1988:
        fuel = 150
    return Formula(
        year,
        DEBUT <= year < BAN,
        year == 1986,
        3.5 if 1987 <= year <= 1994 else 3.0,
        fuel,
        {1987: 4.0, 1988: 2.5}.get(year),
    )


# Year, target gauge pressure, spool time constant, off-boost power factor,
# engine and clutch fatigue factor. First-generation hardware is fragile.
_DEVELOPMENT = {
    1977: (1.00, 1.05, 0.91, 1.80),
    1978: (1.15, 0.96, 0.92, 1.68),
    1979: (1.35, 0.74, 0.93, 1.55),
    1980: (1.50, 0.69, 0.94, 1.45),
    1981: (1.70, 0.62, 0.95, 1.34),
    1982: (1.95, 0.56, 0.96, 1.26),
    1983: (2.20, 0.52, 0.97, 1.18),
    1984: (2.45, 0.48, 0.98, 1.13),
    1985: (2.75, 0.45, 0.99, 1.09),
    1986: (3.00, 0.42, 1.03, 1.06),
    1987: (3.00, 0.38, 1.00, 1.03),
    1988: (1.50, 0.30, 1.00, 1.00),
}


def rival_turbos(year):
    """One pioneer, then a second team that switches back for the 3.5 L formula."""
    return rules(year).allowed, 1982 <= year <= 1986


@lru_cache(maxsize=128)
def _contracts(year, keys):
    # Keep the catalogue dependent on the same era rules as the grid.
    from .suppliers import lookup

    return tuple(lookup(year, key) if key is not None else None for key in keys)


@dataclass(frozen=True, slots=True)
class EraGrid:
    """One locked weekend entry, two drivers per constructor."""

    year: int
    turbo: bool
    suppliers: tuple[str | None, ...] = (None, None, None)
    refuelling: bool | None = None

    def __post_init__(self):
        if self.refuelling is not None and type(self.refuelling) is not bool:
            raise ValueError("Choose a refuelling regulation.")
        rule = self.rules
        if type(self.turbo) is not bool:
            raise ValueError("Choose an engine formula.")
        if self.turbo and not rule.allowed:
            raise ValueError("Turbos can race from 1977 to 1988.")
        if not self.turbo and rule.mandatory:
            raise ValueError("The 1986 grid runs 1.5 litre turbos only.")
        if (type(self.suppliers) is not tuple or len(self.suppliers) != 3
                or any(key is not None and type(key) is not str for key in self.suppliers)):
            raise ValueError("Choose one engine contract per team.")
        for deal, turbo in zip(self.contracts, self.induction, strict=True):
            if deal and deal.turbo != turbo:
                raise ValueError("Engine contract does not match registered induction.")

    @property
    def registration(self):
        """Historical championships save the formula separately from career deals."""
        return {"year": self.year, "turbo": self.turbo}

    @property
    def induction(self):
        return self.turbo, *rival_turbos(self.year)

    @property
    def contracts(self):
        return _contracts(self.year, self.suppliers)

    @property
    def rules(self):
        law = rules(self.year)
        return law if self.refuelling is None else replace(law, can_refuel=self.refuelling)

    @property
    def engines(self):
        return _engines(self)

    def power_factor(self, team):
        deal = self.contracts[team]
        power = deal.power if deal else 1.0
        if self.engines[team].turbo:
            return power * _DEVELOPMENT[self.year][2]
        return power * (1.055 if self.rules.na_litres == 3.5 else 1.0)

    def wear_factor(self, team):
        deal = self.contracts[team]
        return deal.wear if deal else 1.0

    @property
    def fatigue(self):
        return _DEVELOPMENT[self.year][3] if self.rules.allowed else 1.0

    def peak(self, team, base_hp=440):
        unit = self.engines[team].turbo
        gain = torque_factor(unit.boost) if unit else 1.0
        return round(base_hp * self.power_factor(team) * gain)

    def apply(self, car, i):
        """Apply once after Design.fit, before fuel, damage and mixture."""
        engine = self.engines[i // 2]
        car.fit_engine(engine)
        car.rated_power *= self.power_factor(i // 2)
        car.base_supplier_wear = car.supplier_wear = self.wear_factor(i // 2)
        if engine.turbo:
            car.turbo.fatigue = self.fatigue


@lru_cache(maxsize=48)
def _engines(grid):
    year = grid.year
    result = []
    for i, turbo in enumerate(grid.induction):
        deal = grid.contracts[i]
        if turbo:
            pressure, lag, _, _ = _DEVELOPMENT[year]
            cap = grid.rules.boost_cap
            if cap is not None:
                pressure = min(pressure, cap)
            layout = deal.layout if deal else ("I4" if i == 2 else "V6")
            unit = TurboSpec("Race", pressure, lag, 119_000)
            result.append(replace(ENGINES[layout], litres=1.5, turbo=unit))
        else:
            layout = ("V12", "V8", "I6")[i]
            if 1987 <= year <= 1994:
                layout = ("V8", "V10", "V8")[i]
            if deal:
                layout = deal.layout
            spec = replace(ENGINES[layout], litres=grid.rules.na_litres, voice_1989=year == 1989)
            if year == 1989 and i == 2 and layout == "V8":
                # The second V8 team runs shorter pipes at the same rev limit.
                spec = replace(
                    tune(spec, spec.litres, spec.redline, 0.92),
                    collectors=(0.86, 0.83), intake=0.224,
                )
            result.append(spec)
    return tuple(result)
