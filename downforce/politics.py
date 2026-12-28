"""One team's political history, weekend policy and private driver meetings.

The signed agreement is fixed at registration. The principal can change the
weekend policy before lights out, then live with the consequences. Only
satisfaction, a pending engine commitment and the last verdict cross rounds.
"""
from dataclasses import asdict, dataclass, field

BASE = 0.65
EQUAL = -1
MEETINGS = {
    "reassure": "Thank you. I needed to hear that.",
    "standards": "Understood. I'll keep the fight clean.",
    "upgrade": "I'll be looking for that engine on the grid.",
    "title": "Then don't ask me to sacrifice my race.",
    "warn": "I'll follow orders. I won't forget this.",
    "free": "Let us settle this on the track.",
}
REPLIES = {
    "": "No private discussion yet.",
    **MEETINGS,
    "demoted": "This wasn't the deal we signed.",
    "passed": "I gave up my place for the team.",
    "queue": "I lost time waiting for the other car.",
    "spec": "Why is my teammate on the newer engine?",
    "paid": "I expect the same chances on a lower salary.",
    "loan": "You kept your word about that place.",
    "abandoned": "You promised I'd get that place back.",
    "kept": "You kept your word. I appreciate it.",
    "broken": "That order broke our agreement.",
    "delivered": "The new engine is in. Thank you.",
    "late": "I was promised a new engine for this race.",
    "clash": "We're supposed to be on the same side.",
    "challenger": "I'm ahead on points. Why am I number two?",
    "contender": "I'm still in the title fight. Give me a chance.",
}


def _require(ok):
    if not ok:
        raise ValueError("Invalid team politics record.")


def _int(v, low, high):
    return type(v) is int and low <= v <= high


def _unit(v):
    return max(0.0, min(1.0, v))


def _role(leader, i):
    return "Equal status" if leader == EQUAL else "Number one" if leader == i else "Number two"


@dataclass
class History:
    satisfaction: list = field(default_factory=lambda: [BASE, BASE])
    target: list = field(default_factory=lambda: [0, 0])
    due: list = field(default_factory=lambda: [0, 0])
    reply: list = field(default_factory=lambda: ["", ""])

    def record(self):
        return {key: getattr(self, key).copy() for key in ("satisfaction", "target", "due", "reply")}

    @classmethod
    def read(cls, data):
        _require(type(data) is dict and data.keys() == asdict(cls()).keys())
        obj = cls(**data)
        for key, val in data.items():
            if key not in ("leader", "agreement", "round_no"):
                _require(type(val) is list and len(val) == 2)
                setattr(obj, key, val.copy())
        for i in (0, 1):
            x = obj.satisfaction[i]
            _require(type(x) in (int, float) and 0 <= x <= 1)
            _require(_int(obj.target[i], 0, 5) and _int(obj.due[i], 0, 12))
            _require(bool(obj.target[i]) == bool(obj.due[i]))
            _require(type(obj.reply[i]) is str and obj.reply[i] in REPLIES)
        return obj


def winter(year, seats):
    """Personal grievances soften. New signings don't inherit a predecessor's disputes."""
    if not year.season.politics_setup:
        return None
    old = History.read(year.season.politics_setup)
    former = {row["driver"]: i for i, row in enumerate(year.contracts[:2])}
    h = History()
    for i, deal in enumerate(seats[:2]):
        if deal.driver in former:
            h.satisfaction[i] += (old.satisfaction[former[deal.driver]] - BASE) * 0.55
    return h.record()


def for_round(season):
    if season is None:
        return Politics()
    h = History.read(season.politics_setup) if season.politics_setup else History()
    p = Politics(**h.record(), round_no=len(season.records) + 1)
    reg = getattr(season, "register", None)
    drivers = list(reg.filed.people[:2]) if reg and reg.filed else [0, 1]
    for row in season.standings():
        if row.index in drivers:
            p.points[drivers.index(row.index)] = row.points
    if season.team_terms:
        p.agreement, pay = season.team_terms
        p.leader = p.agreement
        p.pay = list(pay)
    return p


def exhibition():
    """A number two currently ahead of the team's contracted leader."""
    return Politics(agreement=1, leader=1, points=[36, 27], pay=[28, 55],
                    satisfaction=[0.24, 0.77], reply=["challenger", ""])


@dataclass
class Politics(History):
    # None distinguishes an unrestricted exhibition or championship from an
    # explicit equal-status agreement. round_no zero denotes a standalone GP.
    agreement: int | None = None
    leader: int = EQUAL
    round_no: int = 0
    points: list = field(default_factory=lambda: [0, 0])
    pay: list = field(default_factory=lambda: [0, 0])
    meeting: list = field(default_factory=lambda: ["", ""])
    verdict: list = field(default_factory=lambda: ["", ""])
    queued: list = field(default_factory=lambda: [False, False])

    def to_dict(self):
        return asdict(self)

    @classmethod
    def read(cls, data):
        p = super().read(data)
        _require(_int(p.round_no, 0, 12) and _int(p.leader, -1, 1))
        _require(p.agreement is None or _int(p.agreement, -1, 1))
        for i in (0, 1):
            _require(_int(p.pay[i], 12, 84) if p.agreement is not None else _int(p.pay[i], 0, 0))
            _require(_int(p.points[i], 0, 600) and type(p.queued[i]) is bool)
            _require(type(p.meeting[i]) is str and p.meeting[i] in ("", *MEETINGS))
            _require(p.verdict[i] in ("", "broken", "kept"))
            _require(not p.verdict[i] or p.meeting[i] in ("free", "title"))
            _require(not p.target[i] or (p.agreement is not None and 0 < p.round_no <= p.due[i] <= p.round_no + 3))
            _require(p.meeting[i] != "upgrade" or (p.agreement is not None and 1 <= p.round_no <= 9))
        _require(sum(job in ("free", "title") for job in p.meeting) <= 1)
        return p

    def validate_weekend(self, original):
        for key in ("round_no", "agreement", "points", "pay"):
            _require(getattr(self, key) == getattr(original, key))
        _require(not any(self.queued) and not any(self.verdict))
        # Rebuild decisions from the signed entry. Toggling a role is free until the grid.
        expected = Politics.read(original.to_dict())
        for i in (0, 1):
            if self.meeting[i]:
                expected.meet(i, self.meeting[i], self.target[i] - 1)
            if self.meeting[i] == "upgrade":
                _require(not original.target[i] and self.due[i] == self.round_no + 3)
            else:
                _require((self.target[i], self.due[i]) == (original.target[i], original.due[i]))

        _require(self.record() == expected.record())

    def validate_race(self, original, on_grid):
        for key in ("round_no", "agreement", "leader", "points", "pay"):
            _require(getattr(self, key) == getattr(original, key))
        for i, job in enumerate(original.meeting):
            _require(not job or job == self.meeting[i])
            if not job and self.meeting[i] == "upgrade":
                _require(not on_grid.target[i] and self.target[i] and self.due[i] == self.round_no + 3)
            else:
                _require((self.target[i], self.due[i]) == (on_grid.target[i], on_grid.due[i]))

    @property
    def priority(self):
        if "broken" in self.verdict:
            return self.leader
        if "free" in self.meeting:
            return EQUAL
        return self.meeting.index("title") if "title" in self.meeting else self.leader

    def change(self, i, amount, reply, gp=None, trust=0):
        self.satisfaction[i] = _unit(self.satisfaction[i] + amount)
        self.reply[i] = reply
        if gp is not None:
            r = gp.relationships
            r.trust[i] = _unit(r.trust[i] + trust)
            mind = gp.cars[i].mind
            mind.morale = _unit(mind.morale + amount * 0.30)
            mind.assess()

    def meet(self, i, job, revision=0):
        self.meeting[i] = job
        if job == "upgrade":
            self.target[i], self.due[i] = revision + 1, self.round_no + 3
        boost = {"reassure": 0.15, "standards": 0.02, "warn": -0.10,
                 "title": 0.10, "free": 0.06, "upgrade": 0.04}
        self.change(i, boost[job], job)

    def apply_meeting(self, gp, i):
        job = self.meeting[i]
        if not job:
            return
        m = gp.cars[i].mind
        if job == "reassure":
            m.frustration *= 0.6
            m.morale = _unit(m.morale + 0.06)
            gp.relationships.trust[i] = _unit(gp.relationships.trust[i] + 0.06)
        elif job == "standards":
            m.frustration *= 0.35
        elif job == "warn":
            gp.relationships.trust[i] = _unit(gp.relationships.trust[i] - 0.08)
            m.morale = _unit(m.morale - 0.05)
        elif job == "free":
            for car in (0, 1):
                if gp.tactics[car] != "race":
                    gp.order(car, "race")
        elif job == "title":
            mate = 1 - i
            if gp.tactics[i] == "hold":
                gp.order(i, "race")
            if self.points[mate] > self.points[i]:
                self.change(mate, -0.10, "challenger", gp, -0.03)
            elif self.agreement == mate and self.leader == mate:
                self.change(mate, -0.10, "demoted", gp, -0.03)
            elif gp.cars[mate].mind.stakes:
                self.change(mate, -0.10, "contender", gp, -0.03)
        m.assess()

    def grid(self, gp):
        """Score the actual engine fitted at the start, never a workshop preview."""
        specs = [_revision(gp, i) for i in (0, 1)]
        for i in (0, 1):
            mate = 1 - i
            self.apply_meeting(gp, i)
            if (self.agreement is not None and self.leader != self.agreement
                    and (self.leader == mate or self.agreement == i)):
                self.change(i, -0.12, "demoted", gp, -0.07)
            if self.pay[mate] - self.pay[i] >= 15:
                self.change(i, -0.03, "paid")
            if self.priority == mate and self.points[i] > self.points[mate]:
                self.change(i, -0.07, "challenger", gp, -0.02)
            if specs[mate] > specs[i]:
                self.change(i, -0.05 if self.agreement == mate else -0.10, "spec", gp, -0.04)
            if self.target[i] and (specs[i] >= self.target[i] or self.round_no >= self.due[i]):
                ok = specs[i] >= self.target[i]
                self.target[i] = self.due[i] = 0
                self.change(i, 0.16 if ok else -0.27, "delivered" if ok else "late", gp, 0.10 if ok else -0.22)
                gp.post(f"{7+i:02}  Upgrade " + ("delivered" if ok else "overdue, trust lost"), "team")

    def bias(self, i):
        """Additional willingness to give up track position for a teammate."""
        role = 0 if self.priority < 0 else -0.15 if self.priority == i else 0.15
        authority = {"warn": 0.27, "standards": 0.12}.get(self.meeting[i], 0)
        return role + authority + (self.satisfaction[i] - BASE) * 0.90

    def style(self, i, style):
        if self.meeting[i] == "standards" or (self.priority == 1 - i and self.satisfaction[i] >= 0.45):
            return max(0, style - 1)
        if self.satisfaction[i] < 0.35:
            return min(2, style + 1)
        return style

    def incident(self, gp):
        for i in (0, 1):
            self.change(i, -0.07, "clash", gp)

    def pit_wait(self, gp, i):
        if not self.queued[i]:
            self.queued[i] = True
            cost = -0.10 if self.priority == i else -0.04
            self.change(i, cost, "queue", gp, -0.03)
            gp.post(f"{7+i:02}  Unhappy with pit priority", "team")

    def sacrifice(self, gp, i, passed=False):
        if passed:
            cost = 0.045 if self.priority == 1 - i else 0.16 if self.priority == i else 0.12
            self.change(i, -cost, "passed", gp)
        for k in (0, 1):
            job = self.meeting[k]
            if self.verdict[k] or not (job == "free" or job == "title" and k == i):
                continue
            self.verdict[k] = "broken"
            self.change(k, -0.25, "broken", gp, -0.16)
            gp.post(f"{7+k:02}  Private agreement broken", "team")

    def finish(self, gp):
        for i in (0, 1):
            if self.meeting[i] in ("free", "title") and not self.verdict[i]:
                self.verdict[i] = "kept"
                self.change(i, 0.12, "kept", gp, 0.08)
                gp.post(f"{7+i:02}  Private agreement kept", "team")


def _revision(owner, i):
    return owner.engines.current(i).revision if owner.engines else 0


def _state(w):
    return w.gp.politics if w.phase in ("live", "result") else w.politics


def available(w, i, job):
    if type(i) is not int or i not in (0, 1) or w.phase not in ("entry", "briefing", "times", "live"):
        return False
    p = _state(w)
    if job in ("lead", "equal"):
        return w.phase != "live" and (job == "lead" or i == 0) and p.leader != (i if job == "lead" else EQUAL)
    if job not in MEETINGS or p.meeting[i]:
        return False
    if w.phase == "live":
        if i not in w.gp.race.active:
            return False
        if job in ("title", "free") and (
            1 - i not in w.gp.race.active or w.gp.relationships.owed >= 0
            or w.gp.relationships.loan >= 0 or "yield" in w.gp.tactics[:2]
        ):
            return False
    if job in ("title", "free"):
        return not any(other in ("title", "free") for other in p.meeting)
    if job == "upgrade":
        owner = w.gp if w.phase == "live" else w
        return (p.agreement is not None and 1 <= p.round_no <= 9 and not p.target[i]
                and _revision(owner, i) < 5)
    return True


def order(w, i, job):
    if not available(w, i, job):
        return False
    p = _state(w)
    if job in ("lead", "equal"):
        p.leader = i if job == "lead" else EQUAL
        return True
    owner = w.gp if w.phase == "live" else w
    p.meet(i, job, _revision(owner, i) if job == "upgrade" else 0)
    if w.phase == "live":
        p.apply_meeting(w.gp, i)
        w.gp.post(f"{7+i:02}  {REPLIES[job]}", "team")
    return True


@dataclass(frozen=True)
class Report:
    name: str
    role: str
    mood: str
    request: str
    promise: str
    feedback: str
    contract: str
    met: bool
    priority: bool


def view(w, i):
    from .grand_prix import FIELD

    p = _state(w)
    drivers = w.gp.field if w.phase in ("live", "result") else w.race_options().get("field", FIELD)
    x = p.satisfaction[i]
    if x <= 0.18:
        mood, request = "Alienated", "My agent is speaking to other teams."
    elif x <= 0.35:
        mood, request = "Unhappy", "I want equal treatment and new terms."
    elif x < 0.50:
        mood, request = "Uneasy", "I want a fair shot at the other car."
    elif x < 0.75:
        mood, request = "Content", "I'm happy to work with the team."
    else:
        mood, request = "Committed", "I'll put the team first."
    if x > 0.35 and p.priority == 1 - i and p.points[i] > p.points[1-i]:
        request = "I'm ahead in the standings. Back me for the title."
    elif x > 0.35 and p.agreement == i and p.leader != i:
        request = "You signed me as number one. Honour that."
    if p.verdict[i]:
        promise = "Agreement " + p.verdict[i] + "."
    elif p.meeting[i] == "title":
        promise = "Title support. No hold or permanent swap."
    elif p.meeting[i] == "free":
        promise = "Free to race. No holds or permanent swaps."
    else:
        promise = "No outstanding promise."
    if p.target[i]:
        target = f"Spec {chr(65+p.target[i])} by R{p.due[i]:02}"
        if p.meeting[i] in ("title", "free"):
            status = "Title support" if p.meeting[i] == "title" else "Free racing"
            promise = f"{target}  /  {status} {p.verdict[i]}".rstrip()
        else:
            promise = f"Race with engine {target}."
    contract = f"{p.points[i]} pts" if p.round_no else "Race weekend"
    if p.agreement is not None:
        contract = f"{_role(p.agreement, i)}  /  £{p.pay[i]}k  /  {p.points[i]} pts"
    return Report(drivers[i].name, _role(p.leader, i), mood, request, promise,
                  REPLIES[p.reply[i]], contract, bool(p.meeting[i]), p.priority == i)
