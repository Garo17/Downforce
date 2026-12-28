"""The drawing board, timed comparison sheets and prototype allocation."""

import pygame as pg

from ..draw import lap_time
from ..stint import KG_PER_UNIT
from .briefs import (
    APPROVED,
    PARTS,
    PENDING,
    SPEED,
    STUDY_COST,
    TABS,
    TARGETS,
    TrialJob,
    _clock,
    _entry,
    due_label,
    stop,
)
from .records import require
from .sheet import Sheet

CHOICES = ("target", "file", "a", "b", "driver", "report", "start")


def _knob(b, key, default=0):
    return b.knobs.get("brief-" + key, default)


def _file(b):
    files = b.career.world.briefs.files
    return files[-1 - _knob(b, "file") % len(files)] if files else None


def _test_settings(b):
    calendar = b.career.season.calendar
    first = calendar.index("Goldstone") if "Goldstone" in calendar else 0
    second = calendar.index("Mozarelli") if "Mozarelli" in calendar else 6
    defaults = (first, second if second != first else (first+6) % len(calendar))
    circuits = tuple(_knob(b, k, default) % len(calendar) for k, default in zip(("a", "b"), defaults, strict=True))
    return circuits, _knob(b, "driver") % 2, defaults


def _busy(b):
    return getattr(b, "brief_job", None)


def _disabled(b):
    return bool(_busy(b) or b.career.season.checkpoint or b.career.retired)


def _part(b):
    return _knob(b, "part") % 2


def _folio(b, s, brief):
    if not brief:
        return
    files = b.career.world.briefs.files
    caption = f"{brief.number}    /    {brief.year} ISSUE"
    if len(files) > 1:
        s.switch("brief-file", caption, 317, 236, 435, keys=True)
    else:
        s.write(caption, 317, 256, 18, "code", s.theme.accent)


def _brief(b, s):
    c, brief = b.career, _file(b)
    target = _knob(b, "target") % len(TARGETS)
    can_file = not c.world.briefs.files or c.world.briefs.files[-1].year < c.year
    disabled = _disabled(b)
    s.title("Design brief", f"{c.year}   /   DRAWING OFFICE")
    if can_file:
        s.switch("brief-target", TARGETS[target], 317, 235, 438, keys=not brief)
        s.button("brief-file-new", 779, 235, 440, 40, "ASK FOR PROPOSALS   ENTER", pg.K_RETURN,
                 primary=True, locked=disabled)
    if not brief:
        s.metric("Performance target", TARGETS[target], 317, 311, 902)
        for i, line in enumerate((
            "Set a target for the next chassis. Both engineering stations receive the same test budget.",
            "Approve the drawings you want to test. Compare them on circuit against the current car.",
            "Release one proposal to the workshop after the tests and allocate the first article in Prototypes.",
        )):
            s.write(line, 317, 437+i*43, 19, "body", width=901)
        return
    if can_file:
        if len(c.world.briefs.files) > 1:
            s.switch("brief-file", f"{brief.number} / {brief.year} ISSUE", 317, 282, 438)
        else:
            s.write(f"{brief.number} / {brief.year} ISSUE", 317, 302, 17, "code", s.theme.accent)
        s.write(TARGETS[brief.target], 1219, 302, 20, "strong", align="right", width=439)
    else:
        _folio(b, s, brief)
        s.write(TARGETS[brief.target], 1219, 256, 20, "strong", align="right", width=437)
    for i, p in enumerate(brief.proposals):
        x, d = 317+i*458, p.drawing
        s.metric(f"{brief.sheet(i)}  /  {d.author}", d.title, x, 332, 444)
        if i == 0:
            estimate = f"Adds {d.wing.rear_force(SPEED):.0f} N rear load at 200 km/h."
            tradeoff = f"New foil drag   {d.wing.drag(SPEED):.0f} N at 200 km/h"
        else:
            estimate = "Better contact over surface changes."
            tradeoff = f"Compression +{d.bump}   /   Rebound +{d.rebound} N s/m"
        s.write(estimate, x, 438, 20, "strong", width=444)
        s.write(tradeoff, x, 466, 17, "body", width=444)
        s.row("Race article", f"£{d.cost}k   /   +{d.mass} kg", x, 504, 444)
        s.row("Production", f"{d.lead} round{'s' if d.lead != 1 else ''}   /   £{d.spare}k spare", x, 534, 444)
        if p.decision == PENDING:
            s.button(f"brief-approve-{i}", x, 571, 253, 42, f"APPROVE TEST   £{STUDY_COST}k",
                     primary=True, locked=disabled)
            s.button(f"brief-reject-{i}", x+264, 571, 180, 42, "DECLINE", locked=disabled)
        else:
            s.write(p.decision.upper(), x, 590, 18, "code",
                    s.theme.accent if p.decision == APPROVED else s.theme.dim)
    if any(p.decision == PENDING for p in brief.proposals):
        line = "Both teams are quoted the same budget for a single test article."
    elif not brief.approved:
        line = "Both proposals were declined. The drawings are filed for future reference."
    elif not brief.tests:
        line = "Track trials is ready for the control car and approved packages."
    else:
        line = f"{len(brief.tests)} comparison{'s' if len(brief.tests) != 1 else ''} filed. Race production and allocation are in Prototypes."
    s.write(line, 317, 642, 17, "body", width=904)


def _table(s, course, x, chosen):
    w = 444
    s.box(x, 354, w, 171)
    s.write(course.track.replace("_", " "), x+12, 373, 21, "strong", width=w-24)
    columns = (("Car", 11), ("Lap", 67), ("Δ Lap", 174), ("Bend", 250), ("Top", 318), ("Δ Drag", 375))
    for heading, offset in columns:
        s.write(heading, x+offset, 405, 15, "code", s.theme.dim)
    s.line(x+10, 418, x+w-12, 418)
    rows = [(None, course.control, 0.0)] + [(o.proposal, o.timed, o.drag) for o in course.observations]
    for index, (i, lap, drag) in enumerate(rows):
        delta = lap.lap - course.control.lap
        items = ("Ref" if i is None else chr(65+i), lap_time(lap.lap), f"{delta:+.3f}" if i is not None else "—",
                 f"{lap.corner:.1f}", f"{lap.top:.1f}", f"{drag:+.0f} N" if i is not None else "—")
        for (_, offset), value in zip(columns, items, strict=True):
            s.write(value, x+offset, 435+index*33, 16, "code",
                    s.theme.accent if i == chosen else s.theme.ink, width=w-offset-8)


def _trace(s, course, x, chosen):
    trace = next(o.timed.trace for o in course.observations if o.proposal == chosen)
    base = course.control.trace
    low = min(min(base), min(trace)) // 10 * 10
    high = (max(max(base), max(trace)) // 10 + 1) * 10
    s.box(x, 354, 444, 171)
    s.write(course.track.replace("_", " "), x+12, 373, 21, "strong", width=320)
    s.write("km/h", x+432, 373, 14, "code", s.theme.dim, "right")
    for y, speed in ((399, high), (444, (high+low)/2), (489, low)):
        s.line(x+51, y, x+428, y)
        s.write(f"{speed:.0f}", x+42, y, 14, "code", s.theme.dim, "right")
    for samples, colour in ((base, s.theme.dim), (trace, s.theme.accent)):
        points = [(x+51+i*377/(len(samples)-1), 489-(speed-low)*90/(high-low))
                  for i, speed in enumerate(samples)]
        if s.dst is not None:
            pg.draw.aalines(s.dst, colour, False, points)
    s.write("Start", x+51, 509, 14, "code", s.theme.dim)
    s.write("Finish", x+429, 509, 14, "code", s.theme.dim, "right")


def _trials(b, s):
    c, brief = b.career, _file(b)
    s.title("Track trials", "MATCHED FLYING LAPS")
    if not brief:
        s.write("Request a design brief before booking a two-circuit comparison.", 317, 273, 21, "body")
        return
    calendar = c.season.calendar
    (a, d), seat, _ = _test_settings(b)
    job = _busy(b)
    ready = bool(brief.approved and all(p.decision != PENDING for p in brief.proposals))
    approved = brief.approved
    if job:
        s.write(job.status, 317, 255, 21, "strong", width=725)
        s.button("brief-cancel", 1041, 237, 177, 40, "STOP TEST")
        s.box(317, 281, 902, 9, s.theme.rule)
        s.box(317, 281, max(1, round(902*job.progress)), 9, s.theme.accent)
    else:
        s.switch("brief-a", calendar[a].replace("_", " "), 317, 234, 289, keys=True)
        s.switch("brief-b", calendar[d].replace("_", " "), 622, 234, 289)
        s.switch("brief-driver", _entry(c, seat).name, 928, 234, 291)
    if brief.tests:
        report_index = len(brief.tests)-1 - _knob(b, "report") % len(brief.tests)
        report = brief.tests[report_index]
        if len(brief.tests) > 1:
            s.switch("brief-report", f"Report {report_index+1} of {len(brief.tests)}  /  {report.year}", 317, 296, 323)
        else:
            s.write(f"{brief.number}  /  {report.year} TEST SHEET", 317, 316, 17, "code", s.theme.accent, width=323)
    else:
        report = None
        s.write(f"{brief.number}  /  TEST REQUEST", 317, 316, 17, "code", s.theme.accent)
    if not job:
        s.button("brief-run", 939, 296, 280, 40, "RUN MATCHED LAPS   ENTER", pg.K_RETURN,
                 primary=True, locked=not ready or a == d or _disabled(b))
    if report is None:
        if not ready:
            message = ("Decide on both proposals on the Design brief page." if any(p.decision == PENDING for p in brief.proposals)
                       else "This brief has no approved test articles.")
        elif a == d:
            message = "Choose two different circuits."
        else:
            message = "Each car runs a warm-up and a timed flying lap. The same driver repeats every run."
        s.write(message, 317, 372, 21, "body", width=904)
        s.write(f"Dry circuit   /   {4*KG_PER_UNIT:.1f} kg fuel   /   Fresh softs   /   Standard pressure at 85 °C",
                317, 413, 17, "code", s.theme.accent, width=898)
        if ready:
            for j, i in enumerate(approved):
                s.row(f"{brief.sheet(i)}   {PARTS[i]}", "Approved test article", 317, 470+j*38, 902)
        return
    chosen = _part(b) if _part(b) in approved else approved[0]
    show_trace = bool(_knob(b, "trace"))
    for n, course in enumerate(report.courses):
        (_trace if show_trace else _table)(s, course, 317+n*458, chosen)
    for i in approved:
        s.button(f"brief-view-{i}", 317+124*i, 539, 115, 33, f"{chr(65+i)} NOTES", selected=i == chosen)
    s.button("brief-trace", 566, 539, 136, 33, "LAP TABLE" if show_trace else "SPEED TRACE",
             selected=show_trace)
    s.write(f"{report.driver}   /   {report.chassis}   /   {report.engine}", 1219, 552, 16,
            "code", s.theme.accent, "right", 501)
    for n, course in enumerate(report.courses):
        x = 317+n*458
        note = next(o for o in course.observations if o.proposal == chosen)
        s.write(f"“{note.driver}”", x, 590, 18, "strong", width=444)
        s.write(note.engineer, x, 615, 17, "body", width=444)
    s.write(f"{report.engineer} logged this test   /   {4*KG_PER_UNIT:.1f} kg fuel, softs, 85 °C   /   Speeds km/h, drag at 200 km/h",
            317, 646, 15, "code", s.theme.dim, width=904)


def _sketch(s, brief, i):
    d = brief.proposals[i].drawing
    paper = Sheet(s.dst, s.mouse, brief.year)
    x, y = 317, 329
    paper.box(x, y, 432, 278)
    paper.box(x, y, 432, 278, paper.theme.rule, 1)
    paper.write(f"{brief.sheet(i)}   /   {d.author.upper()}", x+17, y+22, 16, "code", paper.theme.accent, width=396)
    paper.line(x+16, y+41, x+415, y+41)
    ink, rule = paper.theme.ink, paper.theme.accent
    if d.stage:
        for ax, bx, ay, by in ((61, 354, 204, 204), (116, 292, 116, 116), (120, 285, 128, 128),
                               (116, 120, 116, 128), (292, 285, 116, 128), (151, 169, 128, 204),
                               (256, 234, 128, 204), (126, 126, 100, 112), (282, 282, 100, 112),
                               (125, 284, 105, 105), (291, 330, 124, 139), (330, 360, 139, 139)):
            paper.line(x+ax, y+ay, x+bx, y+by, ink, 2)
        paper.write("REAR SPAN", x+204, y+83, 14, "code", rule, "center")
        paper.write("FOIL", x+370, y+143, 14, "code", rule, "center")
        detail = f"{'HIGH STAYS' if d.stage == 1 else 'LOW STAYS'}  /  INCIDENCE {d.trim}  /  +{d.mass} kg"
    else:
        paper.line(x+100, y+151, x+332, y+151, rule)
        paper.box(x+202, y+132, 92, 35, ink, 2)
        paper.box(x+87, y+138, 30, 24, ink, 2)
        paper.box(x+313, y+138, 30, 24, ink, 2)
        paper.line(x+117, y+166, x+199, y+166, ink, 2)
        for n in range(6):
            ax = x+123+n*13
            paper.line(ax, y+175, ax+11, y+122, ink, 2)
        paper.line(x+181, y+115, x+169, y+91, rule)
        paper.line(x+253, y+168, x+265, y+200, rule)
        paper.write("SPRING", x+145, y+83, 14, "code", rule, "center")
        paper.write("DAMPER BODY", x+286, y+215, 14, "code", rule, "center")
        detail = f"{d.spring:+} N/mm  /  +{d.bump} COMPRESSION  /  +{d.rebound} REBOUND"
    paper.line(x+16, y+234, x+415, y+234)
    paper.write(detail, x+17, y+257, 15, "code", ink, width=397)


def _prototypes(b, s):
    c, brief = b.career, _file(b)
    s.title("Prototypes", "WORKSHOP & DRAWINGS")
    if not brief:
        s.write("Drawings appear here once the engineering stations submit their proposals.", 317, 273, 21, "body")
        return
    office, batch, chosen = c.world.briefs, brief.batch, _part(b)
    active = office.active
    d = brief.proposals[chosen].drawing
    _folio(b, s, brief)
    for i, name in enumerate(PARTS):
        s.button(f"brief-view-{i}", 774+i*228, 235, 217, 41, f"{chr(65+i)}  {name.upper()}",
                 selected=i == chosen)
    _sketch(s, brief, chosen)
    x = 775
    y = 308
    lock = _disabled(b)
    s.write(d.title, x, y+30, 26, "title", width=445)
    if batch is None:
        s.row("Race article", f"£{d.cost}k   /   {d.lead} round{'s' if d.lead != 1 else ''}", x, y+75, 444)
        s.row("Spare article", f"£{d.spare}k", x, y+114, 444)
        s.write("One race design can be released per brief.", x, y+155, 18, "body", width=444)
        can_build = bool(brief.tests and chosen in brief.approved)
        s.button(f"brief-build-{chosen}", x, y+187, 444, 46, "RELEASE SINGLE PROTOTYPE   ENTER", pg.K_RETURN,
                 primary=True, locked=lock or not can_build)
        line = "Bank the track trials before releasing a design." if not brief.tests else brief.proposals[chosen].decision
        s.write(line, x, y+259, 18, "strong", s.theme.accent, width=444)
    elif chosen != batch.proposal:
        s.write(f"{brief.sheet(batch.proposal)} went into production.", x, y+93, 20, "body", width=444)
        s.write("This drawing remains in the archive.", x, y+134, 18, "body", width=444)
    else:
        here = active is brief
        ready = batch.delivery <= _clock(c)
        eligible = c.year >= 1968 and d.street_legal(c)
        status = f"{batch.stock} serviceable" if ready else f"Due {due_label(batch.delivery)}"
        s.row("Workshop stock", status, x, y+74, 444)
        s.row("Spare order", due_label(batch.spare_due) if batch.spare_due >= 0 else f"£{d.spare}k   /   1 round",
              x, y+109, 444)
        s.button("brief-spare", x, y+137, 444, 39, "ORDER A SPARE",
                 locked=lock or not ready or batch.stock >= 2 or batch.spare_due >= 0)
        for seat in range(2):
            s.button(f"brief-fit-{seat}", x+229*seat, y+193, 215, 38, f"FIT TO 0{seat+7}",
                     selected=here and seat == office.seat, locked=lock or not eligible or not batch.stock)
        s.button("brief-fit-standard", x, y+250, 444, 37, "BOTH CARS STANDARD", locked=lock or not active)
        if not eligible:
            note = "Race release begins in 1968." if c.year < 1968 else "Rear mount unavailable under the wing height rule."
            s.write(note, x, y+309, 17, "strong", s.theme.alert, width=444)
        elif batch.starts:
            start = batch.starts[-1 - _knob(b, "start") % len(batch.starts)]
            result = f"P{start.position}" if start.position else "Retired"
            if start.lost:
                result += " / damaged"
            s.switch("brief-start", f"{start.year} R{start.round:02}  /  {start.track.replace('_', ' ')}",
                     317, 617, 432)
            s.write(f"{start.chassis}   /   0{start.seat+7} {start.driver}", x, y+310, 16, "code", width=445)
            s.write(f"{result.upper()}   /   {lap_time(start.fastest)}   /   {len(batch.starts)} STARTS",
                    x, y+338, 16, "code", s.theme.accent, width=445)
    if active and (active is not brief or chosen != active.batch.proposal):
        s.write(f"{active.sheet(active.batch.proposal)} is on number 0{office.seat+7}.", x, y+320, 17, "strong", width=445)


def render(b, s, page):
    return (_brief, _trials, _prototypes)[TABS.index(page)](b, s)


def action(b, cmd, page):
    if not cmd.startswith("brief-"):
        return
    c, brief = b.career, _file(b)
    office = c.world.briefs
    key = cmd[6:]
    if key.endswith(("+", "-")) and key[:-1] in CHOICES:
        dial = key[:-1]
        _, _, defaults = _test_settings(b)
        default = {"a": defaults[0], "b": defaults[1]}.get(dial, 0)
        b.knobs["brief-" + dial] = _knob(b, dial, default) + (1 if key.endswith("+") else -1)
        if dial == "file":
            for k in ("report", "start"):
                b.knobs["brief-" + k] = 0
        return
    if key in ("view-0", "view-1"):
        b.knobs["brief-part"] = int(key[-1])
        return
    if key == "trace":
        b.knobs["brief-trace"] = not _knob(b, "trace")
        return
    if key == "cancel":
        stop(b)
        b.notice = "Test stopped. No partial times entered the archive."
        return
    require(not _busy(b), "Finish or stop the track test first.")
    if key == "file-new" and page == TABS[0]:
        result = office.file(c, _knob(b, "target") % len(TARGETS))
        b.knobs["brief-file"] = b.knobs["brief-report"] = b.knobs["brief-start"] = 0
        return result
    if not brief:
        return
    if page == TABS[0] and key in ("approve-0", "approve-1", "reject-0", "reject-1"):
        return office.decide(c, brief, int(key[-1]), key.startswith("approve-"))
    if page == TABS[1] and key == "run":
        circuits, seat, _ = _test_settings(b)
        b.brief_job = TrialJob(c, brief, b.assets, circuits, seat)
        return
    if page == TABS[2]:
        if key in ("build-0", "build-1"):
            return office.build(c, brief, int(key[-1]))
        if key == "spare":
            return office.order_spare(c, brief)
        if key == "fit-standard":
            return office.assign(c, brief, -1)
        if key in ("fit-0", "fit-1"):
            return office.assign(c, brief, int(key[-1]))
