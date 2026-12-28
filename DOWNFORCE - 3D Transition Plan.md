# DOWNFORCE | The transition to 3D

**Original proposal · Starting point v0.10 · Proposed first build v0.11**

> **Implementation update.** The [development history](docs/project-history.md) traces the rollout from Goldstone through race weekends and manual driving. The prototype uses [ModernGL](downforce/renderer3d.py), a [pygame-ce interface](downforce/app.py) and a software fallback. See [graphics quality](README.md#graphics-quality) for the available presets and [development](README.md#development) for comparison runs. The schedule and pass conditions below are the original targets. They do not certify performance or platform support.

**Build the race view first.** In a dry 1968 exhibition at Goldstone, follow car 07 through the first bend, switch to wingless 08, then zoom out to find both cars. You should see the wheels steer, the chassis lean and the high wing cast a distinct shadow. You should still be able to read the gaps, change pace and call either driver into the pits.

Use the existing Python simulation and pygame-ce interface. Keep the overhead orthographic camera, which makes it easy to judge gaps anywhere on screen. The garage drawings, timing sheets, contracts and career archive keep their period artwork. Retain the current software renderer as a selectable fallback.

## 1 / What we can reuse

| Already in v0.10 | Next change |
| --- | --- |
| The DF-01 consists of coloured polygons with X, Y and Z coordinates. The current drawing code paints them in a fixed order. | Convert reusable faces to triangles, use a depth buffer to choose visible surfaces and separate moving parts. Rebuild incomplete wheel sides and thin panels where necessary. |
| The simulation supplies position, heading, steering, wheel rotation, pitch, roll and aero settings. | Drive the model from these values. Start with the existing shared wheel rotation. Independent suspension travel and wheel speeds need more simulation data. |
| Players paint a three-colour PNG at 0.5 metres per pixel. The importer also supports height, surface grip, bumps and drainage. | Generate terrain and walls from that same data. No extra modelling work for a player importing a circuit. |
| Six neural drivers, weather, tyre wear, fuel, pit strategy, damage, contracts and saved careers already work. | Feed the renderer a read-only view of a completed physics tick. Keep the same drivers, rules, save format and results. |

The high-detail green 07 with medium front and rear wings contains **956 polygon faces** in the v0.10 drawing code. That count includes four wheels, suspension, bodywork and wings. Many surfaces have painted highlights or only an upper face. The first art pass should inspect them under depth testing before commissioning new models.

## 2 / Proposed releases

Each step should leave a playable build. Treat the version numbers as planning labels. Decide the schedule once the first prototype has measured the cost of drawing a frame on the target machines.

| Build | What the player gets | What must work before we move on |
| --- | --- | --- |
| **v0.11 · First 3D race** | An optional 3D preview inside the existing 1968 Wings exhibition. All six cars on a flat Goldstone circuit. Live steering, wheel rotation, body motion, wing variants and contact shadows. | Finish a dry three-lap race. Change focus, give both drivers different orders, use the map, pause, zoom and pit. The same inputs yield the same timing and classification as v0.10. Record frame times and choose the rendering path. |
| **v0.12 · Circuits** | All twelve circuits and custom PNG imports. Raised barriers, kerbs, grass, trees and period grandstands. Elevation where the player supplies it. | Drive or simulate every venue, including a reversed custom track and a banked test hill. Check the road, gates, walls, spawn and tyre contacts against the simulation. Keep labels visible through scenery. |
| **v0.13 · Race weekends** | Use 3D in practice, qualifying, wet races and the career. Show spray, a drying line and supported damage. Carry the correct colours, numbers and wings from one session to the next. | Run a wet six-car weekend with a pit queue and a retirement. Save in the race and resume under either renderer. Check qualifying order, progress, wing fitments, results and championship points. |
| **v0.14 · Driving and detail** | Solo driving and head-to-head races get the same renderer. Restore tyre marks, north-up and car-up views. Articulate hubs and suspension. Test a slightly tilted inspection view in the garage. | Steering direction, wheel contact, shadows and tyre marks agree with the road at all zoom levels. At race scale a player can tell a bare car, a high rear wing and a low mount apart. |
| **v0.15 · Default and fallback** | Ship a graphics selector with automatic detection, 3D and software options. Offer lower-cost shadows and effects for modest machines. | Verify native Windows and Linux builds, a clean install, an upgrade from v0.10, fullscreen, resize and graphics failure recovery. Enable 3D by default only on configurations that pass. |

### What waits for its own release

A full vertical suspension solver, airborne cars, detached parts that affect other cars, and physically modelled pit-lane traffic each change the race simulation. Schedule them separately with their own save and replay tests. Surface existing punctures and mechanical faults first. Show a detached component only when the simulation can identify the part and its state. Keep ground effect and later technical eras independent of graphics progress.

## 3 / The v0.11 build order

1. **Record the control race.** Fix the circuit, starting order, seed, driver list, car specifications, weather and damage mode. Script a pace change for 07 and a pit call for 08 at specified physics ticks. Log timing gates, laps, incidents, stops, race state and final order. Capture the start and first bend in the software view.
2. **Isolate the race view.** Extract the camera calculations from `scenery.Camera.draw`. Make one projection available to the scenery, cars, number labels and effects. Pass a read-only snapshot into the 914 × 434 race area in `pit_wall.PitWall._view`. Keep the full map, pit service screen and management controls in pygame-ce. Start with a software implementation and prove the refactor preserves the original image.
3. **Run a graphics experiment.** Try ModernGL as an optional dependency. Draw the six cars with a depth buffer above a cached section of the existing landscape. Start with flat paint, one directional light and grounded shadows. Check for missing surfaces, flicker, flipped axes, illegible numbers and doubled highlights. Preserve the v0.10 art for printed pages.
4. **Connect the player controls.** Launch through the existing **W** exhibition route. Add an explicit preview switch. Keep software rendering for unconverted modes and provide a way to force it at launch. Switch back safely if graphics initialisation fails. A failed frame must never restart the race or advance the clock twice.
5. **Compare and decide.** Deliver the playable preview, a matched side-by-side clip, the scripted comparison results and a frame-time breakdown. Keep the renderer optional until its reliability and cost are known.

### Graphics decision

Start with an offscreen OpenGL target through [ModernGL contexts](https://moderngl.readthedocs.io/en/stable/topics/context.html). Copy only the race view back via a [framebuffer](https://moderngl.readthedocs.io/en/stable/reference/framebuffer.html) for the existing pygame-ce canvas. This limits the first integration to the race window.

Time the drawing, pixel transfer, overlay composition and final presentation separately. If the transfer prevents the frame target, compare an OpenGL window that draws the pygame-ce interface as a texture. That alternative requires explicit handling of [pygame-ce display modes](https://pyga.me/docs/ref/display.html), scaling, screenshots, fullscreen and context recreation in `app.py`. Select the simplest path that passes on both platforms. If neither passes, keep the software default and use the measurements to choose the next experiment.

## 4 / Rules for the world and the cars

- **One clock.** Keep physics at 120 Hz. Race speed from 1× through 16× changes the number of steps. Skip drawings when behind. Never discard physics steps to meet a graphics target. Pause, camera changes and display settings must leave car state and random sequences untouched.
- **One coordinate conversion.** The track runs rightward in X and downward in Y. Heading increases clockwise. For a right-handed Z-up renderer use (x, −y, height) with negated yaw and corrected triangle winding. Project labels with the same camera. Use the actual car centre of mass as the pivot.
- **One collision model.** Place axles at +1.42 m and −1.03 m from the pivot and wheel centres at ±0.72 m laterally. Display the existing 4.10 × 1.76 m wall-contact box with its centre 0.35 m forward in a developer overlay. An early wing can extend beyond this box. Preserve the current contact rules until a physics release explicitly changes them.
- **One source of terrain.** Build road edges and barriers from `Track.cells`. A centreline alone loses variable widths and branches. Merge adjacent walls and tile large surfaces. Keep the route, start, direction, timing gates and collision grid under `track.py`. Rebuild generated scenery when the base PNG, layer files or start settings change.
- **Show the suspension honestly.** Sample the road below the four tyre contacts for visual wheel placement. Existing pitch and roll already include grade and banking. Adding those angles again would double the tilt. Label visual suspension travel as an approximation until the simulation tracks individual wheel motion.
- **Keep the race readable.** At full zoom use detailed models. Pulling back should simplify distant wheels, wings and shadows before hiding car numbers. At circuit scale retain the clear position markers. Fade scenery over the cars. Keep the focus car visible in spray.

## 5 / Verification before switching the default

| Check | Proposed pass condition |
| --- | --- |
| Race integrity | Run matching seeds and tick-indexed commands in software, 3D and without drawing on the same machine. Compare car states at fixed ticks, lap times, incidents, stops, order and points. Investigate any difference before shipping. |
| Period accuracy | Check the 1967 bare car, 1968 high rear, 1968 front and rear pair, and 1969 low mounts. Check different angles for 07 and 08, all three liveries in a race, and the saved grid after reloading. |
| Geometry | Overlay wheel centres, wall cells and timing gates at several zoom levels. A 20-pixel road measures 10 m. Check a crest, bank, reversed start and narrow chicane. All twelve bundled circuits currently lack height maps, so include a dedicated height fixture. |
| Performance | On named Windows and Linux reference PCs, log hardware, driver, resolution, load time and peak memory. At 1× target 60 fps at 1280 × 768, with 95% of frames at or below 16.7 ms. Also test a reduced-effects mode targeting 30 fps. These targets await measurement. |
| Fast simulation | Measure real seconds per simulated lap at 1×, 4× and 16×, plus unattended races. Report actual speed separately from graphics frame rate. Delegation, training and benchmarks must run without opening a graphics context. |
| Recovery | Test paused saves across both directions, missing graphics libraries, failed context creation, focus loss and fullscreen changes. Run the packaged game on real GPUs as well as the existing dummy-display smoke test. |

**Suggested test venues.** Goldstone for repeated timing runs, Mozarelli for wing and shadow comparisons, Mizuki for a larger map, and a small custom hill for tyre contact. Include both dry and wet conditions before rolling out career support.

## 6 / Implementation map

| Area | Starting points |
| --- | --- |
| Race view and overlays | [pit_wall.py](downforce/pit_wall.py), [session_board.py](downforce/session_board.py), [scenery.py](downforce/scenery.py), [app.py](downforce/app.py) |
| Geometry and car state | [car_art.py](downforce/car_art.py), [vehicle.py](downforce/vehicle.py), [aerodynamics.py](downforce/aerodynamics.py), [identity.py](downforce/identity.py) |
| Tracks and manual driving | [track.py](downforce/track.py), [drive.py](downforce/drive.py). Move tyre marks out of the current software landscape cache before migrating manual driving. |
| Session effects and pit service | [rain_art.py](downforce/rain_art.py), [damage_art.py](downforce/damage_art.py), [pit_art.py](downforce/pit_art.py) |
| Verification | [Race benchmark](tools/benchmark_gp.py), [wing benchmark](tools/benchmark_wings.py), [race save tests](tests/test_race_save.py), [art tests](tests/test_car_art.py), [packaging](tools/package.py) |

The [design interview](DOWNFORCE%20-%20Design%20Q%26A.md) records the key choices in answers 22C, 49B, 50C, 51B, 54A, 55C, 56B, 64A and 65C. The [game design](DOWNFORCE%20-%20Game%20Design.md) explains how the longer-term physics and management systems fit together.
