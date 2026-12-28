"""The GP1 press corps, its interviews and the archived editions."""

from dataclasses import dataclass, field
from random import Random

from ..commentary import booth
from .records import label, require
from .sponsors import started

TABS = ("Newsroom", "Interviews", "Press archive")
SOURCES = (
    ("Club stewards", 86, "Checks the paperwork and asks for evidence."),
    ("Mechanics' benches", 66, "Looks for the human story inside the works."),
    ("Sponsor hospitality", 56, "Writes about money and prefers an on-record answer."),
    ("Pit lane marshals", 75, "Follows the drivers and trusts a clear account."),
)
FIRST_NAMES = ("Inez", "Colin", "Mara", "Hugo", "Elin", "Dario", "Ruth", "Sana", "Celia", "Teo", "Mina")
LAST_NAMES = ("Crane", "Voss", "Oakes", "Bisset", "Lund", "Ferro", "Dalca", "Ives", "March", "Alves", "Holt")
CHOICES = (
    ("records", "Release the records", "Let the garage log settle the claim."),
    ("crew", "Back the crew", "Praise the crew publicly and keep the log private."),
    ("decline", "Decline interview", "Keep the team out of the interview. The outlet can still file."),
)
KINDS = ("Bulletin", "Race report", "Rumour", "Interview", "Confirmation", "Correction")


@dataclass
class Reporter:
    name: str
    country: int
    source: int
    since: int
    until: int
    reputation: int
    relationship: int = 0
    verified: int = 0
    errors: int = 0

    def validate(self):
        require(label(self.name, 40) and 0 <= self.country < 24 and self.source in range(len(SOURCES)))
        require(1950 <= self.since < self.until and 0 <= self.reputation <= 100)
        require(-40 <= self.relationship <= 40 and min(self.verified, self.errors) >= 0)


@dataclass(frozen=True)
class Edition:
    year: int
    round: int
    kind: str
    outlet: str
    author: str
    venue: str
    headline: str
    body: list[str]
    impact: str = ""

    def validate(self):
        require(self.year >= 1967 and 0 <= self.round <= 12 and self.kind in KINDS)
        require(all(label(t, 140) for t in (self.outlet, self.author, self.venue, self.headline)))
        require(1 <= len(self.body) <= 4 and all(label(t, 512) for t in self.body))


@dataclass
class Interview:
    edition: int
    reporter: int
    question: str
    evidence: str
    accurate: bool
    sponsor: str
    reply: str = ""

    def validate(self):
        require(min(self.edition, self.reporter) >= 0)
        require(label(self.question, 120) and label(self.evidence, 256))
        require(self.reply in ("", "records", "crew", "decline"))


@dataclass
class Press:
    reporters: list[Reporter] = field(default_factory=list)
    archive: list[Edition] = field(default_factory=list)
    interview: Interview | None = None
    morale: int = 0

    def validate(self):
        require(-24 <= self.morale <= 24)
        require([p.since for p in self.reporters] == sorted({p.since for p in self.reporters}))
        dates = [(e.year, e.round) for e in self.archive]
        require(dates == sorted(dates))
        q = self.interview
        if q:
            require(q.edition < len(self.archive) and q.reporter < len(self.reporters))
            item = self.archive[q.edition]
            require(item.kind in ("Rumour", "Race report") and item.author == self.reporters[q.reporter].name)
            require(item.kind == "Rumour" or not q.reply)


def active(c):
    return [i for i, p in enumerate(c.world.press.reporters) if p.since <= c.year < p.until]


def _outlet(c, p):
    country = c.world.config.countries[p.country]
    mastheads = ("Motor Gazette", "Motoring Wire", "Grand Prix Desk")
    return f"{country.capital} {mastheads[int(c.year >= 1978) + int(c.year >= 1990)]}"


def open_season(c):
    w = c.world
    state = w.press
    if state.archive and state.archive[-1].year == c.year:
        return
    state.interview = None
    state.morale = 0
    rng = Random(c.seed ^ 0x44C)
    new = []
    # Staggered careers keep the same bylines in the paddock across many years.
    for i, year in enumerate(range(1957, c.year + 1, 5)):
        country = rng.randrange(len(w.config.countries))
        source = (i + c.seed) % len(SOURCES)
        until = year + 12 + rng.randrange(6)
        if i < len(state.reporters):
            continue
        name = f"{FIRST_NAMES[i % len(FIRST_NAMES)]} {LAST_NAMES[(i + i // len(FIRST_NAMES)) % len(LAST_NAMES)]}"
        state.reporters.append(Reporter(name, country, source, year, until, SOURCES[source][1] - 8))
        new.append(name)
    lead, analyst = booth(c.year)
    state.archive.append(Edition(
        c.year, 0, "Bulletin", "GP1 Press Office", "Accreditation desk", "Winter register",
        "The season's press credentials",
        [f"{lead.name} and {analyst.name} take the commentary microphones.",
         "On the press roll: " + ", ".join(state.reporters[i].name for i in active(c)) + "."]
        + (["New credentials issued to " + ", ".join(new) + "."] if new else []),
    ))


def validate_career(c):
    state = c.world.press
    cfg = c.world.config
    require(all(p.country < len(cfg.countries) and p.since <= c.year for p in state.reporters))
    require(c.world.founded or not (state.reporters or state.archive or state.interview or state.morale))
    rounds = {c.year: len(c.season.records), **{1967 + i: len(y.season.records) for i, y in enumerate(c.history)}}
    require(all(e.year in rounds and e.round <= rounds[e.year] for e in state.archive))
    if state.interview:
        q = state.interview
        require(q.reporter in active(c) and bool(c.season.records))
        require(state.archive[q.edition].year == c.year and state.archive[q.edition].round == len(c.season.records))
        require(not q.sponsor or any(s.name == q.sponsor for s in cfg.sponsors))


def _clamp(n, lo, hi):
    return min(hi, max(lo, n))


def _apply(c, p, sponsor, morale, goodwill, patron, access=0):
    w = c.world
    state = w.press
    before = state.morale
    state.morale = _clamp(before + morale, -24, 24)
    balance = w.treasury.goodwill
    w.treasury.change(goodwill)
    trust = p.relationship
    p.relationship = _clamp(trust + access, -40, 40)
    parts = [f"Morale {state.morale-before:+d}", f"Goodwill {w.treasury.goodwill-balance:+d}"]
    if sponsor:
        prior = w.sponsors.reputation.get(sponsor, 0)
        w.sponsors.change(sponsor, patron)
        parts.append(f"{sponsor} {w.sponsors.reputation[sponsor]-prior:+d}")
    if access:
        parts.append(f"Press access {p.relationship-trust:+d}")
    return "   /   ".join(parts)


def _sponsor(c, reporter):
    w = c.world
    if not w.sponsors.active:
        return ""
    deal = max(w.sponsors.active,
               key=lambda d: (w.config.sponsors[d.sponsor].nation == reporter.country, d.retainer))
    return w.config.sponsors[deal.sponsor].name


def _file(c, kind, p, venue, headline, body, impact=""):
    state = c.world.press
    state.archive.append(Edition(c.year, len(c.season.records), kind, _outlet(c, p), p.name,
                                 venue, headline, body, impact))


def _verify(c, q, *, release=False):
    state = c.world.press
    original = state.archive[q.edition]
    p = state.reporters[q.reporter]
    if q.accurate:
        p.verified += 1
        p.reputation = min(100, p.reputation + 3)
        kind, headline = "Confirmation", "Garage log confirms the retirement"
        effects = (0, 2, 3, 5) if release else (-1, -1, -2, 0)
    else:
        p.errors += 1
        p.reputation = max(0, p.reputation - 8)
        kind, headline = "Correction", "We withdraw our engine failure report"
        effects = (3, 4, 6, 3) if release else (1, 2, 3, 0)
    impact = _apply(c, p, q.sponsor, *effects)
    timing = "The team has opened the garage log." if release else "The garage log has now cleared publication."
    _file(c, kind, p, original.venue, headline,
          [f"This follows our report after round {original.round}. {timing}", q.evidence], impact)
    if not release:
        c.journal.append(f"Press   {p.name}   {headline}")
    state.interview = None
    return impact


def _engine_fault(reason):
    reason = reason.casefold()
    return any(term in reason for term in (
        "engine", "oil pump", "oil pressure", "coolant", "piston", "crank", "bearing", "valve", "head gasket"
    ))


def _claims(c, p, idx, result, ours, venue, rng):
    w = c.world
    reg = c.season.register
    state = w.press
    team = reg.teams[0]
    failures = [i for i in ours if result.finish[i] is None and _engine_fault(result.reasons[i])]
    reliability = _clamp((SOURCES[p.source][1] + p.reputation) // 2 + p.relationship // 4, 30, 95)
    accurate = bool(failures)
    sponsor = _sponsor(c, p)
    # If a contributor's tip is bad, a trusted principal and a careful outlet
    # are more likely to get it checked before it becomes a printed allegation.
    if accurate or rng.randrange(100) >= reliability:
        if accurate:
            i = failures[0]
            person = reg.names[result.entry.people[i]]
            evidence = f"The crew recorded {result.reasons[i].lower()} as the cause of {person}'s retirement."
        else:
            evidence = f"The garage log records no engine-related retirement for {team} at {venue}."
        impact = _apply(c, p, sponsor, -3, -3 + int(p.country == w.base), -5)
        _file(c, "Rumour", p, venue, f"Engine trouble alleged at {team}",
              [f"A tip from {SOURCES[p.source][0].lower()} points to an engine-related retirement.",
               "The outlet has requested comment and is awaiting the team's garage log."], impact)
        c.journal.append(f"Press   {p.name} asks about alleged engine trouble   /   F4 Media")
        question = "Can you account for the reported engine failure?"
    else:
        finishers = sum(result.finish[i] is not None for i in ours)
        evidence = f"The race log shows {finishers} of the team's {len(ours)} entries reached the flag."
        question = "What would you tell the people who built your cars this weekend?"
    state.interview = Interview(len(state.archive) - 1, idx, question, evidence, accurate, sponsor)


def finish(c, gp, result):
    """File the round after its classification has been added to the register."""
    w, s = c.world, c.season
    state = w.press
    if not state.reporters:
        open_season(c)
    n = len(s.records)
    if state.archive and (state.archive[-1].year, state.archive[-1].round) == (c.year, n):
        return
    state.morale = int(state.morale * .65)
    q = state.interview
    if q:
        if state.archive[q.edition].kind == "Rumour":
            _verify(c, q)
        else:
            state.interview = None
    venue = result.track.replace("_", " ")
    host = w.config.venues[result.track]
    reg, entry = s.register, result.entry
    rng = Random(f"{c.seed}/press/{c.year}/{n}")
    idx = max(active(c), key=lambda i: rng.randrange(8) + 2 * (state.reporters[i].country == host)
              + state.reporters[i].relationship // 12)
    p = state.reporters[idx]
    podium = [i for i in result.order[:3] if result.finish[i] is not None]
    ours = [i for i in result.order if entry.owners[i] == 0]
    team = reg.teams[0]
    drivers = [reg.names[i] for i in entry.people]
    lead, _ = booth(c.year)
    if podium:
        winner = podium[0]
        short = drivers[winner].split()[-1]
        headline = f"{drivers[winner]} wins at {venue}"
        body = [f"{reg.teams[entry.owners[winner]]} takes the flag. {lead.name}'s verdict from the booth:",
                f'“{lead.verdict.format(a=short)}”']
    else:
        headline, body = f"No finisher at {venue}", ["The classification recorded no driver at the flag."]
    best = next((i for i in ours if result.finish[i] is not None), None)
    if best is None:
        body.append(f"{team} had {sum(bool(started(result, i)) for i in ours)} starters and no finisher.")
    else:
        rank = result.order.index(best) + 1
        body.append(f"{team}'s first finisher was {drivers[best]} in P{rank}.")
    home = next((i for i in result.order if w.nation(c, reg.drivers[entry.people[i]]) == p.country
                 and result.finish[i] is not None), None)
    if home is not None:
        home_country = w.config.countries[p.country].name
        body.append(f"The {home_country} desk followed {drivers[home]} home in P{result.order.index(home)+1}.")
    _file(c, "Race report", p, venue, headline, body)
    if n % 3 == 1:
        _claims(c, p, idx, result, ours, venue, rng)


def respond(c, reply):
    state = c.world.press
    q = state.interview
    require(not c.season.checkpoint, "Press answers are filed between weekends.")
    require(q and not q.reply and reply in ("records", "crew", "decline"), "The interview has closed.")
    source = state.archive[q.edition]
    p = state.reporters[q.reporter]
    rumour = source.kind == "Rumour"
    q.reply = reply
    if reply == "records":
        text = "Here is our garage log. You can print the figures."
        impact = _apply(c, p, q.sponsor, 0, 2, 3, 5) if not rumour else "Garage log released for verification."
    elif reply == "crew":
        text = "I back the people in our garage. Their work got us here and I stand by them."
        access = 4 if p.source in (1, 3) else -2 if rumour else 1
        impact = _apply(c, p, q.sponsor, 6, 1, 1 if not rumour else 0, access)
    else:
        text = "The principal declined to be interviewed."
        impact = _apply(c, p, q.sponsor, 0, 0, 0, -4)
    _file(c, "Interview", p, source.venue, "The principal's response", [q.question, text], impact)
    if reply == "records" and rumour:
        impact = _verify(c, q, release=True)
    elif not rumour:
        state.interview = None
    c.journal.append(f"Press   {p.name}   {impact}")
    return impact


def specification(c):
    return {"press_morale": c.world.press.morale} if c.world.press.morale else {}


def fit(run):
    pulse = (run.world_setup or {}).get("press_morale", 0)
    if pulse:
        for car, entrant in zip(run.cars, run.world_setup["owners"], strict=True):
            if entrant == 0:
                car.mind.morale = _clamp(car.mind.morale + pulse / 200, 0.0, 1.0)
                car.mind.assess()


def render(b, s, page):
    from .press_pages import render as draw

    draw(b, s, page)


def action(b, cmd, page):
    from .press_pages import action as change

    return change(b, cmd, page)
