# DOWNFORCE roadmap after v0.15.0

**Draft for review.** Version numbers describe release order. Priorities, thresholds, and platform scope are proposals. Set dates after the v0.15.x baseline establishes the cost of the long runs and the target hardware.

DOWNFORCE's main game is the Grand Prix One constructor career. A player should be able to found a team, understand how a decision changes the next race, and trust the record over a full career. Adelaide is the standalone driving and spectator showcase. Its 26-car grid also gives the project a demanding test of AI, graphics, audio, and race control. Painted circuits and data packs let players build on both the driving and management systems.

## Starting point

- **GP1.** v0.15.0 documents implementation and checks for all 66 original design decisions. Several careers ran the 40 historical heats, and 97 championship rounds and 25 junior heats ran with live physics across the documented saves. Later chronology uses recorded classifications. A continuous 1967–1999 physics career remains to be demonstrated. [GP1 campaign roadmap](campaign-roadmap.md)
- **Saving and portability.** Open Slots, Ironman recovery, active race saves, and timed-session restores already exist. Timed sessions replay inputs and depend on the original physical circuit and a compatible simulation. Windows OpenGL and Linux software OpenGL have documented checks. A physical Linux GPU remains unverified in the campaign evidence. [Timed checkpoints](timed-checkpoints.md) · [Campaign verification](campaign-roadmap.md)
- **Adelaide and creator tools.** Adelaide has V10 and DF-89 demonstrations, a two-car sprint, and a 26-car exhibition that pairs 1989-inspired cars with a reconstructed 1995 layout. The direct-control neural experiments are separate from the playable controllers. GP1 already accepts campaign data packs, painted tracks, and JSON circuits. The historical circuit collection supplies reference material and candidate layouts. [Adelaide modes](../README.md#adelaide-race-modes) · [Circuit reconstruction](../circuits/Adelaide_1995.md) · [Neural experiments](1989-neural-training.md) · [Modding](modding.md) · [Circuit references](f1-circuits/README.md)

## Priorities

| Priority | Work | Decision rule |
| --- | --- | --- |
| **P0 · Release blockers** | Save integrity, correct classification and scoring, campaign progression, launch and fallback on supported configurations, and usable release packages. | Fix a reproducible blocker before shipping the affected release. |
| **P1 · Core improvements** | First-season onboarding, engineering and strategy feedback, driving and AI quality, race replays, frame pacing, and supported creator workflows. | Ship when the milestone's player flow and verification checks pass. |
| **P2 · Expansion** | New venue variants, additional presentation features, and experimental driver policies. | Schedule independently when there is a defined player outcome, verified assets, and room in the performance budget. |

## Release sequence

| Release | Player outcome | Depends on |
| --- | --- | --- |
| **v0.15.x · Stabilization** | Existing careers and modes reopen reliably, with a tested recovery path and a known performance baseline. | Representative v0.15.0 save fixtures and a clean package build. |
| **v0.16 · Foundations of a team** | A new player takes a constructor from charter to its first winter handover and understands the trade-offs along the way. | Save and race-result checks from v0.15.x. |
| **v0.17 · Race quality** | Races behave consistently across views and delegation. Players can save, rewatch, and change cameras in completed races. Setups, weather, era rules, and pit orders have legible consequences. | Pinned scenarios and reference hardware from v0.15.x. |
| **v0.18 · Adelaide and creator tools** | A reliable full-grid showcase and an end-to-end path from a reference or a painted track to a playable venue or pack. | Race-quality and performance gates from v0.17. |
| **v0.19 · Release candidate** | A qualified desktop package and a complete live-physics career from prehistory through retirement or continuation. | The scope shipped through v0.18 and a feature freeze for the candidate. |
| **v1.0 · Public release** | Players can install, learn, play, upgrade, and recover the supported game using the shipped package and guides. | A passing v0.19 candidate and clean smoke tests on the final artifacts. |

## v0.15.x · Stabilization

**Scope.** Freeze a representative v0.15.0 save corpus and record current behavior before changing formats or simulation logic. Fix recurring launch, save, and classification failures. Establish reference scenarios and hardware for the next milestones.

**Acceptance criteria**

- Open and save a copy of each fixture through the normal game entry points. Cover a winter office, an interrupted historical heat, active practice, active qualifying, a live race during pit service, and an interrupted delegated round. Include Open Slots and Ironman. Verify the original fixture is recoverable and the resumed tick, running order, tyre allocation, pending orders, and ledger agree where applicable.
- Simulate a truncated primary save and a missing or changed custom circuit or policy. A valid recovery file reopens at its documented recovery point. An incompatible restore identifies the dependency and leaves the save recoverable. Interrupt a write and verify that a restart opens either the previous complete state or the new complete state.
- Pass the unit suite, the main application smoke, the GP1 charter smoke, and a fixed wet GP1 race parity check. The packaged Windows and Linux builds launch with fresh data directories and run the documented smoke scenarios. Record real GPU coverage separately from software OpenGL and the game's software renderer.
- Record reference hardware, minimum window size, OS and drivers, build and asset versions, settings, and scenario seeds. Measure median and 95th-percentile frame time, simulated seconds per wall-clock second, and peak process memory for a wet six-car GP1 race and an active 26-car Adelaide run. Time career founding, a late qualifying restore, and Adelaide loading with cold and warm caches. Distinguish active racing from menus and grid walk.

## v0.16 · Foundations of a team

**Scope.** Connect the charter, personnel, finances, engineering, entries, and pit wall into a first-season flow. Explain when the player has to decide, what the decision costs, and where its result will show up. Carry those explanations into the first winter.

**Acceptance criteria**

- At least four of five players new to GP1 use in-game guidance to sign two drivers, nominate two scoring cars, qualify, issue a pit order, and find the race result and its effect on the ledger. Use the same short-distance beginner setup and record where each player needs help. Verify the full path with keyboard alone and with labelled mouse controls at the minimum supported window size.
- Starting from a fresh charter, complete the 40-heat history, run the first weekend, delegate the remaining rounds, and open the 1968 office. Resume at least one interrupted live session and one delegated round during the run. Reconcile both titles, the season ledger, contracts, and opening stock against the prior season's results and commitments.
- Reproduce a same-driver aerofoil versus damper trial at Goldstone and Mozarelli with matched fuel, tyres, and starting conditions. The player can find the lap delta, trade-offs, cost, delivery date, and equipment commitment before choosing a part. A completed legal part appears on the selected 1968 car's build sheet and race entry.
- The result sheet accounts for a guest win, constructor nominations, driver dropped scores, and a protest revision in fixed cases. The standings and archive display the same published result after reopening the career.

## v0.17 · Race quality

**Scope.** Calibrate the existing physics and driving systems where they change player decisions. Cover wet and dry transitions, traffic, qualifying, reliability, era rules, and pit service. Improve frame pacing and sound during live racing. Add player-facing replays for completed six-car standalone Grands Prix and GP1 career races managed live from the pit wall.

**Acceptance criteria**

- Reproduce a dry sprint and a wet six-car weekend from fixed inputs. With the same build and machine, headless, software, and 3D runs agree on checked ticks, decision and order logs, timing gates, incidents, pit events, and classification. Add an interrupted/resumed run and a delegated run to the comparison, using equivalent starting state and orders. The simulation retains its 120 Hz step.
- Run a 50-lap GP1 fixture with changing weather, a tyre crossover, and a service repair. Reconcile tyre sets, service duration, pit loss, penalties, and classification with the event log. In a separate scripted case confirm a missed gate or reverse crossing cannot produce a valid timed lap.
- Test the 1968–69 wing rule change, the 1982–83 floor change, and the 1988–89 turbo change through the GP1 entry and race paths. Illegal hardware is rejected or replaced according to the applicable rule. Verify legal entry, setup, fuel, and scoring after save and resume. Publish the controlled comparisons and document any intentional calibration changes.
- Freeze at least three GP1 circuit cases, including an unseen painted route and both dry and wet traffic. Compare the candidate driver policy with v0.15.0 under paired seeds. Valid-lap completion is at least the baseline in each case and pooled contact and crash-retirement rates stay at or below baseline. Report counts and denominators by circuit, along with any changed controller inputs.
- On each v0.15.x reference GPU, target a 95th-percentile presented frame time of **18 ms for GP1** and **35 ms for Adelaide** against 60 and 30 fps targets respectively. Use Standard at a 1280 × 768 canvas in a 60-second active-race capture with audio. Log CPU/GPU frame time separately and check that the race clock stays within 1% of wall time at 1×, excluding pauses. Check GP1 software fallback against the same race-clock target. Use the existing graphics benchmark for diagnosis and an in-app capture for the presented-frame gate. In a ten-minute live audio check that includes rain, a pit stop, and a camera change, record zero buffer underruns and no clipped output.

### Player-facing race replays

- **Save and reopen.** From the results screen, save a named replay of the whole race, from lights out through final classification. Save a dry standalone race and a wet GP1 race that was saved and resumed during pit service. After restarting the game, find both replays by race name, circuit, and date, then open each from the replay list. Check that the resumed race covers both sides of the interruption and that an interrupted replay save leaves previously saved replays readable.
- **Playback controls.** Play, pause, restart, select 0.5×, 1×, or 2× speed, scrub the timeline in both directions, and jump to a lap from the replay controls. Check that the clock holds while paused, advances at the selected rate, and stops at the finish. Seek across the GP1 pit stop, a lap crossing, and the finish in both directions. The order, lap counts, pit status, and final classification at each checked point match the recorded race.
- **Cameras and car selection.** In 3D, switch between overhead, chase, cockpit, and trackside views during playback and while paused. Follow any of the six cars in chase and cockpit. Verify that switching views or cars preserves the timeline position, playback rate, and pause state. Open the same replay in the software overhead view and verify that car selection and timing match the 3D playback.
- **Career integrity.** Open, scrub, and exit the GP1 replay. Verify that race results, standings, and the career save match their state before playback.

#### Implementation order

**Build a three-lap dry Goldstone replay first.** Save a standalone Grand Prix from its results screen and reopen it after restarting the game. Use the software overhead view, 1× play and pause, and a seek control. Compare the start, a lap crossing, and the finish against the recorded race. Tasks 1–3 check that a saved recording can reproduce the race at any point. Tackle GP1 save and resume next to verify that a recording stays complete across a mid-race save and reload. Then add the full control set and 3D cameras.

1. **Capture a race at the simulation boundary.** Start the recording at lights out. Sample six-car positions, orientations, speeds, and display state after completed physics ticks, regardless of display frame rate. Timestamp discrete events such as lap crossings, order changes, pit phases, incidents, flags, retirements, and the final classification at the tick where they take effect. Store a monotonic replay timeline and the displayed race clock so pauses or suspensions are represented correctly. Start with a 30 Hz sample cadence for continuous motion and measure the effect on file size and playback quality. Verify that enabling capture preserves the original result and event log. [Race tick](../downforce/grand_prix.py) · [Live race loop](../downforce/pit_wall.py)
2. **Write and reopen a named replay.** Define a versioned file with race metadata, stable car identities, circuit and asset identifiers, samples, events, and the result. Use a seek index and keep replay files in the game data directory. Add **Save Replay** at results and a **Replays** list. Commit completed files only after a successful write. Test reopening after restart, an interrupted write, and readable errors for corrupt files, unsupported versions, or missing circuit assets. [Results screen](../downforce/gp_sheets.py) · [Application routing](../downforce/app.py)
3. **Play the file in software overhead.** Give playback its own clock and read-only view of recorded state. Wire 1× play and pause and forward and backward seeking through the normal game UI. Interpolate continuous movement between samples and apply discrete events at their recorded tick. Seek directly to the requested position using the index. At a fixed timestamp, compare the car positions, running order, lap count, and flags reached by continuous playback and by seeking from either direction. [Software camera](../downforce/scenery.py) · [Live overview](../downforce/pit_wall.py)
4. **Carry recording across GP1 save and resume.** Commit the recording through the checkpoint tick and store its identity and committed boundary with the live career checkpoint. Resume from that boundary and handle a recording tail left by an interrupted write. Verify one continuous timeline with no missing or duplicate samples or events across a wet pit-service checkpoint. Older GP1 checkpoints still load. If a checkpoint predates replay capture or its recording is missing, explain why a full replay is unavailable for that round. Keep replay playback outside career sign-off and verify that opening and exiting it leaves the career file and standings intact. [Weekend checkpoint and restore](../downforce/season_weekend.py) · [Live race snapshots](../downforce/race_save.py)
5. **Finish the playback controls.** Add restart, 0.5× and 2× speeds, timeline scrubbing, and lap jumps. Display playhead time and the current lap. Check playback rate, end-of-race stop, and both seek directions across pit entry and exit, a lap crossing, and the finish. Reuse the recorded timing and event data for every playback mode.
6. **Add 3D cameras and car selection.** Adapt recorded state to the existing car poses and camera inputs. Include the livery, wheel and steering motion, cockpit instruments, pit-lane position, and weather needed by the selected views. Support chase and cockpit on all six cars, plus overhead and trackside. Check camera and car changes during playback and while paused. Confirm that the same timestamp, timing, and car selection carry through a switch to software overhead. [Car poses](../downforce/scene3d.py) · [3D renderer](../downforce/renderer3d.py) · [Existing race cameras](../README.md#six-car-race-cameras)
7. **Qualify both gameplay paths.** Run the dry standalone and resumed wet GP1 cases from packaged builds, including a 50-lap GP1 recording. Measure recording overhead, file size, peak memory, open time, and seek latency on the v0.15.x reference machines. Check that capture respects the v0.17 live-race budgets and that a long replay remains usable. Attach recorded-versus-played event comparisons and the interactive before-and-after comparison for the replay UI. [Wet weekend fixture](../tools/benchmark_weekend_3d.py) · [Package and smoke checks](../README.md#development)

## v0.18 · Adelaide and creator tools

**Scope.** Qualify the shipped Adelaide modes and their race-control presentation. Give creators a preflight check and a worked example for packaging a circuit with a campaign. Pilot one additional circuit through the same path, with a documented era, geometry source, and asset credits.

**Acceptance criteria**

- Open each Adelaide mode from the packaged game. The standard live-variation grid smoke finishes with all 26 cars recording valid laps. Run the existing safety-car and red-flag drills through recovery and return to green. The timing tower and TV view agree on flag state, running order, and retirements during camera changes.
- If replacing a shipped Adelaide controller, compare it with the shipping policy on the standard grid and at least four held-out shuffled grids. Keep validation grids and test grids separate from training. Report valid laps, passes, contacts, and crash retirements by driver. Keep the existing **0.5% crash retirements per driver per started lap** target, collecting at least 200 started laps per driver before applying it as an observed-rate gate. Recheck the v0.17 Adelaide frame-time target on the packaged build.
- Validate the bundled Harbour pack and a worked example with a user circuit and portrait from a fresh data folder. Found a team, load the new venue, complete a GP1 weekend, then move the save and its assets to another data folder and reload it. Invalid JSON, a missing dependency, and an invalid circuit layer each yield a message that points to the file and fix. Existing valid v0.15.0 packs still load.
- For the pilot circuit, verify spawn, kerbs, barriers, pit entry and exit, lap gates, and road contact in dry and wet sessions. Finish a player lap and a six-car AI race with valid classification through the normal launcher. Record provenance, redistribution terms, attribution, and geometry assumptions for the packaged assets. Use an original circuit for the pilot if the historical reference cannot meet those checks.

## v0.19 · Release candidate

**Scope.** Freeze the feature set and qualify the packaged builds. Use the full career run to find failures that fixtures and isolated weekends miss. Publish the support matrix and results for the candidate.

**Acceptance criteria**

- Run a single seeded career from all 40 historical heats through the last 1999 round and the first 2000 round. Use the shortest supported career distance and run every scheduled GP1 round and junior heat with live physics. Save and resume at multiple era transitions using the same career. At the end of each season, verify the calendar advanced once, both titles reconcile with the published results, and financial, contract, and archive records carry forward. Save at the 1999 decision and check retirement and next-season continuation from separate Open Slots copies.
- Separately complete an Ironman recovery run across a season boundary and full-distance GP1 weekends in an early and a late era. Include one wet weekend and a pit repair. Record seed, lap count, total runtime, peak memory, save size, restore time, and any failed invariants for the long runs.
- On each named Windows and Linux configuration, verify clean install, upgrade from v0.15.0 using fixture copies, windowed/fullscreen transitions, display and audio initialization, and renderer recovery. Include a physical Linux GPU for supported Linux 3D. Mark any configuration without that evidence as unqualified for 3D in the support matrix and verify the documented fallback.
- Build on each target OS from a clean source and asset set. Record source revision, dependency versions, asset manifest and notices. The outputs include all required circuits, models, policies, examples, and guides. Exercise normal launch, GP1, Adelaide, circuit import, and the relevant fallback with the packaged binaries.

## v1.0 · Public release

**Scope.** Ship the qualified desktop build, its content and examples, and the guides a player needs to start or keep a career.

**Acceptance criteria**

- Use the qualified candidate or repeat the affected gates for every change. Run the package smoke matrix against the exact artifacts to be distributed. Close all P0 defects. Publish any remaining limitations alongside the affected mode or configuration.
- Ship the supported platform and renderer matrix, a first-weekend guide, save upgrade and recovery instructions, and release notes tied to the packaged build. Verify the launch, upgrade, and recovery instructions and the links in the player-facing release guides on a clean install. Record checksums for the distributed packages.

## Evidence for each release

| Area | Existing starting point | Evidence to attach |
| --- | --- | --- |
| Saves and campaign | [Campaign storage tests](../tests/test_campaign_storage.py) · [Timed checkpoint tests](../tests/test_timed_checkpoint.py) · [Campaign benchmark](../tools/benchmark_campaign.py) | Fixture versions, before/after state comparisons, recovery cases, and season logs with live and fixture-based results identified. |
| Physics, timing, and rules | [Wet weekend benchmark](../tools/benchmark_weekend_3d.py) · [Era benchmark](../tools/benchmark_era.py) · [Scoring tests](../tests/test_championship.py) | Fixed inputs, event and classification comparisons, rule checks, and the reason for intentional deltas. |
| Player race replays | [Six-car camera controls](../README.md#six-car-race-cameras) · [Driving replay benchmark](../tools/benchmark_driving.py) | Saved races reopened after restart, playback and seek checks against the recorded race, camera-switch checks, and career save comparison. |
| Graphics and audio | [Graphics benchmark](../tools/benchmark_graphics.py) · [Audio benchmark](../tools/benchmark_audio.py) | Active-race frame timings, real-device checks, and an interactive before-and-after comparison for every graphical update. |
| Adelaide and creators | [Grid benchmark](../tools/benchmark_adelaide_grid.py) · [Circuit benchmark](../tools/benchmark_circuits.py) · [Modding tests](../tests/test_campaign_modding.py) | Seeded classifications, per-driver rates, circuit and pack validation, and an asset manifest. |
| Distribution | [Smoke commands](../README.md#run-checks) · [Package builder](../tools/package.py) | Artifact checksums, platform results, the packaged asset manifest, and the published support matrix. |

At each milestone review, record the build, fixture, result, and responsible owner for each gate. Fix or reschedule items that fail. Changes to a threshold or to supported scope need a recorded decision before the next candidate run.

## Deferred scope

Treat a 26-car GP1 career, player driving in championship rounds, a wider historical venue calendar, and a full direct-control neural grid as separate proposals. Each would need its own player outcome, rules and save design, and verification budget. Keep the existing fictional GP1 history, selectable software GP1 view, and player-created circuit workflows in the v1.0 scope.
