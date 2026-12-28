"""Weekend steering setup, assist commands and cancellable pit work."""

from . import workshop
from .steering import JOBS, MODES, SETTINGS, Steering, stock
from .strategy_sheet import StrategySheet

REPAIRS = dict(zip(("rack", "servo"), JOBS, strict=True))


def state(w, i):
    if w.tyre_run:
        return w.tyre_run.cars[i].rack
    year = w.era.year if w.era else 1967
    return Steering(year, *(w.steering_setup[i] if w.steering_setup else stock(year)))


def available(w, i, job):
    if type(i) is not int or i not in (0, 1) or w.phase not in ("entry", "briefing", "live"):
        return False
    if w.phase == "live" and (i not in w.gp.race.active or w.gp.pits.visits[i]):
        return False
    rack = state(w, i)
    if job in SETTINGS:
        return w.phase != "live" and not w.weekend.grid and rack.index != SETTINGS.index(job)
    if job in MODES:
        return rack.powered and rack.mode != MODES.index(job)
    return (job in REPAIRS and w.phase == "live" and w.reliability != "off"
            and (job != "servo" or rack.powered) and w.gp.race.winner is None
            and w.gp.race.timers[i].laps + 1 < w.gp.laps)


def info(w, i):
    if w.phase in ("entry", "briefing"):
        return "RATIO LOCKED" if w.weekend.grid else "CHOOSE A RATIO BEFORE QUALIFYING"
    if w.phase != "live":
        return "INSPECTION ONLY" if w.phase == "timed" else "FINAL READINGS"
    if i not in w.gp.race.active:
        return "CAR OUT" if i in w.gp.race.retired else "FINISHED"
    if w.gp.pits.visits[i]:
        return "PIT CREW AT WORK"
    for stop in w.gp.pits.plans[i]:
        jobs = [p.split()[-1].upper() for p in stop.repairs if p in JOBS]
        if jobs:
            return f"LAP {stop.lap}   /   " + " + ".join(jobs)
    if w.reliability == "off":
        return "MECHANICAL FAILURES OFF"
    return "REVIEW PIT WORK BEFORE APPLYING" if available(w, i, "rack") else "PIT ENTRY CLOSED"


def order(w, i, job):
    if not available(w, i, job):
        return
    if job in REPAIRS:
        part = REPAIRS[job]
        w.editor = editor = StrategySheet(w, i)
        editor.workshop = editor.hydraulic_work = True
        booked = next((j for j, row in enumerate(editor.stops) if part in row.repairs), None)
        if booked is not None:
            editor.j = booked
        else:
            workshop.order(editor, workshop.ALL_JOBS.index(part))
        w.menu = "strategy"
        return
    rack = state(w, i)
    if job in SETTINGS:
        rack.index = SETTINGS.index(job)
    else:
        rack.select(MODES.index(job))
    if w.phase == "live":
        w.gp.post(f"{7+i:02}  Steering {job}", "team")
    else:
        row = stock(rack.year)
        pair = list(w.steering_setup or (row, row))
        pair[i] = rack.config
        w.steering_setup = tuple(pair)
