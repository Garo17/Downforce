"""Versioned input journal for an unfinished career practice or qualifying run."""

import json
import math
from hashlib import sha256

from .clutch import MAX_BITE, MIN_BITE, MODES
from .driver_learning import circuit_key
from .engine_pool import MODES as ENGINE_MODES
from .neural import DT
from .race_learning import results, roster

VERSION = 1
NEUTRAL = (0, 0, 0)
RATES = (1, 2, 4, 8, 16)
COMMANDS = {
    "pace": range(3),
    "shift": (-1, 1),
    "mode": range(len(MODES)),
    "bite": range(MIN_BITE, MAX_BITE + 1, 5),
    "engine": range(len(ENGINE_MODES)),
    "mixture": range(-2, 3),
    "ignition": range(-2, 3),
}
FIELDS = {
    "version", "qualifying", "release", "circuit", "ticks", "inputs", "orders", "state",
    "focus", "rate", "overview",
}


def enabled(season):
    return season is not None and season.register is not None


def require(ok):
    if not ok:
        raise ValueError("Invalid timed session checkpoint.")


def _integer(value, choices):
    return type(value) is int and value in choices


def _vector(values):
    gas, brake, steer = values
    require(all(type(n) in (int, float) for n in values))
    require(0 <= gas <= 1 and 0 <= brake <= 1 and -1 <= steer <= 1)
    return (gas, brake, steer)


def fingerprint(run):
    """Detect divergence from a changed circuit, setup, input stream or simulation."""
    rows = [
        run.elapsed, sorted(run.active), list(run._queue), run.status, run.times, run.sectors,
        run.pace, run.climate.elapsed, run.weather.sectors, run.contacts,
        [[c.x, c.y, c.heading, c.speed, c.gear, c.clutch.mode, c.clutch.bite,
          c.engine_mode, c.engine_trim] for c in run.cars],
        [[s.km, s.fuel, s.set_id, s.pressure.to_dict(), s.rubber.to_dict()] for s in run.stints],
        results(run) if run.training is not None else None,
    ]
    digest = sha256(json.dumps(rows, allow_nan=False, separators=(",", ":")).encode())
    digest.update(memoryview(run.surface.grid).cast("B"))
    digest.update(memoryview(run.climate._heat).cast("B"))
    if run.weather.enabled:
        digest.update(memoryview(run.weather.grid).cast("B"))
    return digest.hexdigest()


class Journal:
    def __init__(self, run):
        self.circuit = circuit_key(run.track)
        self.training = results(run) if run.training is not None else None
        self.inputs = []
        self.orders = []

    def step(self, inputs):
        if self.inputs and self.inputs[-1][1:] == list(inputs):
            self.inputs[-1][0] += 1
        else:
            self.inputs.append([1, *inputs])

    def order(self, tick, command, seat, value):
        self.orders.append([tick, command, seat, value])


def snapshot(run, desk):
    journal = run.journal
    return {
        "version": VERSION, "qualifying": run.qualifying, "release": list(run.release),
        "circuit": journal.circuit, "ticks": run.pack.ticks,
        "inputs": journal.inputs, "orders": journal.orders, "state": fingerprint(run),
        "focus": desk.focus, "rate": desk.rate, "overview": desk.overview,
    }


def _hex_digest(value):
    return type(value) is str and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def read_training(data):
    """Round-trip the profiles in their exact initial, between-sessions form."""
    profiles = roster(data)
    for profile in profiles:
        profile.new_session()
    canonical = [profile.to_dict() for profile in profiles]
    require(json.dumps(data, allow_nan=False, sort_keys=True) == json.dumps(canonical, sort_keys=True))
    return canonical


def validate(data):
    """Read the booking and view fields before constructing the original run."""
    require(type(data) is dict and data.keys() == FIELDS)
    require(_integer(data["version"], (VERSION,)) and type(data["qualifying"]) is bool)
    release = data["release"]
    require(type(release) is list and len(release) == 2 and all(_integer(n, range(3)) for n in release))
    require(data["qualifying"] or release == [0, 0])
    require(_integer(data["focus"], range(6)) and _integer(data["rate"], RATES))
    require(type(data["overview"]) is bool and _hex_digest(data["state"]))
    require(_hex_digest(data["circuit"]))


def _read_stream(run, data):
    require(data["circuit"] == run.journal.circuit)
    # Every car has a deadline after release and after each counted crossing.
    # Even if they run one at a time the replay cannot take longer than this.
    limit = math.ceil(6 * (run._limit * (run.laps + 2) + run.late_at + run._interval + 1) / DT)
    ticks = data["ticks"]
    require(_integer(ticks, range(limit + 1)))
    inputs = data["inputs"]
    require(type(inputs) is list and len(inputs) <= ticks)
    segments = []
    total = 0
    for row in inputs:
        require(type(row) is list and len(row) == 4 and _integer(row[0], range(1, ticks + 1)))
        command = _vector(row[1:])
        require(run.human is not None or command == NEUTRAL)
        require(not segments or command != segments[-1][1])
        total += row[0]
        require(total <= ticks)
        segments.append((row[0], command))
    require(total == ticks)
    orders = data["orders"]
    require(type(orders) is list and len(orders) <= 6 * limit + 1024)
    previous = 0
    for row in orders:
        require(type(row) is list and len(row) == 4)
        tick, command, seat, value = row
        require(_integer(tick, range(previous, ticks + 1)))
        require(type(command) is str and command in COMMANDS)
        require(_integer(seat, range(2)) and _integer(value, COMMANDS[command]))
        require(command != "shift" or seat == run.human)
        previous = tick
    return segments, orders


def replay(run, data):
    """Reconstruct each tick on an unpublished run before attaching it to the desk."""
    segments, orders = _read_stream(run, data)
    next_order = 0

    def issue_orders():
        nonlocal next_order
        while next_order < len(orders) and orders[next_order][0] == run.pack.ticks:
            _, command, seat, value = orders[next_order]
            require(run.order_driver(command, seat, value))
            next_order += 1

    for count, inputs in segments:
        for _ in range(count):
            require(not run.done)
            issue_orders()
            run.step(inputs)
    require(not run.done)
    issue_orders()
    require(run.pack.ticks == data["ticks"] and fingerprint(run) == data["state"])
