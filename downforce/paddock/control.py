"""GP1 race director. The race clock is held while officials decide on a restart.

Stopped time is a separate ledger. A restart retains the measured gaps, vehicle
state and timing gates, with the field under caution during the initial release.
"""

from dataclasses import asdict, dataclass, field
from random import Random

from .records import load, require

MEDICAL = ("Cleared", "Observation", "Serious injury", "Permanent disability",
           "Career-ending injury", "Fatal injury")
ABSENCE = (0, 1, 4, 8, -1, -1)
PROTECTION = ("Open cockpit", "Harness and fire suit", "Protected fuel cell", "Survival cell",
              "Impact testing", "Raised cockpit sides")


@dataclass
class Report:
    car: int
    when: float
    speed: float
    severity: float
    site: str
    medical: int
    recovery: int

    def validate(self):
        require(self.car in range(6) and self.when >= 0 and self.speed >= 15)
        require(0 <= self.severity <= 1.35 and self.medical in range(len(MEDICAL)))
        require(0 <= self.recovery <= 360 and 0 < len(self.site) <= 32)


def assessment(crash, seed, protection, facilities):
    """Game risk curve in normal impact speed, with a separate glancing component."""
    rng = Random(f"doctor/{seed}/{crash.driver}/{crash.elapsed:.5f}")
    direct = crash.normal_speed
    energy = (direct**2 + .04 * crash.slide_speed**2) ** .5
    load_factor = 1.08 if crash.end == "side" else .90 if crash.end == "rear" else 1.0
    protection_factor = 1 - .092 * (protection-1) - .039 * facilities
    exposure = energy * load_factor * protection_factor * rng.uniform(.63, 1.24)
    outcome = sum(exposure >= threshold for threshold in (22, 29, 39, 45, 55))
    minutes = max(0, direct-15) * 2.2 + 8*crash.severity + 7*outcome - facilities*4
    return Report(crash.driver, crash.elapsed, direct, crash.severity,
                  f"{crash.end} {crash.side}".strip(), outcome, max(4, min(300, round(minutes))))


@dataclass
class Control:
    reports: list[Report] = field(default_factory=list)
    minutes: int = 0
    cautions: int = 0
    stoppages: int = 0
    disputes: int = 0
    conceded: int = 0
    interventions: list[str] = field(default_factory=list)
    objectors: list[int] = field(default_factory=list)
    boycotts: list[int] = field(default_factory=list)
    withdrawn: list[int] = field(default_factory=list)
    incident_at: float = -1.0
    review_at: float = -1.0
    yellow_until: float = 0.0
    pending: bool = False
    extended: bool = False
    delay: int = 0
    risk: int = 0
    message: str = "Course open"
    ballot: str = ""

    def validate(self):
        require(min(self.minutes, self.cautions, self.stoppages, self.disputes, self.conceded) >= 0)
        require(self.conceded <= self.disputes and self.risk in range(101) and 0 <= self.delay <= 540)
        require(min(self.incident_at, self.review_at) >= -1 and self.yellow_until >= 0)
        for ids in (self.objectors, self.boycotts, self.withdrawn):
            require(len(set(ids)) == len(ids) and set(ids) <= set(range(6)))
        require(not set(self.boycotts).intersection(self.withdrawn))
        require(not self.pending or self.delay > 0)
        require(len(self.message) <= 120 and len(self.ballot) <= 180)

    def record(self):
        return asdict(self)

    @classmethod
    def restored(cls, raw, rows):
        obj = load(cls, raw)
        race = rows["race"]
        require(max(obj.review_at, obj.incident_at) <= race["elapsed"])
        require(not obj.pending or bool(race["active"]))
        require(all(r.when <= race["elapsed"] for r in obj.reports))
        require(all(a.when <= b.when for a, b in zip(obj.reports, obj.reports[1:])))
        for ids, reason in ((obj.withdrawn, "Withdrawn"), (obj.boycotts, "Boycott")):
            require(all(i in race["retired"] and rows["director"]["reasons"][i] == reason for i in ids))
        return obj

    def log(self, gp, text, alarm=False):
        self.message = text
        self.interventions.append(f"{gp.race.elapsed:.1f}s   {text}")
        gp.post(text, "alert" if alarm else "race")

    @staticmethod
    def pull(gp, i, reason):
        if i not in gp.race.active:
            return
        from ..engine_life import capture

        capture(gp, i, reason)
        gp.reasons[i] = reason
        gp.race.retire(i)
        gp.reliability.log.append((gp.race.elapsed, i, reason))
        if i < 2 and gp.period_timing and gp.period_timing.equipment.paper:
            gp.period_timing.pending[i].clear()
        gp.post(f"{7+i:02}  {gp.field[i].short}  /  {reason}", "team" if i < 2 else "race")

    def caution(self, gp, seconds):
        self.cautions += 1
        self.yellow_until = max(self.yellow_until, gp.race.elapsed + seconds)
        self.limit(gp)

    def limit(self, gp):
        if self.flag(gp) == "YELLOW":
            gp.limit_caution()

    def flag(self, gp):
        if self.pending:
            return "RED"
        return "YELLOW" if gp.wheel_obstructions or gp.race.elapsed < self.yellow_until else "GREEN"

    def inspect(self, gp):
        """Read impacts after the damage director has retired damaged cars."""
        now = gp.race.elapsed
        cfg = gp.world_setup
        strikes = gp.reliability.incidents.crashes
        recovery = 0
        severe = False
        if strikes and strikes[-1].elapsed > self.incident_at:
            for hit in strikes:
                if hit.elapsed <= self.incident_at:
                    continue
                report = assessment(hit, gp.seed, cfg["safety"], cfg["facilities"])
                self.reports.append(report)
                if report.medical:
                    self.pull(gp, report.car, "Medical stop")
                recovery = max(recovery, report.recovery)
                severe = severe or report.medical >= 2 or report.speed >= 28
            self.incident_at = strikes[-1].elapsed
        if gp.race.done or self.pending or (not recovery and gp.steps % 120):
            return
        if not recovery and now - self.review_at < 22 and self.review_at >= 0:
            return
        water = max(gp.weather.sectors)
        hazard = sum(1 for h in gp.hazards if h.expires > now and h.radius >= .5)
        exposed = any(gp.stints[i].aquaplaning for i in gp.race.active)
        flooded = water > .82 and (exposed or gp.weather.rain > .77)
        if not (recovery or hazard >= 3 or flooded):
            return
        self.review_at = now
        self.risk = min(100, round(18*water + 9*hazard + 35*flooded + recovery*1.05 + 12*exposed))
        delay = recovery + 3*hazard + 16*flooded
        if severe or flooded or self.risk >= 61:
            self.suspend(gp, delay, "Incident recovery" if recovery else
                         "Standing water" if flooded else "Debris on track")
        else:
            self.caution(gp, min(18, 5 + .45*delay))
            self.extended = False
            self.log(gp, "Yellow flags. Slow for recovery crews.", True)

    def suspend(self, gp, delay, cause):
        self.stoppages += 1
        self.pending, self.extended = True, False
        self.delay = min(360, max(3, round(delay)))
        self.log(gp, f"Red flag. {cause}. Officials propose a {self.delay} min hold.", True)
        self.drivers(gp)
        gp.alert = True

    def drivers(self, gp):
        self.objectors = []
        cfg = gp.world_setup
        for i in gp.race.active:
            concern = cfg["caution"][i]
            limit = 79 - concern + (gp.field[i].aggression - .5) * 28 + 3*cfg["facilities"]
            if self.risk > limit:
                self.objectors.append(i)
        if self.objectors:
            names = ", ".join(gp.field[i].short for i in self.objectors)
            self.ballot = f"{names} seek a longer clearance."
        else:
            self.ballot = "All remaining drivers accept the restart."

    def dispute(self, gp):
        require(not self.extended and not gp.race.done, "Officials have already reviewed this decision.")
        self.disputes += 1
        self.extended = True
        if not self.pending:
            self.risk = min(100, round(max(gp.weather.sectors)*50 + 12*len(gp.hazards)
                                      + 24*(self.flag(gp) == "YELLOW")))
            self.review_at = gp.race.elapsed
        if self.risk < 38 and not self.objectors:
            self.log(gp, "Race director rejects the objection. No extra recovery time.")
            return
        self.conceded += 1
        if not self.pending:
            self.suspend(gp, 10 + len(gp.hazards), "Conditions reviewed")
        self.extended = True
        self.delay = min(540, self.delay+15)
        self.risk = max(0, self.risk-37)
        self.drivers(gp)
        self.log(gp, f"Review upheld. Marshals have {self.delay} minutes to clear the course.")

    def withdraw(self, gp):
        for i in list(gp.race.active):
            if gp.world_setup["owners"][i] == 0:
                self.pull(gp, i, "Withdrawn")
                self.withdrawn.append(i)
        if self.pending:
            self.drivers(gp)
        self.log(gp, "Your team withdrew from the race.")
        if gp.race.done:
            self.pending = False

    def release(self, gp):
        require(self.pending)
        # Drivers with unresolved objections decide individually whether to run.
        for i in self.objectors:
            concern = gp.world_setup["caution"][i]
            if i in gp.race.active and self.risk + concern > 95 + 12*gp.field[i].aggression:
                self.pull(gp, i, "Boycott")
                self.boycotts.append(i)
        self.minutes += self.delay
        self.pending = False
        self.delay = 0
        self.objectors.clear()
        self.ballot = ""
        gp.hazards.clear()
        if not gp.race.done:
            self.caution(gp, 6 + (4 if self.extended else 0))
            self.log(gp, "Race resumes under caution. Watch the marshal posts.")
        else:
            self.log(gp, "No cars remaining. Officials close the race.")
