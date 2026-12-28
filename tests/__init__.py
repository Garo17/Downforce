"""Headless acceptance tests."""

import os

# Only the watchdog around background work changes under CPU emulation.
# A normal run uses the original deadlines and identical physics assertions.
WAIT_SCALE = max(1, int(os.environ.get("DOWNFORCE_TEST_WAIT_SCALE", "1")))
