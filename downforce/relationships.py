"""GP1 team trust and shared history, indexed by driver rather than race position.

Only the six trust levels and 15 pair histories survive sign-off. Local counters,
radio events and promises belong to a single running race.
"""
from dataclasses import asdict, dataclass
from itertools import combinations

PAIRS = tuple(combinations(range(6), 2))
INITIAL = 0.62
SIGNALS = {
    "": "No request", "refuse_hold": "Hold refused", "refuse_yield": "Swap refused",
    "loan": "Loan agreed", "return": "Returning place", "kept": "Promise kept",
    "broken": "Promise broken", "talk": "Talk complete", "rival": "Rival close",
    "returned": "Place returned", "cancelled": "Deal cancelled", "missed": "Place not returned",
    "clash": "Contact", "help": "Helped teammate",
}


def _check(ok):
    if not ok:
        raise ValueError("Invalid driver relationship data")


def _unit(value):
    return min(1.0, max(0.0, value))


def _rating(v):
    return type(v) in (int, float) and 0 <= v <= 1


def _count(v):
    return type(v) is int and 0 <= v <= 10**7


@dataclass(slots=True)
class Pair:
    respect: float = 0.50
    rivalry: float = 0.0
    battles: int = 0
    clashes: int = 0
    assists: int = 0

    @property
    def bond(self):
        if self.rivalry >= 0.68:
            return "Fierce rivals" if self.respect < 0.60 else "Sporting rivals"
        if self.respect < 0.34:
            return "Strained"
        if self.rivalry >= 0.36:
            return "Rivals"
        if self.respect >= 0.74:
            return "Friends"
        if self.respect >= 0.57:
            return "Respect"
        return "Professional"

    @property
    def history(self):
        if self.clashes and self.respect < 0.52:
            return f"{self.clashes} contact" + ("s" if self.clashes != 1 else "")
        if self.assists:
            return f"{self.assists} team assist" + ("s" if self.assists != 1 else "")
        if self.battles:
            return f"{self.battles} close duel" + ("s" if self.battles != 1 else "")
        if self.rivalry >= 0.10:
            return "Close finishes"
        return "No recent duel"

    def clean(self, teammates):
        self.battles += 1
        self.rivalry = _unit(self.rivalry + (0.045 if teammates else 0.12))
        self.respect = _unit(self.respect + (0.065 if teammates else 0.03))

    def contact(self):
        self.clashes += 1
        self.rivalry = _unit(self.rivalry + 0.27)
        self.respect = _unit(self.respect - 0.21)

    def cooperate(self):
        self.assists += 1
        self.respect = _unit(self.respect + 0.09)
        self.rivalry = _unit(self.rivalry - 0.10)

    @classmethod
    def read(cls, data):
        _check(type(data) is dict and data.keys() == asdict(cls()).keys())
        _check(_rating(data["respect"]) and _rating(data["rivalry"]))
        _check(all(_count(data[k]) for k in ("battles", "clashes", "assists")))
        return cls(**data)


class History:
    """A detached, canonical grid record. The owning championship fixes its seats."""

    def __init__(self, setup=None):
        if setup is None:
            self.trust = [INITIAL] * 6
            self.pairs = {key: Pair() for key in PAIRS}
        else:
            _check(type(setup) is dict and setup.keys() == {"trust", "pairs"})
            trust, rows = setup["trust"], setup["pairs"]
            _check(type(trust) is list and len(trust) == 6 and all(_rating(t) for t in trust))
            _check(type(rows) is list and len(rows) == len(PAIRS))
            self.trust = trust.copy()
            self.pairs = {key: Pair.read(row) for key, row in zip(PAIRS, rows, strict=True)}

    def pair(self, i, j):
        return self.pairs[min(i, j), max(i, j)]

    def record(self):
        return {"trust": self.trust.copy(), "pairs": [asdict(self.pairs[key]) for key in PAIRS]}


def exhibition():
    sample = History()
    sample.trust[:2] = [0.15, 0.83]
    sample.pairs[0, 1] = Pair(0.26, 0.84, 5, 2, 0)
    sample.pairs[0, 2] = Pair(0.78, 0.73, 7, 0, 0)
    sample.pairs[1, 4] = Pair(0.82, 0.24, 4, 0, 2)
    return sample.record()


def winter(years, deals):
    """Match permanent market IDs, including a returning driver after a year out."""
    current = [d.driver for d in deals]
    grid = History()
    found, known = set(), set()
    for gap, year in enumerate(reversed(years), 1):
        source = year.season.relationship_setup
        if source is None:
            continue
        former = History(source)
        seats = {d["driver"]: i for i, d in enumerate(year.contracts)}
        for i, key in enumerate(current):
            if key not in seats or i in found:
                continue
            found.add(i)
            old = seats[key]
            if i // 2 == old // 2:
                grid.trust[i] += (former.trust[old] - INITIAL) * 0.78**gap
        for i, j in PAIRS:
            if (i, j) in known or current[i] not in seats or current[j] not in seats:
                continue
            known.add((i, j))
            pair = former.pair(seats[current[i]], seats[current[j]])
            pair.respect = 0.5 + (pair.respect - 0.5) * 0.86**gap
            pair.rivalry *= 0.80**gap
            grid.pairs[i, j] = pair
        if len(known) == len(PAIRS):
            break
    return grid.record() if found else None


class Relations(History):
    def __init__(self, setup=None):
        super().__init__(setup)
        self.serial = [0] * 6
        self.signal = [""] * 6
        self.talked = [False, False]
        self.given = [0, 0]
        self.loan = -1    # Original lender, while trying to make the first swap.
        self.owed = -1    # Borrower, after physically taking the place.
        self.engaged = -1
        self.settled = False
        # Half-second samples. Negative counts are a separation period after a duel.
        self.close = [0] * len(PAIRS)
        self.battle = [-1] * 6

    def event(self, i, signal):
        self.signal[i] = signal
        self.serial[i] += 1

    def contact(self, i, j):
        key = min(i, j), max(i, j)
        self.pairs[key].contact()
        self.close[PAIRS.index(key)] = -24
        for k in key:
            self.event(k, "clash")

    def sample(self, gp):
        race = gp.race
        self.battle = [-1] * 6
        if race.elapsed < 4:
            return
        running = {i for i in race.active if not gp.pits.visits[i] and gp.cars[i].speed > 5
                   and not race.timers[i].invalid}
        nearest = [24.0] * 6
        for n, (i, j) in enumerate(PAIRS):
            gap = abs(race.distance[i] - race.distance[j])
            close = i in running and j in running and gap < 22
            if close:
                for a, b in ((i, j), (j, i)):
                    if gap < nearest[a]:
                        self.battle[a], nearest[a] = b, gap
            if self.close[n] < 0:
                self.close[n] += 1
                continue
            active = close and gp.tactics[i] != "yield" and gp.tactics[j] != "yield"
            if i == 0 and j == 1 and "hold" in gp.tactics[:2]:
                active = False
            self.close[n] = self.close[n] + 1 if active else 0
            if self.close[n] >= 12:
                pair = self.pairs[i, j]
                pair.clean(i // 2 == j // 2)
                self.close[n] = -36
                if pair.rivalry >= 0.68:
                    for k in (i, j):
                        if k < 2 and self.signal[k] != "rival":
                            self.event(k, "rival")
                            gp.post(f"{7+k:02}  Battling rival {7+i+j-k:02}", "team")

    def pressure(self, i):
        k = self.battle[i]
        if k == -1:
            return 0.0
        pair = self.pair(i, k)
        return 0.22 * pair.rivalry + 0.16 * (0.5 - pair.respect)

    def style(self, i, normal):
        other = self.battle[i]
        if other < 0:
            return normal
        pair = self.pair(i, other)
        if pair.rivalry >= 0.60:
            return min(2, normal + 1)
        if pair.respect >= 0.72 and pair.rivalry < 0.36:
            return max(0, normal - 1)
        return normal

    def willing(self, gp, i, job):
        """A genuine return takes priority. Ordinary orders need the driver's backing."""
        if job not in ("hold", "yield", "loan") or self.owed == i:
            return True
        m = gp.cars[i].mind
        pair = self.pair(0, 1)
        backing = self.trust[i] + 0.15 * m.traits.discipline + 0.12 * pair.respect
        resistance = 0.25 + 0.28 * pair.rivalry + 0.15 * m.stakes + 0.08 * m.frustration
        if job == "loan":
            backing += 0.16
        elif job == "hold":
            backing += 0.06
        if gp.personnel:
            backing += gp.personnel.support(i)
        if getattr(gp, "world_setup", None):
            from .paddock.profiles import order_bias

            backing += order_bias(gp, i, job)
        return backing + gp.politics.bias(i) >= resistance

    def talk(self, gp, i):
        self.talked[i] = True
        self.trust[i] = _unit(self.trust[i] + 0.18)
        pair = self.pair(0, 1)
        pair.rivalry = _unit(pair.rivalry - 0.10)
        pair.respect = _unit(pair.respect + 0.08)
        m = gp.cars[i].mind
        m.frustration *= 0.65
        m.assess()
        self.event(i, "talk")
        gp.post(f"{7+i:02}  Cleared the air with the pit wall", "team")

    def request(self, gp, i, tactic, loan):
        """Called only after the normal team order checks. Never move a car."""
        if not self.willing(gp, i, "loan" if loan else tactic):
            signal = "refuse_" + tactic
            if self.signal[i] != signal:
                self.event(i, signal)
                gp.post(f"{7+i:02}  {SIGNALS[signal]}, check PgUp", "team")
            return False
        if self.loan >= 0 and (tactic in ("hold", "yield") or self.loan == i):
            self.event(self.loan, "cancelled")
            self.loan = -1
        if tactic == "yield":
            self.engaged = -1
            self.loan = i if loan else -1
            if loan:
                self.event(i, "loan")
                gp.post(f"{7+i:02}  Place promised back by the flag", "team")
            elif self.owed == i:
                self.event(i, "return")
        if tactic != "yield" and (self.engaged == i or tactic == "hold"):
            self.engaged = -1
        if self.signal[i].startswith("refuse_") or (tactic != "yield" and self.signal[i] == "return"):
            self.signal[i] = ""
        return True

    def swapped(self, gp, i):
        """Only score a swap once both drivers have been engaged on the road."""
        engaged = self.engaged == i
        self.engaged = -1
        loan = self.loan == i
        self.loan = -1
        if not engaged:
            if loan:
                self.event(i, "cancelled")
            return
        mate = 1 - i
        if self.owed == i:
            self.resolve(gp, True)
            return
        self.given[i] += 1
        if self.given[i] == 1:
            self.pair(0, 1).cooperate()
        if loan:
            self.owed = mate
            gp.post(f"{mate+7:02}  Owes {i+7:02} a place, return before flag", "team")
        else:
            self.trust[i] = _unit(self.trust[i] - (0.06 if self.given[i] == 1 else 0.14))
            self.event(i, "help")
            gp.politics.sacrifice(gp, i, passed=True)

    def resolve(self, gp, kept):
        borrower = self.owed
        if borrower < 0:
            return
        self.owed = -1
        self.settled = True
        i = 1 - borrower
        pair = self.pair(0, 1)
        self.event(borrower, "returned" if kept else "missed")
        gp.politics.change(i, 0.09 if kept else -0.24, "loan" if kept else "abandoned")
        if kept:
            pair.cooperate()
            self.trust[borrower] = _unit(self.trust[borrower] + 0.05)
            self.trust[i] = _unit(self.trust[i] + 0.16)
            self.event(i, "kept")
            gp.post(f"{i+7:02}  Place returned, promise kept", "team")
        else:
            pair.respect = _unit(pair.respect - 0.26)
            pair.rivalry = _unit(pair.rivalry + 0.38)
            self.trust[i] = _unit(self.trust[i] - 0.36)
            m = gp.cars[i].mind
            m.morale = _unit(m.morale - 0.15)
            m.assess()
            self.event(i, "broken")
            gp.politics.sacrifice(gp, i)
            gp.post(f"{i+7:02}  Promise broken, trust lost", "team")

    def check_promise(self, gp):
        if self.owed < 0 and self.loan < 0:
            return
        race = gp.race
        if any(i in race.retired for i in (0, 1)):
            self.event(1 - self.owed if self.owed >= 0 else self.loan, "cancelled")
            if self.owed >= 0:
                self.event(self.owed, "cancelled")
            self.settled = self.owed >= 0
            self.owed = self.loan = self.engaged = -1
            gp.post("Place agreement cancelled after retirement", "team")
        elif race.done and self.loan >= 0:
            self.event(self.loan, "cancelled")
            self.engaged = self.loan = -1
        elif race.done and self.owed >= 0:
            self.resolve(gp, race.order.index(1 - self.owed) < race.order.index(self.owed))

    def after_race(self, result):
        """Carry clean competition forward. Classifications cannot rewrite a live race."""
        grid = History(self.record())
        for i, j in PAIRS:
            pair = grid.pairs[i, j]
            pair.rivalry *= 0.94
            if result.finish[i] is None or result.finish[j] is None:
                continue
            a, b = result.order.index(i), result.order.index(j)
            if max(a, b) < 3:
                pair.rivalry = _unit(pair.rivalry + 0.10)
            if result.laps[i] == result.laps[j] and abs(result.finish[i] - result.finish[j]) < 1.5:
                pair.rivalry = _unit(pair.rivalry + 0.08)
        return grid.record()

    def to_dict(self):
        data = self.record()
        for key in ("serial", "signal", "talked", "given", "close", "battle"):
            data[key] = getattr(self, key).copy()
        for key in ("loan", "owed", "engaged", "settled"):
            data[key] = getattr(self, key)
        return data

    @classmethod
    def from_dict(cls, raw):
        _check(type(raw) is dict and raw.keys() == cls().to_dict().keys())
        obj = cls({key: raw[key] for key in ("trust", "pairs")})
        for key, length, valid in (
            ("serial", 6, _count), ("signal", 6, lambda x: type(x) is str and x in SIGNALS),
            ("talked", 2, lambda x: type(x) is bool), ("given", 2, _count),
            ("close", 15, lambda x: type(x) is int and -36 <= x < 12),
            ("battle", 6, lambda x: type(x) is int and -1 <= x < 6),
        ):
            row = raw[key]
            _check(type(row) is list and len(row) == length and all(map(valid, row)))
            setattr(obj, key, row.copy())
        for key in ("loan", "owed", "engaged"):
            _check(type(raw[key]) is int and raw[key] in (-1, 0, 1))
            setattr(obj, key, raw[key])
        _check(type(raw["settled"]) is bool)
        obj.settled = raw["settled"]
        _check(sum((obj.loan >= 0, obj.owed >= 0, obj.settled)) <= 1)
        _check(obj.owed < 0 or obj.given[1 - obj.owed] > 0)
        _check(all(i != rival for i, rival in enumerate(obj.battle)))
        _check(all(not s or obj.serial[i] for i, s in enumerate(obj.signal)))
        return obj


def available(w, i, job):
    if w.phase != "live" or type(i) is not int or i not in (0, 1):
        return False
    gp = w.gp
    if i not in gp.race.active:
        return False
    r = gp.relationships
    if job == "race":
        return gp.tactics[i] != "race"
    if 1 - i not in gp.race.active:
        return False
    if job == "talk":
        return not r.talked[i]
    if job == "hold":
        return gp.tactics[i] != "hold"
    if job not in ("yield", "loan", "return") or any(gp.pits.visits[:2]):
        return False
    if gp.tactics[i] == "yield" or gp.race.order.index(i) > gp.race.order.index(1 - i):
        return False
    if job == "return":
        return r.owed == i
    return r.owed < 0 and (job != "loan" or not r.settled)


def order(w, i, job):
    if not available(w, i, job):
        return
    if job == "talk":
        w.gp.relationships.talk(w.gp, i)
    else:
        w.gp.order(i, "yield" if job in ("loan", "return") else job, loan=job == "loan")


@dataclass(frozen=True)
class Row:
    number: int
    name: str
    bond: str
    history: str


@dataclass(frozen=True)
class Report:
    name: str
    trust: str
    response: str
    note: str
    rows: tuple
    tactic: str
    loan: bool
    talked: bool


def view(w, i):
    from .grand_prix import FIELD

    race = w.phase in ("live", "result")
    gp = w.gp if race else None
    if race:
        r, drivers = gp.relationships, gp.field
    else:
        r = Relations(w.relationship_setup)
        drivers = w.race_options().get("field", FIELD)
    rows = tuple(Row(k + 7, drivers[k].name, r.pair(i, k).bond, r.pair(i, k).history)
                 for k in (1-i, 2, 3, 4, 5))
    value = r.trust[i]
    trust = "Broken" if value < 0.22 else "Strained" if value < 0.45 else "Strong" if value >= 0.76 else "Steady"
    note = "No outstanding agreements. Watch for close battles."
    response = SIGNALS[r.signal[i]]
    if r.owed == i:
        note = f"Give the place back to {8-i:02} before the flag."
        response = "Return due"
    elif r.owed != -1:
        note = f"{8-i:02} owes this driver a place before the flag."
        response = "Place owed"
    elif r.loan != -1:
        note = "Waiting for a safe opportunity to exchange places."
        response = "Loan agreed"
    elif r.signal[i] == "cancelled":
        note = "The agreement ended without a penalty."
    elif r.signal[i] == "broken":
        note = "The team did not return a promised place."
    elif r.signal[i] == "kept":
        note = "The team kept its word. Trust has improved."
    elif value < 0.45 or r.signal[i].startswith("refuse_"):
        note = "A swap may be refused. Clear the air first." if not r.talked[i] else "Offer to return the place or let them race."
    elif r.talked[i]:
        note = "The team has listened. A loan is easier to accept."
    elif r.pair(0, 1).rivalry >= 0.6:
        note = "Close competition between teammates is raising tension."
    elif r.pair(0, 1).respect >= 0.72:
        note = "The drivers give each other room in a close fight."
    return Report(drivers[i].name, trust, response, note, rows, gp.tactics[i] if gp else "race",
                  r.owed == i, r.talked[i])

