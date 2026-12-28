"""The first GP1 aero regulations and the three constructors' drawing offices.

A spec describes the hardware built. The two incidence controls describe what
is on each car this weekend. A setting of zero leaves that surface in the van.
"""

import random
from dataclasses import asdict, replace

from .aerodynamics import Wing

BARE = (Wing(),) * 6
STAGES = ("Wingless", "High rear wing", "Front winglets", "Low wings")
SETTINGS = ("OFF", "LOW", "MED", "HIGH")
PROJECTS = ("aero", "aero-rig")
BUILD_ROUNDS = 2
PRICES = (0, 42, 34, 56)
MAX_QUALITY = 125


def low_rule(year, completed):
    """For the fictional calendar the height limit applies from round three."""
    return year > 1969 or (year == 1969 and completed >= 2)


def available_stage(year, completed, previous):
    if year < 1968:
        return 0
    if low_rule(year, completed):
        return 3
    return min(2, previous + 1)


def trim(wing):
    if not (wing.front or wing.rear):
        return "BARE"
    return f"F{wing.front} R{wing.rear}"


def encode_grid(grid):
    return [asdict(w) for w in grid]


def decode_grid(raw, year, completed):
    if not isinstance(raw, list) or len(raw) != 6:
        raise ValueError("Missing aerodynamic specifications.")
    grid = []
    for item in raw:
        if not isinstance(item, dict) or set(item) != {"stage", "front", "rear", "quality"}:
            raise ValueError("Invalid aerodynamic specification.")
        w = Wing(**item)
        if w.stage and (year < 1968 or low_rule(year, completed) != (w.stage == 3)):
            raise ValueError("Wing mounting does not meet these regulations.")
        if len(grid) % 2 and (w.stage, w.quality) != (grid[-1].stage, grid[-1].quality):
            raise ValueError("The two cars need the same wing design.")
        grid.append(w)
    return tuple(grid)


def decode_rounds(raw, year, count):
    if not isinstance(raw, list) or len(raw) != count:
        raise ValueError("Missing wing records.")
    return [decode_grid(row, year, i) for i, row in enumerate(raw)]


def standard(stage, quality=100):
    if stage == 0:
        return Wing()
    return Wing(stage, 0 if stage == 1 else 2, 2, quality)


def _complete_design(c, team, quality):
    office = c.season.technical[team]
    bonus = min(office.aero_bonus, MAX_QUALITY - quality)
    c.season.technical[team] = office.complete()
    return quality + bonus, bonus


class Programme:
    def __init__(self):
        self.wings = BARE
        self.rounds = []
        self.first = None

    @property
    def stage(self):
        return self.wings[0].stage

    def target(self, c):
        return available_stage(c.year, len(c.season.records), self.stage)

    def price(self, c, project):
        stage = self.target(c)
        cost = PRICES[stage] if stage != self.stage else 32
        return cost + (24 if project == "aero-rig" else 0)

    def blocker(self, c):
        if c.year < 1968:
            return "Research opens in the winter of 1968."
        if c.season.complete:
            return "The season has finished."
        if c.season.checkpoint is not None:
            return "Start research between race weekends."
        issue = c.project_issue("aero", BUILD_ROUNDS)
        if issue:
            return issue
        n = len(c.season.records)
        if c.year == 1969 and not c.winter and n < 2:
            return "New mounts are required from round 3. Wait for the new rules."
        if self.target(c) == self.stage and self.wings[0].quality == MAX_QUALITY:
            return "The current design is fully refined."
        return ""

    def commission(self, c, project):
        if project not in PROJECTS:
            raise ValueError("Unknown aero proposal.")
        blocked = self.blocker(c)
        if blocked:
            raise ValueError(blocked)
        price = self.price(c, project)
        if price > c.available:
            raise ValueError("Insufficient funds after contract reserves.")
        if not c.winter:
            c.schedule_project(project, BUILD_ROUNDS)
        c.funds -= price
        c._bind()
        stage = self.target(c)
        name = STAGES[stage] if stage != self.stage else "Wing refinement"
        label = "Rig" if project == "aero-rig" else "Workshop"
        c.journal.append(f"{name}   {label}   -£{price}k")
        if c.winter:
            self.deliver(c, project)
            c.factory.complete(project)

    def deliver(self, c, project):
        stage = self.target(c)
        old = self.wings[0]
        refine = stage == old.stage
        rig = project == "aero-rig"
        rng = random.Random(c.season.seed ^ (stage << 16) ^ (old.quality << 8) ^ len(c.season.records))
        if refine:
            gain = rng.randint(11, 18) if rig else rng.randint(4, 11)
            quality = min(MAX_QUALITY, old.quality + gain)
        else:
            quality = rng.randint(101, 116) if rig else rng.randint(78, 107)
            if old.stage:
                quality = max(quality, old.quality - 3)
        quality, bonus = _complete_design(c, 0, quality)
        tunnel_bonus = min(c.factory.wing_bonus, MAX_QUALITY - quality)
        quality += tunnel_bonus
        if refine:
            pair = tuple(replace(w, quality=quality) for w in self.wings[:2])
        else:
            pair = (standard(stage, quality),) * 2
        self.wings = pair + self.wings[2:]
        c.parts.issue_set(3)
        tunnel_note = f"   Wind tunnel +{tunnel_bonus} quality" if tunnel_bonus else ""
        c.journal.append(
            f"{STAGES[stage]}   Delivered to both cars   Staff +{bonus} quality"
            f"{tunnel_note}   Test before racing"
        )
        c._bind()

    def apply(self, c, pair):
        cp = c.season.checkpoint or {}
        if c.season.complete or "grid" in cp or "race" in cp:
            raise ValueError("The wings are locked for this grid.")
        if (
            len(pair) != 2
            or not self.stage
            or any(
                not isinstance(w, Wing) or (w.stage, w.quality) != (self.stage, self.wings[0].quality)
                for w in pair
            )
        ):
            raise ValueError("This wing design has not been built.")
        self.wings = tuple(pair) + self.wings[2:]
        c._bind()

    def _convert(self, c):
        converted = []
        for w in self.wings:
            if w.stage in (1, 2):
                w = replace(w, stage=3)
            converted.append(w)
        self.wings = tuple(converted)
        c.journal.append("R03   Height limit in force. High wings replaced by low body mounts.")

    def new_year(self, c):
        self.rounds = []
        if c.year == 1968:
            c.journal.append("1968   Engineers propose an inverted wing to improve grip at speed.")
        if c.year == 1969:
            c.journal.append(
                "1969   High rear wings prohibited from round 3. Low mounts supplied free."
            )
        if c.year >= 1970:
            self._rivals(c, 0)

    def _rivals(self, c, n):
        """A public debut accelerates rivals' work, never changes completed races."""
        if c.year < 1968 or n == 12:
            return
        wings = list(self.wings)
        world = getattr(c, "world", None)
        for team in (1, 2):
            if world and not self.first and team not in world.innovation.wing_pioneers:
                # A laboratory unwilling to risk the first inverted foil can
                # still follow a successful public debut in a later season.
                continue
            rng = random.Random(c.seed ^ (team * 9173))
            # Alternate which engineering team gets the first opportunity.
            lead = 1 + (c.seed % 2)
            delay = 1 if team == lead else 4
            debut = delay + rng.randrange(2)
            if self.first:
                debut = min(debut, self.first[1] + (1 if team == lead else 2))
            if low_rule(c.year, n):
                target = 3
            elif c.year > 1968 or n >= debut + 3:
                target = 2
            elif n >= debut:
                target = 1
            else:
                target = 0
            previous = wings[team * 2]
            if target <= previous.stage:
                continue
            quality = rng.randint(84, 107) if target == 1 else rng.randint(96, 116)
            quality, bonus = _complete_design(c, team, quality)
            w = standard(target, quality)
            wings[team * 2 : team * 2 + 2] = [w, replace(w, rear=1 if target == 1 else 3)]
            c.journal.append(
                f"R{n + 1:02}   {c.teams[team]} introduced {STAGES[target].lower()}   Staff +{bonus} quality"
            )
        self.wings = tuple(wings)

    def finish_round(self, c, *, prototype=False):
        n = len(c.season.records)
        self.rounds.append(self.wings)
        if self.first is None:
            for i, w in enumerate(self.wings):
                if w.front or w.rear or (i == 0 and prototype):
                    self.first = (c.year, n, i // 2)
                    c.journal.append(f"R{n:02}   First GP1 wing raced by {c.teams[i // 2]}")
                    break
        if c.year == 1969 and n == 2:
            self._convert(c)
        self._rivals(c, n)

    def to_dict(self):
        return {
            "wings": encode_grid(self.wings),
            "rounds": [encode_grid(row) for row in self.rounds],
            "first": self.first,
        }

    @classmethod
    def restore(cls, c, raw):
        model = cls()
        n = len(c.season.records)
        if raw is None:
            # v0.9 careers and already-qualified grids keep their original bare cars.
            model.rounds = [BARE] * n
            return model
        model.wings = decode_grid(raw["wings"], c.year, n)
        model.rounds = decode_rounds(raw["rounds"], c.year, n)
        if raw["first"] is not None:
            y, r, i = raw["first"]
            if not (
                type(y) is type(r) is type(i) is int
                and 1968 <= y <= c.year
                and 1 <= r <= (n if y == c.year else 12)
                and 0 <= i < 3
            ):
                raise ValueError("Invalid wing debut.")
            model.first = (y, r, i)
        grids = [year.fitments for year in c.history] + [model.rounds]
        first = next(
            (
                (year, rnd, car // 2)
                for year, rounds in enumerate(grids, c.year - len(c.history))
                for rnd, grid in enumerate(rounds, 1)
                for car, wing in enumerate(grid)
                if wing.fitted
            ),
            None,
        )
        world = getattr(c, "world", None)
        if world:
            debut = min(((a.year, a.round, 0) for f in world.briefs.files if f.batch and f.race_drawing.stage
                         for a in f.batch.starts), default=None)
            if debut and (not first or debut < first):
                first = debut
        if model.first != first:
            raise ValueError("Wing debut differs from race records.")
        return model
