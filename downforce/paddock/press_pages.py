"""Campaign press credentials, the interview desk and the retained editions."""

from textwrap import wrap

from . import press
from .sheet import PARCHMENT, TERMINAL, Sheet


def _copy(s, text, x, y, width, *, size=18, family="body", colour=None, chars=85):
    for line in wrap(text, chars, break_long_words=False, break_on_hyphens=False):
        s.write(line, x, y, size, family, colour, width=width)
        y += size + 6
    return y


def _newsroom(b, s):
    c = b.career
    state = c.world.press
    reporters = press.active(c)
    s.title("Newsroom", f"{c.year}   /   GP1 ACCREDITATION")
    if not reporters:
        s.write("Press credentials are issued when the GP1 entry book opens.", 317, 268, 20, "strong")
        return
    reporter = state.reporters[reporters[b.knobs.get("press-reporter", 0) % len(reporters)]]
    allegiance = c.world.config.countries[reporter.country].name
    source, _, note = press.SOURCES[reporter.source]
    s.switch("press-reporter", reporter.name, 317, 244, 409, keys=True)
    s.write(press._outlet(c, reporter), 317, 314, 23, "title", width=408)
    s.row("Allegiance", allegiance, 317, 359, 409)
    s.row("Main contacts", source, 317, 399, 409)
    s.row("Reputation", f"{reporter.reputation} / 100", 317, 439, 409, accent=True)
    s.row("Team access", f"{reporter.relationship:+d}", 317, 479, 409, accent=True)
    s.row("Verification record", f"{reporter.verified} upheld · {reporter.errors} corrected", 317, 519, 409)
    s.write(note, 317, 565, 17, "body", width=409)
    s.write(f"On the beat since {reporter.since}", 317, 605, 16, "code", s.theme.dim)
    s.line(748, 243, 748, 637)
    item = state.archive[-1]
    s.write(item.kind.upper(), 772, 264, 15, "code", s.theme.accent, spacing=1)
    s.write(item.headline, 772, 302, 29, "title", width=449)
    s.write(f"{item.outlet}   ·   {item.author}", 772, 338, 16, "body", s.theme.dim, width=449)
    y = 373
    for line in item.body:
        y = _copy(s, line, 772, y, 448, size=16, chars=55) + 3
    if item.impact:
        _copy(s, item.impact, 772, y + 8, 449, size=16, chars=51, colour=s.theme.accent)
    s.metric("Crew morale", f"{state.morale:+d}", 772, 553, 211)
    s.metric("Team goodwill", f"{c.world.treasury.goodwill} / 100", 998, 553, 223)


def _interviews(b, s):
    c = b.career
    state = c.world.press
    q = state.interview
    s.title("Interviews", "POST-RACE PRESS")
    if not q:
        latest = next((item for item in reversed(state.archive)
                       if item.kind in ("Interview", "Correction", "Confirmation")), None)
        s.write("No interview is awaiting an answer.", 317, 263, 22, "strong")
        s.write("Interview requests follow rounds 1, 4, 7 and 10.", 317, 308, 18, "body")
        if latest:
            s.line(317, 354, 1221, 354)
            s.write(f"{latest.year}   /   R{latest.round:02}   /   {latest.outlet}", 317, 387, 16, "code", s.theme.accent)
            s.write(latest.headline, 317, 430, 29, "title", width=899)
            y = 474
            for line in latest.body:
                y = _copy(s, line, 317, y, 892) + 5
            s.write(latest.impact, 317, y + 8, 17, "code", s.theme.accent, width=898)
        return
    item = state.archive[q.edition]
    reporter = state.reporters[q.reporter]
    s.write(f"{item.author}   /   {item.outlet}", 317, 254, 17, "code", s.theme.accent, width=900)
    s.write(q.question, 317, 302, 28, "title", width=907)
    y = _copy(s, item.body[0], 317, 347, 900, chars=93)
    if item.kind == "Rumour" and q.sponsor:
        balance = c.world.sponsors.reputation.get(q.sponsor, 0)
        s.write(f"{q.sponsor} is following the story. Current standing {balance:+d}.",
                317, y + 9, 17, "body", s.theme.alert, width=900)
    if q.reply:
        s.write("Answer filed. Verification is due after the next race.", 317, 491, 20, "strong", width=900)
        latest = next(e for e in reversed(state.archive) if e.kind == "Interview")
        s.write(latest.body[-1], 317, 537, 18, "body", width=900)
        s.write(latest.impact, 317, 582, 17, "code", s.theme.accent, width=900)
        return
    locked = bool(c.season.checkpoint)
    for i, (key, caption, explainer) in enumerate(press.CHOICES):
        row = 420 + 60 * i
        s.button("press-reply-" + key, 317, row, 275, 42, caption.upper(), locked=locked)
        s.write(explainer, 614, row + 21, 17, "body", width=607)
    if locked:
        hint = "The interview desk is locked while a weekend is in progress."
    elif item.kind == "Rumour":
        hint = "Garage log scheduled for release after the next race."
    else:
        hint = press.SOURCES[reporter.source][2]
    s.write(hint, 317, 631, 16, "code", s.theme.accent, width=904)


def _editions(state, knobs):
    years = list(dict.fromkeys(item.year for item in state.archive))
    year = knobs.get("press-year", years[-1])
    if year not in years:
        year = years[-1]
    return years, year, [item for item in state.archive if item.year == year]


def _document(s, e):
    doc = Sheet(s.dst, s.mouse, e.year)
    theme = doc.theme
    doc.box(317, 297, 904, 342, theme.paper)
    if theme is TERMINAL:
        for y in range(300, 636, 4):
            doc.line(320, y, 1218, y, (13, 31, 30))
    doc.box(317, 297, 904, 342, theme.rule, 1)
    if theme is PARCHMENT:
        doc.line(348, 319, 1190, 319, theme.ink, 2)
        doc.write(e.outlet, 348, 344, 30, "title", width=541)
    elif theme is TERMINAL:
        doc.write(e.outlet.upper(), 348, 344, 23, "code", theme.accent, width=541, spacing=1)
    else:
        doc.box(318, 298, 902, 60, theme.accent)
        doc.write(e.outlet, 348, 328, 26, "strong", theme.panel, width=541)
    round_ref = f"ROUND {e.round:02}" if e.round else "WINTER"
    top_colour = theme.panel if theme not in (PARCHMENT, TERMINAL) else theme.accent
    doc.write(f"{e.year}   /   {round_ref}", 1190, 328 if theme not in (PARCHMENT, TERMINAL) else 344,
              17, "code", top_colour, "right", 277)
    doc.line(348, 367, 1190, 367, theme.ink)
    doc.write(f"{e.kind.upper()}   /   {e.venue.upper()}", 348, 390, 15, "code", theme.accent, width=838)
    doc.write(e.headline, 348, 425, 29, "title", width=835)
    doc.write(e.author, 348, 461, 16, "strong", theme.dim, width=838)
    y = 493
    for msg in e.body:
        y = _copy(doc, msg, 348, y, 838, size=16, family="code" if theme is TERMINAL else "body", chars=83) + 1
    if e.impact:
        doc.line(348, 593, 1190, 593)
        doc.write(e.impact, 348, 614, 16, "code", theme.accent, width=838)


def _archive(b, s):
    state = b.career.world.press
    s.title("Press archive")
    if not state.archive:
        s.write("No editions have been filed.", 317, 269, 22, "strong")
        return
    _, year, editions = _editions(state, b.knobs)
    idx = b.knobs.get("press-edition", -1) % len(editions)
    s.switch("press-year", str(year), 317, 236, 266)
    s.switch("press-edition", f"{idx + 1} of {len(editions)}  ·  {editions[idx].kind}", 603, 236, 618, keys=True)
    _document(s, editions[idx])


def render(b, s, page):
    if page == "Newsroom":
        _newsroom(b, s)
    elif page == "Interviews":
        _interviews(b, s)
    elif page == "Press archive":
        _archive(b, s)


def action(b, cmd, page):
    c = b.career
    if page == "Interviews" and cmd.startswith("press-reply-"):
        return press.respond(c, cmd.removeprefix("press-reply-"))
    if not cmd.endswith(("-", "+")):
        return None
    key = cmd[:-1]
    delta = 1 if cmd.endswith("+") else -1
    if page == "Newsroom" and key == "press-reporter":
        b.knobs[key] = b.knobs.get(key, 0) + delta
    if page == "Press archive" and c.world.press.archive:
        years, year, editions = _editions(c.world.press, b.knobs)
        if key == "press-year":
            b.knobs[key] = years[(years.index(year) + delta) % len(years)]
            b.knobs["press-edition"] = -1
        elif key == "press-edition":
            b.knobs[key] = (b.knobs.get(key, -1) + delta) % len(editions)
    return None
