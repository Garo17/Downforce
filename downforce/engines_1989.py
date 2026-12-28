"""Adelaide engine voices. Pipe lengths and rev limits are game estimates."""

from dataclasses import replace

from .constructors_1989 import team_for
from .engine_specs import DF89, ENGINES, tune

# Alternate the banks on the racing eights. The Sound Lab's cross-plane
# preset groups successive pulses on the same side of the car.
_V8 = replace(
    ENGINES["V8"], crank="Flat-plane", order=(1, 8, 3, 6, 7, 2, 5, 4),
    idle=2100, harmonics=(0.33, 0.67, 0.37),
)
# Closer primary lengths keep the six pulses per bank in time at high
# revs. The longer collectors on the Lola bring its resonance down.
_V12 = replace(
    ENGINES["V12"], idle=2400,
    headers=(0.73, 0.71, 0.69, 0.73, 0.70, 0.75, 0.76, 0.77, 0.70, 0.75, 0.74, 0.71),
)


def _voice(base, limit, primary_scale, collectors, intake):
    return replace(
        tune(base, 3.5, limit, primary_scale),
        collectors=collectors, intake=intake, voice_1989=True,
    )


# Key by chassis so that swapping grid slots never swaps engines. Keep
# common rev ranges for shared engines and vary the installation instead.
_VOICES = {
    "FW13": DF89,
    "640": _voice(_V12, 13200, 0.87, (0.59, 0.60), 0.170),
    "B189": _voice(_V8, 12300, 0.81, (0.625, 0.59), 0.162),
    "101": _voice(_V8, 11500, 0.94, (0.795, 0.73), 0.198),
    # Judd EV
    "BT58": _voice(_V8, 12500, 0.84, (0.67, 0.64), 0.184),
    "CG891": _voice(_V8, 12500, 0.80, (0.61, 0.65), 0.172),
    # Cosworth DFR
    "ORE-1": _voice(_V8, 11200, 0.93, (0.77, 0.73), 0.214),
    "A11": _voice(_V8, 11200, 0.89, (0.72, 0.69), 0.201),
    "M189": _voice(_V8, 11200, 0.96, (0.81, 0.76), 0.226),
    "JS33": _voice(_V8, 11200, 0.91, (0.74, 0.78), 0.208),
    "BMS189": _voice(_V8, 11200, 0.86, (0.68, 0.71), 0.192),
    # Lamborghini V12 and Honda V10
    "LC89": _voice(_V12, 12600, 0.94, (0.65, 0.68), 0.190),
    "MP4/5": _voice(DF89, 13000, 0.98, (0.49, 0.52), 0.152),
}


def engine_for(number):
    return _VOICES[team_for(number).code]
