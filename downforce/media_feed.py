"""The DF-89 television desk reads the live order without advancing any cars."""

from dataclasses import dataclass, replace

from .commentary import BOOTH, Line, Presenter
from .race_control import ESCORT, HOLD
from .speech_timing import phone_plan

PIT, BOOTH_VIEW, CONTROL, PRESS = range(1, 5)
TITLES = ("", "PIT LANE", "COMMENTARY", "TV CONTROL", "PRESS CONFERENCE")
_NUMBERS = [
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
    "thirteen",
    "fourteen",
    "fifteen",
    "sixteen",
    "seventeen",
    "eighteen",
    "nineteen",
]
_MAX, _EVA = BOOTH[-1]


def _presenter(name, timing):
    return Presenter(name, timing, "", "", "", "")


_REPORTER = _presenter("PIT REPORTER", 0.81)
_ENGINEER = _presenter("RACE ENGINEER", 0.9)
_PRODUCER = _presenter("PRODUCER", 0.83)
_MIXER = _presenter("VISION MIXER", 0.86)
_MODERATOR = _presenter("PRESS OFFICE", 0.78)


def _car(n):
    if n < 20:
        return "Car " + _NUMBERS[n]
    tens, digit = divmod(n, 10)
    return (
        "Car "
        + ("twenty" if tens == 2 else "thirty")
        + (" " + _NUMBERS[digit] if digit else "")
    )


def order(race, finishers=False):
    return tuple(
        i + 7
        for i in race.order
        if i not in race.retired and (not finishers or race.finish[i] is not None)
    )[:3]


def phase(race):
    if race.winner is not None:
        return "FINISH"
    flag = race.director.phase
    if flag in HOLD:
        return "RED FLAG"
    if flag in ESCORT:
        return "SAFETY CAR"
    if flag in ("yellow", "double"):
        return "YELLOW"
    return "RACE"


@dataclass(frozen=True, slots=True)
class Feed:
    channel: int
    time: float
    number: int
    leaders: tuple[int, ...]
    status: str
    shot: int
    mouth: float = 0


def _opening(line, age):
    """Open on vowels and close on lip consonants in the caption."""
    ms = (age - 0.06) * 1000
    if ms <= 0:
        return 0
    for phone, length in phone_plan(line.text, line.presenter.timing):
        if ms < length:
            if phone in ("_", "P", "B", "M"):
                return 0
            level = (
                1
                if phone in ("AA", "AO", "AE", "AY", "AW", "AH")
                else 0.65
                if len(phone) > 1
                else 0.27
            )
            return level * min(1, ms / 27, (length - ms) / 27)
        ms -= length
    return 0


def _question(period, status):
    if status == "RED FLAG":
        return "Red flag. What now?", "We wait for the green flag."
    if status == "SAFETY CAR":
        return "What now?", "Stay behind the safety car. Hold position."
    return (
        ("How are the tyres?", "We have the crew ready with fresh slicks."),
        ("Where is the time?", "The last corner. A good exit onto the straight."),
        ("What do you watch?", "The brakes. They get hot behind another car."),
    )[period % 3]


def _call(feed, period):
    status = feed.status
    lead = _car(feed.leaders[0]) if feed.leaders else ""
    if status == "FINISH":
        return f"{lead} wins!", "What a finish!"
    if status == "RED FLAG":
        return "Red flag. The race is stopped.", "Watch for the green flag."
    if status == "SAFETY CAR":
        return "The safety car is out.", "Hold position. No room for a move."
    if status == "YELLOW":
        return "Yellow flags on the circuit.", "The drivers have to leave room."
    if not lead:
        return "Back to the pits.", "Watch the clock."
    second = _car(feed.leaders[1]) if len(feed.leaders) > 1 else ""
    return (
        (
            f"{lead} leads the field.",
            f"{second} is next." if second else "Watch the clock.",
        ),
        (
            "Full noise on the pit straight!",
            "Watch the inside line at the next corner.",
        ),
        (f"{lead} is in front.", "Keep an eye on the tyres."),
    )[period % 3]


def _press(feed, rank):
    n = feed.leaders[rank]
    driver = _presenter(f"DRIVER   /   #{n:02}", 0.86)
    question, answer = (
        ("How does it feel?", "A great win. I want to thank the entire team."),
        ("A tough race?", "I had to watch the tyres on the last lap."),
        ("What was the key?", "A good run out of the last corner."),
    )[rank]
    return (_MODERATOR, question), (driver, answer)


def _cycle(channel, t):
    period = {PIT: 8.4, BOOTH_VIEW: 8, CONTROL: 8, PRESS: 6}[channel]
    switch = {PIT: 3.15, BOOTH_VIEW: 4, CONTROL: 4, PRESS: 2}[channel]
    index = int(t / period)
    return index, int(t - index * period >= switch)


def dialogue(feed):
    period, turn = _cycle(feed.channel, feed.time)
    if feed.channel == PRESS:
        return _press(feed, period % len(feed.leaders))[turn]
    if feed.channel == PIT:
        return (_REPORTER, _ENGINEER)[turn], _question(period, feed.status)[turn]
    if feed.channel == CONTROL:
        sources = max(1, len(feed.leaders))
        camera = ("one", "two", "three")[(2 * period + turn) % sources]
        if turn:
            return _MIXER, f"Camera {camera} on. Sound is good."
        return _PRODUCER, f"Take {camera}. Hold the wide shot."
    return (_MAX, _EVA)[turn], _call(feed, period)[turn]


def _camera(channel, t, leaders):
    if channel == PRESS:
        rank, turn = _cycle(channel, t)
        return 1 + rank % len(leaders) if turn else (4 if rank else 0)
    if channel == PIT:
        age = t % 8.4
        return 0 if age < 2.85 else 1 if age < 6.78 else 2
    if channel == BOOTH_VIEW:
        return (0, 2, 1, 0)[int(t // 4) % 4]
    return int(t // 4) % 3


class Broadcast:
    def __init__(self, channel, race, focus):
        self.clock = 0.0
        self.channel = channel
        self.override = None
        self.cue = None
        self.line = None
        self.advance(0, race, focus)

    def cut(self):
        """Take the next camera for four seconds, then resume the running order."""
        count = 5 if self.channel == PRESS else 3
        shot = (self.feed.shot + 1) % count
        if self.channel == PRESS and len(self.feed.leaders) < shot < 4:
            shot = 4
        self.override = shot, self.clock + 4

    def advance(self, dt, race, focus):
        self.clock += dt
        t = self.clock
        press = self.channel == PRESS
        leaders = order(race, press)
        if press and (not leaders or t >= 6 * len(leaders)):
            return False
        shot = _camera(self.channel, t, leaders)
        if self.override and t < self.override[1]:
            shot = self.override[0]
        self.feed = Feed(self.channel, t, focus + 7, leaders, phase(race), shot)
        index, turn = _cycle(self.channel, t)
        # Latch the caption for the whole turn so a change of leader cannot
        # replace a sentence while the viewer is reading it.
        cue = index * 2 + turn
        if cue != self.cue:
            self.cue = cue
            self.start = t
            presenter, words = dialogue(self.feed)
            self.line = Line(presenter, words, 100000 * self.channel + cue)
        self.feed = replace(self.feed, mouth=_opening(self.line, t - self.start))
        return True
