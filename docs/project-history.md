# DOWNFORCE development history

The [player guide](../README.md) describes the full project. The [design interview](../DOWNFORCE%20-%20Design%20Q%26A.md) records the original 66 choices. The [game design](../DOWNFORCE%20-%20Game%20Design.md) explains the intended campaign. See the [C++ port checklist](native-port.md) for the implementation and checks.

## Which build do I have?

The version number alone can be ambiguous. The local Git history starts with the v0.10 manager. The numbered builds below come from the release readmes, reports and archives. The full development tree also contains work on the Adelaide exhibition that progressed alongside the manager.

Open the current Windows build with `Latest Build.lnk`. The [native guide](native.md) covers current commands and controls. The earlier release numbers below refer to archived versions.

## Centralised Launcher

Use `E:\github\Downforce` for the source, `Latest Build.lnk`, `Launch Options/` and `Launcher Title.txt`. `E:\DOWNFORCE` is a separate workspace whose `output/` also supplies media. Follow `E:\Centralised Launcher\README.md` for machine-wide behavior. Keep publication in the project so users' `projects.json` overrides and `media-folders.json` selections are preserved.

Include all changes in **Main Game**, the main Windows build, unless the maintainer explicitly specifies otherwise.

- **Main Game.** The preset uses the real `Latest Build.lnk` in the project root for **Launch**, double-click and **Enter** in Find. Run `.\native\build.cmd --publish` from the source root to publish the [Windows C++ and OpenGL build](native.md#build-and-test). Keep `DOWNFORCE-GL.exe`, `Adelaide.dfpack` and `Adelaide.dfai` together in `output/Native/<build>/Windows/`. The packager tests that copy before replacing the shortcut.
- **Editions.** Publish each verified player-facing build as `Launch Options/<menu label>.lnk`, one direct shortcut per edition. Keep the main shortcut pointing to its last verified main build. Use Windows shortcut properties. Carry over the edition's play or watch arguments, such as `--race-3d Adelaide_1995`, and set **Start in** to its Windows build folder. Update its link when republishing, rename it to relabel and remove it when retired. Choose names without leading `.` or `~` and leave **Main Game** and **Latest Build** reserved. Reopen the menu to rescan. Labels sort naturally and group into submenus above 12. The launcher rechecks the shortcut and target at launch and disables broken entries individually.
- **Verify and retain.** Check each shortcut's **Target**, **Arguments** and **Start in** after publication. Confirm the desktop user can read the link and its nonempty executable, and check companion assets such as Mario Raceway's `circuits/` beside its executable. Refresh with **F5** or refocus. Test **Launch** for Main Game and select each published edition from the dropdown. During cleanup or archiving, keep the selected build and its assets available at their launch path, including builds on `K:`. If relocating a build, keep the original available until the unpacked copy is verified and the shortcut points to it.
- **Display title.** `Launcher Title.txt` takes one printable UTF-8 line of at most 1,024 bytes including any line ending. It controls the display name and project media label only. A missing, blank, invalid or oversized file falls back to **DOWNFORCE**. Press **F5** or refocus to reload it.
- **Recent media.** Media scans `output`, `outputs`, `generated_images`, `generated_audio`, `generated_videos`, `Art` and `Builds` recursively under the source root. It also scans `E:\DOWNFORCE\output` and separately scans `K:\Archive`. Export supported, nonempty images, audio and video to a visible folder. Choose paths clear of dot-prefixed or `~` entries, temp, cache, backup and dependency folders, symlinks and junctions. Media lists the newest modified files first. Use **Media → Folders → Add folder** for other locations. Check with **F5**, by refocusing, or after 30 seconds with Media visible.

## Archive layout

Use `K:\Archive\` for central archiving and bulk storage. Follow `K:\Archive\ARCHIVE_SPEC.md` for classification, compression, conversion and storage. Use `K:\Archive\<Category>\<UPPERCASE EXTENSION>\<original project-relative or source-relative path>`. Use the last extension for the type folder. Preserve the source or project name, meaningful subfolders, filename and case. Leave existing live folders in place for their current jobs. Never use them as new archive destinations or recreate legacy project or output directories at the archive root. Use a dated source subfolder to avoid overwriting a different version. Verify the archived copy before removing the source.

| File | Example archive path |
| --- | --- |
| Manual backup | `K:\Archive\Archives\ZIP\Downforce\output\Backups\release.zip` |
| Race film | `K:\Archive\Video\MP4\Downforce\output\Adelaide 1989\race.mp4` |
| Temporary render | `K:\Archive\Video\MKV\Downforce\tmp\run-01\preview.mkv` |
| Rendered frame | `K:\Archive\Images\PNG\Downforce\tmp\run-01\frame-001.png` |
| QA capture | `K:\Archive\Images\PNG\Downforce\output\qa\run-01\grid.png` |
| Working audio | `K:\Archive\Audio\WAV\Downforce\tmp\run-01\engine.wav` |
| Timing report | `K:\Archive\Data\JSON\Downforce\tmp\run-01\timings.json` |

Keep each manual backup's designated hierarchy under its type. For DOWNFORCE project ZIPs, retain `Downforce\output\Backups\` beneath `Archives\ZIP`. Keep manual and automatic backups separate. Preserve existing automatic settings unless explicitly instructed to migrate them.

Before rendering, configure working, temporary and output paths. Write all generated media directly to their type folders on K:, including video previews, intermediates and finals. Use a common job suffix such as `Downforce\tmp\run-01\` under each type for [temporary renders, frames and audio](video-recording.md#capture-and-archive-paths). Avoid staging large files on other drives. If K: is unavailable, pause affected writes, report the blocker and continue independent work. Never silently switch drives.

For future PPM captures, encode the archive copy as WebP at quality **95**. Keep the basename and subfolders, so `Downforce\tmp\run-01\grid.ppm` becomes `K:\Archive\Images\WEBP\Downforce\tmp\run-01\grid.webp`. Other examples include `Documents\PDF` and `Code\PY`.

For new multi-file projects that require relative paths, preserve the tree in a ZIP or 7Z under `Archives\ZIP` or `Archives\7Z`.

### Find or restore migrated files

Search the `Original` column of `K:\Archive\_Archive\Inventory.csv` for the original relative path. For example, look up `Downforce\output\Native verification\Adelaide DF89 - 20261229-2108\Benchmark.md` and open the path in `Located at` relative to `K:\Archive\`. This report is under `Documents\MD\` with its original path intact. Check `K:\Archive\_Archive\Exceptions.csv` for exceptions and review the recorded `Result` before using a file.

To restore a build or training run, copy the files from their `Located at` paths to the corresponding `Original` paths under an empty restore folder. Check the byte counts. Keep active launcher targets and their companion files together at their verified launch paths.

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
| v0.14.29 | Engine lubrication adds oil grade, fill, feed and scavenge pumps, pressure warnings and workshop repairs. |
| v0.14.30–0.14.39 | Internal engine wear, suppliers, stock and dyno work join mixture, ignition, fuel delivery, electrical systems, hydraulics and steering. |
| v0.14.40–0.14.48 | Driver fitness, psychology, relationships and hierarchy influence how race engineers, pit crews, strategists and factory staff work. |
| v0.14.49–0.14.53 | Wind tunnels, research, manufacturing, materials and chassis flex connect the factory to the cars on track. |
| v0.15.0 | The [full GP1 campaign](gp1-campaign.md) adds the racing history, junior series, paddock, period pit wall, career files, retirement and future seasons. |

## How the original design plays today

| Design choice | Current behaviour |
| --- | --- |
| **1A, 31C, 33C, 60B, 61A** · Enter a team | In the campaign, six starting places can include guests, privateers, customer cars and one-off entries. Nominate two scoring cars before qualifying. Drivers drop their two worst scores. You can [drive in practice, tests and standalone races](standalone-driving.md). |
| **8A, 9C, 23B, 52C** · Teach a driver | The [shared network](driver-learning.md) learns from demonstrations. Practice on a new route tests changes in traffic and clear air. Each driver learns from the results of competitive driving. The [26-car grid](native.md#train-the-drivers) has separate per-driver networks, recurrent memory and offline reinforcement training. |
| **5C, 21C** · Develop the car | Quick Career follows the historical progression. In GP1, engineering briefs, rival discoveries, testing, protests and federation votes affect which ideas reach the grid and which stay legal. |
| **35C, 36C, 48C** · Build a history | Forty historical races build the world from 1947 to 1966. A junior series supplies prospects during the career. At the end of 1999 you can keep racing or retire and explore the archives. |
| **50C, 54A, 55C** · Watch, delegate and resume | OpenGL renders the live simulation. Delegation runs qualifying and racing without drawing the weekend. [Checkpoints](../native/journal_tests.cpp) preserve an active championship or career round. GP1 also supports [timed-session saves](timed-checkpoints.md), interrupted delegated races, separate files and Ironman. |

## Where to check a change

| Question | Implementation and checks |
| --- | --- |
| Does a result change either title? | [Results](../native/career_results.cpp) · [Championship tests](../native/era_championship_tests.cpp) |
| Does a decision survive a save or the winter? | [Career tests](../native/career_tests.cpp) · [Save tests](../native/save_tests.cpp) |
| Can I repeat the race? | [Race and career checks](native.md#repeat-a-career-or-measure-a-race) |
| Which data belongs to Adelaide? | [Circuit and terrain credits](../circuits/Adelaide_1995.md) · [1989 performance assumptions](1989-performance.md) · [Source assets](../assets/adelaide-source/README.md) |
