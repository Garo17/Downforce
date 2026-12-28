"""The principal's driver files, timing sheets and paddock contacts."""

from dataclasses import dataclass
from textwrap import wrap

from ..draw import lap_time
from . import profiles as files
from .profiles_portraits import portrait
from .series import JUNIOR_ROUNDS

ROLE = ("GP1 entry", "Available", "Former drivers", "Junior")


@dataclass(frozen=True)
class Subject:
    name: str
    age: int
    nation: int
    role: str
    team: str
    identity: str
    driver: object = None
    record: object = None
    cup: object = None

    @property
    def totals(self):
        p = self.driver or self.record
        return p.starts, p.wins, p.podiums


def _roster(c):
    m, w = c.market, c.world
    register = c.season.register
    filed = register.filed if register and not c.winter and not c.season.complete else None
    grid = [register.drivers[i] for i in filed.people] if filed else []
    roster = [[] for _ in ROLE]
    linked = {(cup.junior, p.name) for cup in (w.past, w.academy) for p in cup.people
              if 0 <= p.market_id < len(m.drivers) and m.drivers[p.market_id].name == p.name}
    for d in m.drivers:
        team = ""
        seat = m.seat(d.id)
        if d.retired:
            group, role = 2, "Retired"
        elif d.id in grid:
            n = grid.index(d.id)
            group, team = 0, register.teams[filed.owners[n]]
            role = "Race driver" if n == seat else "Guest" if n == 5 and w.invitation.driver == d.id else "Relief driver"
        elif seat is not None:
            group, role, team = 0, "Contracted", c.teams[seat // 2]
        else:
            group, role = 1, "Available"
            if d.id in w.safety.reserve:
                role = "Relief nominee"
        if not w.safety.fit(c, d.id):
            role = w.safety.summary(c, d.id)
        roster[group].append(Subject(d.name, d.age, w.nation(c, d.id), role, team, files.key(d), d))
    for cup in (w.past, w.academy):
        for p in cup.people:
            if (cup.junior, p.name) in linked or not (p.starts or cup.junior):
                continue
            group = 3 if cup.junior else 2
            role = "Junior driver" if cup.junior else "Pre-founding GP1"
            identity = ("J/" if cup.junior else "H/") + p.name
            roster[group].append(Subject(p.name, c.year - p.born, p.country, role, p.last_team,
                                         identity, record=p, cup=cup))
    return [sorted(group, key=lambda p: (p.driver is None, p.name)) for group in roster]


def _selection(b):
    roster = _roster(b.career)
    options = [i for i, group in enumerate(roster) if group]
    which = b.knobs.get("profile-role", options[0])
    if which not in options:
        which = options[0]
    group = roster[which]
    focus = b.knobs.get("profile-driver")
    p = next((p for p in group if p.identity == focus), group[0])
    return options, which, group, p


def _pick(b, s, page):
    _, group, _, p = _selection(b)
    s.title(page)
    s.switch("profile-role", ROLE[group], 317, 240, 259)
    s.switch("profile-driver", p.name, 601, 240, 620, keys=True)
    return p


def _copy(s, prose, x, y, width, *, chars=67, colour=None):
    for line in wrap(prose, chars, break_long_words=False, break_on_hyphens=False):
        s.write(line, x, y, 17, "body", colour, width=width)
        y += 23
    return y


def _profile(b, s, p):
    c, w = b.career, b.career.world
    country = w.config.countries[p.nation].name
    s.box(317, 298, 259, 346, s.theme.panel)
    s.box(317, 298, 259, 346, s.theme.rule, 1)
    if s.dst is not None:
        s.dst.blit(portrait(c, p.name, p.age), (326, 307))
    s.write(country, 332, 567, 19, "strong", width=232)
    s.write(p.role, 332, 597, 16, "code", s.theme.accent, width=232)
    s.write(f"Age {p.age}" + (f"  /  {p.team}" if p.team else ""), 332, 623, 15, "code", width=232)
    aim, fear, _ = files.temperament(c.seed, p.name)
    info = w.profiles.person(c, p.driver) if p.driver else None
    starts, wins, podiums = p.totals
    titles = (p.driver or p.record).titles
    if p.driver and c.season.records and p.driver.id in c.season.register.drivers:
        index = c.season.register.drivers.index(p.driver.id)
        standings = c.season.standings()
        current = next((row for row in standings if row.index == index), None)
        if current:
            starts, wins, podiums = starts + current.starts, wins + current.wins, podiums + current.podiums
            titles += c.season.complete and current is standings[0]
    s.write("Career record", 601, 319, 27, "title", width=448)
    if titles:
        s.write(f"{titles} championship" + ("s" if titles != 1 else ""), 1221, 320, 15, "code",
                s.theme.accent, "right", 158)
    stats = (("Starts", starts), ("Wins", wins), ("Podiums", podiums))
    for i, (label, value) in enumerate(stats):
        s.metric(label, value, 601 + i * 212, 347, 196)
    if p.record:
        cup = "Junior programme" if p.cup.junior else "Pre-founding GP1"
        s.row("Series", cup, 601, 458, 620)
        s.row("Championships", p.record.titles, 601, 496, 620)
        s.write("Open Timesheets to review the recorded classifications.", 601, 545, 17, "body", width=620)
        return
    s.row("Ambition", files.AMBITIONS[aim], 601, 453, 620)
    s.row("Concern", files.FEARS[fear], 601, 486, 620)
    s.row("Confidence", info.confidence_label, 601, 519, 620, accent=True)
    available = w.profiles.opened and not (c.retired or p.driver.retired or c.season.checkpoint)
    available = available and w.safety.fit(c, p.driver.id)
    if info.interviews:
        n = b.knobs.get("profile-conversation", 0) % len(info.interviews)
        meeting = info.interviews[-1-n]
        if len(info.interviews) > 1:
            s.button("profile-conversation-", 601, 549, 38, 39, "<")
            s.button("profile-conversation+", 1183, 549, 38, 39, ">")
        year, rnd = divmod(meeting.date-1, 12)
        stamp = f"{1967+year} after R{rnd+1:02}" if meeting.date else "1967 winter"
        s.write(f"{stamp}   /   {files.QUESTIONS[meeting.question]}",
                652, 547, 13, "code", s.theme.dim, width=519)
        _copy(s, f"“{meeting.answer}”", 652, 567, 519, chars=62)
    elif available:
        s.write("Ask a question to file the driver's account.", 601, 559, 17, "body", width=620)
    elif c.season.checkpoint:
        s.write("Interview access resumes after this race weekend.", 601, 559, 17, "body", width=620)
    else:
        s.write("No interview on file.", 601, 559, 17, "body", width=620)
    if available:
        locked = bool(info.conversation(files.date(c)))
        for i, question in enumerate(files.QUESTIONS):
            s.button(f"profile-interview-{i}", 601 + i * 212, 601, 196, 40, question.upper(), locked=locked)


@dataclass(frozen=True)
class Outing:
    stamp: int
    title: str
    race: object
    number: int
    register: object = None


def _outings(c, p):
    log = []
    if p.driver:
        for stamp, s, race, i in files._events(c, p.driver.id):
            year, n = divmod(stamp-1, 12)
            log.append(Outing(stamp, f"{1967+year} R{n+1:02}   {race.track}", race, i, s.register))
        cups = list(files._records(c, p.driver))
    else:
        cups = [(p.cup, p.record)]
    for cup, driver in cups:
        for n, race in enumerate(cup.races):
            if driver.name in race.names:
                slot = JUNIOR_ROUNDS[n % cup.rounds] if cup.junior else n % cup.rounds + 1
                stamp = (race.year - 1967) * 12 + slot
                series = "Junior" if cup.junior else "GP1"
                log.append(Outing(stamp, f"{race.year} {series}   {race.track}", race, race.names.index(driver.name)))
    return sorted(log, key=lambda item: -item.stamp)


def _debrief(w, name, uid, stamp):
    person = w.profiles.people.get(f"{uid}/{name}")
    return next((note for note in reversed(person.debriefs) if note.date == stamp), None) if person else None


def market_note(c, driver):
    """Latest public evidence for a licence, including amended results and junior starts."""
    if not c.world:
        return driver.report
    for year in range(c.year, 1966, -1):
        season = c.season if year == c.year else c.history[year-1967].season
        reg = season.register
        if not reg or driver.id not in reg.drivers:
            continue
        licence = reg.drivers.index(driver.id)
        for n in range(len(season.records), 0, -1):
            race = season.records[n-1]
            if licence not in race.entry.people:
                continue
            i = race.entry.people.index(licence)
            place = f"P{race.order.index(i)+1}" if race.finish[i] is not None else "RET"
            if race.reasons[i] == "Disqualified":
                place = "DSQ"
            stamp = (year-1967)*12 + n
            note = _debrief(c.world, driver.name, driver.id, stamp)
            clock = ""
            if note and note.lap:
                clock = "   Lap " + lap_time(note.lap)
            elif race.qualifying[i]:
                clock = "   Q " + lap_time(race.qualifying[i])
            return f"{year} {race.track.replace('_', ' ')}   {place}{clock}"
    for cup, person in files._records(c, driver):
        for race in reversed(cup.races):
            if person.name in race.names:
                i = race.names.index(person.name)
                place = f"P{race.order.index(i)+1}" if race.times[i] is not None else "RET"
                series = "Junior" if cup.junior else "GP1"
                return f"{race.year} {series}   {race.track.replace('_', ' ')}   {place}"
    return "No race record on file"


def _result(s, p, event, w):
    r, reg, base = event.race, event.register, event.number
    if reg:
        names = [reg.names[i] for i in r.entry.people]
        uid = files._ids(reg, r)
        notes = [_debrief(w, n, i, event.stamp) for n, i in zip(names, uid, strict=True)]
        best = [d.lap if d else None for d in notes]
        if r.fastest:
            best[r.fastest[0]] = r.fastest[1]
        finish, quals, team = r.finish, r.qualifying, reg.teams[r.entry.owners[base]]
        s.write(f"{team}  /  Race conditions {r.weather.lower()}", 317, 366, 16, "code", s.theme.accent, width=585)
        heads = ("QUALIFYING", "RACE LAP", "QUAL. Δ")
    else:
        names, finish, quals = r.names, r.times, [None] * 6
        best, notes, team = r.times, [None] * 6, r.teams[base//2]
        s.write(team, 317, 366, 16, "code", s.theme.accent, width=585)
        heads = ("", "RACE TIME", "RACE Δ")
    columns = (669, 790, 901)
    s.write("FIN.", 328, 400, 14, "code", s.theme.dim)
    s.write("DRIVER", 376, 400, 14, "code", s.theme.dim)
    for label, x in zip(heads, columns, strict=True):
        s.write(label, x, 400, 14, "code", s.theme.dim, "right")
    delta = quals if reg else finish
    for slot, i in enumerate(r.order):
        y = 429 + slot * 32
        colour = s.theme.accent if i == base else s.theme.ink
        if i == base:
            s.box(317, y-14, 599, 29)
        s.write(f"{slot+1:02}" if finish[i] is not None else "RET", 328, y, 15, "code", colour)
        s.write(names[i], 376, y, 17, "strong", colour, width=169)
        a = lap_time(quals[i]) if reg else ""
        comparable = delta[i] and delta[base] and (reg or r.laps[i] == r.laps[base])
        difference = f"{delta[i] - delta[base]:+.3f}s" if comparable else "—"
        for value, x in zip((a, lap_time(best[i]), difference), columns, strict=True):
            s.write(value, x, y, 16, "code", colour, "right", 112)
        s.line(317, y+16, 915, y+16)
    s.write(f"Time differences from {p.name}", 317, 635, 15, "code", s.theme.dim, width=597)
    s.line(931, 354, 931, 641)
    s.write("ENGINEER'S LOG", 950, 377, 16, "code", s.theme.accent, width=271)
    note = notes[base]
    if note:
        y = _copy(s, note.note, 950, 415, 271, chars=34)
        s.write(note.engineer, 950, y+9, 16, "strong", width=271)
        s.line(950, y+32, 1221, y+32)
        _copy(s, note.memory + ".", 950, y+53, 271, chars=34, colour=s.theme.accent)
    else:
        _copy(s, "Only the official classification was filed for this meeting.", 950, 415, 271, chars=33)


def _times(b, s, p):
    events = _outings(b.career, p)
    if not events:
        s.write("No timed meetings on file.", 317, 328, 23, "strong")
        s.write("The timing sheet opens after a classified GP1 or junior start.", 317, 375, 17, "body")
        return
    idx = b.knobs.get("profile-outing", 0) % len(events)
    event = events[idx]
    s.switch("profile-outing", event.title, 317, 299, 598)
    s.write(f"{idx+1} / {len(events)}", 1221, 319, 16, "code", s.theme.dim, "right")
    _result(s, p, event, b.career.world)


def _company(cup, focus):
    shared = {}
    for race in cup.races:
        if focus not in race.names:
            continue
        team = race.names.index(focus) // 2
        for i, name in enumerate(race.names):
            if name == focus:
                continue
            starts, garages = shared.get(name, (0, 0))
            shared[name] = starts + 1, garages + (i // 2 == team)
    return shared


def _connections(cup, focus, exclude=()):
    for name, (starts, garages) in _company(cup, focus).items():
        if name not in exclude:
            bond = "Former teammate" if garages else "Raced together"
            note = f"{garages} shared entries" if garages else f"{starts} shared starts"
            yield name, bond, note


def _contacts(c, p):
    if p.driver is None:
        return sorted(_connections(p.cup, p.name), key=lambda row: (row[1] != "Former teammate", row[0]))
    w, d = c.world, p.driver
    rows = []
    for other in c.market.drivers:
        if d.id == other.id:
            continue
        pair = w.profiles.pair(c, d, other)
        recorded = w.profiles.bond(d, other)
        if not recorded and pair.respect == .5 and not (pair.rivalry or pair.battles or pair.clashes or pair.assists):
            continue
        detail = pair.history if pair.assists != 0 or pair.clashes or pair.battles else "Shared GP1 entries"
        if other.retired:
            detail += " · retired"
        bond = "Grudge" if pair.clashes and pair.respect < .38 else pair.bond
        rows.append((other.name, bond, detail))
    # Retired members of the predecessor series and unpromoted juniors can still
    # have worked with a campaign driver. Link the shared entry books without
    # assigning either person the records of a new market occupant.
    market_names = {d.name for d in c.market.drivers}
    for cup, driver in files._records(c, d):
        rows.extend(_connections(cup, driver.name, market_names))
    sig = ("Grudge", "Strained", "Fierce rivals", "Friends", "Sporting rivals", "Rivals",
           "Respect", "Professional", "Former teammate", "Raced together")
    return sorted(rows, key=lambda row: (sig.index(row[1]), row[0]))


def _ties(b, s, p):
    c = b.career
    rows = _contacts(c, p)
    s.write("DRIVER", 328, 365, 14, "code", s.theme.dim)
    s.write("RELATIONSHIP", 523, 365, 14, "code", s.theme.dim)
    s.write("SHARED HISTORY", 911, 365, 14, "code", s.theme.dim, "right")
    if rows:
        count = (len(rows) + 5) // 6
        n = b.knobs.get("profile-contacts", 0) % count
        s.switch("profile-contacts", f"{len(rows)} contacts   ·   {n+1}/{count}", 317, 299, 598)
        for j, (name, bond, note) in enumerate(rows[n*6:n*6+6]):
            y = 396 + j * 39
            if j % 2 == 0:
                s.box(317, y-18, 598, 36)
            s.write(name, 328, y, 17, "strong", width=174)
            s.write(bond, 523, y, 16, "code", s.theme.accent, width=160)
            s.write(note, 911, y, 15, "code", align="right", width=221)
            s.line(317, y+18, 915, y+18)
    else:
        s.write("No shared race history has been filed.", 328, 404, 18, "body", width=550)
    s.line(931, 299, 931, 642)
    if p.driver is None:
        s.write("LAST GARAGE", 950, 323, 16, "code", s.theme.accent, width=271)
        s.write(p.team or "No classified start", 950, 359, 19, "strong", width=271)
        return
    info = c.world.profiles.person(c, p.driver)
    trust = info.trust.get(c.teams[0])
    trust = ("No record" if trust is None else "Broken" if trust < .22 else
             "Strained" if trust < .45 else "Strong" if trust >= .76 else "Steady")
    s.write(c.teams[0].upper(), 950, 323, 16, "code", s.theme.accent, width=271)
    s.row("Pit wall trust", trust, 950, 359, 271, accent=True)
    s.write("RECENT MEMORIES", 950, 405, 15, "code", s.theme.accent, width=271)
    if not info.debriefs:
        s.write("No race debriefs on file.", 950, 449, 17, "body", width=271)
    for j, d in enumerate(reversed(info.debriefs[-3:])):
        year, n = divmod(d.date-1, 12)
        y = 447 + j * 61
        s.write(f"{1967+year}    R{n+1:02}", 950, y, 14, "code", s.theme.dim, width=271)
        _copy(s, d.memory, 950, y+21, 271, chars=32)


def render(b, s, page):
    p = _pick(b, s, page)
    if page == "Driver file":
        _profile(b, s, p)
    elif page == "Timesheets":
        _times(b, s, p)
    elif page == "Paddock ties":
        _ties(b, s, p)


def action(b, cmd, page):
    c = b.career
    options, role, choices, p = _selection(b)
    if page == "Driver file" and cmd.startswith("profile-interview-") and p.driver:
        try:
            topic = int(cmd.removeprefix("profile-interview-"))
        except ValueError:
            return None
        result = c.world.profiles.interview(c, p.driver, topic)
        b.knobs["profile-conversation"] = 0
        return result
    if cmd.endswith(("-", "+")):
        key, delta = cmd[:-1], 1 if cmd.endswith("+") else -1
        if key == "profile-role":
            b.knobs[key] = options[(options.index(role) + delta) % len(options)]
            b.knobs["profile-outing"] = b.knobs["profile-contacts"] = b.knobs["profile-conversation"] = 0
        elif key == "profile-driver":
            b.knobs[key] = choices[(choices.index(p) + delta) % len(choices)].identity
            b.knobs["profile-outing"] = b.knobs["profile-contacts"] = b.knobs["profile-conversation"] = 0
        elif (key, page) in (("profile-outing", "Timesheets"), ("profile-contacts", "Paddock ties"),
                             ("profile-conversation", "Driver file")):
            b.knobs[key] = b.knobs.get(key, 0) + delta
    return None
