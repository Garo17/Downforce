"""Train 26 GRUs on rolling DF-89 practice sequences, then export NumPy weights.

PyTorch is only required here. Practice capture and the game use NumPy.
"""

import argparse
import copy
import sys
from pathlib import Path

import numpy as np
import torch
from torch import nn

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from downforce.grid_memory import (
    HIDDEN,
    LEGACY_INPUTS,
    LEGACY_OUTPUTS,
    MODEL,
    NUMBERS,
    WINDOW,
    Intent,
    load_base,
    load_readout,
)
from downforce.grid_senses import INPUTS
from tools.grid_memory_targets import targets


class Driver(nn.Module):
    def __init__(self, hidden=HIDDEN):
        super().__init__()
        self.gru = nn.GRU(len(INPUTS), hidden, batch_first=True)
        self.head = nn.Linear(hidden, len(Intent._fields))
        # Give some units a longer initial retention time than others.
        with torch.no_grad():
            self.gru.bias_ih_l0[hidden : 2 * hidden].copy_(
                torch.linspace(-1, 4, hidden)
            )

    def forward(self, x):
        h, _ = self.gru(x)
        return self.head(h)


def sequences(x, y, start, stop):
    # Keep the end of each split beyond the farthest forecast label.
    n = (stop - start - 12) // WINDOW
    return tuple(t[start : start + n * WINDOW].reshape(n, WINDOW, -1) for t in (x, y))


def fit(net, data, epochs, lr, *, extend=False, preserve=0):
    x, y = data
    net.gru.flatten_parameters()
    optimizer = torch.optim.AdamW(
        net.parameters(), lr=lr, weight_decay=0.0 if extend or preserve else 0.001
    )
    weights = x.new_tensor([2, 3, 4, 1, 3, 1, 1, 1, 1, 1, 1, 4, 5, 1, 1, 4])
    n_in, n_out = len(LEGACY_INPUTS), len(LEGACY_OUTPUTS)
    if extend:
        # Retain the trained controls on each sequence, including its warmup.
        # The same GRU with the additional inputs masked is the teacher.
        with torch.no_grad():
            frozen = []
            for block in x.split(512):
                masked = block.clone()
                masked[..., n_in:] = 0
                frozen.append(net(masked)[..., :n_out])
            y = torch.cat((torch.cat(frozen), y[..., n_out:]), dim=-1)
        weights[:n_out] *= 8
    warmup = torch.linspace(0.15, 1, WINDOW, device=x.device).view(1, -1, 1)
    for epoch in range(epochs):
        if epoch == int(epochs * 0.8):
            optimizer.param_groups[0]["lr"] *= 0.25
        for idx in torch.randperm(len(x), device=x.device).split(128):
            target = y[idx]
            error = net(x[idx]) - target
            # Manoeuvres and gearchanges are rare relative to cruising.
            loss = error.square() * warmup * weights
            # A cancelled attack lasts at most 12 frames and some cars never
            # attempt one. Keep the pooled detector on those cars.
            rare = target[..., 11:13].clamp(0, 1)
            response = (target[..., 13:15] - 0.5).abs()
            loss = (
                loss.mean()
                + 2.0 * (loss[..., 11:13] * rare).mean()
                + 15.0 * (loss[..., 11] * rare[..., 0]).mean()
                + 0.5 * (loss[..., 13:15] * response).mean()
            )
            if not extend:
                loss = loss + 0.5 * (error[..., 7:9].square() * target[..., 7:9]).mean()
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            if preserve:
                # Keep each original gate intact. New units see both halves
                # of the state and learn the error in the old predictions.
                for param in net.gru.parameters():
                    param.grad.view(3, HIDDEN, -1)[:, :preserve].zero_()
                net.head.weight.grad[:, :preserve].zero_()
                net.head.bias.grad.zero_()
            if extend:
                # Optimise only the 12 new input columns and 5 new outputs.
                net.gru.weight_ih_l0.grad[:, :n_in].zero_()
                net.head.weight.grad[:n_out].zero_()
                net.head.bias.grad[:n_out].zero_()
            nn.utils.clip_grad_norm_(net.parameters(), 1.0)
            optimizer.step()


@torch.no_grad()
def validate(net, data):
    x, y = data
    full = net(x)[:, WINDOW // 2 :]
    short = x[:, WINDOW // 2 :]
    reset = net(short.reshape(-1, 1, len(INPUTS))).reshape_as(full)
    truth = y[:, WINDOW // 2 :]
    return (
        torch.stack([((pred - truth) ** 2).mean((0, 1)) for pred in (reset, full)])
        .cpu()
        .numpy()
    )


@torch.no_grad()
def initialise(net, previous, index=None):
    """Copy each previously trained controller without mixing up grid slots."""

    def old(key):
        a = previous[key]
        return torch.tensor(
            a.mean(0) if index is None else a[index], device=net.head.weight.device
        )

    if index is None:
        net.gru.weight_ih_l0.zero_()
        net.head.weight.zero_()
        net.head.bias[-5:].copy_(net.head.bias.new_tensor([0, 0, 0.5, 0.5, 0.5]))
    net.gru.weight_ih_l0[:, : len(LEGACY_INPUTS)].copy_(old("wi"))
    for param, key in (
        (net.gru.weight_hh_l0, "wh"),
        (net.gru.bias_ih_l0, "bi"),
        (net.gru.bias_hh_l0, "bh"),
    ):
        param.copy_(old(key))
        param.requires_grad_(False)
    net.head.weight[: len(LEGACY_OUTPUTS)].copy_(old("out"))
    net.head.bias[: len(LEGACY_OUTPUTS)].copy_(old("bias"))


@torch.no_grad()
def widen(net, previous, i):
    """Embed all three 64-unit gates separately in a larger GRU."""
    size = previous["wh"].shape[-1]
    for key, param in zip(("wi", "wh", "bi", "bh"), net.gru.parameters(), strict=True):
        old = torch.as_tensor(previous[key][i].copy()).reshape(3, size, -1)
        block = param.view(3, HIDDEN, -1)[:, :size]
        block.zero_()
        block[:, :, : old.shape[-1]].copy_(old)
    net.head.weight.zero_()
    net.head.weight[:, :size].copy_(torch.from_numpy(previous["out"][i].copy()))
    net.head.bias.copy_(torch.from_numpy(previous["bias"][i].copy()))
    return size


def train(source, output, device, epochs, *, teacher=None, additional=(), blend=0.15):
    torch.manual_seed(198907)
    torch.set_num_threads(2)
    previous = None
    if teacher:
        path = teacher / "grid_memory.npz"
        previous = load_readout(load_base(path), path, teacher / "grid_reinforced.npz")
        if previous["wh"].shape[-1] != 64:
            raise ValueError("Transfer requires a 64-unit reference controller")
    widening = previous is not None and len(previous["mean"]) == len(INPUTS)
    if not 0 < blend <= 1:
        raise ValueError("Expected a correction blend in (0, 1]")
    sources = [source, *additional]
    batches = [[], []]
    count = 0
    sums = np.zeros(len(INPUTS))
    squares = np.zeros(len(INPUTS))
    for s, path in enumerate(sources):
        with np.load(path, allow_pickle=False) as data:
            if tuple(data["inputs"]) != INPUTS or len(data["lengths"]) != len(NUMBERS):
                raise ValueError("Unexpected practice data")
            inputs, actions, lengths = data["x"], data["y"], data["lengths"]
            labels = targets(inputs, actions)
            if previous is not None and not widening and "plans" in data:
                labels[..., : len(LEGACY_OUTPUTS)] = data["plans"]
        # Never put two races in a window. Hold out the entire last grid if
        # multiple recordings are provided, including the crowded start.
        if np.any(lengths > len(inputs)) or np.any(lengths < WINDOW + 12):
            raise ValueError("Insufficient complete practice sequences")
        split = (
            lengths * 2 // 3
            if len(sources) == 1
            else (lengths if s < len(sources) - 1 else lengths * 0)
        )
        for part, starts, stops in ((0, split * 0, split), (1, split, lengths)):
            if np.all(starts == stops):
                continue
            if np.any(stops - starts < WINDOW + 12):
                raise ValueError("Insufficient complete practice sequences")
            run = []
            for i, (a, b) in enumerate(zip(starts, stops, strict=True)):
                # Do not allow a forecast label to spill into the next split.
                x, y = sequences(inputs[:, i], labels[:, i], a, b)
                if part == 0:
                    count += x.shape[0] * WINDOW
                    sums += x.sum((0, 1), dtype=float)
                    squares += np.square(x).sum((0, 1), dtype=float)
                run.append(
                    (
                        torch.as_tensor(x, device=device),
                        torch.as_tensor(y, device=device),
                    )
                )
            batches[part].append(run)
    mean = sums / count
    scale = (
        1 / np.maximum(0.08, np.sqrt(np.maximum(0, squares / count - mean**2)))
    ).astype("f")
    mean = mean.astype("f")
    if previous:
        width = len(previous["mean"])
        mean[:width] = previous["mean"]
        scale[:width] = previous["scale"]
    centre = torch.tensor(mean, device=device)
    gain = torch.tensor(scale, device=device)

    def samples(runs, i):
        x, y = (torch.cat(a) for a in zip(*(run[i] for run in runs), strict=True))
        return ((x - centre) * gain).clamp(-4, 4), y

    practice, tests = (
        [samples(runs, i) for i in range(len(NUMBERS))] for runs in batches
    )
    print(
        f"{count:,} training decisions, {sum(len(x) * WINDOW for x, y in tests):,} held out",
        flush=True,
    )
    if not widening:
        base = Driver(64 if previous else HIDDEN).to(device)
        if previous:
            initialise(base, previous)
        fit(
            base,
            tuple(torch.cat(a) for a in zip(*practice, strict=True)),
            epochs,
            0.003,
            extend=bool(previous),
        )
        print(f"Trained common initialisation on {device}", flush=True)
    models, errors = [], []
    for i, examples in enumerate(practice):
        if widening:
            net = Driver().to(device)
            size = widen(net, previous, i)
            fit(net, examples, epochs, 0.002, preserve=size)
            with torch.no_grad():
                net.head.weight[:, size:].mul_(blend)
            print(f"Car {NUMBERS[i]:02d} trained on {device}", flush=True)
        else:
            net = copy.deepcopy(base)
            if previous:
                initialise(net, previous, i)
            fit(net, examples, 8, 0.00065, extend=bool(previous))
            with torch.no_grad():
                for j in (11, 12):
                    if not (examples[1][..., j] > 0.5).any():
                        net.head.weight[j].copy_(base.head.weight[j])
                        net.head.bias[j].copy_(base.head.bias[j])
        errors.append(validate(net, tests[i]))
        models.append([p.detach().cpu().numpy() for p in net.parameters()])
    rmse = np.sqrt(np.mean(errors, axis=0))
    print("Held-out RMSE with state reset every frame and with memory")
    for name, (reset, full) in zip(Intent._fields, rmse.T, strict=True):
        print(f"{name:12} {reset:.4f}  {full:.4f}")
    params = {
        key: np.stack(values)
        for key, values in zip(
            ("wi", "wh", "bi", "bh", "out", "bias"),
            zip(*models, strict=True),
            strict=True,
        )
    }
    if not all(np.isfinite(p).all() for p in params.values()):
        raise ValueError("Non-finite trained weights")
    output.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        output,
        inputs=INPUTS,
        outputs=Intent._fields,
        numbers=NUMBERS,
        window=WINDOW,
        mean=mean,
        scale=scale,
        **params,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--additional", nargs="*", type=Path, default=[])
    parser.add_argument(
        "--teacher",
        type=Path,
        help="Expand the 76-input schema or widen an 88-input, 64-unit GRU",
    )
    parser.add_argument("--output", type=Path, default=MODEL)
    parser.add_argument(
        "--device", default="cuda" if torch.cuda.is_available() else "cpu"
    )
    parser.add_argument("--epochs", type=int, default=32)
    parser.add_argument(
        "--blend", type=float, default=0.15, help="New units' output gain when widening"
    )
    args = parser.parse_args()
    train(
        args.source,
        args.output,
        args.device,
        args.epochs,
        teacher=args.teacher,
        additional=args.additional,
        blend=args.blend,
    )
