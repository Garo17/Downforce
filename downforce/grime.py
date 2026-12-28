"""Cosmetic road deposits for the 1989 cars, independent of tyre grip."""

from typing import NamedTuple


def _coat(coverage, dose):
    # Express the remaining clean area as 1 / (1 + total exposure).
    # The first few laps show up quickly, then build more slowly. Splitting
    # the same distance into smaller steps gives the same coverage.
    clean = 1.0 - coverage
    return coverage + clean * clean * dose / (1.0 + clean * dose)


class Grime(NamedTuple):
    left: float = 0.0
    right: float = 0.0
    rubber: float = 0.0
    wheels: float = 0.0

    def advance(self, metres, contacts, pickup, slip, wet):
        """Accumulate spray on each flank and rubber thrown off the tyres."""
        # Contact index 6 is loose ground. Keep a wall strike separate from
        # a trip through the grass, and count both axles on the affected side.
        left = int(contacts[0][6]) + int(contacts[2][6])
        right = int(contacts[1][6]) + int(contacts[3][6])
        spray = metres * (1.0 + 2.5 * wet) / 12500
        soil = metres * (1.0 + wet) / 160
        # The Adelaide exhibition runs without the GP track evolution model.
        # Normal running and slides still shed rubber on a clean circuit.
        debris = metres * (1 + 4 * slip + 15 * max(pickup)) * (1 - 0.65 * wet) / 10500
        return Grime(
            _coat(self.left, spray + soil * left),
            _coat(self.right, spray + soil * right),
            _coat(self.rubber, debris),
            _coat(self.wheels, spray + debris + 0.4 * soil * (left + right)),
        )


CLEAN = Grime()
