"""Train and play a local GP1 driver policy."""

import argparse
import math
import os
import sys
from hashlib import sha256
from pathlib import Path
from zipfile import BadZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")


def train(args):
    # The trainer configures the BLAS thread count before NumPy is imported.
    from tools.train_rival import train as fit  # isort: split

    from downforce.neural import MODEL
    from downforce.track import Track

    output = args.output.expanduser()
    if output.suffix != ".npz" or output.resolve().is_relative_to(MODEL.parent.resolve()):
        raise ValueError("Choose an output .npz file outside the game's data folder.")
    track = Track(args.track.expanduser().resolve())
    if not track.route:
        raise ValueError("The training circuit needs a complete route.")
    if args.start and not all(math.isfinite(value) for value in args.start):
        raise ValueError("The start coordinates must be finite metres.")
    if args.start or args.reverse:
        track.set_start(*(args.start or track.route[0]), reverse=args.reverse)
    fit(device=args.device, output=output, player_track=track)


def play(args):
    from downforce.neural import use_local_weights

    policy = args.policy.expanduser()
    digest = sha256()
    try:
        with policy.open("rb") as source:
            params = use_local_weights(source)
    except (BadZipFile, KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"Invalid GP1 driver policy: {policy}") from exc
    for param in params:
        digest.update(param.tobytes())
    from downforce import app

    profile = app.data_dir().resolve() / "trained-drivers" / digest.hexdigest()
    profile.mkdir(parents=True, exist_ok=True)
    os.environ["DOWNFORCE_HOME"] = str(profile)
    print(f"GP1 profile for this driver policy: {profile}", flush=True)
    options = ["--software"] if args.software else []
    if args.circuit:
        options.append(str(args.circuit.expanduser().resolve()))
    app.main(options)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    training = subparsers.add_parser("train", help="Collect circuit demonstrations and fit a driver")
    training.add_argument("track", type=Path, help="Circuit PNG or Track Designer JSON")
    training.add_argument("--output", type=Path, required=True, help="Output policy .npz")
    training.add_argument("--device", choices=("cpu", "cuda", "auto"), default="cpu")
    training.add_argument("--start", type=float, nargs=2, metavar=("X", "Y"), help="Start in metres")
    training.add_argument("--reverse", action="store_true", help="Demonstrate in the reverse direction")
    training.set_defaults(run=train)

    playing = subparsers.add_parser("play", help="Start GP1 with a trained driver and its own saves")
    playing.add_argument("policy", type=Path, help="Trained policy .npz")
    playing.add_argument("--circuit", type=Path, help="Open a circuit at startup")
    playing.add_argument("--software", action="store_true", help="Disable OpenGL graphics")
    playing.set_defaults(run=play)

    args = parser.parse_args(argv)
    try:
        args.run(args)
    except (ArithmeticError, OSError, RuntimeError, ValueError) as exc:
        parser.exit(1, f"{parser.prog}: {exc}\n")


if __name__ == "__main__":
    main()
