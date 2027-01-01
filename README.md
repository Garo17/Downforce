# DOWNFORCE

**A Grand Prix racing manager for Windows · C++20 and OpenGL**

Found a two-car constructor in 1967. Hire drivers, set a target for the design office and manage both cars from the pit wall. Six neural drivers contest each round of the Grand Prix One championship. In 1999, review what your team achieved and decide whether to retire or keep racing.

In the [full GP1 campaign](docs/gp1-campaign.md), the first wing could come from a rival. Ask your engineers to compare it with a suspension change. Test both on the same fuel and tyres at two circuits. If you can afford only one prototype, which driver gets it?

## Start here

Select **DOWNFORCE → Main Game → Launch** in Centralised Launcher or open `Latest Build.lnk`. In the garage, choose **Demo** or press **D** to watch the full 26-car DF-89 grid race five laps in fullscreen. The demo runs at [Suzuka](circuits/Suzuka_1989.md) when you select its original layout and at Adelaide otherwise. The AI runs all 13 teams. Every car must stop once for tyres and rejoin the race to be classified. Move the free camera with **WASD**, descend with **Q**, rise with **E** and look around with the mouse. Press **R** to find the leader or **Esc** to return to the garage.

Press **K** for a career, **C** for a championship, **Enter** for a weekend or **3 / 4** to try a dry or wet race. Press **A** followed by **1** for the [1989 circuit guide](circuits/1989.md). Choose **Drive '89** or **Adelaide '89** in the footer for a manual sprint or time trial. Press **8** for 26-car coverage.

Use the [Windows player guide](docs/native.md) for current controls, [native driver training](docs/native.md#train-the-drivers), [build and release commands](docs/native.md#build-and-test) and [save conversion](docs/native.md#keep-or-recover-a-save). The [port checklist](docs/native-port.md) maps systems to source and verification, including differences in archived race results.

```powershell
.\native\build.cmd
.\build\native\DOWNFORCE-GL.exe
```

## Project files

The Windows x64 game uses C++20 and OpenGL 3.3. Install LLVM Clang, the Visual Studio C++ x64 tools and the Windows SDK to [build locally](docs/native.md#build-and-test). Run `.\native\build.cmd --publish` for a tested local release. Keep the published Windows folder together. See the [Centralised Launcher guide](docs/project-history.md#centralised-launcher).

| Folder | Contents |
| --- | --- |
| `native` | Game, rendering, simulation, AI, training, exporters, tests and publisher |
| `assets` | Driver model, icon and Adelaide source geometry |
| `downforce\data` | Trained weights, artwork, audio and campaign configuration read by the C++ tools |
| `circuits` and `examples` | Tracks, terrain and the [Harbour data pack](examples/harbour-gp1.json) |
| `docs` | [Controls](docs/native.md), [campaign](docs/gp1-campaign.md), [modding](docs/modding.md), [driver training](docs/driver-learning.md) and [testing](docs/native-port.md) |

The repository tracks source and documentation. Keep the local models, audio, artwork and terrain with the source tree when copying the project to another PC.

### Project archive

Follow `K:\Archive\ARCHIVE_SPEC.md`. Use `K:\Archive\<Category>\<UPPERCASE EXTENSION>\<original project-relative or source-relative path>`. Preserve filenames and subfolders. Existing live folders are exceptions for ongoing work only. Never use them for new archive work or recreate legacy folders at the archive root.

Write all generated media directly to K: under the appropriate types. Use the same job path for video, frames and audio. Archive PPM images as WebP at quality **95**. For example, store a preview at `K:\Archive\Video\MKV\Downforce\tmp\run-01\preview.mkv` and its audio at `K:\Archive\Audio\WAV\Downforce\tmp\run-01\engine.wav`.

Keep manual and automatic backups separate. Preserve existing automatic configurations unless explicitly instructed to migrate them. Prevent overwrites and verify archived copies before removing sources. If K: is unavailable, pause affected writes, report the blocker and continue independent work without switching drives.

Find a migrated file by matching `Original` in `K:\Archive\_Archive\Inventory.csv`. Open `Located at` relative to `K:\Archive\`. Check `K:\Archive\_Archive\Exceptions.csv` for exceptions. See the [archive and restore guide](docs/project-history.md#archive-layout).

From the repository root, use `scripts\Record-DownforceReplay.ps1` with [a replay job](docs/video-recording.md#native-replay). For a manual backup, preview the destinations with `.\scripts\Save-DownforceArchive.ps1 -Source .\release.zip -ProjectFolder "2027-01-01" -ManualBackup -WhatIf`. Use your own source path and subfolder. Omit `-WhatIf` to copy and verify. The script retains the originals. Pass `-FFmpeg` for a local encoder with libwebp when archiving PPM images.

## Start a campaign

Press **K** in the garage. On the founding page, set the team and race distance, then press **F4** for the full campaign. Sign the charter with **Enter**. The game runs forty historical heats before the first winter. Choose **Quick Career** for a faster start in 1967.

## Adelaide 1989

Choose **Drive '89** on the original Adelaide layout for a sprint or time trial. On the grid, press **Space** to drive, **Enter** to watch or **Tab** to change mode. For the 26-car spectator race, launch `DOWNFORCE-GL.exe --adelaide-grid` from the Windows folder. See [driving controls](docs/native.md#drive-or-watch), [circuit credits](circuits/Adelaide_1995.md) and [benchmarks](docs/native.md#repeat-a-career-or-measure-a-race).

## Licence

Released under [the Unlicense](LICENSE). See the Adelaide circuit guide for [elevation data](circuits/Adelaide_1995.md#elevation-data-credit) and [geographic reference credits](circuits/Adelaide_1995.md#geographic-reference-credit).
