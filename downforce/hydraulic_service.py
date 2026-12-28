"""F11 orders. Mode changes are immediate. Workshop edits stay in the draft."""

from . import gear_setup, workshop
from .hydraulics import JOBS, MODES, STOCK, Hydraulics
from .strategy_sheet import StrategySheet

REPAIRS = dict(zip(("fluid", "lines", "pump"), JOBS, strict=True))


def state(w, i):
    run = w.tyre_run
    if run:
        return run.cars[i].hydraulics
    year = w.era.year if w.era else 1967
    return Hydraulics.build(year, gear_setup.setup_at(w.gear_setup, i), (w.hydraulic_setup or (STOCK, STOCK))[i])


def available(w, i, job):
    if type(i) is not int or i not in (0, 1) or w.phase not in ("entry", "briefing", "live"):
        return False
    if w.phase == "live" and (i not in w.gp.race.active or w.gp.pits.visits[i]):
        return False
    circuit = state(w, i)
    if job in MODES:
        return circuit.mode != MODES.index(job) and (job != "isolate" or circuit.powered)
    return (job in REPAIRS and w.phase == "live" and w.reliability != "off" and
            (job != "pump" or circuit.powered) and w.gp.race.winner is None and
            w.gp.race.timers[i].laps + 1 < w.gp.laps)


def info(w, i):
    if w.phase in ("entry", "briefing"):
        return "STARTING MODE   /   INDIVIDUAL CAR"
    if w.phase != "live":
        return "INSPECTION ONLY" if w.phase == "timed" else "FINAL READINGS"
    if i not in w.gp.race.active:
        return "CAR OUT" if i in w.gp.race.retired else "FINISHED"
    if w.gp.pits.visits[i]:
        return "PIT CREW AT WORK"
    for stop in w.gp.pits.plans[i]:
        rows = [p.split()[-1].upper() for p in stop.repairs if p in JOBS]
        if rows:
            return f"LAP {stop.lap}   /   " + " + ".join(rows)
    if w.reliability == "off":
        return "MECHANICAL FAILURES OFF"
    return "MODES APPLY NOW   /   REVIEW PIT WORK" if available(w, i, "lines") else "PIT ENTRY CLOSED"


def order(w, i, job):
    if not available(w, i, job):
        return
    if job in REPAIRS:
        part = REPAIRS[job]
        w.editor = editor = StrategySheet(w, i)
        editor.workshop = editor.hydraulic_work = True
        booked = next((j for j, row in enumerate(editor.stops) if part in row.repairs), None)
        if booked is None:
            workshop.order(editor, workshop.ALL_JOBS.index(part))
        else:
            editor.j = booked
        w.menu = "strategy"
        return
    circuit = state(w, i)
    circuit.select(MODES.index(job))
    if w.phase == "live":
        w.gp.post(f"{i + 7:02}  Hydraulics {job}", "team")
    else:
        pair = list(w.hydraulic_setup or (STOCK, STOCK))
        pair[i] = circuit.config
        w.hydraulic_setup = tuple(pair)
