"""Independent circuit accounts, UBV host contracts and off-season works."""

from dataclasses import dataclass, field
from functools import lru_cache
from math import isfinite
from pathlib import Path
from random import Random

import pygame as pg

from .. import kerbs
from ..pack import grid
from ..track import Track
from ..venue_course import APRON, CHICANE, can_build
from ..venue_course import prepare as build_layout
from .records import label, require
from .ruleset import circuit_path

ASSETS = Path(__file__).resolve().parents[2] / "circuits"
PROJECTS = ("Facilities", "Runoff", "Chicane")
COSTS = {"Facilities": 30, "Runoff": 25, "Chicane": 55}
WORKS = APRON | CHICANE

__all__ = ["Venues", "action", "prepare", "render"]


def prepare(track, level=0):
    """Survey the finished road once for racing, art, training and lap trials."""
    build_layout(track, level)
    kerbs.prepare(track)


def _name(stem):
    return stem.replace("_", " ")


@lru_cache(maxsize=96)
def _survey(path, changed, size):
    track = Track(path)
    grid(track)
    return can_build(track)


def _inspect(path):
    info = path.stat()
    return _survey(path, info.st_mtime_ns, info.st_size)


def _suitable(c, stem, assets=ASSETS):
    try:
        return _inspect(circuit_path(assets, stem, c.world.home))
    except (OSError, ValueError):
        return False


@dataclass
class Operator:
    name: str
    cash: int
    facilities: int = 0
    works: int = 0
    mandate: int = 0
    report_year: int = 0
    incidents: int = 0
    revenue: int = 0
    expenses: int = 0
    race_year: int = 0
    contract: int = 0
    fee: int = 0
    grant: int = 0
    score: int = 0
    backing: int = 0
    pledged: str = ""
    contribution: int = 0
    news: str = ""

    def validate(self):
        require(label(self.name, 72))
        require(0 <= self.facilities <= 3 and 0 <= self.works <= WORKS and 0 <= self.mandate <= 100)
        require(all(y == 0 or y >= 1967 for y in (self.report_year, self.race_year, self.contract)))
        require((self.report_year > 0) == (self.incidents > 0))
        require(min(self.revenue, self.expenses, self.incidents, self.fee, self.grant, self.backing) >= 0)
        require(0 <= self.fee <= 60 and 0 <= self.grant <= 60 and -300 <= self.score <= 300)
        require(self.pledged in ("", *PROJECTS) and bool(self.pledged) == bool(self.contribution))
        if self.pledged:
            require(self.contribution == self.cost(self.pledged) // 3 and not self.complete(self.pledged))
        require(len(self.news) <= 150)

    def book(self, *, income=0, cost=0):
        self.revenue += income
        self.expenses += cost
        self.cash += income - cost

    def complete(self, project):
        if project == "Facilities":
            return self.facilities == 3
        return bool(self.works & (APRON if project == "Runoff" else CHICANE))

    def cost(self, project):
        return COSTS[project] + (7 * self.facilities if project == "Facilities" else 0)

    def build(self, project):
        self.book(income=self.contribution if self.pledged == project else 0, cost=self.cost(project))
        if project == "Facilities":
            self.facilities += 1
            self.mandate = max(0, self.mandate - 18)
        elif project == "Runoff":
            self.works |= APRON
            self.mandate = max(0, self.mandate - 34)
        else:
            self.works |= CHICANE
            self.mandate = max(0, self.mandate - 62)
        if self.pledged == project:
            self.pledged = ""
            self.contribution = 0
        self.news = f"{project} certified for the new season."


@dataclass
class Venues:
    operators: dict[str, Operator] = field(default_factory=dict)
    year: int = 0
    endorsement: str = ""

    def validate(self):
        require(self.year == 0 or self.year >= 1967)
        require(bool(self.operators) == bool(self.year))
        require(not self.operators or 12 <= len(self.operators) <= 36)
        require(all(label(s, 36) for s in self.operators))
        require(not self.endorsement or self.endorsement in self.operators)
        for venue in self.operators.values():
            require(max(venue.contract, venue.race_year, venue.report_year) <= self.year)

    def validate_career(self, c):
        if not self.operators:
            return
        require(self.year == c.year and self.operators.keys() == c.world.config.venues.keys())
        reg = c.season.register
        require(reg is not None and len(set(reg.calendar)) == 12 and set(reg.calendar) == {
            stem for stem, venue in self.operators.items() if venue.contract == self.year
        })
        require(reg.layouts == {stem: self.operators[stem].works for stem in reg.calendar
                                if self.operators[stem].works})

    def _initial(self, c, *, opening=True):
        cfg = c.world.config
        calendar = c.season.register.calendar
        for stem, host in cfg.venues.items():
            nation = cfg.countries[host]
            rng = Random(f"{c.seed}/{stem}/promoter")
            cash = 23 + 5 * nation.industry + 4 * nation.tradition + rng.randrange(21)
            venue = self.operators[stem] = Operator(
                f"{_name(stem)} Motor Club", cash, int(rng.randrange(3) == 0),
                c.season.register.layouts.get(stem, 0),
            )
            venue.backing = sum(n.bloc == nation.bloc for n in cfg.countries)
            if stem in calendar:
                venue.contract = c.year
                venue.fee = 6 + nation.industry
                venue.grant = 5 + (5 - nation.industry)
                venue.news = "UBV contract ratified."
                if opening:
                    venue.book(income=venue.grant, cost=venue.fee)
            else:
                venue.news = "Available as a reserve."
        self.year = c.year

    def _works(self, c, stem, venue, incumbent):
        cfg = c.world.config
        nation = cfg.countries[cfg.venues[stem]]
        venue.book(income=10 + 3 * nation.industry + 2 * nation.tradition,
                   cost=16 + 2 * venue.facilities)
        if venue.pledged:
            project = venue.pledged
            if (venue.cash + venue.contribution >= venue.cost(project)
                    and (project != "Chicane" or _suitable(c, stem))):
                venue.build(project)
                return
            credit = venue.contribution
            venue.pledged, venue.contribution = "", 0
            treasury = getattr(c.world, "treasury", None)
            reason = f"{_name(stem)} works deposit refunded"
            if treasury is not None:
                treasury.credit(c, credit, reason, revenue=False)
            else:
                c.funds += credit
                c.journal.append(f"{reason}   +£{credit}k")
            venue.news = "Co-funded project could not be commissioned."
        if venue.mandate:
            order = ("Chicane", "Runoff", "Facilities") if venue.mandate >= 55 else ("Runoff", "Facilities")
        elif not incumbent or venue.cash >= 95:
            order = ("Facilities", "Runoff")
        else:
            return
        for project in order:
            if venue.complete(project) or venue.cash - venue.cost(project) < 9:
                continue
            if project == "Chicane" and not _suitable(c, stem):
                continue
            venue.build(project)
            return
        relief = min(venue.mandate, 24, max(0, venue.cash - 12) * 2)
        if relief and venue.works:
            venue.book(cost=(relief + 1) // 2)
            venue.mandate -= relief
            venue.news = "Barrier and recovery equipment repairs passed inspection."

    def _bid(self, c, stem, venue, incumbent):
        world = c.world
        cfg = world.config
        host = cfg.venues[stem]
        nation = cfg.countries[host]
        blocs = {i for i, club in enumerate(cfg.countries) if club.bloc == nation.bloc}
        allies = getattr(getattr(world, "federation", None), "allies", ())
        if stem == self.endorsement:
            blocs.update(i for i, club in enumerate(cfg.countries) if club.bloc == cfg.countries[world.base].bloc)
            blocs.update(allies)
        venue.backing = len(blocs)
        # A promoter offers a sanction fee and seeks a guarantee for long
        # haul and capital costs. Club votes partly underwrite guarantees.
        acceptable = 7 + min((c.year - 1967) // 8, 5) + max(0, venue.mandate - 28) // 10
        offer = 5 + nation.industry + nation.tradition + max(0, venue.cash - 26) // 14
        venue.fee = min(26, offer, max(0, venue.cash - 8))
        demand = 5 + (5 - nation.industry) + min(8, cfg.distance(world.base, host) // 1600)
        venue.grant = min(demand, 5 + 2 * venue.backing + venue.facilities)
        liquidity = max(-16, min(14, (venue.cash - venue.fee + venue.grant - 12) // 3))
        venue.score = (
            8 * nation.tradition + 6 * venue.facilities + 8 * bool(venue.works & APRON)
            + 8 * bool(venue.works & CHICANE) + 5 * venue.backing
            + liquidity + 10 * incumbent + venue.fee - acceptable - venue.grant // 2
            - 2 * venue.mandate
        )
        return venue.fee >= acceptable and venue.mandate < 45

    def open_season(self, c):
        reg = c.season.register
        if not self.operators:
            self._initial(c)
            return
        if self.year == c.year:
            return
        require(c.year == self.year + 1)
        cfg = c.world.config
        prior = [stem for stem in cfg.venues if self.operators[stem].contract == self.year]
        calendar = c.history[-1].season.calendar if c.history else cfg.calendar
        require(set(calendar) == set(prior))
        admissible = {}
        closed = {}
        available = []
        for stem, venue in self.operators.items():
            try:
                path = circuit_path(ASSETS, stem, c.world.home)
                # A bid for a new host needs a usable grid. A registered
                # diversion also needs space when a local map is changed.
                if stem not in prior or venue.works & CHICANE:
                    survey = _inspect(path)
                    if not survey and venue.works & CHICANE:
                        continue
            except (OSError, ValueError):
                continue
            available.append(stem)
        require(len(available) >= 12, "Circuit files are missing from the UBV host register.")
        for stem in available:
            venue = self.operators[stem]
            self._works(c, stem, venue, stem in prior)
            bids = admissible if self._bid(c, stem, venue, stem in prior) else closed
            bids[stem] = venue
        ranked = sorted(admissible, key=lambda t: (-admissible[t].score, t))
        ranked += sorted(closed, key=lambda t: (-closed[t].score, t))
        hosts = set(ranked[:12])
        newcomers = iter(stem for stem in ranked[:12] if stem not in prior)
        reg.calendar = [stem if stem in hosts else next(newcomers) for stem in calendar]
        for stem, venue in self.operators.items():
            if stem in hosts:
                venue.contract = c.year
                venue.book(income=venue.grant, cost=venue.fee)
                if stem in closed:
                    venue.news = "Provisional licence. The UBV requires further safety or funding guarantees."
                elif stem not in prior:
                    action = f"{_name(stem)} wins a Grand Prix contract"
                    venue.news = action + "."
                    c.journal.append(action)
            elif stem in prior:
                action = f"{_name(stem)} loses its Grand Prix contract"
                venue.news = action + "."
                c.journal.append(action)
        reg.layouts = {stem: self.operators[stem].works for stem in reg.calendar if self.operators[stem].works}
        self.year, self.endorsement = c.year, ""

    def finish(self, c, gp, result):
        if not self.operators:
            self._initial(c, opening=False)
        stem = result.track
        venue = self.operators[stem]
        if venue.race_year == c.year:
            return
        cfg = c.world.config
        nation = cfg.countries[cfg.venues[stem]]
        gates = 37 + 4 * nation.tradition + 5 * venue.facilities
        if result.weather != "DRY":
            gates -= 5
        if result.winner is None:
            gates -= 12
        closing = 39 + 2 * venue.facilities + min(12, venue.mandate // 8)
        venue.book(income=gates, cost=closing)
        venue.race_year = c.year
        venue.news = f"Grand Prix accounts   £{gates}k receipts   £{closing}k operating cost."

    def investigate(self, c, stem, severity):
        require(type(severity) in (int, float) and isfinite(severity) and 0 <= severity <= 1)
        if not severity:
            return
        if not self.operators:
            self._initial(c, opening=False)
        venue = self.operators[stem]
        observation = max(1, round(severity * 100))
        venue.mandate = min(100, max(venue.mandate, observation) + min(12, venue.mandate // 5))
        venue.incidents += 1
        venue.report_year = c.year
        venue.news = f"UBV investigation   safety penalty {venue.mandate}."
        c.journal.append(f"{_name(stem)} under investigation   UBV orders circuit works")

    def safety(self, c, stem):
        venue = self.operators.get(stem)
        if venue is None:
            return 0
        installed = c.season.register.layouts.get(stem, 0) if c.season.register else 0
        return min(3, venue.facilities + bool(installed & APRON) + bool(installed & CHICANE))

    def finance(self, c, stem, project, assets=ASSETS):
        require(not c.season.checkpoint, "Works negotiations close during a Grand Prix.")
        venue = self.operators[stem]
        require(project in PROJECTS and not venue.complete(project), "That project is complete.")
        require(not venue.pledged, "This operator already has an approved works order.")
        require(project != "Chicane" or _suitable(c, stem, assets),
                "The survey found no safe place for a chicane.")
        cost = venue.cost(project)
        deposit = cost // 3
        require(venue.cash >= cost - deposit, "The operator cannot fund its share of the works.")
        treasury = getattr(c.world, "treasury", None)
        reason = f"{_name(stem)} {project.lower()} contribution"
        if treasury is not None:
            treasury.draw(c, deposit, reason)
        else:
            require(c.available >= deposit, "Insufficient uncommitted funds.")
            c.funds -= deposit
            c.journal.append(f"{reason}   -£{deposit}k")
        venue.pledged, venue.contribution = project, deposit
        venue.news = f"{project} co-funded. Construction is due during the winter."
        return venue.news

    def endorse(self, c, stem):
        require(not c.season.checkpoint, "Hosting negotiations close during a Grand Prix.")
        require(stem in self.operators)
        release = stem == self.endorsement
        self.endorsement = "" if release else stem
        msg = f"{_name(stem)} hosting endorsement {'withdrawn' if release else 'filed for next season'}."
        c.journal.append(msg)
        return msg


def _selected(b):
    venues = b.career.world.venues
    stems = list(venues.operators)
    return stems[b.knobs.get("venue-select", 0) % len(stems)]


def render(b, s, page):
    c = b.career
    world = c.world
    venues = world.venues
    s.title(page, f"{c.year}   /   UBV")
    if not venues.operators:
        s.write("The host register opens with the next season.", 317, 270, 22, "strong")
        return
    stem = _selected(b)
    venue = venues.operators[stem]
    nation = world.config.countries[world.config.venues[stem]]
    s.switch("venue-select", _name(stem), 317, 241, 543, keys=True)
    s.write(f"{nation.name}   /   {nation.bloc} bloc", 1220, 261, 18, "code", s.theme.accent, "right", 345)
    locked = bool(c.season.checkpoint)
    if page == "Hosting rights":
        round_number = (c.season.calendar.index(stem) + 1) if stem in c.season.calendar else None
        s.metric("Operating balance", f"£{venue.cash}k", 317, 307, 290)
        s.metric("Current calendar", f"Round {round_number:02}" if round_number else "Reserve", 627, 307, 290)
        s.metric("Bid backing", f"{venue.backing} clubs", 937, 307, 283)
        s.row("Promoter", venue.name, 317, 422, 903)
        s.row("Last terms", f"£{venue.fee}k sanction fee   /   £{venue.grant}k grant", 317, 460, 903)
        s.row("Accounts to date", f"£{venue.revenue}k receipts   /   £{venue.expenses}k costs", 317, 498, 903)
        s.write(venue.news, 317, 548, 17, "body", width=903)
        chosen = venues.endorsement == stem
        s.button("venue-endorse", 317, 589, 367, 47, "WITHDRAW ENDORSEMENT" if chosen else "ENDORSE HOST BID",
                 pg.K_RETURN, locked=locked, selected=chosen, primary=not chosen)
        caption = f"Backing    {_name(venues.endorsement)}" if venues.endorsement else "Request backing from allied clubs."
        s.write(caption, 716, 613, 16, "code", s.theme.accent, width=494)
    else:
        s.metric("Safety facilities", f"{venue.facilities} / 3", 317, 307, 290)
        s.metric("Operating balance", f"£{venue.cash}k", 627, 307, 290)
        s.metric("Safety penalty", f"{venue.mandate} / 100" if venue.mandate else "None", 937, 307, 283)
        for i, (project, detail) in enumerate(zip(PROJECTS, (
            "Medical and recovery facilities",
            "High-grip paved escape apron",
            "Slower straight with its own timing gate",
        ), strict=True)):
            y = 422 + i * 53
            s.write(project, 317, y, 19, "strong", width=140)
            s.write(detail, 470, y, 16, "body", width=392)
            cost = venue.cost(project) // 3
            allowed = not venue.complete(project) and not venue.pledged and not locked
            surveyed = project != "Chicane" or not allowed or _suitable(c, stem, b.assets)
            label_text = f"CO-FUND    £{cost}k"
            if venue.pledged == project:
                label_text = "APPROVED FOR WINTER"
            elif venue.complete(project):
                label_text = "INSTALLED"
            elif not surveyed:
                label_text = "NO SAFE CORRIDOR"
            elif venue.cash < venue.cost(project) - cost:
                label_text = "OPERATOR SHARE UNFUNDED"
            s.button("venue-fund-" + project, 903, y - 19, 317, 39, label_text,
                     locked=not (allowed and surveyed and venue.cash >= venue.cost(project) - cost
                                 and c.available >= cost))
            s.line(317, y + 22, 1220, y + 22)
        s.write(venue.news, 317, 603, 17, "body", width=903)
        s.write("Construction and new contracts take effect with the next calendar.",
                317, 639, 16, "code", s.theme.accent, width=903)


def action(b, cmd, page):
    c = b.career
    venues = c.world.venues
    if cmd in ("venue-select-", "venue-select+"):
        b.knobs["venue-select"] = b.knobs.get("venue-select", 0) + (1 if cmd.endswith("+") else -1)
        return None
    if cmd == "venue-endorse" and page == "Hosting rights":
        return venues.endorse(c, _selected(b))
    if cmd.startswith("venue-fund-") and page == "Circuit works":
        return venues.finance(c, _selected(b), cmd.removeprefix("venue-fund-"), b.assets)
    return None
