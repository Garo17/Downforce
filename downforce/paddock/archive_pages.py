"""Browse period documents without touching the live entry book."""

from dataclasses import dataclass
from math import ceil
from re import escape, search

import pygame as pg

from ..draw import lap_time
from ..market import Deal
from . import archive as files
from . import team as constructor
from .archive_photo import SIZE, photo
from .contracts import Agreement
from .sheet import PARCHMENT, TERMINAL, Sheet
from .sponsors import BONUS, PANELS

X, W, END = 317, 904, 1221


def _setting(b, key, length, default=0):
    return b.knobs.get("arc-" + key, default) % max(1, length)


def _year(b):
    seasons = files.seasons(b.career)
    return seasons[_setting(b, "year", len(seasons), -1)]


def _meeting(b):
    season = _year(b)
    return season, _setting(b, "round", len(season.records), -1) + 1


def _years(b, s, year):
    s.switch("arc-year", str(year), X, 235, 227)


def _doc(s, year, x=X, y=294, w=W, h=311):
    paper = Sheet(s.dst, s.mouse, year)
    paper.items, paper.keys = s.items, s.keys
    paper.box(x, y, w, h, paper.theme.paper)
    if paper.theme is TERMINAL:
        for line in range(y+3, y+h-2, 4):
            paper.line(x+1, line, x+w-2, line, (13, 31, 30))
    if paper.theme is PARCHMENT and h > 100:
        paper.line(x+12, y+11, x+w-13, y+11, paper.theme.ink, 2)
        paper.line(x+12, y+h-11, x+w-13, y+h-11)
    paper.box(x, y, w, h, paper.theme.rule, 1)
    return paper


def _heading(doc, title, stamp, x=X, w=W, y=323):
    doc.write(title, x+16, y, 24, "title", width=w-159)
    doc.write(stamp, x+w-16, y, 14, "code", doc.theme.accent, "right", width=144)
    doc.line(x+15, y+19, x+w-15, y+19)


def _track(track):
    return track.replace("_", " ")


def _time(t):
    return lap_time(t) if t is not None else "—"


def _round_switch(s, season, n):
    if season.records:
        track = season.records[n-1].track
        s.switch("arc-round", f"R{n:02}  /  {_track(track)}", 560, 235, 443, keys=True)
    else:
        s.write("No classified races", 560, 255, 18, "strong")


def _table(s, headers):
    for x, label in headers:
        s.write(label, x, 356, 14, "code", s.theme.dim)


def _clipping(c, year, n):
    return any(e.year == year and e.round == n for e in c.world.press.archive)


def _race(b, s, season, n):
    c = b.career
    race = season.records[n-1]
    doc = _doc(s, season.year)
    _heading(doc, _track(race.track), race.weather)
    _table(doc, ((335, "POS"), (389, "NO."), (448, "DRIVER"), (684, "ENTRANT"), (922, "TIME / STATUS"), (1081, "CHASSIS")))
    starts = files.meeting_starts(c, season, n)
    for rank, seat in enumerate(race.order):
        pos, y = starts[seat], 386+34*rank
        doc.write(f"{rank+1:02}" if race.finish[seat] is not None else "—", 335, y, 18, "strong")
        doc.write(f"{seat+7:02}", 389, y, 16, "code", doc.theme.accent)
        doc.write(pos.driver, 448, y, 17, "strong", width=216)
        doc.write(pos.entrant, 684, y, 16, "body", width=214)
        doc.write(_time(race.finish[seat]) if race.finish[seat] else pos.result, 922, y, 15, "code", width=150)
        serial = c.world.chassis.frames[pos.frame].serial
        doc.button(f"arc-frame:{pos.frame}", 1078, y-14, 128, 28, serial)
        doc.line(331, y+17, 1207, y+17)
    if race.fastest:
        seat, elapsed = race.fastest
        doc.write(f"Fastest lap   {starts[seat].driver}   ·   {_time(elapsed)}", 335, 585, 15, "code",
                  doc.theme.accent, width=867)
    s.button(f"arc-photo:{season.year}:{n}:{race.order[0]}", X, 619, 275, 36, "PHOTOGRAPHS")
    s.button(f"arc-press:{season.year}:{n}", 607, 619, 275, 36, "PRESS CLIPPINGS",
             locked=not _clipping(c, season.year, n))
    s.button("arc-results-2", 897, 619, 324, 36, "TRACK LAP RECORDS")


def _standings(b, s, season):
    c = b.career
    doc = _doc(s, season.year)
    state = "FINAL" if season.complete else "PROVISIONAL"
    _heading(doc, "Championship tables", state)
    maps = (season.register.names, season.register.teams)
    for column, (label, names) in enumerate(zip(("DRIVERS", "CONSTRUCTORS"), maps, strict=True)):
        x = 333+column*448
        rows = season.standings(bool(column))
        chunk = _setting(b, "standings", ceil(len(rows)/6))
        doc.write(label, x, 356, 15, "code", doc.theme.dim)
        doc.write("WINS    PTS", x+426, 356, 14, "code", doc.theme.dim, "right")
        for rank, row in enumerate(rows[chunk*6:chunk*6+6], 1+chunk*6):
            y = 386+34*((rank-1) % 6)
            doc.write(f"{rank:02}", x, y, 17, "code", doc.theme.accent)
            doc.write(names[row.index], x+49, y, 18, "strong", width=257)
            doc.write(f"{row.wins:3}    {row.points:3}", x+426, y, 15, "code", align="right")
            doc.line(x, y+16, x+426, y+16)
    win = files.first_win(c)
    s.button("arc-first-win", X, 619, 332, 36, "OUR FIRST WINNING CHASSIS", locked=not win)
    if max(len(season.standings()), len(season.standings(True))) > 6:
        s.switch("arc-standings", "More places", 879, 616, 342)


def _lap_records(b, s, season, n):
    track = season.records[n-1].track
    rows = files.course_records(b.career, track)
    layouts = sorted(rows)
    current = layouts.index(season.register.layouts.get(track, 0))
    layout = layouts[(current + b.knobs.get("arc-layouts", 0)) % len(layouts)]
    data = rows[layout]
    year = max((row[0].year for row in data if row), default=season.year)
    doc = _doc(s, year, h=281)
    stamp = "ORIGINAL" if not layout else f"WORKS {layout}"
    _heading(doc, f"{_track(track)} lap records", stamp)
    for i, (label, row) in enumerate(zip(("Qualifying", "Grand Prix"), data, strict=True)):
        y = 387+i*93
        doc.write(label, 335, y, 19, "strong")
        if row:
            entry, elapsed = row
            doc.write(_time(elapsed), 535, y, 25, "title", doc.theme.accent)
            doc.write(entry.driver, 750, y, 19, "strong", width=255)
            doc.write(f"{entry.entrant}  /  {entry.year} R{entry.round:02}", 750, y+30, 16, "code", width=282)
            doc.button(f"arc-race:{entry.year}:{entry.round}", 1054, y-8, 147, 42, "RESULT")
        else:
            doc.write("No time filed", 535, y, 18, "body")
        doc.line(334, y+57, 1204, y+57)
    s.button("arc-results-0", X, 619, 275, 36, "ROUND CLASSIFICATION")
    if len(rows) > 1:
        s.switch("arc-layouts", stamp, 860, 616, 361)


def _results(b, s):
    season, n = _meeting(b)
    mode = _setting(b, "results", 3)
    s.title("GP1 results", f"{season.year}   /   {len(season.records)} OF 12")
    _years(b, s, season.year)
    _round_switch(s, season, n)
    s.button(f"arc-results-{int(mode == 0)}", 1016, 235, 205, 40,
             "STANDINGS" if mode == 0 else "ROUND RESULT", locked=not season.records)
    if not season.records:
        doc = _doc(s, season.year, h=154)
        _heading(doc, "Results register", str(season.year))
        doc.write("The opening Grand Prix will appear here after classification.", 335, 381, 18, "body")
        if files.first_win(b.career):
            s.button("arc-first-win", X, 482, 332, 39, "OUR FIRST WINNING CHASSIS")
    elif mode == 1:
        _standings(b, s, season)
    elif mode == 2:
        _lap_records(b, s, season, n)
    else:
        _race(b, s, season, n)


def _frame_docs(c, frame):
    return [(i, brief) for i, brief in enumerate(c.world.briefs.files)
            if brief.batch and any(r.chassis == frame.serial for r in brief.batch.starts)]


def _chassis(b, s):
    c = b.career
    frames = c.world.chassis.frames
    s.title("Chassis register", f"{len(frames)} SERIAL NUMBERS")
    if not frames:
        s.write("The works register opens when GP1 is founded.", X, 254, 19, "body")
        return
    uid = _setting(b, "frame", len(frames))
    frame = frames[uid]
    started = list(files.starts(c, frame=uid))
    s.switch("arc-frame", f"{frame.serial}  /  {frame.alias or frame.factory}", X, 235, 561, keys=True)
    s.button("arc-first-win", 894, 235, 327, 40, "OUR FIRST WINNING CHASSIS", locked=not files.first_win(c))
    doc = _doc(s, frame.year, w=440)
    _heading(doc, frame.serial, str(frame.year), w=440)
    for j, (label, content) in enumerate((("Manufacturer", frame.factory), ("Registered owner", frame.owner),
                                         ("Workshop alias", frame.alias or "—"), ("Race starts", len(started)))):
        doc.row(label, content, 335, 365+j*34, 401)
    changes = [item for item in frame.changes if any(word in item for word in ("   Built by ", "   Sold to ",
                                                                             "   Rebuilt by ", " rebuilds "))]
    chunk = _setting(b, "frame-log", ceil(len(changes)/3), -1)
    for i, line in enumerate(changes[3*chunk:3*chunk+3]):
        # The left margin carries the original filing date, even for an old chassis rebuilt years later.
        year = int(line[:4]) if line[:4].isdigit() else frame.year
        leaf = _doc(s, year, 331, 489+i*32, 412, 30)
        leaf.write(line, 341, 504+i*32, 14, "code", width=389)
    drawings = _frame_docs(c, frame)
    if len(changes) > 3:
        s.switch("arc-frame-log", f"Workshop entries {chunk+1}/{ceil(len(changes)/3)}", X, 616,
                 260 if drawings else 441)
    if started:
        latest = started[-1]
        index = _setting(b, "frame-start", len(started), -1)
        p = started[index]
        leaf = _doc(s, p.year, 773, 294, 448)
        _heading(leaf, p.driver, p.result.upper(), 773, 448)
        leaf.write(f"{p.year} R{p.round:02}   ·   {_track(p.race.track)}", 792, 369, 17, "code",
                   leaf.theme.accent, width=407)
        leaf.row("Entrant", p.entrant, 792, 412, 407)
        leaf.row("Competition number", f"{p.seat+7:02}", 792, 452, 407)
        leaf.write(f"Last raced by {latest.driver}", 792, 493, 19, "strong", width=412)
        leaf.write(f"{latest.year} R{latest.round:02}   /   {latest.entrant}", 792, 520, 15, "code", width=410)
        s.switch("arc-frame-start", f"Race start {index+1} of {len(started)}", 789, 550, 419)
        s.button(f"arc-race:{p.year}:{p.round}", 773, 619, 139, 36, "RESULT")
        s.button(f"arc-photo:{p.year}:{p.round}:{p.seat}", 922, 619, 139, 36, "PHOTO")
        s.button(f"arc-person:{p.driver}", 1072, 619, 149, 36, "DRIVER")
    else:
        leaf = _doc(s, frame.year, 773, 294, 448)
        _heading(leaf, "Race log", str(frame.year), 773, 448)
        leaf.write("No Grand Prix starts recorded.", 793, 379, 19, "body")
    if drawings:
        i, _ = drawings[-1]
        x = 589 if len(changes) > 3 else X
        s.button(f"arc-drawing:{i}", x, 619, 758-x, 36, "DRAWING" if x > X else "ENGINEERING DRAWING")


def _photographs(b, s):
    c = b.career
    season, n = _meeting(b)
    s.title("Photographs", f"{season.year}   /   CONTACT SHEET")
    _years(b, s, season.year)
    _round_switch(s, season, n)
    if not season.records:
        s.write("The race photographer files the first plate after the opening Grand Prix.", X, 335, 19, "body")
        return
    race = season.records[n-1]
    seat = _setting(b, "seat", 6, race.order[0])
    p = files.meeting_starts(c, season, n)[seat]
    item = c.world.archive.race(season.year, n)
    doc = _doc(s, season.year, h=362)
    if item and item.exposures:
        doc.box(328, 309, SIZE[0], SIZE[1], doc.theme.ink)
        if s.dst is not None:
            s.dst.blit(photo(item.exposures, seat, race, season.year), (328, 309))
    else:
        doc.box(328, 309, SIZE[0], SIZE[1])
        doc.write("No race photograph on file", 616, 459, 26, "title", align="center", width=530)
    doc.write(p.driver, 925, 335, 23, "title", width=279)
    doc.write(f"{p.entrant}   /   {p.result}", 925, 367, 16, "code", doc.theme.accent, width=279)
    doc.row("Weather", race.weather.title(), 925, 406, 279)
    doc.row("Chassis", c.world.chassis.frames[p.frame].serial, 925, 444, 279)
    if item:
        doc.write(item.engines[seat], 926, 475, 16, "strong", width=278)
    for i in range(6):
        doc.button(f"arc-seat-{i}", 926+i*47, 502, 42, 37, f"{7+i:02}", selected=i == seat)
    doc.button(f"arc-frame:{p.frame}", 925, 565, 279, 37, "CHASSIS REGISTER")
    finish = race.finish[seat]
    caption = f"Finish {lap_time(finish)}" if finish is not None else race.reasons[seat] or "Retired"
    doc.write(f"{season.year} R{n:02}  ·  {_track(race.track)}  ·  {caption}", 331, 633,
              15, "code", width=577)
    doc.button(f"arc-race:{season.year}:{n}", 925, 616, 279, 34, "ROUND CLASSIFICATION")


def _historic(b, s):
    cup = b.career.world.past
    if not cup.races:
        s.title("Pre-1967 results")
        s.write("The historical meeting book is empty.", X, 255, 19, "body")
        return
    index = b.knobs.get("historic-race", -1) % len(cup.races)
    event = cup.races[index]
    doc = _doc(s, event.year, x=304, y=227, w=931, h=431)
    constructor.results(b, doc, cup, "Pre-1967 results")


def _series_person(name, cups):
    for cup in cups:
        series = "Junior Cup" if cup.junior else "Pre-1967"
        for i in range(len(cup.races)-1, -1, -1):
            race = cup.races[i]
            if name in race.names:
                seat = race.names.index(name)
                position = f"P{race.order.index(seat)+1}" if race.times[seat] else "Retired"
                link = f"arc-support:{int(cup.junior)}:{i}"
                yield race.year, series, race.teams[seat//2], position, link


def _driver_rows(c, subject):
    from .profiles import _records

    rows = []
    if subject.driver:
        for p in reversed(list(files.starts(c, driver=subject.name))):
            rows.append((p.year, f"GP1 R{p.round:02}", p.entrant, p.result, f"arc-race:{p.year}:{p.round}"))
        cups = [cup for cup, _ in _records(c, subject.driver)]
    else:
        cups = [subject.cup]
    return sorted([*rows, *_series_person(subject.name, cups)], key=lambda r: -r[0])


def _staff_rows(c):
    registry = {}
    known = set()
    for roll in files.staff_rolls(c):
        for p in roll.people:
            key = (roll.year, p.name, p.team, p.role, p.salary, p.term)
            if key in known:
                continue
            known.add(key)
            detail = f"£{p.salary}k / yr   ·   {p.term} yr" if p.term else ""
            registry.setdefault(p.name, []).append((roll.year, p.role, p.team, detail, ""))
    for cup in (c.world.past, c.world.academy):
        grids = cup.grids.copy()
        if cup.junior and not cup.slot and cup.year <= c.year:
            grids.append(cup.clubs)
        for i, grid in enumerate(grids):
            event = i*cup.rounds
            link = f"arc-support:{int(cup.junior)}:{event}:papers" if event < len(cup.races) else ""
            for club in grid:
                for name, role in ((club.engineer, "Club engineer"), (club.manager, "Club principal")):
                    registry.setdefault(name, []).append((cup.opening+i, role, club.name,
                                                          "Junior Cup" if cup.junior else "Pre-1967", link))
    return registry


def _subjects(c):
    from .profiles_pages import _roster

    return {p.identity: p for p in sorted((p for group in _roster(c) for p in group), key=lambda p: p.name)}


def _person_index(b, names):
    focus = b.knobs.get("arc-person-focus", "")
    return names.index(focus) if focus in names else _setting(b, "person", len(names))


def _career_rows(b, s, rows):
    if not rows:
        s.write("No race starts filed for this driver.", X, 341, 19, "body")
        return
    page_count = ceil(len(rows)/6)
    selected = _setting(b, "person-log", page_count)
    for i, (year, role, team, detail, link) in enumerate(rows[selected*6:selected*6+6]):
        y = 303+48*i
        doc = _doc(s, year, y=y, h=42)
        doc.write(year, 333, y+21, 16, "code", doc.theme.accent)
        doc.write(role, 428, y+21, 18, "strong", width=236)
        doc.write(team, 684, y+21, 17, "body", width=204)
        doc.write(detail, 902, y+21, 15, "code", width=196)
        if link:
            doc.button(link, 1092, y+5, 114, 31, "PAPERS" if link.endswith(":papers") else "RESULT")
    if page_count > 1:
        s.switch("arc-person-log", f"Career entries   {selected+1}/{page_count}", 806, 617, 415)


def _personnel(b, s):
    c = b.career
    staff = b.knobs.get("arc-staff", False)
    registry = _staff_rows(c) if staff else {}
    subjects = {} if staff else _subjects(c)
    identities = sorted(registry) if staff else list(subjects)
    s.title("Personnel", "STAFF ROLLS" if staff else "DRIVER RECORDS")
    s.button("arc-people-mode", 948, 235, 273, 40, "DRIVERS" if staff else "TECHNICAL STAFF")
    if not identities:
        s.write("No files have been opened.", X, 338, 20, "body")
        return
    identity = identities[_person_index(b, identities)]
    subject = subjects.get(identity)
    label = identity if staff else f"{subject.name}   /   {subject.role}"
    s.switch("arc-person", label, X, 235, 612, keys=True)
    rows = sorted(registry[identity], key=lambda r: -r[0]) if staff else _driver_rows(c, subject)
    _career_rows(b, s, rows)
    if not staff:
        s.button(f"arc-profile:{identity}", X, 620, 295, 36, "PERSONNEL DOSSIER")


def _teams(c):
    official = {name for season in files.seasons(c) if season.register for name in season.register.teams}
    past = {name for cup in (c.world.past, c.world.academy) for event in cup.races for name in event.teams}
    return [c.teams[0], *sorted((official | past) - {c.teams[0]})]


def _mentions(name, text):
    return search(r"(?<!\w)" + escape(name) + r"(?!\w)", text) is not None


def _history(c, name):
    events = [entry for entry in reversed(c.world.treasury.equity_log) if _mentions(name, entry)]
    for cup in (c.world.past, c.world.academy):
        events += [item for item in reversed(cup.news) if _mentions(name, item)]
        meetings = [(cup.opening+i, t) for i, grid in enumerate(cup.grids) for t in grid if t.name == name]
        if meetings:
            first, club = meetings[0]
            events.append(f"{first}   {club.partner}   /   {c.world.config.countries[club.country].name}   /   "
                          f"Principal {club.manager}   /   Engineer {club.engineer}")
    first = files.seasons(c)[0].register
    if first:
        finalists = c.world.past.survivors()[:2]
        for i, (club, entered) in enumerate(zip(finalists, first.teams[1:3], strict=True)):
            if club.name != entered and name in (club.name, entered):
                events.append(f"1967   {club.name} enters GP1 as {entered} under {club.partner} ownership.")
            if name in (club.name, entered):
                other = finalists[1-i]
                battle = c.world.past.rivalry(club.name, other.name)
                part = ("engines", "chassis", "reliability")[club.response(other)]
                events.append(f"1967   Against {other.name}   /   {battle.score}   /   Research focus on {part}")
    for entry in c.world.archive.companies:
        if name in entry.teams:
            index = entry.teams.index(name)
            country = c.world.config.countries[entry.countries[index]].name
            events.append(f"{entry.year}   {entry.owners[index]}   /   {country} licence")
    return sorted(events, key=lambda v: int(v[:4]), reverse=True)


def _makers(c, started):
    makers = {}
    files_by_round = {(r.year, r.round): r for r in c.world.archive.races}
    for entry in started:
        frame = c.world.chassis.frames[entry.frame]
        item = files_by_round.get((entry.year, entry.round))
        motor = item.engines[entry.seat] if item else "Engine unfiled"
        makers.setdefault((frame.factory, motor), []).append(entry)
    return sorted(makers.items(), key=lambda pair: (pair[1][-1].year, pair[1][-1].round), reverse=True)


def _constructors(b, s):
    c = b.career
    names = _teams(c)
    name = names[_setting(b, "constructor", len(names))]
    started = list(files.starts(c, team=name))
    events = _history(c, name)
    manufacturers = b.knobs.get("arc-makers", False)
    s.title("Constructors", "CHASSIS & ENGINE MAKERS" if manufacturers else "OWNERSHIP REGISTER")
    s.switch("arc-constructor", name, X, 235, 537, keys=True)
    s.button("arc-makers-mode", 872, 235, 349, 40, "OWNERSHIP" if manufacturers else "MANUFACTURERS")
    years = {p.year for p in started}
    gp_wins = sum(p.race.winner == p.seat for p in started)
    titles = sum(season.complete and season.register.teams[season.standings(True)[0].index] == name
                 for season in files.seasons(c) if season.register)
    pre = [event for event in c.world.past.races if name in event.teams]
    pre_titles = sum(bool(e.titles and e.titles[1] == name) for e in pre)
    s.write(f"GP1   {len(years)} seasons   ·   {len(started)} starts   ·   {gp_wins} wins   ·   {titles} titles",
            X, 303, 17, "strong", width=540)
    junior = [i for i, event in enumerate(c.world.academy.races) if name in event.teams]
    comparison = f"PRE-1967   {len(pre)} meetings   ·   {pre_titles} titles"
    if junior:
        comparison = f"JUNIOR CUP   {len(junior)} meetings"
    s.write(comparison, END, 303, 16, "code", s.theme.accent, "right", 350)
    if manufacturers:
        rows = _makers(c, started)
        where = _setting(b, "manufacturer", ceil(len(rows)/5))
        for i, ((factory, motor), entries) in enumerate(rows[where*5:where*5+5]):
            p = entries[-1]
            y = 326+53*i
            doc = _doc(s, p.year, y=y, h=47)
            doc.write(p.year, 333, y+24, 16, "code", doc.theme.accent)
            doc.write(factory, 435, y+24, 18, "strong", width=269)
            doc.write(motor, 707, y+24, 17, "body", width=297)
            doc.button(f"arc-frame:{p.frame}", 1017, y+7, 185, 33, f"{len(entries)} STARTS")
        if not rows:
            s.write("No GP1 manufacturer entries filed.", X, 362, 19, "body")
        if len(rows) > 5:
            s.switch("arc-manufacturer", f"Suppliers   {where+1}/{ceil(len(rows)/5)}", 846, 616, 375)
    else:
        where = _setting(b, "ownership", ceil(len(events)/5))
        for i, event in enumerate(events[where*5:where*5+5]):
            year = int(event[:4])
            y = 326+53*i
            doc = _doc(s, year, y=y, h=47)
            doc.write(year, 333, y+24, 16, "code", doc.theme.accent)
            doc.write(event[4:].strip(), 428, y+24, 17, "body", width=774)
        if not events:
            s.write("No ownership entries filed.", X, 362, 19, "body")
        if len(events) > 5:
            s.switch("arc-ownership", f"Ownership entries   {where+1}/{ceil(len(events)/5)}", 846, 616, 375)
    if pre:
        i = c.world.past.races.index(pre[-1])
        s.button(f"arc-support:0:{i}", X, 619, 333, 36, "PRE-1967 CLASSIFICATION")
    elif junior:
        s.button(f"arc-support:1:{junior[-1]}", X, 619, 333, 36, "JUNIOR CLASSIFICATION")


CONTRACTS = ("Race drivers", "Race engineers", "Power units", "Sponsor rights")


@dataclass(frozen=True)
class ContractFile:
    name: str
    affiliation: str
    terms: str
    agreement: Agreement | None = None


def _agreement_file(season, agreement):
    return ContractFile(
        agreement.name, f"{season.register.teams[0]}   /   No. {agreement.seat+7:02}",
        f"£{agreement.salary}k a year   ·   £{agreement.bonus}k per win   ·   "
        f"{agreement.years} yr from {agreement.year}", agreement,
    )


def _driver_terms(c, season):
    historical = c.history[season.year-files.FIRST] if season.year < c.year else None
    deals = [Deal(d["driver"], d["salary"], d["bonus"], d["years"])
             for d in historical.contracts] if historical else c.market.seats
    agreements = [a for a in c.world.contracts.agreements if a.year == season.year]
    for seat, deal in enumerate(deals):
        if deal is None:
            continue
        filed = next((a for a in reversed(agreements)
                      if a.seat == seat and a.state in ("Signed", "Closed") and a.matches(deal)), None)
        if filed is not None:
            yield _agreement_file(season, filed)
            agreements.remove(filed)
            continue
        yield ContractFile(
            c.market.drivers[deal.driver].name, f"{season.register.teams[seat//2]}   /   No. {seat+7:02}",
            f"£{deal.salary}k a year   ·   £{deal.bonus}k per win   ·   {deal.years} yr remaining",
        )
    for agreement in reversed(agreements):
        yield _agreement_file(season, agreement)

    # The journal records transaction fees separately from the filed agreement.
    ledger = historical.journal if historical else c.journal
    for row in reversed(ledger):
        cols = row.split("   ")
        if len(cols) == 6 and cols[0] in ("07", "08") and cols[2].endswith("k / yr") and " / win" in cols[3]:
            yield ContractFile(
                cols[1], f"{season.register.teams[0]}   /   No. {cols[0]}   /   Signature journal",
                "   ·   ".join(cols[2:]),
            )


def _engineer_terms(c, season):
    seen = set()
    rolls = [p.people for p in reversed(files.staff_rolls(c)) if p.year == season.year]
    for roll in rolls:
        for posting in roll:
            if not posting.term or not posting.role.startswith("Race engineer"):
                continue
            detail = f"£{posting.salary}k a year   ·   {posting.term} yr remaining"
            key = (posting.name, posting.role, posting.team, detail)
            if key not in seen:
                seen.add(key)
                yield ContractFile(posting.name, f"{posting.team}   /   {posting.role}", detail)


def _motor_terms(c, season):
    for row in c.world.motors.contracts:
        if row.startswith(f"{season.year} "):
            yield ContractFile(c.teams[0], "Power-unit agreement", row[4:].strip())


def _sponsor_terms(c, season):
    for deal in c.world.sponsors.contracts:
        if deal.year == season.year:
            name = c.world.config.sponsors[deal.sponsor].name
            rights = "Exclusive" if deal.exclusive else "Shared"
            yield ContractFile(name, f"{PANELS[deal.panel]}  /  {rights}  /  {BONUS[deal.bonus]}",
                               f"£{deal.retainer}k   ·   {deal.demand}")


def _contracts(b, s):
    c, season = b.career, _year(b)
    kind = _setting(b, "contract-kind", len(CONTRACTS))
    s.title("Contracts", str(season.year))
    _years(b, s, season.year)
    s.switch("arc-contract-kind", CONTRACTS[kind], 560, 235, 661, keys=True)
    forms = (_driver_terms, _engineer_terms, _motor_terms, _sponsor_terms)
    rows = list(forms[kind](c, season)) if season.register else []
    doc = _doc(s, season.year, h=317)
    _heading(doc, CONTRACTS[kind] + " file", str(season.year))
    if not rows:
        doc.write("No agreements filed for this season.", 335, 382, 19, "body")
        return
    idx = _setting(b, "contract-leaf", len(rows))
    row = rows[idx]
    agreement = row.agreement
    doc.write(row.affiliation, 335, 393, 17, "code", doc.theme.accent, width=700 if agreement else 865)
    doc.write(row.name, 335, 432, 29, "title", width=865)
    doc.write(row.terms, 335, 481, 20, "body", width=865)
    if agreement:
        doc.write(agreement.state, 1201, 393, 17, "code", doc.theme.accent, "right", width=150)
        doc.write(agreement.terms.summary(), 335, 516, 16, "code", doc.theme.accent, width=864)
        doc.write(f"Agent   /   {agreement.agent}     Awarded £{agreement.award}k", 695, 577,
                  15, "code", doc.theme.dim, width=510)
    if kind in (0, 1):
        doc.line(335, 557, 651, 557)
        doc.write("Terms on file", 335, 579, 15, "code", doc.theme.dim)
    if len(rows) > 1:
        s.switch("arc-contract-leaf", f"Document {idx+1} of {len(rows)}", 796, 617, 425)
    if kind == 0:
        s.button(f"arc-person:{row.name}", X, 620, 285, 37, "DRIVER CAREER")


def render(b, s, page):
    (_results, _chassis, _photographs, _personnel, _constructors, _contracts, _historic)[files.TABS.index(page)](b, s)
    s.pointer |= any(pg.Rect(rect).collidepoint(s.mouse) for _, rect, _ in s.items)


def _go(b, section, tab):
    from .desk import GROUPS

    group = next((i for i, (name, _mod) in enumerate(GROUPS) if name == section), None)
    if group is not None:
        module = GROUPS[group][1]
        b.group, b.tab = group, module.TABS.index(tab)
        b.confirmation = ""


def _set(b, **opts):
    b.knobs.update({"arc-" + key.replace("_", "-"): value for key, value in opts.items()})


def _jump(b, key, parts):
    c = b.career
    if key in ("arc-race", "arc-photo"):
        year, n = map(int, parts[:2])
        _set(b, year=year-files.FIRST, round=n-1, results=0, seat=int(parts[2]) if len(parts) == 3 else 0)
        _go(b, "Archives", "Photographs" if key == "arc-photo" else "GP1 results")
    elif key == "arc-frame":
        _set(b, frame=int(parts[0]), frame_start=-1, frame_log=-1)
        _go(b, "Archives", "Chassis register")
    elif key == "arc-person":
        identity = next((p.identity for p in _subjects(c).values() if p.driver and p.name == parts[0]), "")
        _set(b, person_focus=identity, person_log=0, staff=False)
        _go(b, "Archives", "Personnel")
    elif key == "arc-support":
        junior, idx = map(int, parts[:2])
        b.knobs["cup-entries"] = parts[2:] == ["papers"]
        b.knobs["academy-race" if junior else "historic-race"] = idx
        _go(b, "Constructor" if junior else "Archives", "Junior results" if junior else "Pre-1967")
    elif key == "arc-press":
        year, n = map(int, parts)
        year_editions = [e for e in c.world.press.archive if e.year == year]
        i = next((i for i, e in enumerate(year_editions) if e.round == n), None)
        if i is not None:
            b.knobs.update({"press-year": year, "press-edition": i})
            _go(b, "Media", "Press archive")
    elif key == "arc-drawing":
        i = int(parts[0])
        choices = c.world.briefs.files
        b.knobs.update({"brief-file": len(choices)-i-1, "brief-part": choices[i].batch.proposal})
        _go(b, "Engineering", "Prototypes")
    elif key == "arc-profile":
        # Resolve the current roster group. A historical guest can now be a retired driver.
        from .profiles_pages import _roster

        for i, group in enumerate(_roster(c)):
            profile = next((p for p in group if p.identity == parts[0]), None)
            if profile:
                b.knobs.update({"profile-role": i, "profile-driver": profile.identity, "profile-outing": 0})
                _go(b, "Personnel", "Driver file")
                break


def action(b, cmd, page):
    if cmd == "cup-entries":
        return constructor.action(b, cmd, page)
    if ":" in cmd:
        key, _, data = cmd.partition(":")
        parts = [data] if key in ("arc-person", "arc-profile") else data.split(":")
        return _jump(b, key, parts)
    if cmd == "arc-first-win":
        p = files.first_win(b.career)
        if p:
            return _jump(b, "arc-frame", [str(p.frame)])
    elif cmd.startswith(("arc-results-", "arc-seat-")):
        key, index = cmd[4:].rsplit("-", 1)
        _set(b, **{key: int(index)})
    elif cmd == "arc-people-mode":
        _set(b, staff=not b.knobs.get("arc-staff", False), person=0, person_focus="", person_log=0)
    elif cmd == "arc-makers-mode":
        _set(b, makers=not b.knobs.get("arc-makers", False))
    elif cmd.endswith(("-", "+")):
        key, delta = cmd[:-1], 1 if cmd[-1] == "+" else -1
        default = -1 if key in ("arc-round", "arc-year", "arc-frame-start", "arc-frame-log",
                                "historic-race") else 0
        if key == "arc-person":
            names = sorted(_staff_rows(b.career)) if b.knobs.get("arc-staff") else list(_subjects(b.career))
            _set(b, person=_person_index(b, names)+delta, person_focus="", person_log=0)
        else:
            b.knobs[key] = b.knobs.get(key, default) + delta
        if key == "arc-year":
            _set(b, round=-1, contract_leaf=0, standings=0, layouts=0)
            b.knobs.pop("arc-seat", None)
        elif key == "arc-round":
            _set(b, layouts=0)
            b.knobs.pop("arc-seat", None)
        elif key == "arc-frame":
            _set(b, frame_start=-1, frame_log=-1)
        elif key == "arc-constructor":
            _set(b, manufacturer=0, ownership=0)
        elif key == "arc-contract-kind":
            _set(b, contract_leaf=0)
    return None

