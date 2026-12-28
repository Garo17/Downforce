"""Pre-rendered radio speech and the transmission clock shared by game and mixer."""

from functools import cache
from pathlib import Path

import numpy as np

from .radio_data import clip_key

SAMPLE_RATE = 12_000
PCM_SCALE = 4096
KEY_IN = 0.128
KEY_OUT = 0.192
BANK = Path(__file__).with_name("data") / "radio_clips.npz"

_DELIVERY_TIME = {
    "Confident": 0.90,
    "Under pressure": 0.90,
    "Frustrated": 0.88,
    "Shaken": 1.15,
    "Overwhelmed": 0.94,
    "Hesitant": 1.18,
    "Encouraging": 0.94,
    "Reassuring": 1.08,
    "Firm": 0.88,
}


@cache
def _index():
    # The game thread needs only the offsets. The mixer loads the PCM separately.
    with np.load(BANK) as bank:
        return {
            tuple(key): (int(start), int(end))
            for key, (start, end) in zip(bank["keys"], bank["bounds"], strict=True)
        }


@cache
def _samples():
    with np.load(BANK) as bank:
        return bank["pcm"]


def _playback(call):
    bounds = _index().get(clip_key(call))
    if bounds is None:
        return None
    start, end = bounds
    scale = _DELIVERY_TIME.get(call.delivery, 1.0)
    engineer = call.engineer
    if engineer is not None:
        # Small tape-speed changes retain individual pacing and urgent delivery.
        scale *= (
            0.94
            + 0.018 * (5 * engineer.uid % 9)
            + 0.11 * (engineer.communication / 100 - 0.5)
        )
        if call.priority >= 4:
            scale *= 1 - 0.12 * (1 - engineer.composure / 100)
    return start, end, round((end - start) * scale)


def duration(call):
    """Time on air, including the two push-to-talk transients."""
    playback = _playback(call)
    if playback is None:
        return max(1.2, 0.32 * len(call.text.split()) + KEY_IN + KEY_OUT)
    return KEY_IN + playback[2] / SAMPLE_RATE + KEY_OUT


def clip(call):
    """Decode a dry recording at the receiver's source rate."""
    playback = _playback(call)
    if playback is None:
        return None
    start, end, frames = playback
    recorded = _samples()[start:end].astype(np.float32) / PCM_SCALE
    if frames == len(recorded):
        return recorded
    positions = np.linspace(0, len(recorded) - 1, frames)
    return np.interp(positions, np.arange(len(recorded)), recorded).astype(np.float32)
