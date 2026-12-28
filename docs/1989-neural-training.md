# Adelaide 1989 neural driver experiments

**Through Generation 130, the drivers learned to travel farther, but they still struggle to finish a lap.** In the latest 20 generations, mean distance on the fixed test rose 17.4%. No driver completed a lap with separate pedals. Car #8 completed one in each of two separate combined-pedal evaluations.

These experiments use a frozen copy of the [26-car Adelaide grid](../README.md#the-26-car-grid). The [playable game's controllers](../README.md#how-the-adelaide-grid-drives) remain unchanged by this training run.

## How the experiment evolved

Each car number keeps its own weights and 128-unit gated recurrent unit (GRU) memory. Moving a driver to a different starting slot leaves its network attached to its car. The direct-control experiment gave each network authority over throttle, braking, steering and gear requests. The existing steering rack, pedal response, gearbox and vehicle physics still determine how the car responds.

| Generations | Change |
| --- | --- |
| 1–10 | Tested direct control, rewarded new ground covered from each starting slot and added live neural telemetry to the films. |
| 11–25 | Began training recurrent weights alongside the control outputs. Retired cars stayed on the circuit and coasted to a stop. |
| 26–50 | Counted one penalty per wall incident. The whole car must clear the barrier by at least 0.5 m before another impact can cost points. |
| 51–110 | Disabled collisions between cars, including retired cars. Drivers could still see traffic through their sensors. |
| 111–130 | Added 36 inputs, masked traffic and compared two pedal designs. Car-to-car collisions stayed off. Walls, damage and retirements remained active. |

## What the drivers could sense

The Generation 110 networks grew from **88 to 124 inputs**. We preserved the existing weights and initialized the new connections with small random values. We zeroed 26 traffic channels before and after normalization and froze their weights, leaving **98 usable inputs**. Each driver made 30 decisions per second using observations delayed by 17–24 physics ticks, about 142–200 ms.

| New signals | Inputs |
| --- | ---: |
| Progress over 0.5, 1, 3 and 5 seconds | 4 |
| Time stationary, since meaningful progress and since wall contact | 3 |
| Pedal overlap and the car's response to acceleration and braking | 3 |
| Position around the lap, encoded as sine and cosine | 2 |
| Curvature and track width 180, 250 and 350 m ahead | 6 |
| Distance to barriers in nine directions across a 120° arc | 9 |
| Predicted lateral position and heading error after 0.5 and 1 second | 4 |
| Estimated stopping distance and clear braking distance straight ahead | 2 |
| Forward and lateral speed relative to the track, plus heading alignment | 3 |

## Training and results

We rescored Generation 110 with the new inputs and mask to establish a comparable baseline. Each generation tested the current networks and four variants on two practice grids (seeds `761987` and `761988`). Each driver kept the weights that earned its highest mean reward across the two grids. The fixed test (seed `89402`) played no part in selection.

Drivers earned one point per metre beyond their previous furthest position and 5,000 per completed lap. Reversing and retracing the same ground earned nothing extra. Each wall incident cost 10 points, a crash cost 50 and retirement cost 25. A crash that ended a run incurred both penalties.

Across 200 practice races and 5,200 driver starts, all 26 drivers improved at least once. They retained 199 network updates. The replay checks reproduced the recorded neural outputs exactly for all 21 fixed tests and 19 featured practice drives.

| Measure | Generation 110 | Generation 130 |
| --- | ---: | ---: |
| Mean best two-grid practice reward | 289.13 | 525.01 |
| Mean fixed-test distance | 327.9 m | 384.8 m |
| Median fixed-test distance | 335.7 m | 348.7 m |
| Longest fixed-test drive | 833.6 m | 833.2 m |
| Fixed-test crash retirements | 12 of 26 | 13 of 26 |

Seventeen drivers went farther on the fixed test. The longest drive barely changed. With no completed laps in the main run, we cannot establish a crash rate against the **0.5% per driver per lap** target. The comparison measures training progress under the new conditions. It cannot isolate the effect of the extra inputs from the traffic mask.

## Separate pedal comparison

At each checkpoint we tested the same frozen networks on the same three grids, giving 78 starts per design. The combined version subtracts the brake output from the throttle output before clipping, then smooths one signed command. Positive values apply throttle and negative values apply brakes. This prevents overlap. The comparison never affected training selection.

| Generation | Pedals | Mean distance | Median distance | Laps | Crashes |
| --- | --- | ---: | ---: | ---: | ---: |
| 110 | Separate | 339.9 m | 335.7 m | 0 | 38 |
| 110 | Combined | 428.7 m | 334.0 m | 1 | 39 |
| 130 | Separate | 518.5 m | 413.9 m | 0 | 40 |
| 130 | Combined | 500.7 m | 353.1 m | 1 | 40 |

**We kept separate pedals for training.** At Generation 130 they produced higher mean and median distances with the same crash count. Car #8 was a striking exception. On the fixed grid it covered 6,545.8 m with the combined pedal versus 689.0 m with separate pedals. It completed a lap in 4:30.7 before getting stranded on the next lap.

## Footage and checkpoints

The [offline player][player] includes one full drive per generation and links to both combined-pedal tests. Generation 125 qualified on the fixed test. The other 19 films show retained practice improvements against the previous network on the same grid. The [viewing guide][guide] lists each gain and when the driver passed the old mark.

All 22 films run continuously from the countdown through the featured driver's finish or retirement. Only the camera angle changes. The archived films use 2560 × 1440 at 30 fps, H.264 CRF 30 and stereo audio. Use the [1440p and higher recording preset](video-recording.md) for new exports.

The following links use the local DOWNFORCE archive on drive `K:`. To continue training, keep `Gen130/grid_memory.npz` and `Gen130/selection.json` together. Rescore the baseline if the sensor, pedal or collision settings change.

- [Generation results][results] · [Individual driver results][drivers] · [Paired pedal tests][pedals]
- [All films and reports][films] · [Frozen engine, training scripts and checkpoints][source]

[player]: <file:///K:/Archive/Downforce/output/Adelaide 1989/Neural grid/Direct neural - Generations 111-130 - No car collisions/Watch.html>
[guide]: <file:///K:/Archive/Downforce/output/Adelaide 1989/Neural grid/Direct neural - Generations 111-130 - No car collisions/Highlights.md>
[results]: <file:///K:/Archive/Downforce/output/Adelaide 1989/Neural grid/Direct neural - Generations 111-130 - No car collisions/Generations.csv>
[drivers]: <file:///K:/Archive/Downforce/output/Adelaide 1989/Neural grid/Direct neural - Generations 111-130 - No car collisions/Drivers.csv>
[pedals]: <file:///K:/Archive/Downforce/output/Adelaide 1989/Neural grid/Direct neural - Generations 111-130 - No car collisions/Pedal test.csv>
[films]: <file:///K:/Archive/Downforce/output/Adelaide 1989/Neural grid/Direct neural - Generations 111-130 - No car collisions/Adelaide 1989 - Cinematic highlights 111-130.zip>
[source]: <file:///K:/Archive/Downforce/output/Adelaide 1989/Neural grid/Direct neural - Generations 111-130 - No car collisions/Working files - Neural races 111-130.zip>
