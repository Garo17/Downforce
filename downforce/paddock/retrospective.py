"""Principal's report, personal objectives and the choice at the 1999 finale."""

from textwrap import wrap

import pygame as pg

from ..draw import DARK, WHITE
from .legacy import DEFAULTS, FIRST, GOALS, LAST, assess
from .records import require
from .ruleset import AMBITIONS
from .sheet import BRASS, MINT


def open_report(b):
    c = b.career
    require(c and c.world and c.world.founded)
    b.confirmation = ""
    b.report = assess(c)
    b.goal = c.world.ambition
    b.target = c.world.legacy.target


def _record(b, s):
    c, r = b.career, b.report
    w = c.world
    bank = w.treasury
    cash = ("−" if r.cash < 0 else "") + f"£{abs(r.cash):,}k"
    drawings = sum(f.batch is not None for f in w.briefs.files)
    details = [
        ("Competition",
         f"{r.wins} wins    /    {len(r.teams)} team titles    /    {len(r.drivers)} drivers’ titles",
         "First win     " + r.first_win if r.first_win else f"{r.poles} pole positions    /    {r.podiums} podiums"),
        ("Financial survival",
         f"{cash} net funds    /    {bank.founder}% founder ownership",
         f"£{bank.arrears+bank.debt:,}k owed    /    {bank.bankruptcies} rescues    /    {r.best_run} seasons in control"),
        ("Engineering",
         f"{r.firsts} GP1 firsts    /    {r.patents} designs    /    {drawings} prototypes",
         f"{r.engine_wins} wins with our engines    /    {r.winning_designs} race-winning inventions"),
        ("Safety",
         f"{len(w.safety.funded)} research grants    /    {r.support} safety votes won",
         f"{r.injuries} team injuries    /    {w.safety.petitions} protests    /    Protection level {w.safety.level(c)} of 5"),
    ]
    for i, (label, headline, detail) in enumerate(details):
        y = 178 + i*105
        s.line(51, y, 696, y, s.theme.ink if not i else s.theme.rule)
        s.write(f"0{i+1}   /   {label.upper()}", 51, y+21, 15, "code", s.theme.accent, spacing=2)
        s.write(headline, 51, y+51, 23, "strong", width=643)
        s.write(detail, 51, y+80, 18, "body", s.theme.dim, width=643)


def _placings(s, r):
    x, y = 733, 452
    s.box(x, y, 488, 132, DARK)
    places = r.positions[-33:]
    if not places:
        s.write("CONSTRUCTORS’ CHAMPIONSHIP", x+17, y+31, 16, "code", MINT, spacing=1)
        s.write("The first result is filed after round 12.", x+17, y+82, 18, "body", WHITE, width=444)
        return
    first = FIRST+r.seasons-len(places)
    s.write("CONSTRUCTORS’ FINISHES", x+16, y+22, 15, "code", MINT, spacing=1)
    s.write(f"{first} – {FIRST+r.seasons-1}", x+470, y+22, 15, "code", WHITE, "right")
    for rank in range(1, 4):
        y1 = y+30+rank*25
        s.write(f"P{rank}", x+16, y1, 15, "code", BRASS if rank == 1 else MINT)
        s.line(x+54, y1, x+469, y1, (50, 79, 77))
    # The final line is the bottom of the chart. Label lower finishes explicitly.
    for i, pos in enumerate(places):
        x1 = x+61 + round(i * 399 / max(len(places)-1, 17))
        y1 = y+30+min(3, pos)*25
        if pos > 3:
            s.write(pos, x1, y1+9, 13, "code", BRASS, "center")
        else:
            s.box(x1-4, y1-4, 9, 9, BRASS if pos == 1 else WHITE)

def _goal(b, s):
    w = b.career.world
    current = (b.goal, b.target) == (w.ambition, w.legacy.target)
    value = b.report.progress[b.goal]
    s.write("PRINCIPAL’S AMBITION" if current else "PROPOSED AMBITION", 733, 186, 15, "code",
            s.theme.accent, spacing=1)
    status = "ACHIEVED" if value >= b.target else "UNMET" if b.career.retired else "IN PROGRESS"
    s.write(status, 1221, 186, 15, "code", s.theme.accent, "right", 166, 1)
    if b.career.retired:
        s.write(AMBITIONS[b.goal], 733, 233, 25, "strong", width=480)
    else:
        s.switch("ambition", AMBITIONS[b.goal], 733, 211, 488, keys=True)
    for i, line in enumerate(wrap(GOALS[b.goal], 49)):
        s.write(line, 734, 280+23*i, 18, "body", width=485)
    s.box(733, 350, 488, 8, s.theme.rule)
    s.box(733, 350, min(488, round(488*value/b.target)), 8, s.theme.accent)
    if b.career.retired:
        s.write(f"{value} achieved    /    Target {b.target}", 733, 397, 19, "strong")
    else:
        s.switch("target", f"{value}   /   {b.target}", 733, 381, 245)
        s.keys[pg.K_UP] = "world:target+"
        s.keys[pg.K_DOWN] = "world:target-"
        s.button("set-goal", 991, 381, 230, 40, "CURRENT GOAL" if current else "SET GOAL   G", pg.K_g,
                 primary=not current, locked=current)


def _confirm(b, s):
    c = b.career
    retire = b.confirmation == "retire"
    title = "Retire from GP1?" if retire else f"Enter the {c.year+1} championship?"
    s.title(title, "PRINCIPAL’S DECISION", 51, 130)
    s.box(51, 187, 1170, 134, DARK)
    s.write(c.teams[0].upper(), 76, 231, 42, "title", WHITE, width=1092)
    s.write(f"{FIRST} – {c.year}     /     {b.report.seasons} SEASONS     /     {b.report.wins} RACE WINS",
            77, 286, 19, "code", MINT)
    lines = (
        "The rolling save becomes a permanent, read-only archive.",
        "You can revisit results, drawings, photographs, people, contracts and the press.",
        "Ironman ends here. This career cannot be reopened for competition." if c.world.ironman else
        "Make a copy in Career Files before retiring if you want to race again from here."
    ) if retire else (
        "The historical formula gives way to a new generation of drivers and constructors.",
        "Engineers will propose new technology and the national clubs will keep voting on rules.",
        "Your contracts, results, factories, ownership and outstanding debts carry forward."
    )
    for i, msg in enumerate(lines):
        s.write(msg, 53, 375+46*i, 22 if i == 0 else 20, "strong" if i == 0 else "body", width=1160)
    s.write("Outstanding hearings, votes, bonuses and contract disputes will be settled.",
            53, 535, 18, "code", s.theme.accent, width=1162)
    if retire and not c.world.ironman:
        s.button("files", 51, 598, 286, 48, "CAREER FILES   F12", pg.K_F12)
    s.button("confirm", 781, 598, 440, 48, "CONFIRM RETIREMENT   ENTER" if retire else
             f"START {c.year+1}   ENTER", pg.K_RETURN, primary=True)
    s.footer("Return to the review without making a decision.", "CANCEL   ESC", "keep-reviewing")


def render(b, s):
    c, r = b.career, b.report
    finale = c.year >= LAST and c.season.complete
    subtitle = "ARCHIVED" if c.retired else "CAREER REVIEW"
    s.head(f"{c.teams[0]}    /    {subtitle}", f"GP1    /    {FIRST} – {c.year}")
    if b.confirmation in ("retire", "future"):
        return _confirm(b, s)
    s.title("Retrospective" if finale else "Principal’s report",
            f"{r.seasons} SEASONS   /   {r.rounds} GRANDS PRIX", 51, 126)
    _record(b, s)
    _goal(b, s)
    _placings(s, r)
    s.button("see-archive", 51, 606, 287, 46, "EXPLORE ARCHIVES   H", pg.K_h)
    s.button("files", 353, 606, 273, 46, "CAREER FILES   F12", pg.K_F12)
    if c.retired:
        s.button("found", 911, 606, 310, 46, "NEW CAREER", pg.K_n)
        s.keys[pg.K_RETURN] = "world:see-archive"
        s.footer(b.notice or "Your career is archived. Enter opens the records.", "GARAGE   ESC")
        _, rect, label = s.items[-1]
        s.items[-1] = ("garage", rect, label)
        s.keys[pg.K_ESCAPE] = "garage"
    else:
        if finale:
            s.button("retire", 733, 606, 173, 46, "RETIRE   R", pg.K_r)
            s.button("future", 918, 606, 303, 46, f"ENTER {c.year+1}    RETURN", pg.K_RETURN, primary=True)
        else:
            s.button("back", 883, 606, 338, 46, "TEAM OFFICE   ENTER", pg.K_RETURN, primary=True)
        hint = "← →    Ambition       ↑ ↓    Target       G    Set goal"
        if r.pending:
            hint = "Provisional results. Open cases may change the championship."
        s.footer(b.notice or hint, "OFFICE   ESC")

def action(b, cmd):
    c = b.career
    w = c.world
    if cmd == "files":
        b.confirmation = ""
        b.action("files")
    elif cmd == "see-archive":
        b.desk_return = "retrospective"
        b.group, b.tab = 6, 0
        b.show("paddock")
    elif cmd == "found" and c.retired:
        b.action("found")
    elif not c.retired:
        if cmd == "back":
            b.show("office")
        elif cmd in ("future", "retire", "keep-reviewing", "confirm"):
            require(c.year >= LAST and c.season.complete)
            if cmd == "confirm":
                require(b.confirmation in ("retire", "future"))
                if b.confirmation == "retire":
                    c.retire()
                    b._commit("retrospective")
                else:
                    b.confirmation = ""
                    c.advance()
                    b._commit("office", f"The {c.year} market is open. New designs are on the drawing board.")
            else:
                b.confirmation = "" if cmd == "keep-reviewing" else cmd
        elif cmd in ("ambition-", "ambition+"):
            b.goal = (b.goal + (1 if cmd[-1] == "+" else -1)) % len(AMBITIONS)
            b.target = w.legacy.target if b.goal == w.ambition else DEFAULTS[b.goal]
        elif cmd in ("target-", "target+"):
            b.target = max(1, min(999, b.target+(1 if cmd[-1] == "+" else -1)))
        elif cmd == "set-goal":
            note = w.legacy.choose(c, b.goal, b.target)
            b.save()
            b.notice = note
