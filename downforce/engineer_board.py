"""The race engineers' notes. Inspecting a suggestion is a read-only operation."""
from dataclasses import dataclass

import pygame as pg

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
from .grand_prix import FIELD
from .pressure import MAX_PSI, MIN_PSI, cold_psi, valid_setup
from .stint import WET

MINT = (139, 232, 196)
PALE = (232, 234, 213)
PACE = ("Save", "Normal", "Push")
PANELS = (48, 654)
FOOTER = [
    ("politics", (642, 701, 180, 37), "POLITICS  PGDN"),
    ("mind", (832, 701, 150, 37), "MIND  INS"),
    ("engineers-close", (992, 701, 239, 37), "BACK   ESC"),
]


def _trim(pressure, precision):
    """Estimate a cold setting from the last run, ignoring punctures and leaks."""
    if any(pressure.leak) or not all(pressure.psi):
        return None
    adjustment = 1.0 if precision >= 0.70 else 0.65
    return tuple(min(MAX_PSI, max(MIN_PSI, round(2 * (
        cold + adjustment * (pressure.target(j) - pressure.psi[j])
    )) / 2)) for j, cold in enumerate(pressure.cold))


def debrief(run):
    return [_trim(st.pressure, run.personnel.precision(i, "technical")) if st.age >= 0.5 else None
            for i, st in enumerate(run.stints[:2])]


def read_notes(raw):
    if type(raw) is not list or len(raw) != 2 or any(
        v is not None and (type(v) not in (tuple, list) or not valid_setup(tuple(v))) for v in raw
    ):
        raise ValueError("Invalid engineering notes.")
    return [tuple(v) if v else None for v in raw]


def _pressure(values):
    return "  ".join(f"{p:.1f}" for p in values)


def _fault(gp, i, precise):
    h = gp.health[i]
    c = gp.cars[i]
    if h.puncture is not None or c.puncture is not None:
        return "Puncture. Box for fresh tyres.", True
    if h.urgent or h.suspect:
        part = h.worst if h.urgent else h.suspect
        return f"{part} damage. Check repairs on H.", True
    if c.lube.warning or c.thermal.protected or c.brakes.failed:
        return "Oil pressure, cooling or brake alert. Check the car.", True
    fault = h.fault
    # A specialist can recognise a pending fault before the automatic alert.
    # A tentative diagnosis never writes into the official damage report.
    if fault and fault.stress >= fault.threshold * (0.65 if precise else 0.88):
        part = fault.part if precise else {"Engine": "Clutch", "Front": "Rear"}.get(fault.part, "Engine")
        return f"Possible {part.lower()} fault. Check before pushing.", True
    if h.damage[h.worst] > (0.12 if precise else 0.28):
        return f"Watch the {h.worst.lower()}. Check wear on H.", True
    return "", False


@dataclass(frozen=True)
class Advice:
    observation: str
    instruction: str
    message: str
    action: str = ""
    value: object = None


def _race(w, i):
    gp = w.gp
    crew = gp.personnel
    car = gp.cars[i]
    st = gp.stints[i]
    if i not in gp.race.active:
        msg = "Finished" if gp.race.finish[i] is not None else "Retired"
        return Advice(msg, f"Last tyres at {st.temp:.0f} C. Wear {st.wear:.0%}.", "Review the pit report after the flag.")
    if gp.pits.visits[i]:
        return Advice("In the pits", "The crew is servicing the car.", "Wait until pit exit for the next call.")
    sharp = crew.precision(i, "technical") >= 0.67
    strategy = crew.precision(i, "strategy")
    fault, caution = _fault(gp, i, sharp)
    left = max(0, gp.pits.need(i))
    fuel = st.fuel / max(0.001, st.burn)
    margin = 0.15 + (1 - strategy) * 0.9
    mode = 1
    if caution:
        mode, reason = 0, fault
    elif st.water > 0.4 and st.compound != WET:
        mode, reason = 0, "Water on slicks. Plan a stop for wets."
    elif st.life + 0.2 < left:
        mode, reason = 0, "Tyres may fall short. Bring the stop forward."
    elif fuel < left + margin:
        mode, reason = 0, "Fuel margin is tight. Lift before braking."
    elif car.mind.strain > 0.56 or car.physio.impairment > 0.5:
        reason = "Give the driver a steady lap to recover."
    elif st.water < 0.15 and st.life > left + margin and fuel > left + margin + 0.25:
        mode, reason = 2, "We have the fuel and tyres for an attack."
    else:
        reason = "Stay on plan and protect the tyres."
    if strategy >= 0.67:
        view = f"Fuel {fuel:.1f} laps  /  Tyres {st.life:.1f}  /  Required {left:.1f}"
    else:
        view = f"About {round(fuel)} laps of fuel and {round(st.life)} on the tyres."
    note = garage_view(gp, i)
    if mode == gp.pace[i]:
        return Advice(view, reason, note, f"{PACE[mode]} pace selected")
    return Advice(view, reason, note, f"Call {PACE[mode]} pace", mode)


def garage_view(gp, i):
    p = gp.politics
    if p.verdict[i] == "broken":
        return "We gave our word. I'll have to rebuild that trust."
    if p.queued[i]:
        return "Waiting for the other car cost us track time."
    if p.reply[i] in ("challenger", "demoted", "spec", "passed", "late"):
        return "My driver deserves the same support as the other car."
    if p.verdict[i] == "kept":
        return "Keeping that promise made my job easier."
    mind = gp.cars[i].mind
    if mind.strain > 0.35 or mind.shock > 0.2:
        return mind.advice
    if gp.personnel.chemistry[i] < 0.45:
        return "We're still learning how to read each other."
    if gp.personnel.chemistry[i] >= 0.75:
        return "We're in sync. I'll talk them through the next stint."
    return mind.advice


def advice(w, i):
    if w.phase in ("live", "result"):
        return _race(w, i)
    if w.phase in ("timed", "times"):
        run = w.weekend.run
        st = run.stints[i]
        setting = debrief(run)[i]
        observation = f"Tyres {st.temp:.0f} C  /  Wear {st.wear:.0%}  /  {st.age:.1f} laps"
        if not setting:
            note = "Waiting for a clean pressure reading."
        else:
            note = f"Next cold PSI    {_pressure(setting)}"
        return Advice(observation, note, run.cars[i].mind.advice)
    briefing = w.phase == "briefing"
    session = w.weekend
    current = cold_psi(session.settings[i][1] if briefing else w.plans[i][0].setup)
    wet = session.weather == "rain" if briefing else w.forecast.wet_start
    target = w.notes[i] if w.notes_wet == wet else None
    if target is None:
        target = cold_psi(1)
        # A less experienced engineer can overcorrect a cold tyre on the first run.
        if w.personnel.precision(i, "technical") < 0.54:
            target = (18.5, 18.5, 17.0, 17.0)
        note = "Start with a baseline. I'll check it after a run."
    else:
        note = "I've corrected for the pressure gain on our last run."
    use = tuple(target) != current
    return Advice(_pressure(current), _pressure(target), note,
                  "Use pressures" if use else "Pressures match", target if use else None)


def _box(i):
    return pg.Rect(PANELS[i] + 18, 621, 541, 43)


def _can_swap(w):
    return w.engineer_test and w.phase == "entry" and not w.weekend.grid and not w.weekend.attempt


def buttons(w):
    result = list(FOOTER)
    if _can_swap(w):
        result.append(("engineers-swap", (48, 701, 231, 37), "SWAP ENGINEERS"))
    for i in (0, 1):
        a = advice(w, i)
        if a.value is not None:
            result.append((f"engineers-use-{i}", tuple(_box(i)), a.action.upper()))
    return result


def action(w, cmd):
    if cmd == "engineers-swap" and _can_swap(w):
        w.personnel.engineers.reverse()
        w.personnel.chemistry = [0.91, 0.32] if w.personnel.engineers[0].uid == 0 else [0.46, 0.57]
        return True
    if cmd not in ("engineers-use-0", "engineers-use-1"):
        return False
    i = int(cmd[-1])
    a = advice(w, i)
    if a.value is None:
        return False
    if w.phase == "live":
        w.gp.set_pace(i, a.value)
    elif w.phase == "briefing":
        w.weekend.settings[i][1] = a.value
    elif w.phase == "entry":
        w.plans[i][0].setup = a.value
    else:
        return False
    return True


def _choice(dst, w, i, over=False):
    a = advice(w, i)
    rect = _box(i)
    active = a.value is not None
    fill, ink = (INK if over else TEAL, WHITE) if active else (PALE, DIM)
    pg.draw.rect(dst, fill, rect)
    text(dst, a.action.upper() if a.action else "OBSERVING", *rect.center, 17, "code", ink, "center", spacing=1)


def control(dst, w, cmd, over):
    if cmd == "engineers-swap":
        rect = pg.Rect(48, 701, 231, 37)
        pg.draw.rect(dst, TEAL if over else PAPER, rect)
        pg.draw.rect(dst, INK, rect, 1)
        text(dst, "SWAP ENGINEERS", *rect.center, 16, "code", WHITE if over else INK, "center")
    else:
        _choice(dst, w, int(cmd[-1]), over)


def _panel(dst, w, i, driver):
    x = PANELS[i]
    crew = w.personnel
    e = crew.engineers[i]
    a = advice(w, i)
    pg.draw.rect(dst, PAPER, (x, 161, 578, 522))
    pg.draw.rect(dst, DARK, (x, 161, 578, 110))
    pg.draw.rect(dst, TEAL, (x, 161, 66, 110))
    text(dst, f"{7+i:02}", x + 33, 215, 31, "title", WHITE, "center")
    text(dst, driver.name.upper(), x + 85, 190, 17, "code", MINT, spacing=1, max_w=305)
    text(dst, e.name.upper(), x + 84, 231, 32, "title", WHITE, max_w=322)
    text(dst, "CHEMISTRY", x + 557, 190, 15, "code", MINT, "right", spacing=1)
    text(dst, f"{crew.chemistry[i]:.0%}", x + 557, 230, 33, "title", GOLD, "right")
    for j, key in enumerate(("technical", "communication", "strategy", "composure", "understanding", "experience")):
        left, y = x + 18 + j // 3 * 278, 295 + j % 3 * 30
        value = getattr(e, key)
        text(dst, key.title(), left, y, 16, "strong", INK)
        pg.draw.rect(dst, LINE, (left + 146, y - 3, 72, 6))
        pg.draw.rect(dst, TEAL, (left + 146, y - 3, round(0.72 * value), 6))
        text(dst, str(value), left + 259, y, 16, "code", TEAL, "right")
    pg.draw.rect(dst, PALE, (x + 1, 381, 576, 42))
    for j, (key, value) in enumerate((("MORALE", e.morale), ("LOYALTY", e.loyalty))):
        text(dst, key, x + 18 + 278 * j, 402, 15, "code", DIM, spacing=1)
        text(dst, str(value), x + 277 + 278 * j, 402, 17, "code", RED if value < 40 else INK, "right")
    if w.phase in ("entry", "briefing"):
        text(dst, "COLD PSI", x + 18, 454, 15, "code", RED, spacing=1)
        text(dst, "Current", x + 18, 489, 17, "body", INK)
        text(dst, "Suggested", x + 18, 525, 18, "strong", TEAL)
        for j, (corner, now, suggested) in enumerate(zip(
            ("FL", "FR", "RL", "RR"), a.observation.split(), a.instruction.split(), strict=True
        )):
            centre = x + 215 + j * 102
            text(dst, corner, centre, 454, 15, "code", DIM, "center")
            text(dst, now, centre, 489, 18, "code", INK, "center")
            text(dst, suggested, centre, 525, 19, "code", TEAL, "center")
    else:
        label = "PACE CALL" if w.phase in ("result", "live") else "TYRE REPORT    /    FL   FR   RL   RR"
        text(dst, label, x + 18, 454, 15, "code", RED, spacing=1)
        text(dst, a.observation, x + 18, 489, 18, "code", INK, max_w=540)
        text(dst, a.instruction, x + 18, 525, 19, "strong", TEAL, max_w=540)
    rule(dst, x + 18, 551, x + 558, 551, LINE)
    text(dst, a.message, x + 18, 583, 18, "body", INK, max_w=540)
    _choice(dst, w, i)
    pg.draw.rect(dst, INK, (x, 161, 578, 522), 1)


def report(w):
    dst = pg.Surface((W, H))
    label = {"live": "PIT WALL", "timed": "ON TRACK", "times": "DEBRIEF", "result": "RESULT",
             "entry": "RACE GRID", "briefing": "QUALIFYING" if w.weekend.is_q else "PRACTICE"}[w.phase]
    drawing_board(dst, f"{label}    9", "RACE ENGINEERS")
    text(dst, w.name, 48, 118, 37, "title", INK, max_w=705)
    text(dst, "ENGINEERING BRIEF    /    CARS 07 & 08", 1231, 119, 16, "code", TEAL, "right", spacing=1)
    drivers = w.tyre_run.field if w.tyre_run else w.race_options().get("field", FIELD)
    for i in (0, 1):
        _panel(dst, w, i, drivers[i])
    if _can_swap(w):
        text(dst, "Esc then R to try the pairing.", 300, 719, 17, "strong", TEAL)
    else:
        hint = {"entry": "Apply cold pressures to the first race stint only.",
                "briefing": "Apply cold pressures for this session only.",
                "live": "Calls change pace only. You control the stops."}
        text(dst, hint.get(w.phase, "Review the readings with both engineers."), 48, 719, 17, "strong", TEAL)
    return dst
