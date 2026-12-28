"""Per-car front bias (%), maximum hydraulic pressure (bar) and duct openings."""

from dataclasses import asdict, dataclass

LIMITS = {
    "bias": (48, 72, 1),
    "pressure": (70, 120, 5),
    "front": (1, 5, 1),
    "rear": (1, 5, 1),
}
FIELDS = tuple(LIMITS)


@dataclass(frozen=True, slots=True)
class BrakeSetup:
    bias: int = 60
    pressure: int = 100
    front: int = 3
    rear: int = 3

    def __post_init__(self):
        for name, (low, high, step) in LIMITS.items():
            value = getattr(self, name)
            if (
                type(value) is not int
                or not low <= value <= high
                or (value - low) % step
            ):
                raise ValueError(f"Invalid brake {name} setting.")

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data):
        if type(data) is not dict or data.keys() != LIMITS.keys():
            raise ValueError("Invalid brake setup.")
        return cls(**data)


_DEFAULT = BrakeSetup()


def check_pair(pair):
    if pair is not None and (
        type(pair) is not tuple
        or len(pair) != 2
        or any(type(setup) is not BrakeSetup for setup in pair)
    ):
        raise ValueError("Supply a brake setup for each team car.")


def setup_at(pair, index):
    """Only car numbers 07 and 08 receive the team's settings."""
    return pair[index] if pair is not None and 0 <= index < 2 else _DEFAULT


def setup_entry(pair):
    check_pair(pair)
    return [setup.to_dict() for setup in pair] if pair is not None else None


def read_setup(data):
    if type(data) is not list or len(data) != 2:
        raise ValueError("Invalid brake setup entry.")
    return tuple(BrakeSetup.from_dict(row) for row in data)
