# Grand Prix One campaign roadmap

The [campaign design](../DOWNFORCE%20-%20Game%20Design.md) and [confirmed choices](../DOWNFORCE%20-%20Design%20Q%26A.md) define the scope. Each row keeps its original interview number. The choices in the interview take precedence over its suggested alternatives.

**v0.15.0** covers all 66 decisions. [Start a campaign](gp1-campaign.md) or [run the checks](../README.md#run-checks). The evidence column refers to game files under `downforce/` and test modules under `tests/` unless a directory is specified.

Each verified row has an implemented game path and a supporting check. Three independent careers each ran 40 historical heats. Team Eclipse finished 1967–1971 on three-lap distance. Terra Works finished 1967–1969 on one-lap distance in Ironman. Harbour ran a 50-lap Grand Prix at High Tor under its own scoring and fuel rules. Together these saves cover 97 championship rounds and 25 junior heats. Tests through 1999 and into the future use recorded classifications for the longer chronology. A continuous 33-season physics run remains untested.

| Choice | Area | Status | Evidence |
| --- | --- | --- | --- |
| 1A | Team principal | Verified | `docs/standalone-driving.md`, `tests/test_standalone_drive*`, `weekend.py` and `pit_wall.py` |
| 2A | Team founder | Verified | `CareerBook`, `career.py`, `tests/test_campaign.py` |
| 3B | Generated grid | Verified | `paddock/series.py` and `market.py`, multiple seeded campaigns |
| 4B | Design authority | Verified | `test_campaign_briefs` checks matched laps, winter handover and the office build sheets against the actual GP1 grid. Tested transferring the single aerofoil between cars and fitting the damper kit. |
| 5C | Invention | Verified | `paddock/innovation.py` ranks proposals with the designer’s intelligence, creativity, experience, works budget and rivals’ discoveries. `test_campaign_innovation` checks rival firsts, bench results and fitted Grand Prix hardware. |
| 6B | Regulations | Verified | `paddock/federation.py`, `paddock/tribunal.py` and `tests/test_campaign_federation.py` cover agenda, voting, lobbying, protests, incidents and enforcement. |
| 7A | Custom tracks | Verified | `tests/test_first_playable.py` drops a three-colour loop into the editor, selects the line and direction and drives the traced route. |
| 8A | Neural drivers | Verified | `neural.py` produces steering and pedal demands. `pack.py` compares the network’s response with the current lane blocked or open. `test_neural` and `test_driver_learning` check braking, evasive steering and a pass without contact. |
| 9C | Track learning | Verified | `practice.py` and `route_learning.py` train before releasing the field. On a freshly painted 519 m circuit, `tools/benchmark_driver_learning.py` recorded three clean laps and recovery from a wall. |
| 10A | Race presentation | Verified | `tests/test_period_timing.py` follows both cars, switches back to the live map, checks 1× through 16× and tests manual pause and an alert at 16×. |
| 11A | Tyre wear | Verified | `test_stint`, `test_tread_physics` and `test_campaign_wheels` check pressure, slipping, heat, pace and wheel contact. Ran the two 50-lap plans at Goldstone and High Tor with the drivers swapping strategies. |
| 12C | Period danger | Verified | `paddock/control.py`, `paddock/safety.py` and `tests/test_campaign_safety.py` cover injuries, substitutes, recovery and permanent outcomes. |
| 13C | Hidden ability | Verified | `test_campaign_profiles` checks that roster entries use filed results and lap times. Wages follow public achievements. Interviews and debriefs follow the driver across moves and relief appearances. |
| 14C | Personalities | Verified | Driver-specific ambitions, fears, trust, friendships, grudges and confidence survive transfers and racing absences. Inspected all three Personnel pages and tested race/save continuity. |
| 15B | Team orders | Verified | `profiles.order_bias` and `relationships.willing` use temperament, trust and title stakes. `test_campaign_profiles` and `test_relationships.TeamPanel` cover refusals and broken promises. |
| 16C | Ownership and finance | Verified | `paddock/treasury.py`, `tests/test_commercial.py` check acquisition, debt, rescue and hostile takeover. |
| 17C | Sponsor influence | Verified | `paddock/sponsors.py` and `tests/test_commercial.py` cover signing, bonuses, exclusive trades and breach. |
| 18C | Engines | Verified | `paddock/motors.py`, `tests/test_commercial.py` cover four types of power-unit agreement. |
| 19B | Factory management | Verified | `test_campaign_factory` runs the office, departments, staff, timed manufacturing and winter handover. Research, tunnel and wing trials all used the selected local track with its revised layout. |
| 20C | Industrial espionage | Verified | The Intelligence desk offers six transfer routes. Tested real recruitment, rival copies, blueprint investigations, fines and championship exclusions in `test_campaign_innovation` and `test_campaign_federation`. |
| 21C | Alternate history | Verified | A seed with no wing pioneer stayed wingless through 1969. Other entrants led in 1968. Weak designs are shelved, successful ones spread, a ban removes the part from works and customer cars, and safety has an independent floor. |
| 22C | Vehicle physics | Verified | `test_campaign_kerbs` measures the change in right-front load, `test_campaign_wheels` resumes six moving platforms, `test_suspension_physics` and `test_campaign_briefs` cover ride height, wheel forces and aero balance. |
| 23B | Individual driving styles | Verified | `driver_learning.py` updates per-driver weights from the shared network. `test_driver_learning` checks how passing changes a later choice, and `test_timed_checkpoint` verifies a saved driver resumes with the same experience. |
| 24C | Fuel and engine management | Verified | `tests/test_stint.py`, `test_era_fuel`, `test_campaign_wheels` and `test_fuel_race` check acceleration, stopping, fuel maps, load, idle consumption and the period tank rules. |
| 25C | Mechanical failures | Verified | `incidents.py`, `damage.py`, `tests/test_incident_damage.py` |
| 26C | Collision damage | Verified | `damage3d.py`, `incidents.py`, `tests/test_incident_damage.py` |
| 27C | Race control | Verified | `paddock/officials.py`, `tests/test_campaign_safety.py` and `tests/test_campaign_venues.py` check stoppages, decisions, boycotts and recovery. |
| 28C | Wet weather | Verified | `test_weather` and `test_campaign_wheels` check a moving shower, drainage, aquaplaning and tyre tracks. All six cars finished the 50-lap shower run on slicks after running wets. `test_intelligence` checks predicted conditions at pit exit. |
| 29C | Circuit development | Verified | `paddock/venues.py`, `venue_course.py`, `tests/test_campaign_venues.py` cover hosting, facilities, runoff and revised racing lines. |
| 30C | Pit wall | Verified | `period_timing.py`, `period_timing_board.py`, `docs/period-timing.md` |
| 31C | Championship scoring | Verified | `paddock/entries.py`, championship tables and `tests/test_campaign.py` |
| 32A | Qualifying | Verified | `tests/test_timed_runs.py` checks the out-lap, each of three flying laps, invalidated attempts, countback and full-precision ranking. All twelve GP1 rounds produced a qualifying report. |
| 33C | Entries | Verified | `test_campaign_entries` follows selected starts, chassis and engine sales, local qualifiers, guests and a takeover. The 1967 season run included factory, independent and customer cars. |
| 34C | Team origins | Verified | `paddock/founding.py`, `tests/test_commercial.py` cover three charters and local advantages. |
| 35C | Racing history | Verified | `paddock/series.py` preserves 20 seasons of entries and results. `test_campaign_clubs` follows a closed team, engineering rivalries, manufacturers and the first 1967 research targets. |
| 36C | Feeder series | Verified | Junior teams race three heats with their own contracts, staff and cash. `test_campaign_clubs` sponsors a club and signs its champion with the original licence, learning and race history. |
| 37B | Setting | Verified | `data/campaign.json`, founding charter and club geography |
| 38B | Modding | Verified | The charter reads the pack in `docs/modding.md`, validates settings and freezes a copy for each save. `test_campaign_modding` drives a changed roster, circuit, colours, rules, engine and components into a live session. |
| 39C | Visual identity | Verified | `paddock/headquarters.py`, departmental desks and `test_campaign_headquarters` cover paper plans, CRT terminals and CAD. Reviewed the office and archived documents in different periods. |
| 40C | Governing body | Verified | `paddock/congress.py`, `paddock/federation.py` and `tests/test_campaign_venues.py` check UBV clubs, alliances and hosting bids. |
| 41B | Regulation votes | Verified | `tests/test_campaign_federation.py` counts the registered teams including a customer entrant. |
| 42C | Technical disputes | Verified | `paddock/tribunal.py`, `tests/test_campaign_federation.py` check provisional entries, exclusions, appeals and restoration. |
| 43C | Driver contracts | Verified | Personnel negotiates agents’ terms and tests rival offers, equipment priority, substitute starts, laps, audited claims, mediation and performance pay in `test_campaign_contracts` and `test_campaign_briefs`. |
| 44C | Media | Verified | `paddock/press.py`, `tests/test_campaign_press.py` cover sources, bias, responses, corrections, morale and sponsors. |
| 45C | Commentary | Verified | `commentary.py`, `tests/test_campaign_press.py` and `tests/test_commentary.py` cover booth changes, context and rivalries. |
| 46C | Archives | Verified | `test_campaign_archive` and `test_campaign_clubs` trace a winning chassis, individual finish photographs, people and dissolved constructors. Agreements retain their terms, fees and agent through renegotiation, transfers and changes of season. |
| 47C | Career goals | Verified | `paddock/legacy.py`, the Retrospective and `test_campaign_retrospective` cover selectable ambitions, revised results, financial outcomes, inventions, safety and permanent retirement. |
| 48C | Beyond 1999 | Verified | Continued four seeded careers through 2006 using recorded-result fixtures. `test_campaign_retrospective` checks the 1999 decision, the 2000 entrant, future inventions and a federation vote. |
| 49B | Game software | Verified | `run.py` and `downforce/app.py` run the Python game with pygame-ce. `test_first_playable` drives the desktop application. |
| 50C | Rendering | Verified | `scene3d.py` and `renderer3d.py` draw live overhead models, steering, suspension and loose parts. `test_scene3d`, `test_damage3d` and `tools/benchmark_campaign.py` cover geometry, damage and the overhead OpenGL replay. |
| 51B | Platforms | Verified | `tests/test_first_playable.py` passed in the Windows build environment and under Debian 13 x86-64 in QEMU. The initial Linux run passed 36 checks. Two overhead frames rendered using Mesa llvmpipe and EGL. The Windows OpenGL replay ran on an RTX 5060 Ti. A physical Linux GPU remains untested. |
| 52C | Training method | Verified | `tools/train_rival.py` imitates a conventional demonstrator. Competitive rollouts and each driver’s value estimates use progress, passing and collision rewards. `test_driver_learning` checks how a clean pass or contact changes later decisions. |
| 53B | Training hardware | Verified | `tools/driver_training.py` trains on a player circuit with CPU fallback. `docs/driver-learning.md` records a CUDA run on an RTX 5060 Ti, with cold startup and warm timings reported separately. |
| 54A | Simulation fidelity | Verified | `tools/benchmark_campaign.py` matched 15,549 ticks, 88,942 controller commands, 27 checkpoints and the classification with drawing off, software and overhead OpenGL. Three seeded histories, 97 championship races and 25 junior heats ran their actual controllers. |
| 55C | Career saves | Verified | `test_campaign_storage`, `test_campaign_handover`, `test_timed_checkpoint` and `test_period_timing` restore live sessions, delegated rounds, historical heats, pit signals and learning. Checked separate copies and Ironman crash recovery. |
| 56B | Circuit data | Verified | `test_track.PaintedCircuit` checks the one-image defaults, all optional layers and wrong sizes. `test_first_playable` drives the default surface. |
| 57A | First playable build | Verified | `test_first_playable` runs the editor and the timed solo session through `App`, hits a barrier, finishes and improves the saved time without resetting. |
| 58B | Series name | Verified | The charter, office, pit wall and records use Grand Prix One (GP1). |
| 59C | UBV geography | Verified | `paddock/ruleset.py`, `tests/test_commercial.py`, `tests/test_campaign_federation.py` and `paddock/series.py` exercise the effects of country, bloc and industry. |
| 60B | Dropped scores | Verified | `championship.py`, `paddock/entries.py`, `tests/test_championship.py` |
| 61A | Nominations | Verified | `tests/test_campaign.py` covers guest wins, locked and corrupt nominations |
| 62B | First test car | Verified | `test_first_playable` checks a wingless rear-biased 600 kg car and 440 hp, 3.0-litre V12. |
| 63C | Keyboard driving | Verified | `test_first_playable` uses digital throttle and brake, progressive steering, Q/E, reverse, WASD and arrows. |
| 64A | Circuit scale | Verified | The editor maps a 480 × 320 PNG to 240 × 160 metres and the start spans a 10 m road. Tested in `test_first_playable`. |
| 65C | Camera | Verified | `test_first_playable` switches between north-up, car-up and full map on a timed lap, checking trajectory and clock continuity. |
| 66A | Lap validity | Verified | `test_first_playable` records a lap after runoff and wall contact, rejects a missed gate and backwards crossing and then files a faster valid time. |

## On-track comparisons

These checks use fixed starting conditions so another run can be compared with them. Traffic and changes in strategy affect the finishing times.

### Hold the race constant

The Goldstone benchmark starts from one saved six-car grid. The race began wet and eased near lap three. The run with drawing disabled, the software map and the overhead OpenGL view produced the same 15,549 physics ticks, 88,942 individual driver commands, 27 checked states and final classification. The renderer received a frame every 30 ticks, with physics running at 120 Hz. The replay measures simulation speed, including the cost of drawing the requested frames. It does not measure a player's display frame rate.

### Change one part

In 1967, Team Eclipse compared the aerofoil and damper kit with Gino Arlen at equal fuel, tyre compound and temperature. Each design team received £8k for its test article. A negative change means the driver completed the lap sooner.

| Circuit | Control lap | Aerofoil | Dampers |
| --- | --- | --- | --- |
| Goldstone | 34.344 s | −0.125 s | −0.123 s |
| Mozarelli | 42.842 s | −0.049 s | −0.141 s |

On these runs the dampers gave up just 0.002 s to the wing at Goldstone and beat it by 0.092 s at Mozarelli. The wing also added 363 N of drag at 200 km/h. The dampers are a reasonable first purchase for this pair of circuits. Replaying 1968 Goldstone from the same winter produced qualifying times of 32.389 s on the dampers, 32.390 s on the wing and 32.500 s on the standard car. The gap between the two prototypes at Goldstone is small enough to justify another test.

### Price a second pit stop

On dry Goldstone tarmac both drivers tried **25 + 25** on hards and **20 + 20 + 10** on softs, softs and supersofts. The extra service cost about 16 seconds. Car 07 gained 14.235 s overall on the softer tyres. Car 08 gained 10.966 s. At High Tor, car 08 gained 30.243 s. Car 07 completed different distances in the two High Tor races, so its elapsed times cannot be compared directly.

In a separate 50-lap Goldstone race with showers, all six cars used wets and finished back on slicks. Car 07 went in for a clutch repair. The race took 242,272 physics ticks. See the [player guide](gp1-campaign.md) for the controls and [developer checks](../README.md#run-checks) for repeatable runs.
