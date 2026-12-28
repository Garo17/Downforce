"""Manage each chassis circuit and open the shared, cancellable pit plan."""

from . import workshop
from .electrical import JOBS, MODES, SIZES, STOCK, Electrical
from .strategy_sheet import StrategySheet

REPAIRS = {part.lower(): part for part in JOBS}


def state(w, i):
    if w.tyre_run:
        return w.tyre_run.cars[i].electrical
    return Electrical(*(w.electrical_setup or (STOCK, STOCK))[i])


def info(w, i):
    if w.phase in ("entry", "briefing"):
        return "BATTERY LOCKED   /   MODE OPEN" if w.weekend.grid else "FRESH CHARGE BEFORE EACH SESSION"
    if w.phase != "live":
        return "INSPECTION ONLY" if w.phase == "timed" else "FINAL READINGS"
    if i not in w.gp.race.active:
        return "CAR OUT" if i in w.gp.race.retired else "FINISHED"
    if w.gp.pits.visits[i]:
        return "PIT CREW AT WORK"
    for stop in w.gp.pits.plans[i]:
        jobs = [p.upper() for p in stop.repairs if p in JOBS]
        if jobs:
            return f"LAP {stop.lap}   /   " + " + ".join(jobs)
    if w.reliability == "off":
        return "MECHANICAL FAILURES OFF"
    if not available(w, i, "battery"):
        return "PIT ENTRY CLOSED"
    return "MODES APPLY NOW   /   REVIEW PIT WORK"


def available(w, i, job):
    if type(i) is not int or i not in (0, 1):
        return False
    if w.phase in ("entry", "briefing"):
        if job in SIZES:
            return not w.weekend.grid and state(w, i).size != SIZES.index(job)
        return job in MODES and state(w, i).mode != MODES.index(job)
    if w.phase != "live" or i not in w.gp.race.active or w.gp.pits.visits[i]:
        return False
    if job in MODES:
        return state(w, i).mode != MODES.index(job)
    return (job in REPAIRS and w.reliability != "off" and w.gp.race.winner is None
            and w.gp.race.timers[i].laps + 1 < w.gp.laps)


def order(w, i, job):
    if not available(w, i, job):
        return
    if job in REPAIRS:
        part = REPAIRS[job]
        w.editor = editor = StrategySheet(w, i)
        editor.workshop = editor.engine_work = True
        booked = next((j for j, row in enumerate(editor.stops) if part in row.repairs), None)
        if booked is not None:
            editor.j = booked
        else:
            workshop.order(editor, workshop.ALL_JOBS.index(part))
        w.menu = "strategy"
        return
    system = state(w, i)
    if job in SIZES:
        system.size = SIZES.index(job)
        system.service(("Battery",))
    else:
        system.select(MODES.index(job))
    if w.phase == "live":
        w.gp.post(f"{i + 7:02}  Electrical mode {job}", "team")
    else:
        pair = list(w.electrical_setup or (STOCK, STOCK))
        pair[i] = system.config
        w.electrical_setup = tuple(pair)
