"""F1 adjusts the car's fuel equipment independently of its engine serial."""

from . import workshop
from .fuel_delivery import JOB, MODES, STOCK, TANKS, Delivery
from .stint import CAPACITY
from .strategy_sheet import StrategySheet


def state(w, i):
    if w.tyre_run:
        return w.tyre_run.cars[i].delivery
    config = (w.fuel_setup or (STOCK, STOCK))[i]
    d = Delivery(*config, running=False, pressure=0)
    d.backup = d.mode == 2
    return d


def level(w, i):
    if w.tyre_run:
        return min(1.0, w.tyre_run.stints[i].fuel / CAPACITY)
    return w.plans[i][0].fuel / CAPACITY


def label(w, i):
    if w.tyre_run:
        st = w.tyre_run.stints[i]
        if st.allowance:
            return st.allowance.label(st.fuel)
    return f"{level(w, i):.0%}"


def info(w, i):
    if w.phase in ("entry", "briefing"):
        if w.weekend.grid:
            return "TANK LOCKED   /   SELECT PUMP MODE"
        return "GRID LOAD   /   SET FUEL IN STRATEGY"
    if w.phase == "live":
        if i not in w.gp.race.active:
            return "CAR OUT" if i in w.gp.race.retired else "FINISHED"
        if w.gp.pits.visits[i]:
            return "PIT CREW AT WORK"
        for stop in w.gp.pits.plans[i]:
            if JOB in stop.repairs:
                return f"PUMP SERVICE BOOKED   /   LAP {stop.lap}"
        if w.reliability == "off":
            return "PUMP WEAR OFF   /   SURGE STILL ACTIVE"
        if not available(w, i, "pump"):
            return "PIT ENTRY CLOSED"
        return "SWITCH NOW OR BOOK BOTH PUMPS"
    return "INSPECTION ONLY" if w.phase == "timed" else "FINAL READINGS"


def available(w, i, job):
    if type(i) is not int or i not in (0, 1):
        return False
    if w.phase in ("entry", "briefing"):
        if job in TANKS:
            return not w.weekend.grid and state(w, i).tank != TANKS.index(job)
        return job in MODES and state(w, i).mode != MODES.index(job)
    if w.phase != "live" or i not in w.gp.race.active or w.gp.pits.visits[i]:
        return False
    if job in MODES:
        return state(w, i).mode != MODES.index(job)
    return (job == "pump" and w.reliability != "off" and w.gp.race.winner is None
            and w.gp.race.timers[i].laps + 1 < w.gp.laps)


def order(w, i, job):
    if not available(w, i, job):
        return
    if job == "pump":
        w.editor = editor = StrategySheet(w, i)
        editor.workshop = True
        booked = next((j for j, row in enumerate(editor.stops) if JOB in row.repairs), None)
        if booked is not None:
            editor.j = booked
        else:
            workshop.order(editor, workshop.ALL_JOBS.index(JOB))
        w.menu = "strategy"
        return
    d = state(w, i)
    if job in TANKS:
        d.tank = TANKS.index(job)
    else:
        d.select(MODES.index(job))
    if w.phase != "live":
        pair = list(w.fuel_setup or (STOCK, STOCK))
        pair[i] = d.config
        w.fuel_setup = tuple(pair)
    else:
        w.gp.post(f"{i + 7:02}  Fuel pump set to {job}", "team")
