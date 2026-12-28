"""Weekend orders, active mechanics and the shared pit box's stop clock."""

from dataclasses import dataclass

import pygame as pg

from . import mechanics, tyre_staging, wheel_jam
from .draw import (
    DARK,
    DIM,
    GOLD,
    INK,
    LINE,
    PAPER,
    RED,
    TEAL,
    WHITE,
    H,
    W,
    drawing_board,
    rule,
    text,
)
from .identity import current
from .stint import TYRES
from .strategy import ENTRY, EXIT

MINT = (139, 232, 196)
PALE = (233, 232, 213)
WARM = (244, 224, 184)
METER = (211, 213, 195)
AMBER = (138, 83, 25)
MODES = {
    "careful": "Prioritise consistency",
    "normal": "Balance speed and risk",
    "attack": "Prioritise a quick stop",
}
MODE_BOXES = {mode: (804, 228 + j * 70, 410, 62) for j, mode in enumerate(MODES)}
MODE_PREFIX = "crew-mode-"
TYRE_PREFIX = "crew-tyres-"
TYRE_CHOICES = {"stay": "STAY OUT", "box": "BOX FOR CORRECT TYRES"}
JAM_PREFIX = "crew-jam-"
JAM_CHOICES = {"keep": "KEEP WORKING", "release": "RELEASE ON CURRENT TYRES"}
STOP_X, STOP_Y, STOP_GAP = 48, 495, 602
FOOTER = [
    ("engineers", (850, 701, 181, 37), "ENGINEERS  9"),
    ("crew-close", (1041, 701, 191, 37), "BACK  ESC"),
]
PHASES = {
    "entry": "RACE GRID",
    "briefing": "SESSION BRIEF",
    "timed": "ON TRACK",
    "times": "DEBRIEF",
    "live": "PIT WALL",
    "result": "RESULT",
}
BOX_STATES = {
    "in": "PIT ENTRY",
    "queue": "QUEUED",
    "service": "IN SERVICE",
    "out": "PIT EXIT",
    "merge": "WAITING TO MERGE",
}
STAGING_STATES = {"fetch": "FETCHING TYRES", "ready": "TYRES READY", "return": "RETURNING SET"}
JAM_STATES = {
    "retry": "WHEEL NUT RETRY", "decision": "WHEEL STILL JAMMED", "fetch": "FETCHING BACKUP GUN",
    "backup": "USING BACKUP GUN", "release": "SECURING CURRENT WHEELS",
}


@dataclass(frozen=True)
class StopReading:
    lap: int
    mode: str
    status: str
    service: float | None
    wait: float
    delay: float | None
    loss: float
    detail: str
    incident: bool
    progress: float = 1.0
    tyre_wait: float = 0.0
    tyre_report: str = ""


def _stop_report(crew, car, lap):
    return next((r for r in reversed(crew.history) if r.car == car and r.lap == lap), None)


def _detail(report, complete):
    if report is None:
        return "No crew report for this stop.", False
    if report.revealed and report.error:
        detail = f"{report.error}  /  {report.mechanic}" if report.mechanic else report.error
        return detail, True
    return ("Clean service" if complete else "Awaiting service report"), False


def _tyre_label(compound, set_id):
    return f"{TYRES[compound]} {set_id}"


def _readings(w, crew, car):
    """Read the live visit and latest completed receipt without exposing an unseen error."""
    if w.phase not in ("live", "result") or w.gp is None:
        return None, None
    gp = w.gp
    visit = gp.pits.visits[car]
    receipts = gp.pits.history[car]
    last = live = None
    if receipts:
        receipt = receipts[-1]
        report = _stop_report(crew, car, receipt.lap)
        detail, incident = _detail(report, True)
        delay = report.delay if incident else 0.0 if report else None
        tyre_report = ""
        if receipt.wrong_car:
            detail, incident = "Wrong car boxed", True
        elif receipt.intended_tyres:
            ordered = _tyre_label(*receipt.intended_tyres)
            fitted = _tyre_label(receipt.compound, receipt.set_id)
            tyre_report = f"Ordered {ordered}  /  Fitted {fitted}"
            detail, incident = detail if incident else "", True
        elif receipt.jam:
            jam = receipt.jam
            result = ("current tyres kept" if jam.decision == "release" else
                      "backup gun used" if jam.needs_backup else "retry cleared nut")
            detail, incident = f"{jam.corner} jam  /  {result}", True
            if jam.skipped:
                delay = wheel_jam.RETRY + wheel_jam.SECURE
        service = report.service - (receipt.jam.skipped if receipt.jam else 0) if report else None
        last = StopReading(
            receipt.lap, report.mode if report else "",
            "WRONG TYRES FITTED" if tyre_report else "LAST STOP",
            service, receipt.wait, delay,
            receipt.loss, detail, incident, tyre_wait=receipt.tyre_wait, tyre_report=tyre_report,
        )
    if visit:
        report = _stop_report(crew, car, visit.stop.lap)
        complete = visit.phase in ("out", "merge")
        detail, incident = _detail(report, complete)
        delay = report.delay if incident else 0.0 if complete and report else None
        service = visit.service
        if report and not report.revealed:
            service = report.service - report.delay
        if visit.jam and visit.jam.skipped:
            service -= visit.jam.skipped
            delay = wheel_jam.RETRY + wheel_jam.SECURE
        wait = crew.visible_wait(car, visit.wait)
        loss = ENTRY + EXIT + wait + visit.tyre_wait + service
        if visit.phase == "merge":
            loss = max(loss, gp.race.elapsed - visit.arrived)
        status = BOX_STATES[visit.phase]
        if visit.phase == "service" and report and report.delayed(gp.race.elapsed):
            status = "CORRECTING"
        elif visit.phase == "service" and visit.tyre_wait and not visit.progress:
            status = "WAITING FOR TYRES"
        if visit.wrong_car:
            status, detail, incident = "WRONG CAR", "Returning to track", True
        jam = wheel_jam.reading(gp, car)
        if jam:
            status, detail, incident = JAM_STATES[jam.phase], f"{jam.corner} wheel", True
        live = StopReading(
            visit.stop.lap, report.mode if report else "", status,
            service, wait, delay,
            loss, detail, incident, visit.progress, visit.tyre_wait,
        )
    return live, last


def _tyre_issue(w, car):
    if w.phase == "live" and w.gp is not None and car in w.gp.race.active:
        return w.gp.pits.tyre_mismatches[car]
    return None


def _tyre_buttons(car):
    x = STOP_X + STOP_GAP * car
    return (
        (f"{TYRE_PREFIX}stay-{car}", (x + 278, STOP_Y + 148, 92, 30), TYRE_CHOICES["stay"]),
        (f"{TYRE_PREFIX}box-{car}", (x + 378, STOP_Y + 148, 180, 30), TYRE_CHOICES["box"]),
    )


def _jam_status(w, car):
    if w.phase == "live" and w.gp is not None:
        return wheel_jam.reading(w.gp, car)
    return None


def _jam_buttons(car):
    x = STOP_X + STOP_GAP * car
    return (
        (f"{JAM_PREFIX}keep-{car}", (x + 218, STOP_Y + 148, 132, 30), JAM_CHOICES["keep"]),
        (f"{JAM_PREFIX}release-{car}", (x + 360, STOP_Y + 148, 198, 30), JAM_CHOICES["release"]),
    )


def buttons(w):
    result = list(FOOTER)
    if mechanics.allowed(w):
        result.extend((MODE_PREFIX + mode, MODE_BOXES[mode], mode.upper()) for mode in MODES)
    for car in (0, 1):
        jam = _jam_status(w, car)
        if jam and jam.phase == "decision":
            result.extend(_jam_buttons(car) if jam.safe else _jam_buttons(car)[:1])
        elif not jam and _tyre_issue(w, car):
            result.extend(_tyre_buttons(car))
    return result


def action(w, cmd):
    if cmd.startswith(MODE_PREFIX):
        return mechanics.order(w, cmd[len(MODE_PREFIX):])
    if cmd.startswith(JAM_PREFIX):
        choice, _, car_id = cmd.removeprefix(JAM_PREFIX).partition("-")
        if choice in JAM_CHOICES and car_id in ("0", "1"):
            car = int(car_id)
            jam = _jam_status(w, car)
            if jam and jam.phase == "decision":
                accepted, message = w.gp.pits.resolve_wheel_jam(car, keep=choice == "keep")
                w.crew_tyre_feedback = f"{7 + car:02}  /  {message}"
                if accepted:
                    w.paused = False
                return True
    if cmd.startswith(TYRE_PREFIX):
        choice, _, car_id = cmd.removeprefix(TYRE_PREFIX).partition("-")
        if choice in TYRE_CHOICES and car_id in ("0", "1"):
            car = int(car_id)
            if _tyre_issue(w, car):
                message = w.gp.pits.resolve_tyres(car, box=choice == "box")
                w.crew_tyre_feedback = f"{7 + car:02}  /  {message}"
                return True
    return False


def _meter(dst, x, y, width, value, col=TEAL, track=METER):
    pg.draw.rect(dst, track, (x, y - 3, width, 6))
    pg.draw.rect(dst, col, (x, y - 3, round(width * value), 6))


def _pace_card(dst, mode, active, enabled, seconds, risk, over=False):
    box = pg.Rect(MODE_BOXES[mode])
    selected = mode == active
    fill, ink, note = PAPER, INK, DIM
    if selected:
        fill, ink, note = TEAL, WHITE, MINT
    elif over and enabled:
        fill, ink = WARM, DARK
    elif not enabled:
        fill, ink = PALE, DIM
    pg.draw.rect(dst, fill, box)
    pg.draw.rect(dst, INK if over and enabled else LINE, box, 1)
    if selected:
        pg.draw.rect(dst, GOLD, (box.x, box.y, 5, box.h))
    x, y = box.topleft
    text(dst, mode.upper(), x + 16, y + 21, 18, "code", ink, spacing=1)
    text(dst, MODES[mode], x + 16, y + 44, 15, "body", note, max_w=179)
    text(dst, f"{seconds:.1f}s", x + 270, y + 30, 23, "code", ink, "right")
    text(dst, f"{risk:.1%}", x + 393, y + 30, 22, "code", GOLD if selected else RED, "right")


def control(dst, w, cmd, over):
    if not over:
        return
    if cmd.startswith(MODE_PREFIX):
        mode = cmd.removeprefix(MODE_PREFIX)
        _pace_card(dst, mode, mechanics.current(w).mode, mechanics.allowed(w),
                   *mechanics.preview(w, mode), over=True)
    elif cmd.startswith((TYRE_PREFIX, JAM_PREFIX)):
        for car in (0, 1):
            actions = _jam_buttons(car) if cmd.startswith(JAM_PREFIX) else _tyre_buttons(car)
            for name, box, label in actions:
                if cmd == name:
                    _tyre_button(dst, box, label, over=True)
                    return


def _tyre_button(dst, box, label, over=False):
    r = pg.Rect(box)
    colour = RED if label in (TYRE_CHOICES["box"], JAM_CHOICES["release"]) else TEAL
    pg.draw.rect(dst, colour if over else PAPER, r)
    pg.draw.rect(dst, colour, r, 1)
    text(dst, label, *r.center, 14, "code", WHITE if over else colour, "center", max_w=r.w - 12)


def _decision_panel(dst, x, y, car, issue):
    pg.draw.rect(dst, WARM, (x + 19, y + 146, 544, 34))
    text(dst, "ORDERED", x + 27, y + 155, 11, "code", DIM)
    text(dst, "FITTED", x + 27, y + 171, 11, "code", RED)
    text(dst, _tyre_label(issue.intended_compound, issue.intended_set_id),
         x + 100, y + 155, 15, "strong", INK)
    text(dst, _tyre_label(issue.actual_compound, issue.actual_set_id),
         x + 100, y + 171, 15, "strong", RED)
    for _, box, label in _tyre_buttons(car):
        _tyre_button(dst, box, label)


def _jam_panel(dst, x, y, car, jam):
    pg.draw.rect(dst, WARM, (x + 19, y + 146, 544, 34))
    safety = "Original set secured" if jam.safe else "Original set unsafe"
    text(dst, safety, x + 27, y + 163, 15, "strong", INK)
    for _, box, label in (_jam_buttons(car) if jam.safe else _jam_buttons(car)[:1]):
        _tyre_button(dst, box, label)


def _roster(dst, crew):
    pg.draw.rect(dst, PAPER, (48, 150, 720, 326))
    pg.draw.rect(dst, DARK, (48, 150, 720, 46))
    text(dst, "ACTIVE ROSTER", 67, 173, 19, "code", WHITE, spacing=1)
    text(dst, "COHESION", 552, 173, 14, "code", MINT, spacing=1)
    _meter(dst, 646, 173, 56, crew.cohesion / 100, GOLD, (55, 79, 76))
    text(dst, f"{crew.cohesion:02}", 747, 173, 19, "code", GOLD, "right")
    for label, x in (("ROLE", 67), ("MECHANIC", 216), ("ABILITY", 400), ("FATIGUE", 532), ("READINESS", 671)):
        text(dst, label, x, 212, 13, "code", DIM, spacing=1)
    for role, member in enumerate(crew.members[:6]):
        y = 243 + role * 37
        if role % 2 == 0:
            pg.draw.rect(dst, PALE, (49, y - 18, 718, 37))
        rule(dst, 67, y - 18, 749, y - 18, LINE)
        text(dst, mechanics.ROLES[role], 67, y, 17, "strong", TEAL, max_w=137)
        name_y = y if member.specialty == role else y - 7
        text(dst, member.name, 216, name_y, 17, "strong", INK, max_w=162)
        if member.specialty != role:
            text(dst, f"{mechanics.ROLES[member.specialty]} specialist", 216, y + 10,
                 12, "body", DIM, max_w=164)
        ability = mechanics.ability(member, role)
        _meter(dst, 400, y, 57, ability / 100)
        text(dst, ability, 494, y, 16, "code", TEAL, "right")
        ready, col = ("FATIGUED", RED) if member.fatigue >= 65 else (
            ("TIRED", AMBER) if member.fatigue >= 35 else ("READY", TEAL)
        )
        _meter(dst, 532, y, 57, member.fatigue / 100, col)
        text(dst, f"{member.fatigue}", 625, y, 16, "code", col, "right")
        pg.draw.circle(dst, col, (675, y), 3)
        text(dst, ready, 686, y, 13, "code", col)
    rule(dst, 67, 451, 749, 451, LINE)
    text(dst, "Ability scores reflect each mechanic's assigned role.", 67, 463, 14, "body", DIM)
    pg.draw.rect(dst, INK, (48, 150, 720, 326), 1)


def _orders(dst, w, crew):
    pg.draw.rect(dst, PAPER, (786, 150, 446, 326))
    pg.draw.rect(dst, DARK, (786, 150, 446, 46))
    text(dst, "STOP PACE", 805, 173, 19, "code", WHITE, spacing=1)
    text(dst, "DRY TYRE STOP ESTIMATE", 1213, 173, 14, "code", MINT, "right", spacing=1)
    text(dst, "ORDER", 820, 212, 13, "code", DIM, spacing=1)
    text(dst, "CLEAN TIME", 1074, 212, 13, "code", DIM, "right", spacing=1)
    text(dst, "ERROR RISK", 1197, 212, 13, "code", DIM, "right", spacing=1)
    enabled = mechanics.allowed(w)
    for mode in MODES:
        _pace_card(dst, mode, crew.mode, enabled, *mechanics.preview(w, mode))
    rule(dst, 804, 444, 1214, 444, LINE)
    hint = "Applies from the next pit entry." if enabled else "Pace orders are closed for this session."
    text(dst, hint, 805, 461, 15, "body", TEAL if enabled else DIM)
    pg.draw.rect(dst, INK, (786, 150, 446, 326), 1)


def _time(seconds):
    return "—" if seconds is None else f"{seconds:.1f}s"


def _staging_line(dst, x, y, stage):
    colour = RED if stage.wrong else TEAL
    status = "RETURN WRONG TYRES" if stage.wrong else STAGING_STATES[stage.phase]
    tyre = f"BAY {stage.slot + 1}   {TYRES[stage.compound].upper()}  {stage.set_id}"
    if stage.phase == "return" and stage.requested_set_id:
        tyre += f"  >  {TYRES[stage.requested_compound].upper()}  {stage.requested_set_id}"
    text(dst, status, x + 19, y, 13, "code", colour, max_w=148)
    text(dst, tyre, x + 169, y, 14, "code", INK, max_w=305)
    _meter(dst, x + 485, y, 78, stage.progress, colour)


def _stop_card(dst, w, crew, car, stage=None, height=187):
    x, y = STOP_X + STOP_GAP * car, STOP_Y
    live, last = _readings(w, crew, car)
    stop = live or last
    jam = _jam_status(w, car)
    jam_choice = jam and jam.phase == "decision"
    issue = None if jam else _tyre_issue(w, car)
    pg.draw.rect(dst, PAPER, (x, y, 582, height))
    pg.draw.rect(dst, DARK, (x, y, 582, 47))
    pg.draw.rect(dst, TEAL, (x, y, 62, 47))
    text(dst, f"{7 + car:02}", x + 31, y + 23, 31, "title", WHITE, "center")
    text(dst, current().field[car].name.upper(), x + 76, y + 23, 22, "title", WHITE, max_w=250)
    status = stop.status if stop else "STOP PREPARATION" if stage else "NO STOP YET"
    if issue and not live:
        status = "WRONG TYRES FITTED"
    colour = GOLD if live or stage or issue or (stop and stop.tyre_report) else MINT
    text(dst, status, x + 563, y + 23, 14, "code", colour, "right", spacing=1)
    if stop is None and stage is None:
        text(dst, "Service, queue and pit loss will appear here.", x + 19, y + 111, 18, "body", DIM)
    elif stop:
        metrics = (
            ("SERVICE", stop.service, INK),
            ("QUEUE", stop.wait, AMBER if stop.wait else INK),
            ("ERROR DELAY", stop.delay, RED if stop.delay else INK),
            ("EST. LOSS" if live else "TOTAL LOSS", stop.loss, TEAL),
        )
        for i, (label, seconds, col) in enumerate(metrics):
            left = x + 19 + i * 141
            if i:
                rule(dst, left - 11, y + 58, left - 11, y + 102, METER)
            text(dst, label, left, y + 64, 13, "code", DIM, spacing=1)
            value = _time(seconds)
            if label == "ERROR DELAY" and stop.delay:
                value = "+" + value
            text(dst, value, left, y + 88, 23, "code", col)
        rule(dst, x + 19, y + 109, x + 563, y + 109, LINE)
        meta = f"LAP {stop.lap:02}" + (f"  /  {stop.mode.upper()}" if stop.mode else "")
        text(dst, meta, x + 19, y + 126, 14, "code", TEAL)
        text(dst, stop.detail, x + 563, y + 126, 16, "strong",
             RED if stop.incident else DIM, "right", max_w=353)
        progress_y = y + (139 if issue or jam_choice else 144)
        if live:
            _meter(dst, x + 19, progress_y, 344 if stop.tyre_wait else 544, live.progress,
                   RED if live.incident else TEAL)
        if stop.tyre_wait:
            text(dst, f"TYRE WAIT  +{_time(stop.tyre_wait)}", x + 563, progress_y, 13, "code", RED, "right")
        if not live and stop.tyre_report and not issue:
            text(dst, stop.tyre_report, x + 19, y + 162, 16, "strong", RED, max_w=544)
        if live and last and not issue and not jam_choice:
            summary = (f"PREVIOUS  LAP {last.lap:02}   SERVICE {_time(last.service)}"
                       f"   QUEUE {_time(last.wait)}   LOSS {_time(last.loss)}")
            text(dst, summary, x + 19, y + 159, 13, "code", DIM, max_w=544)
            if last.incident:
                delay = f"  +{_time(last.delay)}" if last.delay else ""
                text(dst, last.tyre_report or last.detail + delay, x + 19, y + 174,
                     13, "strong", RED, max_w=544)
    if jam_choice:
        _jam_panel(dst, x, y, car, jam)
    elif issue:
        _decision_panel(dst, x, y, car, issue)
    if stage:
        _staging_line(dst, x, y + (height - 13 if stop else 111), stage)
    pg.draw.rect(dst, INK, (x, y, 582, height), 1)


def report(w):
    dst = pg.Surface((W, H))
    drawing_board(dst, f"{PHASES[w.phase]}    8", "PIT CREW")
    text(dst, w.name, 48, 114, 38, "title", INK, max_w=755)
    text(dst, "SHARED PIT BOX    /    CARS 07 & 08", 1232, 114, 15, "code", TEAL, "right", spacing=1)
    crew = mechanics.current(w)
    _roster(dst, crew)
    _orders(dst, w, crew)
    stages = {}
    if w.phase == "live" and w.gp is not None:
        stages = {stage.car: stage for stage in tyre_staging.readings(w.gp.pits, 0, w.gp.race.elapsed)}
    for car in (0, 1):
        _stop_card(dst, w, crew, car, stages.get(car), 201 if stages else 187)
    if w.crew_test and w.phase == "entry":
        hint = "Esc then R starts the race. Both cars stop at the end of lap 1."
    elif w.season and w.phase != "live":
        hint = "Rotate and train mechanics in Team Office."
    else:
        hint = "Total pit loss includes lane time and the wait to merge."
    hint = getattr(w, "crew_tyre_feedback", "") or hint
    text(dst, hint, 48, 719, 17, "strong", TEAL, max_w=783)
    return dst
