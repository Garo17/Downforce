"""Technical protests, evidence and the stewards' official classification."""

from dataclasses import dataclass, field, replace
from random import Random

from .records import label, require

GROUNDS = ("Bodywork", "Engine output", "Materials", "Copied drawings")
OUTCOMES = ("No infringement", "Clarify rule", "Race exclusion", "Fine", "Title exclusion")
STAGES = ("Provisional entry", "Hearing due", "Appeal possible", "Final")


@dataclass
class Docket:
    year: int
    round: int
    plaintiff: str
    team: int
    grounds: str
    evidence: int
    note: str
    stage: int = 0
    ruling: str = ""
    initial: str = ""
    appeal: str = ""
    amount: int = 0
    device: str = ""

    def validate(self):
        require(self.year >= 1967 and 1 <= self.round <= 12 and self.team >= 0)
        require(self.grounds in GROUNDS and label(self.plaintiff, 60) and label(self.note, 200))
        require(self.stage in range(4) and 0 <= self.evidence <= 100 and 0 <= self.amount <= 120)
        require(self.ruling in OUTCOMES if self.stage >= 2 else self.ruling == "")
        require(not self.initial or self.initial in OUTCOMES)


@dataclass
class Timing:
    year: int
    round: int
    order: list[int]
    times: list[float | None]
    reasons: list[str]
    fastest: int
    lap: float

    def validate(self):
        require(self.year >= 1967 and 1 <= self.round <= 12)
        require(sorted(self.order) == list(range(6)) and len(self.times) == len(self.reasons) == 6)
        require(-1 <= self.fastest < 6 and (self.lap == 0 if self.fastest == -1 else self.lap > 0))

    @classmethod
    def read(cls, year, n, race):
        return cls(year, n, list(race.order), list(race.finish), list(race.reasons), *(race.fastest or (-1, 0.)))

    def reclassify(self, race, excluded):
        out = {i for i in self.order if race.entry.owners[i] in excluded}
        order = tuple(sorted(self.order, key=lambda i: i in out))
        clocks = tuple(None if i in out else t for i, t in enumerate(self.times))
        reasons = tuple("Disqualified" if i in out else text for i, text in enumerate(self.reasons))
        lap = (self.fastest, self.lap) if self.fastest >= 0 and self.fastest not in out else None
        return replace(race, finish=clocks, order=order, fastest=lap, reasons=reasons)


@dataclass
class Tribunal:
    cases: list[Docket] = field(default_factory=list)
    sheets: list[Timing] = field(default_factory=list)
    findings: list[str] = field(default_factory=list)

    def validate(self):
        require(len({(k.year, k.round) for k in self.sheets}) == len(self.sheets))

    def validate_career(self, c):
        for case in self.cases:
            s = c.season if c.year == case.year else c.history[case.year-1967].season
            require(0 <= case.team < len(s.register.teams))
            require(case.stage == 3 or case.year == c.year)
            if case.stage:
                require(case.round <= len(s.records))
            else:
                require(case.round == len(s.records)+1)
        for sheet in self.sheets:
            s = c.season if c.year == sheet.year else c.history[sheet.year-1967].season
            race = s.records[sheet.round-1]
            raw = sheet.reclassify(race, set())
            raw.validate(race.track, race.seed, s.laps)
            require(race == sheet.reclassify(raw, self.exclusions(sheet.year, sheet.round)))

    def pending(self, year, n):
        return any(q.year == year and q.round == n and q.stage < 3 for q in self.cases)

    def exclusions(self, year, n):
        return {q.team for q in self.cases if q.year == year and q.round == n and q.ruling == "Race exclusion"}

    def lodge(self, c, team, ground, *, previous=False):
        """Enter a protested device provisionally or challenge a recent result."""
        s = c.season
        require(not (c.winter or s.checkpoint), "Reach the entry office between rounds.")
        n = len(s.records)+(not previous)
        require(1 <= n <= 12 and ground in GROUNDS)
        reg = s.register
        row = s.records[-1].entry if previous else reg.filed
        require(team in row.owners and team != 0)
        require(not any(d.year == c.year and d.round == n and d.plaintiff == c.teams[0] for d in self.cases),
                "A protest is already on file for this round.")
        c.world.treasury.draw(c, 4, "Protest deposit")
        rng = Random(f"seal/{c.seed}/{c.year}/{n}/{team}/{ground}")
        evidence = rng.randrange(14, 86)
        tech = getattr(c.world, "innovation", None)
        device = tech.leading(c, team) if tech else ""
        if device and ground in ("Bodywork", "Materials"):
            evidence = min(95, evidence+9)
        note = ("Seals and photographs are consistent." if evidence < 38 else
                "The workshop drawing leaves the permitted tolerance unclear." if evidence < 63 else
                "A measurement falls outside the declaration. A second inspection is available.")
        case = Docket(c.year, n, c.teams[0], team, ground, evidence, note, int(previous), device=device)
        self.cases.append(case)
        return f"{reg.teams[team]}   /   {ground}. Result provisional until the hearing."

    def investigate(self, c, team, proof, note, *, device=""):
        """The inspector may open an independent inquiry after a design leak."""
        n = max(1, len(c.season.records))
        q = Docket(c.year, n, "UBV inspectors", team, "Copied drawings", proof, note,
                   int(bool(c.season.records)), device=device)
        self.cases.append(q)
        c.journal.append(f"UBV inquiry   {c.season.register.teams[team]}   /   {note}")
        return q

    def _record(self, c, q, verdict):
        name = c.season.register.teams[q.team]
        msg = f"{q.year} R{q.round:02}   {name}   /   {verdict}"
        self.findings.append(msg)
        c.journal.append(msg)
        return msg

    def _apply(self, c, q, ruling):
        s = c.season
        w = c.world
        reg = s.register
        previous = q.ruling
        q.ruling = ruling
        if ruling == "Race exclusion" or previous == "Race exclusion":
            n = q.round - 1
            race = s.records[n]
            original = next((a for a in self.sheets if (a.year, a.round) == (q.year, q.round)), None)
            if not original:
                original = Timing.read(q.year, q.round, race)
                self.sheets.append(original)
            amended = original.reclassify(race, self.exclusions(q.year, q.round))
            amended.validate(race.track, race.seed, s.laps)
            s.records[n] = amended
            if amended != race:
                w.innovation.amend(c, n, race.winner, amended.winner)
                title = reg.names[amended.entry.people[amended.winner]] if amended.winner is not None else "No winner"
                c.journal.append(f"Amended R{q.round:02}   {title}")
                for i in race.order:
                    if amended.order.index(i) != race.order.index(i) or amended.finish[i] != race.finish[i]:
                        uid = w.chassis.starts[(c.year-1967)*12+n][i]
                        result = f"P{amended.order.index(i)+1}" if amended.finish[i] else amended.reasons[i]
                        w.chassis.frames[uid].changes.append(f"{q.year} R{q.round:02}   Amended result   {result}")
        reg.excluded = sorted({case.team for case in self.cases
                               if case.year == q.year and case.ruling == "Title exclusion"})
        if ruling == "Clarify rule":
            from .federation import MEASURES

            reason = f"R{q.round:02} hearing   {q.grounds.lower()} wording disputed."
            host = w.config.venues[s.records[q.round-1].track]
            rule = MEASURES[-1] if q.device else ("Limit engine power" if q.grounds == "Engine output"
                                                   else "Restrict testing")
            w.federation.table(c, rule, reason, host, q.device)
        fine = 25 if ruling == "Fine" else 60 if ruling == "Title exclusion" else 0
        amount = fine - q.amount
        if q.team == 0:
            if amount > 0:
                w.treasury.draw(c, amount, "UBV fine", mandatory=True)
                w.treasury.change(-8)
            elif amount < 0:
                w.treasury.credit(c, -amount, "UBV refund", revenue=False)
                w.treasury.change(5)
        elif q.team in (1, 2):
            w.treasury.companies[q.team-1].capital -= amount
        q.amount = fine
        if q.stage == 3 and q.plaintiff == c.teams[0] and ruling not in ("No infringement", "Clarify rule"):
            w.treasury.credit(c, 4, "Protest deposit returned", revenue=False)

    @staticmethod
    def verdict(q, proof):
        if q.grounds == "Copied drawings":
            return "Title exclusion" if proof >= 82 else "Fine" if proof >= 50 else "No infringement"
        return "Race exclusion" if proof >= 64 else "Clarify rule" if proof >= 42 else "No infringement"

    def hear(self, c, q):
        require(q.stage == 1 and q.year == c.year and not c.season.checkpoint,
                "Wait for the classification before convening a hearing.")
        q.stage = 2
        q.initial = self.verdict(q, q.evidence)
        self._apply(c, q, q.initial)
        return self._record(c, q, f"{q.ruling}. Appeal before the next result.")

    def appeal(self, c, q, *, independent=False):
        require(q.year == c.year and q.stage == 2 and not c.season.checkpoint)
        if not independent:
            c.world.treasury.draw(c, 7, "Appeal panel")
        rng = Random(f"appeal/{c.seed}/{q.year}/{q.round}/{q.team}/{q.grounds}")
        # Inspect the sealed part independently of the original observer.
        proof = min(100, max(0, q.evidence + rng.randint(-30, 29)))
        outcome = self.verdict(q, proof)
        q.appeal = "Confirmed" if q.ruling == outcome else "Revised"
        q.stage = 3
        self._apply(c, q, outcome)
        return self._record(c, q, f"{q.appeal} on appeal. {q.ruling}.")

    def confirm(self, c, q):
        require(q.stage == 2 and q.year == c.year and not c.season.checkpoint)
        if q.team and q.ruling in ("Race exclusion", "Title exclusion") and (q.year+q.round+q.team) % 3 == 1:
            return self.appeal(c, q, independent=True)
        q.stage = 3
        self._apply(c, q, q.ruling)
        return self._record(c, q, f"Final. {q.ruling}.")

    def finish(self, c):
        for q in self.cases:
            if q.year != c.year or q.stage == 3:
                continue
            if q.stage == 0 and q.round == len(c.season.records):
                q.stage = 1
                self._record(c, q, "Provisional. The stewards are ready for the hearing.")
            elif q.round < len(c.season.records):
                if q.stage == 1:
                    self.hear(c, q)
                elif q.stage == 2:
                    self.confirm(c, q)

    def settle(self, c):
        for q in self.cases:
            if q.year == c.year and q.stage != 3:
                if q.stage == 1:
                    self.hear(c, q)
                self.confirm(c, q)
