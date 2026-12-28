"""Carry a person's learned decisions through a weekend without sharing a mutable driver."""

from .driver_learning import DriverLearning, RoutePolicy


def roster(data):
    if not isinstance(data, list) or len(data) != 6:
        raise ValueError("Expected a learning profile per driver.")
    return [DriverLearning.from_dict(row) for row in data]


def install(run, practice, data):
    # Historic saves without personal policies finish on the same neural controller.
    run.training = roster(data) if data is not None else None
    if run.training is not None:
        for driver, profile in zip(run.pack.drivers, run.training, strict=True):
            profile.new_session()
            driver.attach_learning(profile, route_policy=getattr(practice, "route_policy", None))


def results(run):
    return [p.to_dict() for p in run.training]


def score(run, active, collisions, previous=None):
    """Measure motion along the local tangent and passes between competing cars."""
    touched = {i for pair in collisions for i in pair}
    for i in active:
        if i == getattr(run, "human", None):
            continue
        driver, car = run.pack.drivers[i], run.cars[i]
        gain = 0
        if previous and previous != run.race.order:
            # Exclude apparent passes caused by pit entry or a retirement.
            for j in active:
                if j != i and j in run.race.active and i in run.race.active:
                    gain += (previous.index(j) < previous.index(i)) - (
                        run.race.order.index(j) < run.race.order.index(i)
                    )
        dx, dy = driver.road.tangent[driver.index]
        driver.record_experience(
            car, progress=float(dx * car.vx + dy * car.vy) / 120,
            contact=bool(car.contact or i in touched), position_gain=gain,
        )


def snapshot(run):
    policy = run.pack.drivers[0].route_policy
    return {"people": results(run), "route": policy.to_dict() if policy else None}


def restore_data(run, data):
    if not isinstance(data, dict) or set(data) != {"people", "route"}:
        raise ValueError("Invalid driving records.")
    policy = RoutePolicy.from_dict(data["route"]) if data["route"] is not None else None
    expected = run.pack.drivers[0].route_policy
    if policy != expected:
        raise ValueError("Race saved with a different circuit policy.")
    profiles = roster(data["people"])
    if any(p.windows < start.windows for p, start in zip(profiles, run.training, strict=True)):
        raise ValueError("A driver has lost previously completed training.")
    return profiles


def resume(run, profiles):
    run.training = profiles
    for driver, profile in zip(run.pack.drivers, profiles, strict=True):
        driver.attach_learning(profile, route_policy=driver.route_policy)
