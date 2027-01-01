# Adelaide source recipes

The current native exporter reads these editable polygon meshes and paint paths directly. It rebuilds DF89GL03 with a native C++20 tool from the source recipes, the original Adelaide JSON and elevation surveys, the original art PNGs and the Sigma driver source mesh. Carry this directory beside the baked asset inputs in assets/adelaide-source.

| Source | Contents |
| --- | --- |
| city.npz | Adelaide CBD primitive faces and finishes. |
| furniture.npz | Survey-relative circuit faces, foundations, spectator anchors, wall print placement, lamp, kerb, foliage and cloth material attributes. |
| grandstand-walks.npz | The original ticket-linked timing parameters for aisle trips. |
| grandstand-motion.json | Ticket, seat and staircase links for 865 original spectator trips, including departure and return schedules. |
| public-footpaths.json | Routes, dwell times and concession schedules for 170 fan, vendor and customer paths. |
| public-performers.npz | Original public character and prop mesh streams, gait and refreshment poses, and paired transaction poses. |
| district-paths.npz, park-paths.json | Road, park, river, building and circuit plan drawing paths. |
| ground-planting.npz, ground-paths.json | Original planting locations, roadside paving and plan artwork. |
| paving-paths.json | Asphalt repairs, loose rubber, race-grid marking paths and underlying street paint strokes. |
| cars.npz | Shared DF-89 polygons, constructor liveries, chassis part assemblies and Sigma neutral pose binding. |
| crowd.npz, trackside.npz | Spectator poses, local race crew and gantry meshes, and the original crew assembly transforms. |
| cockpit.npz, instruments.json | Thirteen cockpit geometry sets and plate drawings including digital and analogue instruments. The native solver generates the grip matrices. |
| posters.json | Print sheets referencing the original artwork or specifying the original paper tones, lettering, shapes and mirror layout. |
| font-raster/ | Original native SDL2 2.32.10 and SDL_ttf 2.25.0. The latter includes FreeType 2.13.3 and HarfBuzz 8.5.0. Licenses accompany the two DLLs. Fonts come from the local Windows Fonts folder. |

These local recipes were migrated once from the original Downforce source authoring functions. They preserve source polygons, positions, material attributes, original paint commands and artwork links. The migration did not read an Adelaide.dfpack. Existing survey, art and model inputs remain recoverable in their original project paths. Mesh assembly, tessellation, skinning, texture rasterization, culling, GPU shadows, five-face reflection probes, arm inverse kinematics and pack generation all run natively.

After [building the tools](../../docs/native.md#build-and-test), run this from the project root to bake a separate asset pack. The example uses the `Games\DFPACK` mapping in `K:\Archive\ARCHIVE_SPEC.md` and a unique [job folder](../../docs/project-history.md#archive-layout).

```powershell
$job = Join-Path 'K:\Archive\Games\DFPACK\Downforce\tmp' ('Native export ' + [guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path $job | Out-Null
.\build\native\DOWNFORCE-Export.exe --source . --out "$job\Adelaide.dfpack"
```

Use `--art` to supply recipes from another folder. The default is `assets/adelaide-source` under the `--source` directory. The game reads the finished pack alongside the shipped data files.

The release places `grandstand-motion.json`, `public-footpaths.json` and `public-performers.npz` under `data` beside the Adelaide pack. They were migrated from the archived Python project dated 29 December 2026. The native renderer uses the race clock to place spectators, animate reactions and pass props between people. The ticket file uses the spectator seat order from the matching Adelaide pack.

## Demo garage

The release copies `downforce/data/garage_1989.npz` alongside the Demo driver model. The source for this one-time artwork export is the archived Python project from 29 December 2026. The native renderer runs the poses, gaze, dispatch and TV timing on the race clock.

* `index[13,15,14]` selects the mesh for each constructor, job and body part. Constructor order follows cars 7–32 in pairs. Each job in `crewJobs` uses the role and variant from `adelaide_rest.uniform` and the summer workwear from `crew_rig.rig(role, team.base, False, variant, pit=True)`. The order is torso, head, then shoe, shin, thigh, upper arm, forearm and hand for the left side followed by the right side.
* `props[42]` selects the folding stool, TV cabinet and 40 cels from `garage_anime.picture`. Both sets play frames 0–23 twice and 24–39 once at eight exposures per second.
* `offsets` gives the start and exclusive end of each unique triangle stream in `vertices`. Each vertex has ten float32 values for position, normal, RGB and specular strength. The index arrays and offsets use uint32. Identical meshes share a single stream across jobs and teams.
