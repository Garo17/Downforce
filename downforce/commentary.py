"""The live Grand Prix booth. Read the timing desk, never write to the race."""

import random
from dataclasses import dataclass
from itertools import combinations, pairwise

from .commentary_words import NAMES
from .speech_timing import speech_seconds


@dataclass(frozen=True, slots=True)
class Presenter:
    name: str
    timing: float
    opening: str
    move: str
    verdict: str
    opinion: str


# The lead calls the action. The second microphone has a different racing philosophy.
BOOTH = (
    (
        Presenter(
            "Bert Vale",
            0.89,
            "Off they go!",
            "Good heavens, {a} takes the lead!",
            "Hats off to {a}! Victory!",
            "Give me a driver with the nerve to go first.",
        ),
        Presenter(
            "Jo Finch",
            1.01,
            "Watch the inside line.",
            "I prefer the inside line.",
            "Neatly done by {a}.",
            "I like a patient driver. Let the other car wear out its tyres.",
        ),
    ),
    (
        Presenter(
            "Nell Reed",
            0.84,
            "Stand by for thunder!",
            "What a turn up! {a} leads!",
            "Ring the bell! {a} wins!",
            "I love a late move. Give them no time to think.",
        ),
        Presenter(
            "Len Pike",
            0.98,
            "Watch the tyres.",
            "I would shut the door.",
            "That will do for {a}.",
            "I would take track position over fresh tyres.",
        ),
    ),
    (
        Presenter(
            "Max Rowe",
            0.81,
            "Full noise!",
            "Blink and you miss it! {a} goes top!",
            "Put that in the book! {a} wins!",
            "I want to see a race. Let the drivers fight.",
        ),
        Presenter(
            "Eva Kent",
            0.91,
            "Watch the clock.",
            "I would leave room.",
            "A good move by {a}.",
            "I would pit early. Put the fresh rubber to work.",
        ),
    ),
)


def booth(year):
    return BOOTH[int(year >= 1978) + int(year >= 1989)]

# Original on-air tangles. Each one is tied to a situation, never a fake incident.
SLIPS = {
    "lead": (
        "{a} is out in front, with nobody ahead except the next corner!",
        "{a} has the entire field in the mirrors. Except, of course, for {a}!",
        "The only way past {a} now is to get in front!",
    ),
    "duel": (
        "There is no room between them, and it is getting smaller!",
        "{b} is breathing down the neck of the gearbox of {a}!",
        "They are nose to tail, in that order!",
    ),
    "pit": (
        "{a} is in for a quick stop. The faster the better, once stationary!",
        "{a} is coming in to save time by stopping!",
    ),
    "fast": (
        "{a} has gone quicker than the fastest lap, which it now is!",
        "A new fastest lap for {a}! The old one was slower!",
    ),
    "rain": (
        "It is dry everywhere except where the rain is falling!",
        "The rain has arrived, and it is the wet sort!",
    ),
    "last": (
        "One lap left, including this one and excluding the next!",
        "This is the penultimate lap, if you count the lap of honour!",
    ),
}
NUMBERS = ("seven", "eight", "nine", "ten", "eleven", "twelve")


@dataclass(frozen=True, slots=True)
class Line:
    presenter: Presenter
    text: str
    serial: int


@dataclass(frozen=True, slots=True)
class Cue:
    priority: int
    expires: float
    topic: str
    text: str
    analyst: bool
    slip: str | None


@dataclass(frozen=True, slots=True)
class Memory:
    age: int
    track: str
    finishers: tuple
    club: bool = False


def _archive(season, career):
    """Keep each filed finisher's identity, even if a grid number has changed hands."""
    if not season:
        return
    ids = (
        {deal.driver: i for i, deal in enumerate(career.market.seats) if deal is not None} if career else {}
    )
    years = [(season, tuple(range(6)))]
    if career:
        for past in reversed(career.history):
            years.append(
                (past.season, tuple(ids.get(d["driver"]) for d in past.contracts))
            )
    for age, (year, seats) in enumerate(years):
        for record in reversed(year.records):
            finishers = [i for i in record.order if record.finish[i] is not None]
            if year.register and record.entry:
                identities = tuple(year.register.names[record.entry.people[i]] for i in finishers)
            else:
                identities = tuple(seats[i] for i in finishers)
            yield Memory(age, record.track, identities)
    if career and career.world:
        for heat in reversed(career.world.past.races):
            finishers = tuple(heat.names[i] for i in heat.order if heat.times[i] is not None)
            yield Memory(career.year - heat.year, heat.track, finishers, club=True)


class Commentary:
    def __init__(self, season=None, career=None, year=1967):
        self.year = career.year if career else year
        self.lead, self.analyst = booth(self.year)
        self.archive = tuple(_archive(season, career))
        self.mode = "TEXT"
        self.gp = None
        self.serial = 0
        self.closing = None
        self.clear()

    def clear(self):
        self.active = self.pending = None
        self.discussing = None
        self.remaining = 0
        self.priority = 0

    def cycle(self):
        self.mode = "TEXT" if self.mode == "OFF" else "OFF"
        self.clear()

    def prepare(self, gp):
        if gp is self.gp:
            return
        self.gp = gp
        self.clear()
        self.closing = None
        self.rng = random.Random(gp.seed ^ self.year ^ 0x45C)
        self.names = tuple(
            e.short.title() if e.short in NAMES else "car " + NUMBERS[i]
            for i, e in enumerate(gp.field)
        )
        seats = {entry.name: i for i, entry in enumerate(gp.field)}
        self.finishes = tuple(
            tuple(seats.get(i) if isinstance(i, str) else i for i in memory.finishers)
            for memory in self.archive
        )
        self.meetings = {}
        for memory, finishers in zip(self.archive, self.finishes, strict=True):
            for a, b in combinations(finishers[:3], 2):
                if a is not None and b is not None:
                    self.meetings.setdefault(frozenset((a, b)), []).append((a, b, memory))
        self.clock = 0
        self.next_feature = 8
        self.next_slip = 6
        self.used = set()
        self.slips = set()
        self.last = {}
        self.order = tuple(gp.race.order)
        self.change_at = None
        self._snapshot()

    def _snapshot(self):
        gp = self.gp
        self.lights = bool(gp.countdown)
        self.retired = set(gp.race.retired)
        self.visits = {i for i, v in enumerate(gp.pits.visits) if v}
        self.incidents = dict(gp.incidents)
        self.fastest = gp.fastest
        self.raining = gp.weather.rain >= 0.065
        self.lap = gp.lap

    def _offer(self, topic, text, priority, *, analyst=False, cooldown=0, slip=None):
        if self.clock - self.last.get(topic, -1000) < cooldown:
            return
        if self.pending and self.pending.priority > priority:
            return
        # A single short-lived slot, so a busy lap cannot produce a backlog.
        self.pending = Cue(priority, self.clock + 3.5, topic, text, analyst, slip)

    def _call(self, topic, plain, priority, a="", b="", cooldown=0):
        fresh = [s for s in SLIPS[topic] if s not in self.slips]
        slip = (
            self.rng.choice(fresh) if fresh and self.clock >= self.next_slip else None
        )
        if slip or plain:
            self._offer(
                topic,
                slip.format(a=a, b=b) if slip else plain,
                priority,
                cooldown=cooldown,
                slip=slip,
            )

    def _positions(self, gp, order):
        race = gp.race
        if race.elapsed < 3 or order == self.order:
            self.order, self.change_at = order, None
            return
        # Wait for the timing line to settle when two cars run side by side.
        if self.change_at is None or self.change_at[0] != order:
            self.change_at = order, race.elapsed
            return
        if race.elapsed - self.change_at[1] < 0.45:
            return
        prior = self.order
        self.order, self.change_at = order, None
        for pos, i in enumerate(order):
            if i not in race.active or prior.index(i) <= pos or gp.pits.visits[i]:
                continue
            a = self.names[i]
            j = prior[pos]
            if pos == 0:
                line = self.lead.move.format(a=a)
                if line in self.used:
                    line = f"{a} is back in front!"
                self._offer("lead_change", line, 7, cooldown=3)
                return
            if j in race.active and not gp.pits.visits[j] and order.index(j) > pos:
                self._offer(
                    "pass", f"{a} moves ahead of {self.names[j]}!", 4, cooldown=8
                )
                return

    def _events(self):
        gp = self.gp
        race = gp.race
        names = self.names
        if race.winner is not None or race.done:
            if getattr(gp, "start_verdict_pending", False):
                return
            if not self.closing:
                self.closing = (
                    self.lead.verdict.format(a=names[race.winner])
                    if race.winner is not None
                    else "No finishers. What a race."
                )
                self._offer("finish", self.closing, 10)
            return
        if gp.countdown:
            return
        # At 16x a single radio exchange can span a whole lap. Discard
        # queued observations as soon as the timing screen contradicts them.
        if self.pending:
            topic = self.pending.topic
            if (
                topic in ("lead_change", "pass")
                and self.order != tuple(race.order)
                or topic == "fast"
                and self.fastest != gp.fastest
                or topic == "pit"
                and self.visits != {i for i, v in enumerate(gp.pits.visits) if v}
                or topic == "start"
                and race.elapsed > 4
            ):
                self.pending = None
        if self.lights:
            self._offer("start", self.lead.opening, 6)
        if self.lap < gp.laps == gp.lap:
            self._call("last", "The final lap!", 6)
        if self.raining != (gp.weather.rain >= 0.065):
            if self.raining:
                self._offer(
                    "dry",
                    "The rain has stopped. I would wait before going to slicks.",
                    5,
                    analyst=True,
                )
            else:
                self._call("rain", "Rain on the circuit!", 5)
        for i, visit in enumerate(gp.pits.visits):
            if visit and i not in self.visits:
                self._call(
                    "pit", f"{names[i]} heads for the pits.", 4, names[i], cooldown=6
                )
        if gp.fastest and gp.fastest != self.fastest:
            a = names[gp.fastest[0]]
            self._call("fast", f"Fastest lap goes to {a}!", 4, a, cooldown=10)
        for key, stamp in gp.incidents.items():
            if stamp - self.incidents.get(key, -10) > 1.5:
                if isinstance(key, tuple):
                    a, b = (names[i] for i in key)
                    self._offer(
                        "contact", f"Contact between {a} and {b}!", 6, cooldown=6
                    )
                else:
                    self._offer(
                        "wall", f"{names[key]} hits the barrier!", 5, cooldown=9
                    )
        self._positions(gp, tuple(race.order))
        for i in sorted(race.retired - self.retired):
            self._offer("out", f"{names[i]} is out of the race!", 8)

    def _memory(self, running):
        names = self.names
        # A rivalry needs repeated shared podiums.
        for i, j in pairwise(running):
            pair = self.meetings.get(frozenset((i, j)), [])
            if len(pair) < 2:
                continue
            a, b, record = pair[0]
            place = self._place(record.track)
            if pair[1][:2] == (b, a):
                before = self._place(pair[1][2].track)
                line = (
                    f"{names[b]} beat {names[a]} {before}. "
                    f"Then {names[a]} hit back {place}."
                )
            else:
                line = f"Old rivals! {names[a]} beat {names[b]} {place}."
            if line not in self.used:
                return line
        track = self.gp.track.path.stem
        for index, (record, finishers) in enumerate(zip(self.archive, self.finishes, strict=True)):
            if finishers and finishers[0] in running:
                a = names[finishers[0]]
                if record.track == track and record.club:
                    line = f"Remember the old race? {a} won here."
                elif record.age == 1 and record.track == track:
                    line = f"Remember last year? {a} won here."
                elif record.age > 1 and record.track == track:
                    line = f"{a} has won here before."
                elif index == 0 and not record.club:
                    place = self._place(record.track, otherwise="")
                    line = f"{a} won the last race" + (f" {place}." if place else ".")
                else:
                    continue
                if line not in self.used:
                    return line

    def _place(self, track, otherwise="in another race"):
        venue = track.replace("_", " ")
        if all(c.isascii() and (c.isalpha() or c in " -") for c in venue):
            try:
                if speech_seconds(venue, self.analyst.timing):
                    return f"at {venue}"
            except KeyError:
                pass
        return "here" if track == self.gp.track.path.stem else otherwise

    def _feature(self):
        gp = self.gp
        race = gp.race
        running = [i for i in race.order if i in race.active and not gp.pits.visits[i]]
        if not running:
            return
        a = self.names[running[0]]
        if self.clock >= self.next_slip:
            for i, j in pairwise(running):
                if 0 <= race.distance[i] - race.distance[j] < 12:
                    self._call("duel", None, 1, self.names[i], self.names[j])
                    break
            if not self.pending and running[0] == race.order[0]:
                self._call("lead", None, 1, a)
            if self.pending:
                return
        memory = self._memory(running)
        if memory and memory not in self.used:
            self._offer("history", memory, 2, analyst=True)
            return
        for i, j in pairwise(running):
            if 0 <= race.distance[i] - race.distance[j] < 22:
                if "duel_analysis" not in self.last:
                    line = (
                        f"{self.names[j]} is right behind {self.names[i]}. "
                        + self.analyst.move
                    )
                    self._offer("duel_analysis", line, 1, analyst=True)
                    return
                if gp.stints[i].wear - gp.stints[j].wear > 0.2:
                    line = f"{self.names[j]} has the fresher tyres. I would go now."
                    if line not in self.used:
                        self._offer("tyres", line, 1, analyst=True)
                        return
        if gp.fastest and gp.fastest[0] in running[1:]:
            quick = self.names[gp.fastest[0]]
            line = f"{quick} has the fastest lap. I would keep an eye on that car."
            if line not in self.used:
                self._offer("pace", line, 1, analyst=True, cooldown=50)
                return
        for presenter in (self.analyst, self.lead):
            if presenter.opinion not in self.used:
                self._offer(
                    "opinion", presenter.opinion, 1, analyst=presenter is self.analyst
                )
                return
        if running[0] == race.order[0]:
            line = f"{a} still leads the race."
            if line not in self.used:
                self._offer("leader", line, 1)

    def update(self, gp, seconds, radio=None):
        self.prepare(gp)
        self.clock += seconds
        self.remaining -= seconds
        if radio or gp.race.order[0] != self.discussing:
            self.discussing = None
        if self.remaining <= 0 or radio:
            self.active = None
            self.priority = 0
        if (
            self.pending
            and self.pending.expires < self.clock
            and self.pending.topic != "finish"
        ):
            self.pending = None
        if self.mode != "OFF":
            self._events()
        self._snapshot()
        if self.mode == "OFF":
            self.order = tuple(gp.race.order)
            self.change_at = None
            return
        if radio:
            return
        if (
            not self.active
            and not self.pending
            and not self.closing
            and not gp.countdown
        ):
            if (
                self.discussing is not None
                and self.clock - self.last["lead_change"] < 6
                and "verdict" not in self.last
            ):
                a = self.names[gp.race.order[0]]
                verdict = self.analyst.verdict.format(a=a)
                if verdict not in self.used:
                    self._offer("verdict", verdict, 1, analyst=True)
            elif (
                self.clock < 8
                and self.analyst.opening not in self.used
                and gp.race.elapsed < 5
            ):
                self._offer("opening", self.analyst.opening, 1, analyst=True)
        if (
            not (self.active or self.pending or gp.countdown or self.closing)
            and self.clock >= self.next_feature
        ):
            self._feature()
            self.next_feature = self.clock + 12
        if self.pending:
            cue = self.pending
            if not self.active or cue.priority >= 7 and cue.priority > self.priority:
                self.serial += 1
                presenter = self.analyst if cue.analyst else self.lead
                self.active = Line(presenter, cue.text, self.serial)
                self.remaining = max(
                    2.2, speech_seconds(cue.text, presenter.timing) + 0.55
                )
                self.priority = cue.priority
                self.discussing = gp.race.order[0] if cue.topic == "lead_change" else None
                self.used.add(cue.text)
                self.last[cue.topic] = self.clock
                if cue.slip:
                    self.slips.add(cue.slip)
                    self.next_slip = self.clock + self.rng.uniform(43, 72)
                self.next_feature = max(
                    self.next_feature, self.clock + self.remaining + 2
                )
                self.pending = None
        return self.active
