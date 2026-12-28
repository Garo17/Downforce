"""Drive all twelve GP1 rounds and resume each one from the last classification.

python tools/benchmark_season.py --seed 1967 --laps 3 --weather random
"""

import argparse
import os
import sys
from itertools import pairwise
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ["OPENBLAS_NUM_THREADS"] = "1"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce.championship import CALENDAR, Season
from downforce.grand_prix import DISTANCES, FIELD, POINTS, TEAMS, GrandPrix
from downforce.practice import Practice
from downforce.timed_runs import TimedRun
from downforce.track import Track
from downforce.weather import MODES, make_forecast
from tools.benchmark_weekend import classification, timed_session, timesheet


def verify_tables(season, results):
    drivers = season.standings()
    teams = season.standings(True)
    for row in drivers:
        scores = [points[row.index] for points in results]
        if row.scores != scores or row.gross != sum(scores):
            raise RuntimeError("Driver results do not match race points.")
        if row.points != sum(sorted(scores, reverse=True)[:10]) or len(row.dropped) != max(
            0, len(scores) - 10
        ):
            raise RuntimeError("Driver discarded scores differ from the best ten.")
        if row.gross - sum(scores[k] for k in row.dropped) != row.points:
            raise RuntimeError("Wrong dropped scores shown.")
    for team in teams:
        scores = [points[2 * team.index] + points[2 * team.index + 1] for points in results]
        if team.dropped or team.scores != scores or team.points != sum(scores):
            raise RuntimeError("A constructor lost points from a nominated car.")
    for table in (drivers, teams):
        if any(a.points < b.points for a, b in pairwise(table)):
            raise RuntimeError("Incorrect championship order.")
        if sum(row.wins for row in table) != len(results):
            raise RuntimeError("Incorrect win count.")


def report_table(season, teams=False):
    names = TEAMS if teams else [driver.name for driver in FIELD]
    rounds = "".join(f"{r:>4}" for r in range(1, len(CALENDAR) + 1))
    yield (
        "CONSTRUCTORS   /   Both cars, every round"
        if teams
        else "DRIVERS   /   Best ten scores, discards in brackets"
    )
    yield f"Pos Name                Win Pod  PP  FL OUT   {rounds}   Gross   Net"
    for place, row in enumerate(season.standings(teams), 1):
        values = [
            f"({points})" if k in row.dropped else str(points) for k, points in enumerate(row.scores)
        ]
        scores = "".join(f"{v:>4}" for v in values)
        yield (
            f"{place:>3} {names[row.index]:<19}{row.wins:>4}{row.podiums:>4}{row.poles:>4}"
            f"{row.fastest:>4}{row.retirements:>4}   {scores}   {row.gross:>5} {row.points:>5}"
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=1967)
    parser.add_argument("--laps", type=int, choices=DISTANCES, default=3)
    parser.add_argument("--weather", choices=MODES, default="random")
    parser.add_argument("--output", type=Path, default=ROOT / "output" / "qa" / "season")
    args = parser.parse_args()
    season = Season(args.seed, args.laps, args.weather)
    args.output.mkdir(parents=True, exist_ok=True)
    report = args.output / f"{args.seed}.txt"
    results = []
    lines = [
        f"DOWNFORCE v0.8   /   GP1 1967   /   Seed {args.seed}",
        f"{len(CALENDAR)} rounds, {args.laps} laps per race, {args.weather} weather, normal damage.",
        "Dry qualifying, three flying laps after an out lap. No practice credits.",
        "Both Wren cars run on Normal pace with the suggested plans. All times in seconds.",
    ]
    for number, stem in enumerate(CALENDAR, 1):
        seed = season.round_seed()
        print(f"Round {number:02}   {stem}   seed {seed}", flush=True)
        practice = Practice(Track(ROOT / "circuits" / (stem + ".png")))
        practice.run()
        if practice.error:
            raise RuntimeError(practice.error)
        errors = []
        q = TimedRun(practice, seed, qualifying=True)
        timed_session(q, errors)
        if errors:
            raise RuntimeError(" | ".join(errors))
        forecast = make_forecast(season.weather, seed, season.laps, practice)
        gp = GrandPrix(practice, season.laps, seed, weather=forecast, order=q.order)
        if gp.race.order != q.order:
            raise RuntimeError("Qualifying order lost before the race.")
        while not gp.race.done:
            gp.step()
        if gp.race.winner is None:
            raise RuntimeError("No finisher in the Grand Prix.")
        finishers = sorted(
            (i for i in gp.race.order if gp.race.finish[i] is not None),
            key=lambda i: (-gp.race.timers[i].laps, gp.race.finish[i], i),
        )
        points = [POINTS[finishers.index(i)] if i in finishers else 0 for i in range(len(FIELD))]
        previous = season.standings()
        result = season.record(gp, q)
        if list(result.points) != points or result.pole != q.order[0] or result.winner != finishers[0]:
            raise RuntimeError("Incorrect race record.")
        results.append(points)
        path = args.output / f"round-{number:02}.json"
        season.save(path)
        season = Season.load(path)
        if (
            season.recovered
            or season.records[-1] != result
            or previous != season.standings(through=number - 1)
        ):
            raise RuntimeError("Race results changed on reload.")
        verify_tables(season, results)
        driver, team = season.standings()[0], season.standings(True)[0]
        leaders = f"Leaders   {FIELD[driver.index].name} {driver.points} pts   /   {TEAMS[team.index]} {team.points} pts"
        print(f"Winner {FIELD[result.winner].name}   {leaders}", flush=True)
        lines.extend(
            [
                "",
                f"ROUND {number:02}   /   {stem.replace('_', ' ').upper()}   /   {result.weather}   /   Seed {seed}",
                "QUALIFYING",
                *timesheet(q),
                "GRAND PRIX",
                *classification(gp),
                leaders,
            ]
        )
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if not season.complete:
        raise RuntimeError("Season still open after twelve rounds.")
    summary = [
        "",
        *report_table(season),
        "",
        *report_table(season, True),
        "",
        "PASS | Twelve qualifying sessions, races, save reloads and both standings verified.",
    ]
    report.write_text("\n".join(lines + summary) + "\n", encoding="utf-8")
    print("\n".join(summary), flush=True)
    print(f"Report saved to {report}")


if __name__ == "__main__":
    main()
