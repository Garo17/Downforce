"""Suspended, unattended GP1 sessions. Only the main thread writes career files."""

import json
from hashlib import sha256

from .. import race_save
from ..driver_learning import circuit_key
from ..neural import DT
from .records import require, whole


def wrap(state):
    # A truncated record or an accidental edit should trigger normal backup
    # recovery at load time, before a background worker takes the starting grid.
    encoded = json.dumps(state, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()
    return {"state": state, "check": sha256(encoded).hexdigest()}


def unpack(record):
    require(type(record) is dict and record.keys() == {"state", "check"})
    state = record["state"]
    require(type(state) is dict and wrap(state)["check"] == record["check"])
    return state


def validate(c, state):
    if state is None:
        return
    require(c.season.checkpoint is None and whole(state["seed"], 0, 2**32-1))
    require(isinstance(state["circuit"], str) and len(state["circuit"]) == 64)
    common = {"seed", "circuit", "kind"}
    cup = c.world.due(c)
    if state["kind"] == "heat":
        require(cup and state["seed"] == cup.race_seed)
        require(state.keys() == common | {"race", "after"})
        require(state["after"] in ("office", "enter-round", "one", "all"))
    else:
        require(cup is None and c.can_simulate and state["seed"] == c.season.round_seed())
        require(type(state["multiple"]) is bool)
        if state["kind"] == "qualifying":
            require(state.keys() == common | {"multiple", "ticks", "fingerprint"})
            require(whole(state["ticks"], 0, 2**31-1))
            require(isinstance(state["fingerprint"], str) and len(state["fingerprint"]) == 64)
            return
        require(state["kind"] == "race" and state.keys() == common | {"multiple", "grid", "race"})
        require(isinstance(state["grid"], dict) and
                state["grid"].keys() == {"times", "status", "reasons", "pool", "stock", "mind"})
    race = state["race"]
    require(isinstance(race, dict) and race["event"][3] == state["seed"])
    # The office displays a clock before the course and the race can be
    # reconstructed. Reject a broken preview while recovery is still possible.
    require(whole(race["ticks"], 0, 2**31-1))
    clock = race["race"]["elapsed"]
    require(type(clock) in (int, float) and 0 <= clock <= (race["ticks"] + 1) * DT)
    require("training" in race and "surface" in race and "climate" in race)


def check_course(state, track, seed):
    require(state["seed"] == seed and circuit_key(track) == state["circuit"],
            "The saved race needs the original circuit and surface layers.")


def resume(gp, state):
    check_course(state, gp.track, gp.seed)
    race_save.restore(gp, state["race"])
    require(not gp.race.done, "Cannot resume a completed race.")
