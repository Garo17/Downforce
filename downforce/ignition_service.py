"""F12 inspects the fitted serial. Race orders go into a cancellable pit plan."""

from . import engine_life, workshop
from .engine_specs import for_number
from .ignition import GRADES, Ignition
from .strategy_sheet import StrategySheet

_GRADES = tuple(g.lower() for g in GRADES)
_PRICES = {"Plugs": (300, 10), "Electrics": (900, 20)}


def state(w, i):
    if w.tyre_run:
        return w.tyre_run.cars[i].ignition
    unit = w.engines.current(i)
    count = for_number(i + 7, w.team_engine).cylinders
    if unit.ignition and unit.ignition.count == count:
        return unit.ignition
    return Ignition(count)


def info(w, i):
    if w.phase in ("entry", "briefing"):
        pool = w.engines
        return f"{pool.current(i).serial}   /   £{pool.funds[0]:,}   /   {pool.minutes[0]} MIN LEFT"
    if w.phase == "live":
        if i not in w.gp.race.active:
            return "CAR OUT" if i in w.gp.race.retired else "FINISHED"
        if w.gp.pits.visits[i]:
            return "PIT CREW AT WORK"
        if w.reliability == "off":
            return "MECHANICAL FAILURES OFF"
        for stop in w.gp.pits.plans[i]:
            jobs = [j for j in stop.repairs if j in ("Engine", "Plugs", "Electrics")]
            if jobs:
                return f"LAP {stop.lap}   /   " + " + ".join(jobs).upper()
        if not available(w, i, "plugs"):
            return "PIT ENTRY CLOSED"
        return "REVIEW WORK BEFORE APPLYING"
    return "SERVICE BETWEEN SESSIONS" if w.phase == "timed" else "FINAL READINGS"


def available(w, i, job):
    if type(i) is not int or i not in (0, 1):
        return False
    if w.phase in ("entry", "briefing"):
        if job not in (*_GRADES, "plugs", "electrics"):
            return False
        pool = w.engines
        if pool.current(i).serial in pool.away:
            return False
        spark = state(w, i)
        if job == _GRADES[spark.grade] or (job == "electrics" and not spark.electrics):
            return False
        if job == "plugs" and not spark.plug_wear:
            return False
        price, minutes = _PRICES["Electrics" if job == "electrics" else "Plugs"]
        return pool.funds[0] >= price and pool.minutes[0] >= minutes
    if w.phase != "live" or i not in w.gp.race.active or w.gp.pits.visits[i]:
        return False
    gp = w.gp
    if job == "retire":
        return gp.race.elapsed > 0
    return (job in ("plugs", "electrics") and w.reliability != "off"
            and gp.race.winner is None and gp.race.timers[i].laps + 1 < gp.laps)


def order(w, i, job):
    if not available(w, i, job):
        return
    part = "Electrics" if job == "electrics" else "Plugs"
    if w.phase in ("entry", "briefing"):
        pool = w.engines
        unit = pool.current(i)
        spark = state(w, i)
        if job in _GRADES:
            spark.grade = _GRADES.index(job)
        spark.service((part,))
        unit.ignition = spark
        price, minutes = _PRICES[part]
        pool.funds[0] -= price
        pool.minutes[0] -= minutes
        label = f"{GRADES[spark.grade]} plugs" if part == "Plugs" else part
        unit.log(f"{unit.km:.1f} km  /  {label}  /  £{price}  {minutes}m")
    elif job == "retire":
        gp = w.gp
        engine_life.capture(gp, i)
        gp.reasons[i] = "Team withdrawal"
        gp.race.retire(i)
        gp.reliability.log.append((gp.race.elapsed, i, gp.reasons[i]))
        gp.post(f"0{7+i}  Retired by the team", "team")
        if w.focus == i and gp.race.active:
            w.focus = gp.race.active[0]
    else:
        w.editor = editor = StrategySheet(w, i)
        editor.workshop = editor.engine_work = True
        if not editor.j or (part not in editor.selected.repairs and "Engine" not in editor.selected.repairs):
            workshop.order(editor, workshop.ALL_JOBS.index(part))
        w.menu = "strategy"
