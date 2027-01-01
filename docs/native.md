# DOWNFORCE for Windows

Open **Main Game** in Centralised Launcher, double-click `Latest Build.lnk` in the project, or run `DOWNFORCE-GL.exe` in the Windows folder. The game opens in the garage. Keep the entire Windows folder together. The game uses `Adelaide.dfpack`, `Adelaide.dfai`, the models and artwork under `data` and the calendar under `circuits`.

The game runs on Windows x64. It uses an OpenGL 3.3 core driver for 3D and has a software renderer for the menus and top-down racing. The simulation updates 120 times per second. Rendering, audio and AI have their own update rates. The runtime, training, import, release and content tools are native C++20. They work without Python, an embedded interpreter or an internet connection. The Windows build uses WGL, Windows Graphics Device Interface, Windows Imaging Component and the Windows audio APIs.

## Start a game

For the **1989 circuits**, press **A** from the garage, then **1** in the Circuit Guide. Pick a round with the mouse or **Left / Right**. Press **3** to race it, or **Enter** to return to the garage with that circuit selected. **Space** starts solo practice and **4** starts a wet race. Press **1** in the guide to return to the full list. The 16 rounds use the 14 new period layouts, Suzuka and the existing Adelaide street course. The Windows folder includes the full list in `circuits/1989.md`. The GP1 championship keeps its own calendar.

| From the garage | Action |
| --- | --- |
| **K** | Open a saved career or found a team. Choose **New Career** to start another. |
| **C** | Open a standalone championship. |
| **Y** or **F** | Select a historical formula or ground effect setup. From that desk press **C** for a new championship. |
| **Left / Right** or **A** | Change circuit or open the circuit guide. |
| **Enter** | Open a race weekend on the selected circuit. |
| **Demo** or **D** | Watch a 26-car race in fullscreen at Suzuka when its original layout is selected, or at Adelaide otherwise. The AI drives all 26 DF-89s for five laps. Each car must stop once for tyres and rejoin to be classified. Look around with the mouse, move with **WASD**, descend with **Q** and rise with **E**. Hold **Shift** to fly faster. Press **F3** to fly alongside the TV helicopter and **F3** again for its live feed. **R** returns to the free camera at the action. **Space** pauses or resumes the race, **M** toggles sound and **Esc** returns to the garage with your circuit selection intact. |
| **3 / 4** | Start a dry or wet six-car exhibition. |
| **Space / H** | Solo test or head-to-head duel. |
| **I / T** | Open the circuit workshop or edit the starting line. |
| **S / L / F2 / F3** | Suspension, geometry, brakes and gears. |
| **W / J / B** | Wings, 3D car inspection and Sound Lab. |
| **F10 / M** | Graphics settings or mute. |
| **F11** | Fullscreen. Use **Shift+F11** where F11 opens hydraulics. |
| **Esc** | Back or exit the garage. |

### Run a constructor

On the founding page, set the team, race length and weather. Choose **Enter** for Quick Career. For the full Grand Prix One campaign choose **F4**, select the base, goal and save policy, then sign the charter. The game simulates 40 historical heats from 1947 through 1966. **Esc** suspends the work. Sign drivers in winter and enter the 1967 season.

The office is your starting point for cash, contracts, personnel, suppliers, production, research and testing. Try a change to one car, compare it against the other on the same compound, and check practice timing before committing to qualifying. The technical rules change over the campaign. The retrospective at the end of 1999 offers retirement or continuation. Standalone historical championships support the 1977–1989 formula selections.

### Work a weekend

1. Open **Season Desk**, choose **Race Weekend** and set up practice. Use **P** for practice, **Q** for qualifying and **R** for the race when available. Choose the driver, weather, start hour and strategist. **D** hands the weekend to your team.
2. Use **U** for run setup, **T** for tyres, **B** for strategy and **F5** for starts. The garage equipment pages cover fuel **F1**, cooling **F6**, oil **F7**, electrics **F10** and hydraulics **F11**. Powertrain trims use **F9**, ignition **F12** and chassis checks **Backspace**. Check both cars. Wear carries through the weekend. Qualifying locks hardware while some operating modes stay available.
3. Press **Enter** to start the chosen session. In live timing **Space** pauses, **+** changes the rate while watching, **F** changes focus, **Tab** switches coverage and **T** opens the pit wall. **B** and **N** select the two cars. Use **P** to hand over the seat when driving is available. **Enter** delegates the current session. Review the result and press **Enter** to continue.
4. If officials display a red flag, read the notice. The clock is stopped until race control releases the field. You can suspend the race with the notice still open. Repair and tyre service are separate choices. Check the pit receipt before changing the next scheduled stop.

### Keep or recover a save

The Windows profile defaults to `%LOCALAPPDATA%\Downforce`. Native rolling saves, dated copies and lap records use its `Native` folder. Set `DOWNFORCE_HOME` before launching to use a separate profile, such as an empty directory for tests. Use the same circuit, data pack, policy and model when resuming.

For a self-contained copy, close the game and create a normal folder called `Portable saves` beside `DOWNFORCE-GL.exe`. The window title shows **Portable saves** when that profile is active. The game never copies your regular profile into this folder. Keep the folder with the game when moving it and back it up before replacing a build. To switch back, close the game and rename or move the folder. An explicit `DOWNFORCE_HOME` takes priority. Avoid links and junctions for the portable folder.

* **Ctrl+S** saves the current career. **Ctrl+Shift+S** also creates a dated copy in Open Slots. **F12** in the office or calendar opens Career Files. Ironman keeps a single rolling career with a recovery backup. **Esc** in a live championship suspends the session. A suspended session reopens paused.
* If the native rolling save is damaged and its backup is valid, the game announces recovery. Check the restored session before saving again. A newer native file takes precedence over the old game in that profile.
* A compatible original save opens from its existing profile. Choose **Resume** and review **Convert**. Cancellation leaves the original in place. Conversion writes a separate native file. Original timed inputs are replayed to their saved tick. Resumed driving uses the native rules, so positions and future results can change. Completed qualifying times, tyre allocations and strategy are carried over on supported weekend sheets. If the game reports an incompatible save, keep the original and check the circuit and model. **Restart Round** discards the suspended weekend when available.

## Drive or watch

In GP1, the desk follows the [period timing and radio rules](period-timing.md).
When a watched car enters the pits or its crew brings tyres out, 3D coverage
cuts to the pit box, then returns to the selected camera.

Press **J** during a Grand Prix to toggle the race booth captions. The presenters
change by era and yield to team-radio calls. In sessions with tyre telemetry,
**Y** opens the two-car tread comparison, **U** shows rubber condition and **O**
shows pressures. Use **7** or **8** to inspect one car, or **9** to compare both.
**Y** on the classification opens the tyre debrief for any era.

Select **Drive '89** in the garage to race at the selected venue on the original Suzuka or Adelaide layout. Press **7** for Suzuka or **0** for Adelaide. On other courses, **7** opens the Adelaide sprint. The sprint and unlimited time trial share the manual driving controls. The sprint starts car 07 in 14th position. The solo clock starts at the line. A recovery invalidates that lap.

| In the manual sprint or time trial | Action |
| --- | --- |
| **Tab** at the grid or finish | Switch sprint and solo. |
| **Space / Enter** | Drive or watch from the grid. Space pauses or resumes. Enter from pause or results returns to the grid. |
| **W / S** or **Up / Down** | Throttle and brake. |
| **A / D** or **Left / Right** | Steer. |
| **E / Q / G** | Shift up, shift down or toggle automatic gears. |
| **P / F** | Hand car 07 to the AI or take it back. While watching, F changes focus. |
| **C** or **1 / 2 / 3** | Cycle or choose chase, cockpit and aerial cameras. |
| **B / R** | Hold to look back, or recover on the current section. |
| **H / 0 / F3** | Toggle instruments, change pedal display or toggle frame statistics. |

With the original start and direction at Suzuka or Adelaide, use **5** for V10, **6** for the 1989 attack and **8** for the 26-car exhibition. The two-car duel is **0** at Suzuka and **7** at Adelaide. In the exhibition press **/** for help. Change car with the arrows, lens with **V**, and zoom with **+ / −**. **F1** opens the pit wall, **F5** toggles the safety car before launch or opens race control in motion, **F6** follows an incident, **F8** opens press photography and **F10** switches to GP1 TV. Before lights out **F4**, **F7** and **F9** select stall, medical and obstruction drills.

From a terminal inside the Windows folder, use `.\DOWNFORCE-GL.exe --sprint`, `--solo` or `--watch` to go straight to the driving modes. Adelaide supports `--adelaide-v10`, `--adelaide-1989`, `--adelaide-sprint` and `--adelaide-grid`. At Suzuka use `--suzuka-sprint`, `--suzuka-trial`, `--suzuka-v10`, `--suzuka-1989`, `--suzuka-duel`, `--suzuka-grid` or `--suzuka-demo`. Add `--suzuka-seed 89` to repeat a grid variation. In the Windows folder, see `circuits/Suzuka_1989.md` for the pit entry, start drills and pit wall controls. Use `--mute` for a silent start. `--campaign` resumes a career or opens the founding charter in a new profile. `--race-3d` and `--wet-3d` enter a dry or wet Grand Prix. Add a name such as `Mizuki` or a path to choose the course. The old `--goldstone-3d` switch also works.

Start with `--software` or set `DOWNFORCE_SOFTWARE=1` to select software rendering. The
normal launch switches to software if 3D graphics fail. The game keeps an active
race running in the top-down view. In that view, **Tab** switches between the
follow camera and the circuit map. In a solo drive **C** changes the map orientation.

## Train the drivers

Choose the tool that matches the checkpoint. Each development step below writes a separate result. The published models stay in place. In PowerShell, change to the published Windows folder or `build\native` first. Use a fresh directory when changing weights or settings.

| Program | Purpose | Output |
| --- | --- | --- |
| `DOWNFORCE-Train.exe` | Compare the incumbent field and a challenger with the same start. Each driver keeps its recurrent layer. All 16 readout channels participate. | A playable `Adelaide.dfai` per completed generation |
| `DOWNFORCE-Academy.exe` | Collect demonstrations, fit shared and individual recurrent networks, reinforce, validate and export. | `grid_memory.npz`, `Adelaide.dfai` and reports |
| `DOWNFORCE-Grid.exe` | Fit pedal, line and speed, personal driver and racecraft networks. Assemble the five specialist files. | A directory for `--grid-models` |
| `DOWNFORCE-Corners.exe` | Search and verify single-car lines for V10, classic or attack. | Plans for `--corner-plans` |
| `DOWNFORCE-Pilot.exe` | Fit or check the shared policy for six-car GP1 racing. | A policy for `--driver-policy` |
| `DOWNFORCE-FiveLap.exe` | Run the independent research contest with two candidates, a compulsory tyre stop, pit crews, scoring and lineage. | `actor.npz`, lineage, decisions and CSV reports |
| `DOWNFORCE-Avoidance.exe` | Train or test individual research drivers on paired obstacle and recovery drills. | Mixed checkpoints, trial measurements and driver choices |

### Try the in-game field

```powershell
$run = Join-Path $env:LOCALAPPDATA 'Downforce experiments'
New-Item -ItemType Directory -Path $run -Force | Out-Null
.\DOWNFORCE-Train.exe --check
.\DOWNFORCE-Train.exe --out "$run\field" --laps 1 --through 3 --workers 2
.\DOWNFORCE-GL.exe --watch --model "$run\field\Gen000003\Adelaide.dfai"
```

Rerun the training command to continue an interrupted generation or increase `--through`. Each completed generation includes `Drivers.csv`, `Selection.txt` and the selected model. Use `--workers 1` for sequential races. The normal race length is three laps. The range is one to five. `--model` sets a different starting model. Compare results over several seeds before changing your usual drivers.

### Fit a recurrent network and race it

```powershell
.\DOWNFORCE-Academy.exe collect "$run\practice.npz" --laps 1 --observation-ms 100
.\DOWNFORCE-Academy.exe fit "$run\academy" --practice "$run\practice.npz" --device auto
.\DOWNFORCE-Academy.exe rollout "$run\rollout.json" --model "$run\academy\Adelaide.dfai" --laps 3 --seed 1989
.\DOWNFORCE-GL.exe --watch --model "$run\academy\Adelaide.dfai"
```

Repeat `fit` or `reinforce` with the same directory and settings to resume. Use the Academy's `--help` for repeated demonstrations, validation and test splits, paired races, reports and combined model exports. Practice collection rejects invalid laps or incomplete fields. Both Academy and Pilot accept `--device cpu`, `auto` or `cuda`. Auto uses a compatible NVIDIA driver when available and otherwise runs on the CPU. A forced CUDA run fails clearly when unavailable. Backend rounding can differ. The game can run the resulting networks on the CPU.

### Compare new specialists

```powershell
.\DOWNFORCE-Grid.exe record "$run\standard.npz"
.\DOWNFORCE-Grid.exe record "$run\delayed.npz" --seed 1989 --observation-ms 100
.\DOWNFORCE-Grid.exe fit "$run\drivers.npz" --practice "$run\standard.npz" --validation "$run\delayed.npz" --epochs 24 --workers 6
.\DOWNFORCE-Grid.exe assemble "$run\personal" --drivers "$run\drivers.npz"
.\DOWNFORCE-Academy.exe rollout "$run\personal.json" --grid-models "$run\personal" --laps 3 --seed 1989
.\DOWNFORCE-GL.exe --watch --grid-models "$run\personal"
.\DOWNFORCE-Corners.exe --model attack --through 1 --out "$run\corners"
.\DOWNFORCE-Corners.exe --model attack --out "$run\corners" --workers 5
.\DOWNFORCE-Pilot.exe train --output "$run\pilot.npz" --circuits .\circuits --device auto
.\DOWNFORCE-Pilot.exe verify "$run\pilot.npz" .\circuits\Goldstone.png --cars 6 --laps 1
.\DOWNFORCE-Pilot.exe benchmark
.\DOWNFORCE-Pilot.exe benchmark --policy "$run\pilot.npz" --laps 3
.\DOWNFORCE-GL.exe --driver-policy "$run\pilot.npz"
```

Use `benchmark` to compare a conventional driver, the shared or selected imitation policy, and the driver after practice in the same GP1 car. It reports clear laps, contacts, recoveries, sector decisions and time spent learning. It defaults to Sandwort. Supply a PNG or Track Designer JSON after `benchmark` to test another route. For a fair test, choose a circuit outside the examples used to train your policy. The training run above uses the whole installed calendar.

The two corner commands deliberately interrupt and resume the same search. The first saves a checkpoint. The second finishes the scheduled generations. Only a **validated candidate** produces a game-ready plan. After validation, try `.\DOWNFORCE-GL.exe --corner-plans "$run\corners" --adelaide-1989`. The GP1 driver policy gets its own save directory under `trained-drivers` in the selected profile.

`assemble` copies unchanged specialists from the chosen source. Supply `--pedals`, `--road`, `--racecraft` or `--steering` with a corresponding replacement. Use new names for each output. The game checks dimensions, car identities and compatible corner plans. Lower imitation error alone can still mean more contact on track. Test both finish rates and driving errors.

### Seeded driver variation

New GP1 weekends (gp1-120.2), three- and five-lap research series (v4) and seeded DF-89 drivers use Wildcat RandomLehmer for variation in observations and controls. The game and trainer use the same noise sequence for a given race seed, driver, channel and 36-tick interval. The variation stays within ±5% and blends between samples. Reaction delays, grid draws, model mutations and career events keep their existing generators.

A saved gp1-120.1 weekend keeps its previous generator through the end of the weekend. Research replays and resumed series retain the generator recorded by their simulator version. To use RandomLehmer with an older model, start a new series in an empty output folder using that generation as the founder. Compare both models on the same simulator version. The same seed can produce different race results across versions.

### Continue a five-lap series

A five-lap founder needs both `GRID` and `Mixed` with their original weights and lineage. Set `$founder` to the full path of the verified `Gen412` folder to continue from that checkpoint. Existing series keep their saved scoring and simulation version on resume.

New series award one point per percentage of the race distance covered, up to 100. Classified finishers also earn 100 points for first, 96 for second, and so on down to zero for 26th. Each generation runs three rounds. Both fields use the same shuffled start within each round, with a random draw for which field races first. A challenger must outscore its incumbent in at least two rounds to join the next mixed field.

The driving-memory and racecraft networks receive the state and relative heading of monitored opponents. They also receive distance signals for disabled cars nearby and ahead on the racing surface. New traffic weights start at zero when continuing from an older checkpoint.

```powershell
.\DOWNFORCE-FiveLap.exe --check --seed $founder
.\DOWNFORCE-FiveLap.exe --seed $founder --through 413 --out "$run\research"
.\DOWNFORCE-FiveLap.exe --through 414 --out "$run\research"
.\DOWNFORCE-FiveLap.exe --status --out "$run\research"
.\DOWNFORCE-Replay.exe --generation "$run\research\Series\Gen414" --out "$run\review" --verify
```

The selected research actor has different inputs, pit rules and network layout from the playable GRU. Keep its files together. Use `compare` for held-out starts and `benchmark` for physics throughput. `DOWNFORCE-Replay.exe` runs the saved mix on the first round's start or verifies an archived race. Use `--help` for camera proofs and FFmpeg video. For previews and films, route video directly to `K:\Archive\Video\MKV\Downforce\tmp\<job>\` and audio separately to `K:\Archive\Audio\S32\Downforce\tmp\<job>\`. Use `--archive-job "Adelaide review"` on a compatible recorder. Add `--plan` to check the paths without writing. The `--out` option is for verification only. Archived RC3 race replay requires `--resimulate` because a new race may diverge from its original results.

### Three laps with optional stops

Use `--three-lap` to start a new series from a verified mixed grid. Use a separate output folder when changing formats. The trainer and replay tool read the saved rules on subsequent runs. For a G550 founder, the following commands run one three-lap generation and check its mixed grid.

```powershell
.\DOWNFORCE-FiveLap.exe --three-lap --seed $founder --through 551 --out "$run\three-lap"
.\DOWNFORCE-FiveLap.exe --status --out "$run\three-lap"
.\DOWNFORCE-Replay.exe --generation "$run\three-lap\Series\Gen551" --out "$run\review-551" --verify
```

The distance score reaches 100 at 11,340 metres. Every finisher qualifies for position points, including drivers who skip the pits. The pit network can still request service without a scheduled stop. The three paired rounds, traffic inputs and best-of-three selection stay the same.

### Obstacle and recovery training

Run these commands in a v6 Windows build directory. For this example, set `$founder` to the full path of a verified Gen688 directory and `$run` to a fresh working directory. The first command runs a repeatability check. The next commands run two focused generations with six workers, test the selected grid on separate scenarios, then seed one regular three-lap generation.

```powershell
.\DOWNFORCE-Avoidance.exe . $founder
.\DOWNFORCE-Avoidance.exe . $founder train "$run\drills" 6 2
.\DOWNFORCE-Avoidance.exe . "$run\drills\Series\Gen690" test "$run\held-out" 6
.\DOWNFORCE-FiveLap.exe --three-lap --seed "$run\drills\Series\Gen690" --through 691 --out "$run\races"
```

The last argument to `train` counts generations from the founder. Repeat the same command to resume. Each driver faces nine scenarios per round, with identical conditions for both candidates and a randomized order. The round ranking prioritizes clean successes, then fewer crashes and contacts, progress adjusted for impact, and time. Two wins out of three replace the incumbent. Clear-road checks are reserved for evaluation.

Focused mutations cover traffic and racecraft, pedals, throttle and brake motor outputs, following parameters and reverse controls. New v6 series add reverse choice, throttle and steering to older checkpoints in memory. The gearbox and rear-clearance checks still apply. A lone active driver responds to physical wrecks until they are removed. After ten seconds without 4.6 metres of forward progress, moving at least one metre grants four seconds from that movement, capped at twenty seconds since the last progress marker.

In both training modes, each challenger has a one-in-three chance to sample a donor from the previous grid's top six. A transfer requires a higher, positive score. It copies the pedal network, the two pedal motor outputs, following settings and reverse controls before mutation. The first generation from a seed without scores uses mutation alone. Check `control_donors` in `selection.json` alongside `driver_choices` to see which transfers were retained. Zero means no donor. Drill reports also record reverse engagement and the return to first in `trials.csv`.

## Circuits and data packs

In the garage press **I** to import a PNG or JSON circuit, paint a layout or manage a GP1 data pack. **T** opens route editing. Move the starting line, change direction, inspect the test layout and export a separate copy. A painted layout needs a closed, usable route. Use **P** on the founding page to choose the campaign pack before signing the charter. Keep a copy alongside long-running saves.

```powershell
.\DOWNFORCE-Circuit.exe --list .\circuits
.\DOWNFORCE-Circuit.exe .\circuits\Goldstone.png --nodes "$run\goldstone.csv"
.\DOWNFORCE-GL.exe --circuit .\circuits\Goldstone.png
```

Build the 12 calendar layouts and High Tor with its height and surface layers using `.\DOWNFORCE-Circuit.exe --build-calendar "$run\calendar"`. Use a new folder. Check every pixel against the distributed circuits with `.\DOWNFORCE-Circuit.exe --compare-calendar "$run\calendar" .\circuits`. The release builder regenerates any of these 15 PNGs missing from the source folder in its own staging area. Supplied custom circuits remain untouched.

In a Track Designer JSON, the optional `elevation_m` array accepts 3 to 256 pairs of `[distance from start, height]` in metres. Begin at distance zero, in driving order. Leave at least one metre between stations, including the return to the start. Keep the average grade of each interval within 25%. The road interpolates smoothly through the heights and closes automatically. At a bridge, leave the full upper ramp and deck at zero in the profile and the lower crossing at the negative of `under_depth_m`. The bridge supplies its own rise and fall. See `circuits\Spa_Francorchamps_1989.json` and `circuits\Suzuka_1989.json` for examples.

The circuit tool also supports `--start X Y` in metres, `--reverse`, `--trace`, `--paint`, `--save-edits` and `--works`. Use `--help` for arguments. Live racing, delegation and training use the surveyed track.

## Character and helmet artwork

Run these commands in the Windows folder. Choose fresh output names. The round-trip check runs in memory. The GLB and NPZ exports below go directly to their archive types.

```powershell
$suffix = 'Downforce\tmp\Art-' + [guid]::NewGuid()
$art = Join-Path 'K:\Archive\3D\GLB' $suffix
$models = Join-Path 'K:\Archive\Data\NPZ' $suffix
New-Item -ItemType Directory -Path $art,$models -ErrorAction Stop | Out-Null
.\DOWNFORCE-Rig.exe check .\data
.\DOWNFORCE-Rig.exe export .\data\grid_07.npz "$art\driver.glb"
.\DOWNFORCE-Rig.exe bake "$art\driver.glb" "$models\grid_07.npz"
.\DOWNFORCE-Helmet.exe --output "$art\Wren 07.glb"
```

`check` rebuilds the seated driver (`sigma_1989`) and five grid characters (`grid_07`, `grid_amber`, `grid_blue`, `grid_pearl`, `grid_red`). It compares every array and checks edited geometry, skin motion and paint. Omit the output directory for an in-memory check.

`export` creates a self-contained binary glTF. Edit a copy, then use `bake` to make a new asset. Preserve the DOWNFORCE extras, mesh structure, vertex order, joint order, material groups and 24 Hz grid samples. The format retains original joint transforms, facial shapes, clothing and hair responses. General-purpose editors can discard these fields when exporting. Use a tool that preserves the supplied schema. To preview, use the matching filename under `data` in a separate copy of the Windows folder and launch that copy. Keep the original models.

`DOWNFORCE-Helmet` generates the Wren 07 helmet and its one-second visor animation in C++. For an editable Blender scene, create the matching job folder under `K:\Archive\3D\BLEND` as `$blend` and pass `--output "$blend\Working.blend" --blend-template "PATH\TO\SIGMA - Wren 07 helmet.blend"`. This option verifies and copies the authored Wren 07 scene. Native geometry generation works without Blender.

## Pit-crew artwork

Choose `standard`, `catgirls`, `schoolgirls` or `maids`. Run the commands from the Windows game folder or pass that folder as the last argument. Each command writes a new self-contained GLB.

```powershell
.\DOWNFORCE-Rig.exe crew standard "$art\crew.glb"
.\DOWNFORCE-Rig.exe pit-stop standard "$art\pit-stop.glb"
```

`crew` exports a posed crew and tools. `pit-stop` adds the DF-89, driver and pit apron, with a 15-second animation at 60 Hz. The car approaches, changes from slicks to wets and leaves. The scene uses separate parts for the actors, tools and wheels. Import the GLB as a scene in your 3D editor.

## Build and test

On Windows, set `DOWNFORCE_NATIVE_BUILD` and `DOWNFORCE_NATIVE_RELEASES`
to absolute directories to build and publish on another drive. The publisher
still updates the source checkout's Main Game shortcut after checking the package.

Install LLVM Clang and LLD together, the Visual Studio 2022 x64 C++ build tools and the Windows SDK. The publisher, game, tools and tests use C++20 with `-O3` and full link-time optimisation (`-flto`). The build uses `lld-link.exe` beside Clang with `/opt:lldlto=3`. Visual Studio supplies the C++ headers and static runtime.

The Windows build enables Clang `-ffast-math` only for the driver network arithmetic in `native/inference.cpp`. This covers steering, pedals, recurrent memory, racecraft and pit decisions. The recurrent dot product keeps its eight-lane summation order so saved races can be replayed exactly. Physics, timing, model validation and tests retain the standard floating-point settings. For a comparison build, set `$env:DOWNFORCE_FAST_MATH = "0"` in PowerShell before running the build script. Set it to `"1"` or remove the variable to restore the default.

The script looks for `clang-cl.exe` on PATH, in Visual Studio and in the standard LLVM installation. It also accepts `clang.exe` on PATH or in the default MSYS2 CLANG64 installation. Both drivers target Windows x64 with the MSVC ABI. From the source root run the first command to compile, bake and test. Run the second when you want a local release.

```powershell
.\native\build.cmd
.\native\build.cmd --publish
```

The input directories are `native`, `assets`, `circuits` and `downforce\data` together with this guide at `docs\native.md`. The native exporter builds the Adelaide pack from source data. The importer reads zipped model arrays directly. The C++ builder runs the physics, driver, component, workflow and OpenGL tests in an isolated profile, including launch from a different working directory. A local publication creates `output\Native\<timestamp>\Windows`, checks the packaged game, then updates `Latest Build.lnk`. Other projects and launcher preferences are unchanged.

The Adelaide demo uses the selected G382 driver model, its original starting grid (seed 570382) and its recorded v3 driver variation so all 26 cars complete their pit stops. When assembling the local build assets, copy `Series\Gen382\GRID\actor.npz` from the native five-lap training series to `downforce\data\demo_1989.npz`. The Windows release includes this file under `data` and runs the simulation locally.

After building, check the baked assets or produce independent copies from the project root. Pick an unused destination.

```powershell
$bin = Join-Path $PWD 'build\native'
$check = Join-Path $env:TEMP ('Downforce-check-' + [guid]::NewGuid())
New-Item -ItemType Directory -Path $check | Out-Null
& "$bin\DOWNFORCE-Export.exe" --inspect "$bin\Adelaide.dfpack"
& "$bin\DOWNFORCE-Export.exe" --source $PWD --out "$check\Adelaide.dfpack"
& "$bin\DOWNFORCE-Export.exe" --compare "$bin\Adelaide.dfpack" "$check\Adelaide.dfpack"
& "$bin\import-memory.exe" .\downforce\data\grid_memory.npz .\downforce\data\grid_reinforced.npz "$check\imported.dfai"
& "$bin\memory-tests.exe" "$check\imported.dfai"
```

### Verify a launch or old saves

From the Windows folder, give `--smoke-test` a fresh output directory after the requested mode. For example, `.\DOWNFORCE-GL.exe --campaign --smoke-test "$check\charter"` captures the charter and records the opened screen in `result.txt`. A launch check uses a separate profile in its output directory. The plain smoke test without a mode exercises the Adelaide grid, cockpit, manual input and cameras.

For the long interface test, use `.\DOWNFORCE-GL.exe --ui-test "$check\ui"`. If you have the original regression fixtures, add `--reference-saves DIRECTORY`. The directory must contain `legacy-gp1-opening-season.json` and `legacy-gp1-second-winter.json`. The test also checks `original-historical-heat-live.json` when present. It copies the inputs into a new test profile. These commands are for regression checks. To play an existing career, use the normal garage and review any conversion prompt.

### Repeat a career or measure a race

Run from the Windows folder. Use an empty test profile and a new job directory. The career tool simulates every event, including history, qualifying and championship races. The fixture-based ledger tests in the source tree check scoring rules separately.

```powershell
$job = Join-Path (Read-Host 'Active GP1 test profile parent on K:') ('GP1-' + [guid]::NewGuid())
$previousProfile = $env:DOWNFORCE_HOME
try {
    $env:DOWNFORCE_HOME = (New-Item -ItemType Directory -Path "$job\profile" -Force).FullName
    .\DOWNFORCE-Season.exe --out "$job\career" --mode gp1 --seed 1967 --laps 3 --through 1999
    Start-Process -FilePath .\DOWNFORCE-GL.exe -ArgumentList "--race-benchmark `"$job\profile-race`"" -Wait
} finally {
    $env:DOWNFORCE_HOME = $previousProfile
}
```

To resume the season run, use `.\DOWNFORCE-Season.exe --out "$job\career" --resume --through 1999` with the same data. The full race benchmark records the 26-car cockpit, mirrors, HUD, weather, sound mixing, frame times and simulation speed. It disables VSync. Results depend on local hardware and concurrent load. Save the report alongside the executable version.

Only the Windows x64 package was tested. Runtime speech depends on installed Windows voices. Optional GPU fitting and video encoding require their respective drivers and local tools. Source-tree notes in `docs/native-port.md` document fixture provenance, known simulation differences and performance measurements.
