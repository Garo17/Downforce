"""Transient pit-wall conversations, independent of the simulation clock."""

from dataclasses import dataclass, replace

from .intelligence import RADIO
from .mechanics import correction


@dataclass(frozen=True, slots=True)
class EngineerVoice:
    """An assignment snapshot for a single transmission."""

    uid: int
    name: str
    communication: int
    composure: int


@dataclass(frozen=True, slots=True)
class RadioCall:
    """One transmission on a team channel. Number zero addresses both cars."""

    speaker: str
    number: int
    text: str
    priority: int = 1
    serial: int = 0
    delivery: str = ""
    engineer: EngineerVoice | None = None


_NUMBER = {7: "SEVEN", 8: "EIGHT"}
_RANK = ("ONE", "TWO", "THREE", "FOUR", "FIVE", "SIX")
_TEAM_LINES = {
    "check": "RADIO CHECK.",
    "start": "GREEN FLAG.",
    "rain": "RAIN COMING.",
    "drying": "RAIN EASING.",
    "wets": "WET TYRES.",
    "slicks": "SLICKS.",
}
_ENGINEER_LINES = {
    "stop": "STOP THE CAR.",
    "win": "WE WIN.",
    "finish": "CHEQUERED FLAG.",
    "box": "BOX THIS LAP.",
    "tyres_gone": "TYRES GONE.",
    "tyres_fading": "TYRES FADING.",
    "fuel_critical": "FUEL CRITICAL.",
    "engine_hot": "ENGINE HOT. EASE OFF.",
    "engine_cool": "ENGINE COOL.",
    "invalid": "LAP INVALID.",
    "last_lap": "FINAL LAP.",
    "good_lap": "GOOD LAP.",
    "fastest": "FASTEST LAP.",
}
_DRIVER_LINES = {
    "close": "CONTACT. TOO CLOSE.",
    "damage": "CAR DAMAGED.",
    "water": "WATER ON TRACK.",
    "contact": "CONTACT.",
    "box": "COPY. BOX THIS LAP.",
}
_CREW_LINES = {
    "ready": "PIT CREW READY.",
    "hold": "HOLD.",
    "release": "GO, GO, GO.",
    "exit": "PIT EXIT CLEAR.",
}
_TIMED_LINES = {
    "OUT": "OUT LAP.",
    "FLY": "FLYING LAP.",
    "DONE": "SESSION COMPLETE.",
    "STOP": _ENGINEER_LINES["stop"],
}
_PACE = ("SAVE FUEL.", "NORMAL PACE.", "PUSH NOW.")
_MIX = ("LEAN MIX.", "NORMAL MIX.", "RICH MIX.")
_ORDERS = {
    "race": "FREE TO RACE.",
    "defend": "DEFEND POSITION.",
    "hold": "HOLD POSITION.",
}
_YIELD = "LET {mate} THROUGH."
_RELATION_ORDERS = {
    "refuse_hold": (_ORDERS["hold"], "NO. I AM RACING.", "Frustrated"),
    "refuse_yield": (_YIELD, "I AM STAYING AHEAD.", "Frustrated"),
    "loan": (_YIELD + " WE WILL SWAP BACK.", "COPY. I WILL MAKE ROOM.", "Hesitant"),
    "return": ("GIVE {mate} THE PLACE BACK.", "I WILL GIVE IT BACK.", "Confident"),
}
_RELATION_OUTCOMES = {
    "kept": ("I GOT THE PLACE BACK. THANK YOU.", "Reassuring"),
    "broken": ("WE HAD A DEAL.", "Frustrated"),
    "help": ("I LET THEM THROUGH.", "Confident"),
}
_RELATION_REPORTS = {
    "talk": ("WE CAN WORK TOGETHER.", "Reassuring"),
    "rival": ("IT IS THEM AGAIN.", "Under pressure"),
}
_CONTACT_COOLDOWN = 12.0
_CONDITION_LINES = {
    "Heat stress": "TOO HOT IN HERE.",
    "Dehydration": "NEED A DRINK.",
    "Heavy arms": "ARMS FEEL HEAVY.",
    "Heavy legs": "LEGS FEEL HEAVY.",
    "Neck strain": "NECK HURTS.",
    "Fatigue": "GETTING TIRED.",
    "": "FEELING BETTER.",
}
_CONDITION_COOLDOWN = 16.0
MOOD_LINES = {
    "Settled": "BACK IN A RHYTHM.",
    "Confident": "I CAN HOLD THIS PACE.",
    "Under pressure": "WORKING HARD HERE.",
    "Frustrated": "CANNOT FIND A RHYTHM.",
    "Shaken": "THAT WAS CLOSE.",
    "Overwhelmed": "GIVE ME A MOMENT.",
    "Hesitant": "TAKING IT CAREFULLY.",
}
_MIND_ORDERS = {
    "encourage": ("YOU CAN DO THIS.", "Encouraging"),
    "calm": ("BREATHE. TAKE YOUR TIME.", "Reassuring"),
    "press": ("PICK UP THE PACE.", "Firm"),
    "focus": ("STAY FOCUSED.", "Firm"),
    "home": ("BRING IT HOME.", "Reassuring"),
}
_MIND_REPLIES = {"Understood": "UNDERSTOOD.", "Reluctant": "UH. I WILL TRY."}
_MOOD_DWELL = 2.5
_MOOD_COOLDOWN = 18.0
_MOOD_REPORT_GAP = 4.0
_ACKNOWLEDGEMENT = "COPY."
_CHECK_REPLY = "LOUD AND CLEAR."


def _address(number, line):
    if not number or line == _CREW_LINES["release"]:
        return line
    return f"{_NUMBER[number]}, {line}"


def _reply_line(number, line):
    return f"{_NUMBER[number]}. {line}"


def _position_line(rank):
    return f"POSITION {_RANK[rank]}."


def clip_key(call):
    """Identify recorded material independently of the transmission or delivery."""
    role = call.speaker
    if role == "driver":
        role = f"driver-{call.number:02}"
    elif role == "engineer" and call.delivery == "Strategy":
        role = "strategist"
    return role, call.text


@dataclass(slots=True)
class _Message:
    call: RadioCall
    expires: float
    reply: RadioCall | None
    reported: str | None = None


class TeamRadio:
    """One half-duplex channel shared by the team's two cars.

    Read changes in the actual team state, independently of which car is on
    screen. The queue and all its clocks belong to the desk, never the save.
    """

    def __init__(self):
        self.channel = 0
        self.serial = 0
        self._clock = 0.0
        self._session = None
        self._previous = {}
        self._last = {}
        self._queue = {}
        self.clear()

    def clear(self):
        self.active = self._topic = self._reply = None
        self.remaining = self.length = 0.0
        self._queue.clear()

    @property
    def label(self):
        return {0: "TEAM", 7: "07", 8: "08", -1: "OFF"}[self.channel]

    def cycle(self):
        self.channel = {0: 7, 7: 8, 8: -1, -1: 0}[self.channel]
        self.clear()

    def _cancel(self, key):
        self._queue.pop(key, None)
        if self._topic == key:
            self.active = self._topic = self._reply = None
            self.remaining = 0.0

    def _send(
        self,
        number,
        topic,
        line,
        priority=1,
        *,
        speaker="engineer",
        delivery="",
        reply=None,
        ttl=4.0,
        cooldown=0.0,
        reported=None,
    ):
        if self.channel == -1 or (number and self.channel not in (0, number)):
            return
        key = number, topic
        if self._clock - self._last.get(key, -100) < cooldown:
            return
        line = _address(number, line)
        call = RadioCall(speaker, number, line, priority, delivery=delivery)
        if self._topic == key and self.active.text == line:
            self._reply = reply
            return
        # A revised instruction replaces its old acknowledgement as well.
        self._cancel(key)
        self._queue[key] = _Message(call, self._clock + ttl, reply, reported)

    def _air(self, seconds):
        from .radio_clips import duration

        self.remaining -= seconds
        if self.active and self.remaining <= 0:
            if self._reply:
                self._queue[self._topic] = _Message(
                    self._reply, self._clock + 1.5, None
                )
            self.active = self._topic = self._reply = None
            self.remaining = 0.17
        for key, item in tuple(self._queue.items()):
            if item.expires <= self._clock:
                del self._queue[key]
        if not self._queue:
            return
        key = max(self._queue, key=lambda k: self._queue[k].call.priority)
        item = self._queue[key]
        # Urgent warnings and the release signal can interrupt routine traffic.
        if self.remaining > 0 and item.call.priority <= max(
            3, self.active.priority if self.active else 0
        ):
            return
        del self._queue[key]
        self.serial += 1
        self._last[key] = self._clock
        if item.reported is not None:
            self._previous[key] = item.reported
        call = item.call
        self.active = replace(call, serial=self.serial, engineer=self._engineer(call))
        self._topic, self._reply = key, item.reply
        self.length = self.remaining = duration(self.active)

    def _engineer(self, call):
        if call.delivery == "Strategy":
            person = self._session.intel.team[0]
            return EngineerVoice(40 + sum(map(ord, person.name)), person.name, person.tactics, person.composure)
        personnel = getattr(self._session, "personnel", None)
        if (
            personnel is None
            or call.speaker != "engineer"
            or call.number not in _NUMBER
        ):
            return None
        engineer = personnel.engineers[call.number - 7]
        return EngineerVoice(
            engineer.uid, engineer.name, engineer.communication, engineer.composure
        )

    def _change(self, key, value):
        old = self._previous.get(key, value)
        self._previous[key] = value
        return old != value

    def _order(self, number, topic, line):
        self._send(
            number,
            topic,
            line,
            3,
            reply=RadioCall("driver", number, _reply_line(number, _ACKNOWLEDGEMENT), 2),
        )

    def _relationship(self, relationships, i, active):
        if relationships is None:
            return False
        number, signal = i + 7, relationships.signal[i]
        if not self._change((i, "relationship"), (relationships.serial[i], signal)):
            return False

        # Accepting a revised instruction can clear the last refusal without
        # generating a new relationship event.
        if not signal:
            self._cancel((number, "order"))
            return False
        if signal in _RELATION_OUTCOMES:
            line, delivery = _RELATION_OUTCOMES[signal]
            self._send(
                number, "order", line, 3, speaker="driver", delivery=delivery, ttl=6.0
            )
            return True
        if not active:
            return False
        if signal in _RELATION_ORDERS:
            line, response, delivery = _RELATION_ORDERS[signal]
            self._send(
                number,
                "order",
                line.format(mate=_NUMBER[8 - i]),
                3,
                delivery="Firm",
                reply=RadioCall("driver", number, response, 2, delivery=delivery),
            )
            return True
        if signal == "clash":
            self._send(
                number,
                "contact",
                _DRIVER_LINES["close"],
                3,
                speaker="driver",
                delivery="Shaken",
                cooldown=_CONTACT_COOLDOWN,
            )
        elif signal in _RELATION_REPORTS:
            line, delivery = _RELATION_REPORTS[signal]
            self._send(
                number,
                "relationship",
                line,
                2,
                speaker="driver",
                delivery=delivery,
                cooldown=8.0 if signal == "rival" else 0.0,
            )
        return False

    def _crew(self, number, phase, prior):
        self._cancel((number, "crew"))
        if phase:
            self._cancel((number, "box"))
        if phase == "in" or phase == "service" and prior == "tyre-prep":
            self._send(number, "crew", _CREW_LINES["ready"], 4, speaker="crew")
        elif phase in ("queue", "merge", "correction", "tyre-prep"):
            self._send(number, "crew", _CREW_LINES["hold"], 5, speaker="crew")
        elif phase == "out":
            self._send(number, "crew", _CREW_LINES["release"], 5, speaker="crew", ttl=1.1)
        elif not phase and prior == "merge":
            self._send(number, "crew", _CREW_LINES["exit"], 4, speaker="crew", ttl=1.5)

    def _race(self, gp, i):
        race, pits, car = gp.race, gp.pits, i + 7
        if self._change((i, "active"), i in race.active) and i not in race.active:
            for key in list(self._queue) + [self._topic]:
                if key and key[0] == car:
                    self._cancel(key)
            if i in race.retired:
                self._send(car, "finish", _ENGINEER_LINES["stop"], 5)
            else:
                self._send(
                    car,
                    "finish",
                    _ENGINEER_LINES["win"]
                    if race.winner == i and not getattr(gp, "start_verdict_pending", False)
                    else _ENGINEER_LINES["finish"],
                    4,
                )
        relationships = getattr(gp, "relationships", None)
        relationship_order = self._relationship(relationships, i, i in race.active)
        if i not in race.active:
            return
        visit = pits.visits[i]
        phase = visit.phase if visit else ""
        if visit and visit.stop.compound is not None:
            job = getattr(pits, "preparations", [None] * 6)[i]
            if job and job.ready_at > race.elapsed:
                if phase == "in":
                    phase = "in-prep"
                elif phase == "service":
                    phase = "tyre-prep"
        if phase == "service" and correction(gp, i):
            phase = "correction"
        previous = self._previous.get((i, "crew"))
        if self._change((i, "crew"), phase):
            self._crew(car, phase, previous)
        # Starting with a lap-one stop on the plan should still generate
        # its box instruction, but only once the race has started.
        due = (
            not visit
            and not gp.countdown
            and race.elapsed >= 1.25
            and bool(pits.plans[i])
            and pits.target(i) == pits.next_lap(i)
        )
        if self._change((i, "box"), due):
            if due:
                self._send(
                    car,
                    "box",
                    _ENGINEER_LINES["box"],
                    4,
                    reply=RadioCall("driver", car, _DRIVER_LINES["box"], 3),
                )
            else:
                self._cancel((car, "box"))
        if getattr(gp, "intel", None):
            suggestion = "" if visit else gp.intel.calls[i]
            if self._change((i, "strategy"), suggestion):
                self._cancel((car, "strategy"))
                if suggestion:
                    self._send(car, "strategy", RADIO[suggestion], 3, delivery="Strategy", cooldown=12)
        if self._change((i, "mix"), gp.stints[i].mixture):
            self._order(car, "mix", _MIX[gp.stints[i].mixture])
        tactic = gp.tactics[i]
        order_key = i, "order"
        prior_tactic = self._previous.get(order_key)
        tactic_changed = self._change(order_key, tactic)
        # The lender stops yielding after the first swap. Keep the promise
        # on air even if the teammate got through before the engineer finished.
        loan_completed = (
            prior_tactic == "yield"
            and tactic == "hold"
            and getattr(relationships, "owed", -1) == 1 - i
            and relationships.signal[i] == "loan"
        )
        if tactic_changed and not (relationship_order or loan_completed):
            self._order(
                car, "order", _ORDERS.get(tactic, _YIELD.format(mate=_NUMBER[8 - i]))
            )
        if self._change((i, "tyres"), pits.wear_warning[i]) and pits.wear_warning[i]:
            self._send(
                car,
                "tyres",
                _ENGINEER_LINES["tyres_gone" if pits.wear_warning[i] == 2 else "tyres_fading"],
                3,
            )
        if self._change((i, "fuel"), pits.fuel_warning[i]) and pits.fuel_warning[i]:
            self._send(
                car,
                "fuel",
                _ENGINEER_LINES["fuel_critical"] if pits.fuel_warning[i] == 2 else _PACE[0],
                4,
            )
        hot = gp.warned[i] or gp.cooling[i]
        if self._change((i, "hot"), hot):
            self._send(
                car,
                "temp",
                _ENGINEER_LINES["engine_hot" if hot else "engine_cool"],
                4 if hot else 2,
            )
        if self._change((i, "damage"), gp.health[i].urgent) and gp.health[i].urgent:
            self._send(car, "damage", _DRIVER_LINES["damage"], 4, speaker="driver")
        if self._change((i, "slide"), gp.sliding_report[i]):
            self._send(
                car, "water", _DRIVER_LINES["water"], 2, speaker="driver", cooldown=18
            )
        timer = race.timers[i]
        if self._change((i, "invalid"), timer.invalid) and timer.invalid:
            self._send(car, "lap", _ENGINEER_LINES["invalid"], cooldown=10)
        if self._change((i, "lap"), timer.laps) and timer.laps == gp.laps - 1:
            self._send(car, "lap", _ENGINEER_LINES["last_lap"], 2)

    def _timed(self, run, i):
        number = i + 7
        if self._change((i, "status"), run.status[i]):
            self._send(number, "session", _TIMED_LINES[run.status[i]], 2)
        if self._change((i, "laps"), len(run.times[i])) and run.status[i] == "FLY":
            self._send(
                number,
                "lap",
                _ENGINEER_LINES["good_lap" if run.times[i][-1] is not None else "invalid"],
            )

    def _condition(self, number, car, on_track, mood):
        key = number, "condition"
        fault = getattr(getattr(car, "physio", None), "fault", "")
        if not on_track or self.channel not in (0, number):
            self._cancel(key)
            self._previous[key] = fault
            return
        # Keep the latest change eligible until it airs. A fault that clears
        # before anyone hears about it does not generate a recovery call.
        known = self._previous.setdefault(key, fault)
        if fault == known or fault not in _CONDITION_LINES:
            self._queue.pop(key, None)
            return
        pending = self._queue.get(key)
        if pending is None or pending.reported != fault:
            self._send(
                number,
                "condition",
                _CONDITION_LINES[fault],
                2,
                speaker="driver",
                delivery=mood,
                cooldown=_CONDITION_COOLDOWN,
                reported=fault,
            )

    def _mood(self, number, mood, on_track):
        key = number, "mood"
        candidate = number, "mood candidate"
        if not on_track or self.channel not in (0, number) or mood not in MOOD_LINES:
            self._cancel(key)
            self._previous[key] = mood
            self._previous.pop(candidate, None)
            return

        known = self._previous.setdefault(key, mood)
        previous, since = self._previous.setdefault(candidate, (mood, self._clock))
        if mood != previous:
            self._previous[candidate] = mood, self._clock
            self._queue.pop(key, None)
            return
        if mood == known or self._clock - since < _MOOD_DWELL:
            return

        # Space out mood reports, advice and physical complaints.
        last_report = max(
            self._last.get((number, topic), -100) for topic in ("condition", "advice")
        )
        if self._clock - last_report < _MOOD_REPORT_GAP:
            self._queue.pop(key, None)
        elif key not in self._queue:
            self._send(
                number,
                "mood",
                MOOD_LINES[mood],
                0,
                speaker="driver",
                delivery=mood,
                cooldown=_MOOD_COOLDOWN,
                reported=mood,
            )

    def _advice(self, number, mind, available):
        key = number, "advice"
        changed = self._change(key, mind.serial)
        if not available or self.channel not in (0, number):
            self._cancel(key)
            return
        if mind.remaining <= 0:
            self._cancel(key)
            return
        if not changed:
            return
        self._cancel(key)
        if mind.order not in _MIND_ORDERS:
            return
        line, delivery = _MIND_ORDERS[mind.order]
        response = _MIND_REPLIES.get(mind.response)
        reply = (
            RadioCall(
                "driver",
                number,
                response,
                2,
                delivery="Hesitant" if mind.response == "Reluctant" else mind.mood,
            )
            if response
            else None
        )
        self._send(number, "advice", line, 3, delivery=delivery, reply=reply)

    def _read(self, session, muted=False):
        timed = hasattr(session, "qualifying")
        if not timed:
            if (
                self._change("lights", bool(session.countdown))
                and not session.countdown
            ):
                self._send(0, "lights", _TEAM_LINES["start"], 3, ttl=1.4)
            if (
                self._change("fast", session.fastest)
                and session.fastest
                and session.fastest[0] < 2
            ):
                self._send(session.fastest[0] + 7, "lap", _ENGINEER_LINES["fastest"], cooldown=15)
            wet = session.weather.wet
            raining = session.weather.rain >= 0.065
            if self._change("raining", raining):
                self._send(
                    0,
                    "rain",
                    _TEAM_LINES["rain" if raining else "drying"],
                    2,
                    cooldown=10,
                )
            if self._change("wet", wet):
                self._send(0, "weather", _TEAM_LINES["wets" if wet else "slicks"], 3)
        for i in (0, 1):
            number = i + 7
            if self._change((i, "pace"), session.pace[i]) and (
                timed or not session.cooling[i]
            ):
                self._order(number, "pace", _PACE[session.pace[i]])
            if timed:
                self._timed(session, i)
                active = on_track = i in session.active
            else:
                self._race(session, i)
                active = i in session.race.active
                on_track = active and not session.countdown and not session.pits.visits[i]
            car = session.cars[i]
            mind = getattr(car, "mind", None)
            mood = mind.mood if mind is not None else ""
            self._condition(number, car, on_track and not muted, mood)
            self._mood(number, mood, on_track and not muted)
            if mind is not None:
                self._advice(number, mind, active and not muted)
            if (number, "contact") not in self._queue and any(
                hit.kind != "debris" and hit.speed > 4 for hit in car.strikes
            ):
                self._send(
                    number,
                    "contact",
                    _DRIVER_LINES["contact"],
                    3,
                    speaker="driver",
                    delivery=mood,
                    cooldown=_CONTACT_COOLDOWN,
                )

    def prepare(self, session):
        """Snapshot the session before the next simulation step or command."""
        if self._session is session:
            return
        self._session = session
        self._previous.clear()
        self._last.clear()
        self._read(session)
        self.clear()
        if getattr(session, "countdown", 0) == 360:
            car = 8 if self.channel == 8 else 7
            self._send(
                0,
                "check",
                _TEAM_LINES["check"],
                ttl=1,
                reply=RadioCall("driver", car, _reply_line(car, _CHECK_REPLY)),
            )
        elif hasattr(session, "qualifying") and not session.elapsed:
            self._send((session.human or 0) + 7, "session", _TIMED_LINES["OUT"])

    def report(self, session, focus):
        """Ask for the tuned car, or the followed team car on the shared channel."""
        self.prepare(session)
        race = getattr(session, "race", session)
        candidates = (self.channel - 7,) if self.channel else (focus, 0, 1)
        for i in candidates:
            if i in (0, 1) and i in race.active:
                self._cancel((0, "check"))
                # Before a first valid timed lap the tower uses seeded order,
                # not a measured position. Read the lap status instead.
                if hasattr(session, "qualifying") and session.best[i] is None:
                    line = _TIMED_LINES["OUT" if session.status[i] == "OUT" else "FLY"]
                    if session.timers[i].invalid:
                        line = _ENGINEER_LINES["invalid"]
                else:
                    line = _position_line(race.order.index(i))
                self._send(i + 7, "position", line, 3, ttl=2.8)
                break

    def finish_agreement(self, session):
        """Only a new verdict at classification gets a final transmission."""
        links = getattr(session, "relationships", None)
        if links is None:
            return None
        for i in (0, 1):
            signal = links.signal[i]
            if signal not in ("broken", "kept"):
                continue
            if self._previous.get((i, "relationship")) == (links.serial[i], signal):
                continue
            self.clear()
            self._relationship(links, i, False)
            self._air(0)
            return self.active
        return None

    def update(self, session, seconds, muted=False):
        self.prepare(session)
        self._clock += seconds
        self._read(session, muted)
        if muted or self.channel == -1:
            self.clear()
        else:
            self._air(seconds)
        return self.active
