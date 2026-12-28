# DOWNFORCE development history

The [player guide](../README.md) describes the full project. The [design interview](../DOWNFORCE%20-%20Design%20Q%26A.md) records the original 66 choices. The [game design](../DOWNFORCE%20-%20Game%20Design.md) explains the intended campaign. See the [campaign roadmap](campaign-roadmap.md) for a decision-by-decision index of the implementation and checks.

## Which build do I have?

The version number alone can be ambiguous. The local Git history starts with the v0.10 manager. The numbered builds below come from the release readmes, reports and archives. The full development tree also contains work on the Adelaide exhibition that progressed alongside the manager.

The v0.14.28 and v0.14.29 source archives include the Adelaide 1995 circuit and the six-car game. The full tree also has `downforce/adelaide_gp.py`, the DF-89 drivers, grid crew and TV cameras. Run `python run.py --help` in your copy. If it lists `--adelaide-grid`, you have the spectator launch options. In the garage, look for keys **5–8** after selecting the original Adelaide circuit.

## Playable milestones

| Build | What changed |
| --- | --- |
| v0.1–0.2 | Drive a timed lap on a painted circuit, then race a neural rival head to head. |
| v0.3–0.4 | Manage two of six cars from the pit wall. Plan tyre and fuel stops for both drivers. |
| v0.5–0.7 | Rain, drying roads, damage and repairs made strategy depend on conditions. Practice and qualifying joined the race weekend. |
| v0.8–0.9 | Twelve rounds decide two titles. The career adds team founding, driver contracts, budgets and winter development from 1967 to 1999. |
| v0.10 | The first historical engineering choice arrives in 1968. Compare wings on the same car and adapt to the 1969 mounting rules. |
| v0.11–0.12 | The 3D view starts at Goldstone, then expands to the calendar, custom circuits and elevation at High Tor. |
| v0.13–0.14 | The renderer reaches complete race weekends, careers, solo driving, duels and car inspection. |
| v0.14.1–0.14.4 | Synthesised V12, road contact, suspension, drivetrain and airflow sounds. |
| v0.14.5–0.14.9 | Collisions, rain, pits, crowds and team radio join the sound simulation. |
| v0.14.10–0.14.14 | Eight engine layouts, turbo sound and boost physics lead into the historical engine, fuel and ground effect rules. |
| v0.14.15–0.14.20 | Adjustable suspension and alignment, tread temperatures and wear, tyre damage, pressures and a finite weekend allocation. |
| v0.14.21–0.14.24 | Rubber builds up on the line. Start time affects road temperature. Brake heat, bias, pressure and ducts become setup decisions. |
| v0.14.25–0.14.28 | Gear ratios, differential, clutch, launch procedure and engine cooling connect setup choices to reliability on track. |
| v0.14.29 | [Engine lubrication](../README.md#manage-engine-lubrication) adds oil grade, fill, feed and scavenge pumps, pressure warnings and workshop repairs. |
| v0.14.30–0.14.39 | Internal engine wear, suppliers, stock and dyno work join mixture, ignition, fuel delivery, electrical systems, hydraulics and steering. |
| v0.14.40–0.14.48 | Driver fitness, psychology, relationships and hierarchy influence how race engineers, pit crews, strategists and factory staff work. |
| v0.14.49–0.14.53 | Wind tunnels, research, manufacturing, materials and chassis flex connect the factory to the cars on track. |
| v0.15.0 | The [full GP1 campaign](gp1-campaign.md) adds the racing history, junior series, paddock, period pit wall, career files, retirement and future seasons. |

## How the original design plays today

| Design choice | Current behaviour |
| --- | --- |
| **1A, 31C, 33C, 60B, 61A** · Enter a team | In the campaign, six starting places can include guests, privateers, customer cars and one-off entries. Nominate two scoring cars before qualifying. Drivers drop their two worst scores. You can [drive in practice, tests and standalone races](standalone-driving.md). |
| **8A, 9C, 23B, 52C** · Teach a driver | The [shared network](driver-learning.md) learns from demonstrations. Practice on a new route tests changes in traffic and clear air. Each driver learns from the results of competitive driving. The [26-car grid](../README.md#how-the-adelaide-grid-drives) has separate per-driver networks, recurrent memory and offline reinforcement training. |
| **5C, 21C** · Develop the car | Quick Career follows the historical progression. In GP1, engineering briefs, rival discoveries, testing, protests and federation votes affect which ideas reach the grid and which stay legal. |
| **35C, 36C, 48C** · Build a history | Forty historical races build the world from 1947 to 1966. A junior series supplies prospects during the career. At the end of 1999 you can keep racing or retire and explore the archives. |
| **50C, 54A, 55C** · Watch, delegate and resume | ModernGL renders the live simulation alongside the software option. [Delegation](../downforce/delegation.py) runs qualifying and racing without drawing the weekend. [Checkpoints](../downforce/season_weekend.py) preserve an active championship or career round. GP1 also supports [timed-session saves](timed-checkpoints.md), interrupted delegated races, separate files and Ironman. |

## Where to check a change

| Question | Implementation and checks |
| --- | --- |
| Does a result change either title? | [Classification and standings](../downforce/championship.py) · [Scoring tests](../tests/test_championship.py) |
| Does a decision survive a save or the winter? | [Career](../downforce/career.py) · [Race snapshots](../downforce/race_save.py) · [Career tests](../tests/test_career.py) · [Save tests](../tests/test_race_save.py) |
| Do both renderers produce the same race? | [Original 3D plan](../DOWNFORCE%20-%203D%20Transition%20Plan.md) · [Race comparison](../tools/benchmark_3d.py) · [Weekend comparison](../tools/benchmark_weekend_3d.py) |
| Which data belongs to Adelaide? | [Circuit and terrain credits](../circuits/Adelaide_1995.md) · [1989 performance assumptions](1989-performance.md) · [Grid benchmark](../tools/benchmark_adelaide_grid.py) |
