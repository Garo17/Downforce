"""National clubs, the annual congress and the stewards' hearings."""

import pygame as pg

from ..draw import DARK, WHITE
from . import venues
from .control import MEDICAL, PROTECTION
from .records import require
from .tribunal import GROUNDS, STAGES

TABS = ("National clubs", "Regulations", "Protests", "Hearings", "Race safety", "Hosting rights", "Circuit works")


def _page(b, key, choices, start=0):
    return choices[b.knobs.get(key, start) % len(choices)]


def _clubs(b, s, c):
    w = c.world
    f = w.federation
    club = _page(b, "delegate", f.clubs)
    nation = w.config.countries[club.nation]
    s.title("National clubs", "UBV  /  MOTORING FEDERATION")
    s.switch("delegate", club.name, 317, 240, 520, keys=True)
    s.write(nation.bloc.upper()+" BLOC", 1220, 259, 17, "code", s.theme.accent, "right")
    s.row("Delegate", club.delegate, 317, 328, 457)
    s.row("Elected", club.since, 317, 371, 457)
    s.row("Our meetings", club.meetings, 317, 414, 457)
    s.row("Alliance", "Member" if club.nation in f.allies else "Neutral", 317, 457, 457)
    s.box(804, 303, 414, 176, DARK)
    s.write("ALLIED CLUBS", 825, 326, 16, "code", WHITE, spacing=1)
    for i, seat in enumerate(f.allies[:8]):
        s.write(w.config.countries[seat].name, 826+(i//4)*186, 362+(i%4)*30, 18, "strong", WHITE, width=172)
    s.write("Allied clubs support your host proposals and open talks with registered teams.",
            317, 523, 19, "body", width=902)
    s.write("Each registered entrant has one ballot, including customer teams and privateers.",
            317, 556, 19, "body", width=902)
    s.button("meet", 317, 592, 466, 49, "INVITE DELEGATION   £4k", pg.K_RETURN,
             locked=bool(c.season.checkpoint) or club.name in f.campaigns)
    s.write(f"{len(f.allies)} allies / {len(f.clubs)} clubs", 1218, 615, 18, "code", s.theme.accent, "right")


def _motions(b, s, c):
    f = c.world.federation
    p = _page(b, "ballot", f.active(c))
    frozen = bool(c.season.checkpoint)
    s.title(f"Congress   /   {c.year+1}", "SIMPLE MAJORITY   /   TIES FAIL")
    s.switch("ballot", p.name, 317, 241, 455, keys=True)
    s.write(f.clubs[p.club].name, 1219, 261, 17, "code", s.theme.accent, "right", 429)
    s.write(p.cause, 317, 311, 19, "strong", width=898)
    votes = f.votes(c, p)
    forecast = f"{votes.count(1)} for    {votes.count(-1)} against    {votes.count(0)} abstain"
    s.write(f"Forecast    {forecast}", 317, 350, 17, "code", s.theme.accent, width=895)
    for i, label in enumerate(("AGAINST", "ABSTAIN", "FOR")):
        s.button(f"vote-{i}", 317+i*165, 379, 155, 39, label, selected=p.vote==i-1,
                 locked=frozen or bool(p.canvassed))
    s.write("Voting closes at year end.", 1218, 398, 18, "body", align="right")
    teams = c.season.register.teams
    idx = _page(b, "lobby", range(1, len(teams)))
    name = teams[idx]
    s.switch("lobby", name, 317, 443, 423)
    cost = 2 if f.host(c, idx) in f.allies else 5
    invited = name in p.canvassed
    s.button("seek", 757, 443, 461, 42, "TALKS HELD" if invited else f"SEEK SUPPORT   £{cost}k",
             locked=frozen or not p.vote or invited)
    s.line(317, 504, 1218, 504)
    s.switch("measure", _page(b, "measure", f.available(c)), 317, 526, 423)
    s.button("propose", 757, 526, 461, 42, "NEW MOTION   £3k", locked=frozen)
    stops = "Fuel stops allowed" if c.era.rules.refuelling else "Fuel stops banned"
    s.write(f"{stops}    /    {f.permits(c)} tests    /    {1.5*f.power:.1f}% power reduction",
            317, 600, 16, "code", s.theme.accent, width=892)
    if f.log:
        s.write(f.log[-1], 317, 638, 16, "code", s.theme.dim, width=892)


def _selection(b):
    c = b.career
    previous = c.season.complete or (bool(c.season.records) and bool(b.knobs.get("finished")))
    entry = c.season.records[-1].entry if previous else c.season.register.filed
    team = _page(b, "accused", sorted(set(entry.owners)-{0}))
    return previous, team, _page(b, "suspect", GROUNDS)


def _protest(b, s, c):
    s.title("Technical protest", "DEPOSIT    £4k")
    if c.winter:
        s.write("The technical inspector accepts protests once the grid is registered.", 317, 302, 21, "body")
        return
    past, team, grounds = _selection(b)
    reg = c.season.register
    n = len(c.season.records) + (not past)
    for i, label in enumerate(("NEXT RACE", "LAST RESULT")):
        s.button(f"context-{i}", 317+i*225, 245, 215, 42, label, selected=int(past)==i,
                 locked=not c.season.records or c.season.complete)
    s.write(f"R{n:02}    {reg.calendar[n-1].replace('_', ' ')}", 1220, 265, 19, "code", s.theme.accent, "right", 414)
    s.switch("accused", reg.teams[team], 317, 327, 444, keys=True)
    s.switch("suspect", grounds, 775, 327, 445)
    s.line(317, 397, 1220, 397)
    for i, line in enumerate((
        "The entrant keeps its place while inspectors check the sealed parts.",
        "The result stays provisional until the stewards rule. You can request a second inspection.",
        "A successful protest returns your deposit. New wording goes to the clubs for a vote.",
    )):
        s.write(line, 317, 431+i*34, 19, "body", width=900)
    s.button("lodge", 317, 554, 443, 50, "FILE PROTEST    ENTER", pg.K_RETURN,
             primary=True, locked=bool(c.season.checkpoint))
    pending = c.world.tribunal.pending(c.year, n)
    s.write("PROVISIONAL" if pending else "UNCONTESTED", 1220, 579, 17, "code",
            s.theme.alert if pending else s.theme.accent, "right")


def _hearings(b, s, c):
    file = c.world.tribunal
    s.title("Stewards' hearings", f"{len(file.cases)} CASES")
    if not file.cases:
        s.write("No protests or technical investigations on file.", 317, 302, 23, "strong")
        return
    case = _page(b, "docket", file.cases, -1)
    season = c.season if case.year == c.year else c.history[case.year-1967].season
    name = season.register.teams[case.team]
    s.switch("docket", f"{case.year}    /    R{case.round:02}    /    {name}", 317, 243, 520, keys=True)
    s.write(STAGES[case.stage].upper(), 1219, 263, 17, "code", s.theme.accent, "right", 360)
    s.row("Applicant", case.plaintiff, 317, 325, 432)
    s.row("Subject", case.grounds, 780, 325, 439)
    s.row("First ruling", case.initial or "Pending", 317, 374, 432)
    s.row("Appeal", case.appeal or "–", 780, 374, 439)
    s.write(case.note, 317, 430, 19, "body", width=896)
    s.write(case.ruling or "Awaiting the stewards", 317, 489, 34, "title", s.theme.accent, width=896)
    s.write("Unresolved cases proceed after each race. Winter closes the appeal period.",
            317, 535, 17, "body", width=903)
    locked = bool(c.season.checkpoint)
    if case.stage == 1:
        s.button("hear", 317, 579, 448, 49, "HOLD HEARING   ENTER", pg.K_RETURN, primary=True, locked=locked)
    elif case.stage == 2:
        s.button("appeal", 317, 579, 448, 49, "APPEAL   £7k", locked=locked)
        s.button("accept", 779, 579, 440, 49, "ACCEPT RULING", locked=locked)
    elif case.stage == 3:
        amount = f"£{case.amount}k fine" if case.amount else "No fine"
        s.write(f"{amount}    /    Official championship record updated", 317, 600, 18, "strong")


def _safety(b, s, c):
    w = c.world
    safety = w.safety
    s.title("Safety commission", "ON TRACK   /   DEL   RACE CONTROL")
    level = safety.level(c)
    s.write(f"Grade {level}    {PROTECTION[level]}", 317, 261, 23, "strong", s.theme.accent, width=505)
    s.button("grant", 845, 241, 374, 42, "FUND ACCIDENT STUDIES   £12k",
             locked=bool(c.season.checkpoint) or c.season.complete or c.year in safety.funded)
    s.write(f"{len(safety.cases)} reports   /   {safety.minutes} min stopped   /   "
            f"{safety.boycotts} boycotts   /   {safety.withdrawn} withdrawals", 317, 322, 16, "code", width=904)
    s.line(317, 349, 1220, 349)
    if safety.cases:
        case = _page(b, "injury", safety.cases, -1)
        year, n = divmod(case.date-1, 12)
        r = case.report
        s.switch("injury", f"{1967+year} R{n+1:02}   {case.venue.replace('_',' ')}", 317, 375, 443, keys=True)
        s.write(c.market.drivers[case.driver].name, 1220, 395, 26, "title", align="right", width=426)
        s.write(f"{r.site.title()}   /   {3.6*r.speed:.0f} km/h normal impact   /   {MEDICAL[r.medical]}",
                317, 454, 18, "strong", s.theme.alert if r.medical else s.theme.ink, width=901)
        s.write(safety.summary(c, case.driver), 317, 486, 16, "code", width=902)
    else:
        s.write("No major impacts recorded.", 317, 403, 21, "strong")
        s.write("Three research grants or successful safety motions bring protection forward.", 317, 460, 19, "body")
    s.line(317, 518, 1220, 518)
    if c.winter or c.season.complete:
        s.write("A reserve covers each absent driver once the race entry is open.", 317, 578, 19, "body")
        return
    reg = c.season.register
    for seat in (0, 1):
        driver = c.market.seats[seat].driver
        y = 546 + 53*seat
        s.write(f"0{7+seat}    {c.market.drivers[driver].name}", 317, y+20, 18, "strong", width=331)
        if not safety.fit(c, driver):
            sub = reg.names[reg.filed.people[seat]]
            s.button(f"reserve-{seat}", 693, y, 526, 41, f"COVER   {sub}   /   CHANGE",
                     locked=bool(c.season.checkpoint))
        else:
            s.write(safety.summary(c, driver), 1220, y+20, 17, "code", s.theme.accent, "right", 543)


def render(b, s, page):
    if page in TABS[-2:]:
        return venues.render(b, s, page)
    (_clubs, _motions, _protest, _hearings, _safety)[TABS.index(page)](b, s, b.career)


def action(b, cmd, page):
    c = b.career
    f = c.world.federation
    if page in TABS[-2:]:
        return venues.action(b, cmd, page)
    if cmd.endswith(("+", "-")):
        k = cmd[:-1]
        default = -1 if k in ("docket", "injury") else 0
        b.knobs[k] = b.knobs.get(k, default) + (1 if cmd.endswith("+") else -1)
    elif cmd == "meet":
        return f.persuade(c, _page(b, "delegate", f.clubs).nation)
    elif cmd == "propose":
        p = f.propose(c, _page(b, "measure", f.available(c)))
        b.knobs["ballot"] = f.active(c).index(p)
        return "Motion submitted. Cast your vote before the close of the season."
    elif cmd.startswith("vote-"):
        return f.cast(c, _page(b, "ballot", f.active(c)), int(cmd[-1])-1)
    elif cmd == "seek":
        who = _page(b, "lobby", range(1, len(c.season.register.teams)))
        return f.lobby(c, _page(b, "ballot", f.active(c)), who)
    elif cmd.startswith("context-"):
        b.knobs["finished"] = int(cmd[-1])
    elif cmd == "lodge":
        previous, team, ground = _selection(b)
        msg = c.world.tribunal.lodge(c, team, ground, previous=previous)
        b.tab, b.knobs["docket"] = 3, -1
        return msg
    elif cmd in ("hear", "appeal", "accept"):
        agent = c.world.tribunal
        fn = {"hear": agent.hear, "appeal": agent.appeal, "accept": agent.confirm}[cmd]
        return fn(c, _page(b, "docket", agent.cases, -1))
    elif cmd == "grant":
        return c.world.safety.sponsor(c)
    elif cmd.startswith("reserve-"):
        require(not c.season.checkpoint and not c.season.complete and not c.winter)
        seat = int(cmd[-1])
        reg = c.season.register
        ids = [reg.drivers[p] for p in reg.filed.people]
        choices = [p.id for p in c.world.invitation.candidates(c)
                   if p.id == ids[seat] or p.id not in ids]
        require(len(choices) > 1 and ids[seat] in choices, "No other relief driver is available.")
        uid = choices[(choices.index(ids[seat])+1)%len(choices)]
        c.world.safety.reserve[seat] = uid
        return f"{c.market.drivers[uid].name} will cover 0{seat+7}."
