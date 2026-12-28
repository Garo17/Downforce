"""Resolve the tyre requests on a race plan without consuming any sets."""

from .stint import LIFE, TYRES, WET


def timed_choice(stock, i, compound, session, code, distance):
    """Keep a race set intact and let rivals extend practice on other slicks."""
    items = [t for t in stock.sets[i].values() if t.usable]
    if len(items) <= 1:
        return None
    choice = stock.choose(i, compound, session, code=code, laps=distance)
    if i < 2:
        if not choice:
            name = code or TYRES[compound]
            raise ValueError(f"Car {7+i:02} cannot fit {name}. Choose another set in Tyre Store.")
        return choice
    if compound == WET:
        return choice if sum(t.compound == WET for t in items) > 1 else None
    if session == "qualifying":
        return choice or stock.choose(i, 1, session) or stock.choose(i, 0, session)
    # Save the last set of each dry compound if possible. Prefer a used set
    # with enough tread over a new one, including on a longer practice run.
    for candidate in dict.fromkeys((compound, 0, 1, 2)):
        if sum(t.compound == candidate for t in items) > 1:
            tyre = stock.choose(i, candidate, session, laps=distance)
            if tyre and tyre.life * LIFE[candidate] >= distance:
                return tyre
    return None


def project(allocation, i, rows, laps):
    """Return one physical set per tyre change. Keep rows have no new set.

    Explicit bookings get first choice, even if the grid row is automatic.
    A set can be booked again after it comes off the car and is inspected.
    """
    choices = [None] * len(rows)
    taken = set()
    for j, row in enumerate(rows):
        if row.compound is not None and (type(row.compound) is not int or row.compound not in range(4)):
            raise ValueError("Unknown tyre compound.")
        if row.set_id is not None and type(row.set_id) is not str:
            raise ValueError("Unknown tyre set.")
        if row.compound is None or row.set_id is None:
            continue
        tyre = allocation.choose(i, row.compound, "race", code=row.set_id, exclude=taken)
        if tyre:
            choices[j] = tyre
            taken.add(tyre.code)
    end = laps
    spans = [0] * len(rows)
    for j in reversed(range(len(rows))):
        row = rows[j]
        if row.compound is not None:
            spans[j] = end - row.lap
            end = row.lap
    for j, row in enumerate(rows):
        if row.compound is None or row.set_id is not None:
            continue
        tyre = allocation.choose(i, row.compound, "race", exclude=taken, laps=spans[j])
        if tyre:
            choices[j] = tyre
            taken.add(tyre.code)
    return choices


def validate(allocation, i, rows, laps):
    """Fail before accepting any part of a plan that overbooks a driver's rack."""
    choices = project(allocation, i, rows, laps)
    for row, tyre in zip(rows, choices):
        if row.compound is None:
            if row.set_id is not None:
                raise ValueError("A fuel-only stop cannot request another tyre set.")
        elif tyre is None:
            name = row.set_id or TYRES[row.compound]
            raise ValueError(f"Car {7+i:02} cannot fit {name}. Change tyres in Strategy.")
    return choices


def alternative(allocation, i, compound, distance, wet):
    """Rivals favour the correct surface, then enough life to reach the next stop."""
    candidates = [
        tyre for tyre in allocation.sets[i].values()
        if tyre.usable and tyre.code != allocation.fitted[i]
    ]

    def preference(tyre):
        life = tyre.life * LIFE[tyre.compound]
        return (
            (tyre.compound == WET) == wet,
            life >= distance,
            tyre.compound == compound,
            life,
        )

    return max(candidates, key=preference, default=None)
