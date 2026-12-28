"""Apply pit-wall driver orders to the selected car only."""

from .grand_prix import FIELD
from .physiology import FRESH, DriverCondition

SIZES = ("small", "standard", "large")
PACES = ("save", "normal", "push")


def state(w, i):
    if w.tyre_run:
        return w.tyre_run.cars[i].physio
    row = w.fitness_setup[i] if w.fitness_setup else FRESH
    driver = w.race_options().get("field", FIELD)[i]
    return DriverCondition(driver.name, w.era.year if w.era else 1967, *row)


def available(w, i, job):
    if type(i) is not int or i not in (0, 1):
        return False
    if w.phase in ("entry", "briefing"):
        return job == "auto" or (job in SIZES and not w.weekend.grid and state(w, i).size != SIZES.index(job))
    if w.phase != "live" or i not in w.gp.race.active:
        return False
    if job == "auto":
        return True
    if job == "drink":
        return state(w, i).can_drink
    return job in PACES and w.gp.pace[i] != PACES.index(job)


def order(w, i, job):
    if not available(w, i, job):
        return
    if w.phase != "live":
        rows = list(w.fitness_setup or (FRESH,) * 6)
        size, auto, *rest = rows[i]
        rows[i] = (SIZES.index(job) if job in SIZES else size, not auto if job == "auto" else auto, *rest)
        w.fitness_setup = tuple(rows)
        return
    f = state(w, i)
    if job in PACES:
        w.gp.set_pace(i, PACES.index(job))
    elif job == "drink":
        amount = f.drink()
        w.gp.post(f"{i+7:02}  Drinking {amount*1000:.0f} ml", "team")
    elif job == "auto":
        f.auto = not f.auto
        w.gp.post(f"{i+7:02}  Automatic drinks {'on' if f.auto else 'off'}", "team")
