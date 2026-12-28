"""Regenerate the shipped dry speech bank using Kokoro ONNX v1.0.

Pass the published kokoro-v1.0.int8.onnx and voices-v1.0.bin files.
Install kokoro-onnx in a separate tool environment. The game only needs the bank.
"""

import argparse
import os
import re
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

from downforce import radio_data as radio
from downforce import radiobench
from downforce.radio_audio import _transmit
from downforce.radio_clips import BANK, PCM_SCALE, SAMPLE_RATE

_VOICES = {
    "engineer": "bm_daniel",
    "driver-07": "bm_george",
    "driver-08": "bf_emma",
    "crew": "bm_fable",
    "strategist": "bm_lewis",
}
# Preserve the speech levels of the eight Sound Lab audition takes.
_BENCH_LEVELS = (0.44888, 0.43137, 0.48563, 0.42077, 0.46453, 0.36401, 0.46283, 0.46094)


def catalog():
    calls = [
        radio.RadioCall("engineer", 0, line) for line in radio._TEAM_LINES.values()
    ]
    for number in radio._NUMBER:
        other = radio._NUMBER[15 - number]
        engineer_lines = (
            *radio._ENGINEER_LINES.values(),
            *radio._PACE,
            *radio._MIX,
            *radio._ORDERS.values(),
            *radio._TIMED_LINES.values(),
            *(radio._position_line(rank) for rank in range(len(radio._RANK))),
            *(line for line, _ in radio._MIND_ORDERS.values()),
            radio._YIELD,
            *(line for line, _, _ in radio._RELATION_ORDERS.values()),
        )
        calls.extend(
            radio.RadioCall(
                "engineer", number, radio._address(number, line.format(mate=other))
            )
            for line in engineer_lines
        )
        calls.extend(
            radio.RadioCall(
                "engineer", number, radio._address(number, line), delivery="Strategy"
            )
            for line in radio.RADIO.values()
        )
        driver_lines = (
            *(line for key, line in radio._DRIVER_LINES.items() if key != "box"),
            *radio._CONDITION_LINES.values(),
            *radio.MOOD_LINES.values(),
            *(line for line, _ in radio._RELATION_OUTCOMES.values()),
            *(line for line, _ in radio._RELATION_REPORTS.values()),
        )
        calls.extend(
            radio.RadioCall("driver", number, radio._address(number, line))
            for line in driver_lines
        )
        replies = (
            radio._reply_line(number, radio._ACKNOWLEDGEMENT),
            radio._reply_line(number, radio._CHECK_REPLY),
            radio._DRIVER_LINES["box"],
            *radio._MIND_REPLIES.values(),
            *(line for _, line, _ in radio._RELATION_ORDERS.values()),
        )
        calls.extend(radio.RadioCall("driver", number, line) for line in replies)
        calls.extend(
            radio.RadioCall("crew", number, radio._address(number, line))
            for line in radio._CREW_LINES.values()
        )
    calls.extend(
        radiobench.demo(None, index * radiobench.SPAN)[1]
        for index in range(len(radiobench.PRESETS))
    )
    return {radio.clip_key(call): call for call in calls}


def _at_receiver_rate(signal, rate):
    if rate != 2 * SAMPLE_RATE:
        raise ValueError(f"Unexpected Kokoro output rate of {rate} Hz")
    taps = np.arange(-32, 33)
    kernel = 0.45 * np.sinc(0.45 * taps) * np.hamming(taps.size)
    samples = np.convolve(signal, kernel / kernel.sum(), mode="same")[::2].astype(
        np.float32
    )
    ramp = np.linspace(0, 1, 48, dtype=np.float32)
    samples[: len(ramp)] *= ramp
    samples[-len(ramp) :] *= ramp[::-1]
    return samples


def _level(call, signal, target):
    step = SAMPLE_RATE // 100
    low, high = 0.0, 16.0
    for _ in range(18):
        gain = (low + high) / 2
        voice = _transmit(call, signal * gain)
        power = np.mean(
            voice[: len(voice) // step * step].reshape(-1, step) ** 2, axis=1
        )
        active = np.sqrt(np.mean(power[power >= power.max() / 100]))
        if active < target:
            low = gain
        else:
            high = gain
    pcm = np.rint(signal * gain * PCM_SCALE)
    if (
        not np.isfinite(pcm).all()
        or not 0 < np.abs(pcm).max() < 32767
        or abs(active - target) > 0.015
    ):
        raise ValueError(f"Invalid or unmatched PCM level for {call.text!r}")
    return pcm.astype("<i2")


def render(model, output):
    bench_levels = {
        radio.clip_key(radiobench.demo(None, i * radiobench.SPAN)[1]): level
        for i, level in enumerate(_BENCH_LEVELS)
    }
    keys, bounds, clips = [], [], []
    offset = 0
    calls = sorted(catalog().items())
    for count, (key, call) in enumerate(calls, 1):
        role, phrase = key
        text = re.sub(
            r"(^|[.!?] )([a-z])", lambda match: match[0].upper(), phrase.lower()
        )
        samples, rate = model.create(text, voice=_VOICES[role], speed=1.0, lang="en-gb")
        pcm = _level(
            call, _at_receiver_rate(samples, rate), bench_levels.get(key, 0.44)
        )
        keys.append(key)
        bounds.append((offset, offset + len(pcm)))
        clips.append(pcm)
        offset += len(pcm)
        if count % 10 == 0 or count == len(calls):
            print(f"Rendered {count}/{len(calls)} calls", flush=True)
    with NamedTemporaryFile(dir=output.parent, suffix=".npz", delete=False) as work:
        temporary = Path(work.name)
    try:
        np.savez_compressed(
            temporary, keys=keys, bounds=bounds, pcm=np.concatenate(clips)
        )
        temporary.replace(output)
    finally:
        temporary.unlink(missing_ok=True)
    print(f"Wrote {output.stat().st_size:,} bytes to {output}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("voices", type=Path)
    parser.add_argument("--output", type=Path, default=BANK)
    args = parser.parse_args()

    from kokoro_onnx import Kokoro
    from onnxruntime import InferenceSession, SessionOptions

    options = SessionOptions()
    options.intra_op_num_threads = 2
    session = InferenceSession(
        str(args.model), sess_options=options, providers=["CPUExecutionProvider"]
    )
    render(Kokoro.from_session(session, str(args.voices)), args.output)


if __name__ == "__main__":
    main()
