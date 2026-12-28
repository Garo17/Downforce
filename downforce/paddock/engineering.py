"""Drawing office, workshop releases and competitive intelligence."""

from math import cos, pi, sin
from random import Random

import pygame as pg

from . import briefs
from .innovation import BUDGETS, CHANNELS, EXPOSURE, TARGETS, faculty
from .records import require
from .sheet import PARCHMENT, TERMINAL

TABS = (*briefs.TABS, "Research", "New designs", "Grid watch", "Intelligence")
RISK = ("On public display", "Staff transfer", "Supplier contacts", "Confidential notebook",
        "Undeclared payment", "Theft of drawings")


def _selected(b, key, values):
    return values[b.knobs.get(key, 0) % len(values)] if values else None


def _known(book, c):
    return [(rival, i) for rival in (1, 2) for i in book.public(c, rival)]


def _plot(s, spec, x, y):
    """Draw a schematic from the proposal's family and drawing number."""
    if s.dst is None:
        return
    rng = Random(spec.name)
    if s.theme is PARCHMENT:
        bg, grid, fg, accent = (30, 68, 99), (44, 82, 113), (221, 238, 234), (246, 211, 126)
    elif s.theme is TERMINAL:
        bg, grid, fg, accent = (6, 26, 20), (14, 48, 39), (149, 234, 157), (231, 226, 117)
    else:
        bg, grid, fg, accent = (20, 31, 48), (34, 52, 76), (116, 212, 238), (248, 185, 86)
    s.box(x, y, 390, 170, bg)
    for i in range(15, 390, 15):
        s.line(x+i, y, x+i, y+169, grid)
    for i in range(15, 170, 15):
        s.line(x, y+i, x+389, y+i, grid)
    s.box(x+8, y+8, 374, 154, fg, 1)

    def line(a, b, colour=fg, width=1):
        s.line(x+a[0], y+a[1], x+b[0], y+b[1], colour, width)

    def circle(p, r, colour=fg):
        pg.draw.circle(s.dst, colour, (x+p[0], y+p[1]), r, 1)

    def note(px, py, text):
        s.write(text, x+px, y+py, 13, "code", accent, width=213)

    def mount(a, b):
        line(a, b, fg, 7)
        line(a, b, bg, 5)
        for p in (a, b):
            circle(p, 7)
            circle(p, 3, accent)

    if spec.target == "Corners":
        offset = rng.randint(-12, 12)
        for xx, sign in ((72, 1), (318, -1)):
            s.box(x+xx-12, y+43, 24, 81, fg, 2)
            s.box(x+xx-6, y+49, 12, 69, fg, 1)
            mount((xx+17*sign, 57), (xx+89*sign, 49+offset))
            mount((xx+17*sign, 112), (xx+89*sign, 114))
            mount((xx+32*sign, 110), (xx+81*sign, 43))
            mount((xx+17*sign, 57), (xx+17*sign, 112))
        s.box(x+155, y+35, 80, 93, fg, 1)
        line((195, 26), (195, 142), accent)
        note(18, 21, "FRONT ELEVATION")
    elif spec.target == "Power":
        bore = rng.randrange(17, 23)
        s.box(x+62, y+37, 266, 84, fg, 2)
        for i in range(4):
            centre = (99+64*i, 80)
            circle(centre, bore+8)
            circle(centre, bore+4)
            circle(centre, bore)
            for a in range(4):
                phi = pi*(a+.5)/2
                circle((centre[0]+round(12*cos(phi)), 80+round(12*sin(phi))), bore//3)
            line((centre[0], 31), (centre[0], 127), accent)
        line((43, 80), (348, 80), accent)
        note(18, 21, "POWER UNIT   /   PLAN")
    else:
        spacing = rng.randrange(6, 11)
        s.box(x+51, y+45, 216, 78, fg, 1)
        for i in range(58, 267, spacing):
            line((i, 45), (i, 122))
        for row in (38, 123):
            s.box(x+50, y+row, 218, 7, fg, 1)
        for i in range(3):
            circle((313, 84), (6, 21, 24)[i])
        for h in (40, 127):
            line((267, h), (313, h), accent, 2)
            line((313, h), (313, 61 if h == 40 else 108), accent, 2)
        note(18, 21, "FLUID CIRCUIT")
    note(18, 149, spec.name.upper())
    note(290, 149, "SCHEMATIC")


def _changes(s, spec, x, y, w, compare=None):
    options = (("Engine output", "hp", "hp"), ("Dry weight", "kg", "kg"),
               ("Mechanical grip", "grip", "‰"), ("Part wear", "wear", "%"))
    for n, (name, key, unit) in enumerate(options):
        amount = getattr(spec, key)
        row = y+37*n
        s.write(name, x, row, 18, "strong", width=w-218)
        if compare:
            s.write(f"{getattr(compare, key):+} {unit}", x+w-130, row, 17, "code", s.theme.dim, "right")
        good = amount > 0 if key in ("hp", "grip") else amount < 0
        ink = s.theme.accent if good else s.theme.alert if amount else s.theme.dim
        s.write(f"{amount:+} {unit}", x+w, row, 18, "code", ink, "right")
        s.line(x, row+17, x+w, row+17)


def _locked(b):
    return bool(b.career.season.checkpoint or b.career.season.complete or getattr(b, "brief_job", None))


def _research(b, s):
    c = b.career
    w = c.world
    book = w.innovation
    lab = book.labs[0]
    locked = _locked(b)
    s.title("Research office", c.technical.designer.name)
    intellect, invention, experience = faculty(c, 0)
    q = lab.job
    for i, (title, value) in enumerate((("Intelligence", intellect), ("Creativity", invention),
                                         ("Experience", experience))):
        s.write(f"{title.upper()}   {value}", 317+i*313, 249, 16, "code", s.theme.accent, width=269)
    if q:
        s.write(q.part.upper(), 317, 304, 26, "title", width=390)
        s.write(f"{q.author}   /   {q.source}", 729, 304, 17, "strong", width=491)
        s.box(317, 333, 888, 15, s.theme.rule)
        s.box(317, 333, int(888*q.progress/q.target), 15, s.theme.accent)
        s.write(f"{100*q.progress//q.target}% developed    /    £{q.cost}k authorised", 317, 377, 17, "code")
        s.write(f"{lab.testing} of {w.federation.permits(c)} bench tests used", 1221, 377, 17,
                "code", s.theme.accent, "right")
        label = q.part
    else:
        for j, opts in enumerate((TARGETS, BUDGETS)):
            for i, option in enumerate(opts):
                cmd = ("focus-", "fund-")[j] + str(i)
                s.button("idea-"+cmd, 317+304*i, 276+j*52, 294, 42, option.upper(),
                         selected=i == (lab.target, lab.funding)[j], locked=locked)
        label = _selected(b, "idea-draft", lab.drafts)
        if not label:
            s.write("No fresh proposals. New ideas arrive each winter.", 317, 458, 20, "strong")
            s.write("Study another constructor’s work on the Intelligence page.", 317, 500, 17, "code")
            return
        s.switch("idea-draft", f"{label}    /    {len(lab.drafts)} on file", 317, 383, 904, keys=True)
    spec = book.concept(label)
    _plot(s, spec, 317, 429)
    _changes(s, spec, 740, 454, 480)
    if q:
        s.button("idea-test", 317, 612, 390, 42, "EXTRA BENCH TEST    £6k", pg.K_RETURN, primary=True,
                 locked=locked or lab.testing >= w.federation.permits(c))
        s.write("The workshop revises these estimates after trials.", 740, 634, 16, "strong", width=480)
    else:
        proposal = book.quotation(c, 0, label)
        s.button("idea-reject", 317, 611, 170, 42, "SET ASIDE", locked=locked)
        s.button("idea-approve", 499, 611, 315, 42, f"APPROVE STUDY   £{proposal.cost}k",
                 pg.K_RETURN, primary=True, locked=locked)
        s.write("Projected changes to the standard car", 843, 633, 16, "strong", width=370)


def _released(b, s):
    c = b.career
    book = c.world.innovation
    lab = book.labs[0]
    s.title("New designs", f"{len(lab.roster)} DRAWINGS ON FILE")
    index = _selected(b, "idea-design", lab.roster[::-1])
    if index is None:
        s.write("No drawings have reached the workshop.", 317, 288, 24, "strong")
        s.write("Authorise a proposal in Research or study a rival in Intelligence.", 317, 338)
        if lab.job:
            s.write(f"In development   /   {lab.job.part}", 317, 407, 19, "strong", s.theme.accent)
        return
    item = book.patents[index]
    s.switch("idea-design", f"{item.part}    /    {item.year} R{item.round:02}", 317, 242, 904, keys=True)
    s.write(item.author.upper(), 317, 318, 18, "strong", width=390)
    s.write("TEST REPORT", 740, 318, 15, "code", s.theme.accent)
    s.write("FORECAST", 1090, 318, 15, "code", s.theme.dim, "right")
    s.write("MEASURED", 1220, 318, 15, "code", s.theme.accent, "right")
    _plot(s, item.actual, 317, 341)
    _changes(s, item.actual, 740, 364, 480, book.concept(item.part))
    label = "First in GP1" if item.first else item.origin
    s.write(f"{label}    /    {item.starts} starts    /    {item.wins} wins", 317, 541, 17, "strong")
    s.write("Fitted to the team   /   "+(book.leading(c, 0) or "Standard car"), 317, 576, 18, "code", s.theme.accent)
    banned = item.part in c.world.federation.disabled
    s.button("idea-stock", 317, 609, 325, 43, "REVERT TO STANDARD", locked=_locked(b) or lab.fitted < 0)
    s.button("idea-fit", 656, 609, 565, 43, "PROHIBITED BY UBV" if banned else "MAKE AND FIT WORKS SETS    £12k",
             pg.K_RETURN, primary=True, locked=banned or _locked(b) or lab.fitted == index)


def _watch(b, s):
    c = b.career
    book = c.world.innovation
    s.title("Grid watch", f"£{book.costs}k   /   RESEARCH OUTLAY")
    for i, lab in enumerate(book.labs):
        x = 317 + i*305
        s.metric(lab.constructor, book.leading(c, i) or "Standard", x, 245, 294)
        s.write(c.season.technical[i].designer.name, x, 355, 19, "strong", width=292)
        text = f"{len(book.public(c, i))} designs raced"
        s.write(text, x, 387, 16, "code", s.theme.accent, width=292)
    events = book.bulletins[::-1]
    size = max(1, (len(events)+3)//4)
    page = b.knobs.get("idea-news", 0) % size
    s.line(317, 416, 1221, 416, s.theme.ink)
    s.switch("idea-news", f"Workshop reports    /    {page+1} of {size}", 317, 434, 904, keys=True)
    for i, item in enumerate(events[page*4:page*4+4] or ["Race to see how rival workshops respond."]):
        s.write(item, 317, 507+i*41, 16, "code", width=902)
        s.line(317, 525+i*41, 1221, 525+i*41)


def _intelligence(b, s):
    c = b.career
    book = c.world.innovation
    lab = book.labs[0]
    s.title("Competitive intelligence", f"{len(book.operations)} TRANSFERS IN GP1")
    pair = _selected(b, "idea-source", _known(book, c))
    if pair:
        donor, index = pair
        item = book.patents[index]
        s.switch("idea-source", f"{c.teams[donor]}    /    {item.part}", 317, 241, 904, keys=True)
        s.write(f"{item.author}   /   {item.starts} starts   /   {item.wins} wins", 317, 310,
                18, "strong", width=890)
    else:
        s.write("No rival has raced an eligible design.", 317, 266, 23, "strong")
        s.write("Public sightings appear after the first race with a new part.", 317, 307)
    route = b.knobs.get("idea-channel", 0)
    for i, name in enumerate(CHANNELS):
        s.button(f"idea-route-{i}", 317+(i%3)*305, 346+(i//3)*54, 294, 44, name.upper(), selected=i == route)
    danger = EXPOSURE[route]
    consequence = f"{danger}% risk of inquiry" if danger else "Permitted"
    s.write(f"{RISK[route]}    /    {consequence}", 317, 480, 19, "strong",
            s.theme.alert if danger else s.theme.accent)
    if danger:
        info = "Evidence of theft or bribery can lead to fines and loss of the constructors’ title."
    elif route == 1:
        info = "Hire their chief designer this winter. Your outgoing chief joins their team."
    elif route == 2:
        info = "Existing engine supply contracts give the workshop a head start."
    else:
        info = "Measure and photograph the exposed parts in the paddock."
    s.write(info, 317, 516, 16, "code", width=900)
    if not pair:
        return
    q = book.quotation(c, 0, item.part, route, donor)
    eligible = False
    if lab.job:
        reason = f"Research in progress   /   {lab.job.part}"
    elif any(book.patents[k].part == item.part for k in lab.roster):
        reason = "This design is in our workshop."
    elif route == 1 and (c.year == book.hire_year or c.season.records):
        reason = "Recruitment opens next winter."
    else:
        eligible = True
        reason = f"{100*q.progress//q.target}% of the initial work covered"
    s.write(reason, 317, 571, 18, "strong", width=899)
    s.button("idea-copy", 317, 608, 545, 44, f"AUTHORISE   /   {CHANNELS[route].upper()}   £{q.cost}k",
             pg.K_RETURN, primary=True, locked=_locked(b) or not eligible)
    if route == 1:
        s.write(c.season.technical[donor].designer.name, 889, 631, 17, "code", width=330)


def render(b, s, page):
    if page in briefs.TABS:
        return briefs.render(b, s, page)
    (_research, _released, _watch, _intelligence)[TABS.index(page)-len(briefs.TABS)](b, s)


def action(b, cmd, page):
    if page in briefs.TABS:
        return briefs.action(b, cmd, page)
    if not cmd.startswith("idea-"):
        return
    if cmd.endswith(("+", "-")):
        k = cmd[:-1]
        b.knobs[k] = b.knobs.get(k, 0) + (1 if cmd[-1] == "+" else -1)
        return
    if cmd.startswith("idea-route-"):
        b.knobs["idea-channel"] = int(cmd[-1])
        return
    c = b.career
    book = c.world.innovation
    lab = book.labs[0]
    require(not _locked(b), "Finish the test or close the weekend first.")
    if cmd.startswith(("idea-focus-", "idea-fund-")):
        b.knobs["idea-draft"] = 0
        if cmd.startswith("idea-focus-"):
            return book.set_brief(c, int(cmd[-1]), lab.funding)
        return book.set_brief(c, lab.target, int(cmd[-1]))
    draft = _selected(b, "idea-draft", lab.drafts)
    if cmd == "idea-approve" and draft:
        return book.start(c, 0, draft)
    if cmd == "idea-reject" and draft:
        return book.dismiss(c, draft)
    if cmd == "idea-test":
        b.knobs["idea-design"] = 0
        return book.expedite(c)
    if cmd == "idea-stock":
        return book.install(c, -1)
    if cmd == "idea-fit":
        return book.install(c, _selected(b, "idea-design", lab.roster[::-1]))
    if cmd == "idea-copy":
        donor, i = _selected(b, "idea-source", _known(book, c))
        return book.start(c, 0, book.patents[i].part, b.knobs.get("idea-channel", 0), donor)
