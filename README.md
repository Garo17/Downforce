# DOWNFORCE

**A classic Grand Prix racing manager · v0.15.0**

Found a two-car constructor in 1967. Hire drivers, set a target for the design office and manage both cars from the pit wall. Six neural drivers contest each round of the Grand Prix One championship. In 1999, review what your team achieved and decide whether to retire or keep racing.

In the [full GP1 campaign](docs/gp1-campaign.md), the first wing could come from a rival. Ask your engineers to compare it with a suspension change. Test both on the same fuel and tyres at two circuits. If you can afford only one prototype, which driver gets it?

## Start here

Open `DOWNFORCE.exe` on Windows, run `./DOWNFORCE` inside the extracted Linux folder or [run from source](#run-from-source).

**Start a campaign.** Press **K** in the garage. On the founding page, set your team and race distance, then press **F4** for the full campaign. Sign the charter with **Enter**. The game races forty historical heats before your first winter. Allow several minutes. **Esc** saves your place. If you have a career, **K** reopens it and **New Career** takes you to the founding page. For a faster start in 1967, choose **Quick Career** there.

**Try a race.** Press **3** in the garage. You'll manage cars 07 and 08 for three dry laps without affecting a saved season. Press **Space** to pause, **1** or **2** to follow a car and **B** or **N** to plan its stop. To drive yourself, start with **Space** in the garage.

| I want to… | Where to start |
| --- | --- |
| Found a constructor | [GP1 campaign and controls](docs/gp1-campaign.md) · [Create a data pack](docs/modding.md) · [Driver training](docs/driver-learning.md) · [66 design decisions](docs/campaign-roadmap.md) |
| Run a team | [Garage keys, championship and career](#get-on-track) · [Chassis flex](#test-chassis-flex) · [Materials](#build-a-monocoque) · [Parts](#manufacture-and-inspect-parts) · [Research](#research-an-experimental-design) · [Factory](#manage-the-factory) · [Technical Office](#run-the-technical-office) · [Race strategy](#work-with-a-race-strategist) · [Pit crews](#manage-your-pit-crew) · [Race engineers](#work-with-your-race-engineers) · [Team politics](#choose-your-number-one) · [Team relations](#manage-team-relations) · [Driver psychology](#coach-both-drivers) · [Driver fitness](#manage-driver-fitness) · [Steering](#manage-the-steering-rack) · [Hydraulics](#manage-hydraulic-pressure) · [Electrical systems](#manage-the-charging-system) · [Fuel delivery](#keep-fuel-flowing) · [Ignition faults](#diagnose-an-ignition-fault) · [Fuel and timing](#tune-the-mixture-and-ignition) · [Engine development](#develop-and-test-an-engine) · [Engine contracts](#choose-an-engine-supplier) · [Race weekend](#run-a-3d-race-weekend) · [Saves](#saves) |
| Get behind the wheel | [Driving controls](#drive-the-df-01-in-3d) · [Car inspection](#inspect-both-cars) · [Circuit guide and Adelaide](#choose-a-circuit) |
| Build a track | [Paint a circuit](#paint-a-circuit) · [Track Designer](#design-a-circuit-in-json) |
| Compare the eras | [Wind tunnel](#run-a-wind-tunnel-test) · [Wing test](#a-first-experiment) · [Ground effect](#race-the-ground-effect-era) · [Turbo rules](#race-the-turbo-era) |
| Set up both cars | [Suspension](#set-up-the-suspension) · [Alignment](#set-wheel-alignment) · [Brakes](#set-up-the-brakes-on-cars-07-and-08) · [Gears](#set-up-the-gearbox-and-differential) · [Cooling](#manage-engine-cooling) · [Lubrication](#manage-engine-lubrication) · [Engine inventory](#manage-weekend-engines) · [Engine wear](#inspect-the-engine) · [Starts](#plan-a-grand-prix-start) |
| Plan a stint | [Tyre allocation](#manage-a-weekends-tyre-allocation) · [Pressure](#set-cold-pressure-and-read-the-hot-tyres) · [Wear](#read-the-tyres) · [Damage](#inspect-tyre-damage) · [Track grip](#read-the-track-and-time-qualifying) · [Heat](#choose-a-start-time-and-read-the-heat) |
| Explore the simulation | [Sound Lab](#try-the-sound-lab) · [Development and benchmarks](#development) |

## Test chassis flex

Press **F6** in the Career Team Office, then **V** to open the Torsion Rig. Choose **7 / 8** to inspect each car. The standard chassis is a reference on the rig and keeps its original on-track handling. Build a monocoque in the Materials Lab to enable structural dynamics and strain gauges for that car.

- **← / →** change the applied torque by 500 Nm, from −6,000 to +6,000. The bench holds the rear bulkhead fixed. It measures twist in degrees and compares fitted stiffness with the original in Nm per degree. The drawing exaggerates twist for visibility.
- **↑ / ↓** select 1,000, 5,000 or 10,000 virtual load cycles. The forecast shows how much life would remain. Red zones exceed the local proof load. The simulation is free and leaves the tub untouched.
- **Backspace** during practice, qualifying or a race pauses the session to compare both cars. The pit wall shows live twist on the car you follow. Inspect fore and aft movement, lateral movement, peak loads, fatigue and impact losses. Press **Backspace** or **Esc** to return.
- After classification, return to the rig to inspect the previous race’s peak twist and the most stressed area. In Materials, **K** repairs a worn tub once. Changing suspension parts in the pits cannot restore the shell. Below 30% remaining life the team withdraws the tub after the race. Below 20% during a race the chassis can fail when failures are enabled.

The physics model couples front and rear roll through a damped torsional spring. The reaction at each wheel depends on spring and anti-roll bar settings, dampers and the road under that tyre. Built tubs use the factory suspension when no custom setup is fitted. Twist affects camber, contact forces and tunnel sealing. Large deflections can strain the suspension mounts and unsettle the driver.

Weekend mileage, race load cycles and impacts reduce the stiffness carried into the next round. Older saves retain fitted shells and start with zero stored twist. The stiffness curves, service limits and inspection findings are game calibrations. Run `python tools/benchmark_structure.py` to repeat a kerb test and a Goldstone weekend.

## Build a monocoque

Press **F6** in the Career Team Office, Factory, Development, Research or Parts Store. The standard 64 kg tub needs no servicing. Older saves keep their existing cars, orders and suspended weekends.

1. Choose **1–4** for riveted alloy, bonded aluminium honeycomb, glass fibre or carbon fibre. Use **← / →** to change the skin thickness or fibre lay-up. The drawing shows one half of a symmetric ply stack. Diagonal pairs carry shear and transverse plies spread the load. Glass fibre opens in 1974. Carbon fibre opens in 1981 with a level 1 Materials lab. Upgrade it in winter through **F**, **Tab**, **4**.
2. Press **Enter** to test a sample. One test qualifies that construction for both cars for the season. The designer, fabrication shop, lab, Chassis and Reliability knowledge and a race-proven chassis study improve quality. Each batch varies by up to six points. The result stays fixed when you reload.
3. Press **T** to compare its bend test with riveted alloy. The curve shows load against deflection. A steep rise means a stiff panel. The peak marks the onset of damage. A sharp drop means the specimen carries little load after that point. Press **T** again for the car figures. The grip and mass changes are relative to the standard car. A lower impact load protects suspension mounts in a crash.
4. Select **7** or **8**, press **Enter** to review and **Enter** again to sign. Each order replaces one tub. Winter builds fit immediately. In season, Chassis and Reliability share a factory slot and your existing tub races until delivery. Experimental designs and manufactured parts still apply to each car.
5. Mileage and impacts reduce tub life. Worn tubs lose grip and pass more of a hit into the suspension. The service interval assumes clean running. Press **K** and confirm for one repair per tub. Below 30% life the team withdraws it and fits the standard chassis. Every winter brings fresh standard tubs and new samples.

The unlock dates, weights, loads and service lives are game calibrations. Run `python tools/benchmark_materials.py` for a two-car weekend with different constructions.

## Manufacture and inspect parts

Press **F7** from Team Office, Development, Factory or Research in Career. Each winter you receive two certified assemblies and one spare for each available part type. Wings join the register when your team builds its first wing. Engines still use their own season inventory. Older saves receive the same starting stock without disturbing active orders or suspended weekends.

1. Use **1–4** to select gearboxes, suspension, brakes or wings. Use **Up / Down** to select a serial. Each department can hold six active assemblies. The right-hand card shows remaining life, mileage and inspection history.
2. Press **N** for a new part. Compare methods with **Left / Right** and confirm with **Enter**. Standard work takes 140 units. Precision takes 240 and has tighter tolerances. A rush order takes 70 with more risk of rejection. The quote shows the price, odds and predicted delivery. **Escape** cancels before signing.
3. Use **I** for a £2k inspection. Parts above the game’s 40 µm tolerance fail inspection. You can race an untested part, but a hidden fault reduces performance and can accelerate damage. A failed part is withdrawn on inspection or after use. Rework it with **K** or permanently scrap it with **X**, then confirm. Each part can be reworked twice. Rework includes certification and keeps the mileage.
4. Fit the selected part to car **7** or **8**. The previous one goes back into stores. Pack one spare per car with **[** or **]**. Select it and press **U** to unpack. Decisions lock during a saved weekend.
5. The first matching pit repair fits that spare. Gearbox, suspension and brake jobs use their own parts. A stop that replaces every fitted wing uses a packed wing assembly if available. An individual wing swap on a two-wing car uses a like-for-like replacement. The certified spare stays on the car after the Grand Prix. No stock is consumed on a restart.

New parts benefit from design upgrades, proven experimental work and better factory facilities. Production competes for the same department and factory slots as development and research. Winter orders arrive immediately. In season, the factory works between Grands Prix, including delegated races. Manufacturing tolerances improve in 1975, 1985 and 1995.

The build score combines manufacturing accuracy, specification and wear. The standard score is 80. Gearbox quality affects drive efficiency, suspension affects grip, brakes affect stopping effort and wings affect aerodynamic efficiency. Parts below 25% life come off the car. At zero they are scrapped. If stock runs short, the team fits a certified spare or falls back to a lower-performance loan assembly. The ledger records changes.

Mileage includes running across the weekend. Mileage after a pit change is estimated from lap distance. Wing wear tracks damage to the fitted wings. The prices, limits and manufacturing eras are game calibrations.

Run `python tools/benchmark_production.py` to check a three-lap race with a travelling spare, a factory delivery and a save reload.

## Research an experimental design

In Career, press **R** from Team Office, Development or Factory. Try **3** for Powertrain, then **Right** for Radical. In a 1967 winter you can fund a set of short-skirt pistons, compare them at Goldstone and enter one car with the experimental engine.

1. **Choose a brief with 1–5.** Each of the five departments offers one project per season. New ideas appear through 1999. Use **Left / Right** to compare Evolution and Radical. Radical costs more and carries both a higher chance of a breakthrough and a higher risk of a setback.
2. **Press Enter to review, then Enter to fund.** Escape cancels the review. The technical director, chief designer, department output and knowledge influence the odds at signing. The result is fixed for that brief and approach. Winter builds are immediate. In season, each project needs a free department and a factory slot. Results advance the build, even in delegated races.
3. **Inspect the prototype.** A setback halves the targeted benefit and adds five wear points. A breakthrough increases the benefit by about 30% and removes two points. Extra weight or wear in the original brief still counts. The initial part carries seven more wear points for testing and race validation. The screen shows the current net change. One wear point adds 0.01 to the car's wear multiplier.
4. **Press T for an optional £4k test.** A neural driver runs two dry flying laps at the next circuit using the same driver settings, fuel, tyres and car 07's wing and floor. The first lap uses the team's standard design and the second adds only the selected prototype. A negative difference means the prototype was quicker. This controlled test uses the reference engine model, so race trim, weather and supplier effects can change the result. Completing it once removes four wear points and adds two knowledge points. Escape cancels an unfinished test for free.
5. **Use 7 or 8 to fit or remove the part.** Each car has one experimental slot. Fitting a different design replaces the current one. Finish a Grand Prix with the part to remove the last three provisional wear points and release a second copy. A retirement earns no sign-off. You decide whether to fit it to the other car.

Research closes during a saved weekend. Prototypes last one season. The next winter brings fresh briefs while departmental knowledge and technical experience carry over. Existing careers open with empty research slots. The figures and dates are game calibrations.

Run `python tools/benchmark_research.py` to compare a prototype with the standard build, then follow both cars through two race weekends and a save reload.

## Run a wind tunnel test

Press **W** in the garage, choose the circuit, then press **N** for a free exhibition test. In Career, open **Factory → Wind Tunnel** with **F** then **N**, or press **N** from the wings desk. Build your first wing from the Wings desk in 1968 or later. The factory accepts tests between race weekends.

1. Select **1** or **2** for car 07 or 08. Model A is its trim on the setup sheet. Click the front and rear settings for model B, or cycle them with **↑** and **↓**. Each car has its own candidate.
2. Press **Enter** for nine readings from 100 to 300 km/h. **Esc** cancels without charge during the sweep. **Space** finishes it immediately.
3. Use **← / →** to inspect each speed and **Tab** to switch between downforce and added drag. The gold curve is A and the green curve is B. The right column shows B minus A. Front percentage is the proportion of added load on the front axle.
4. Press **T** on the report for matched flying laps with the same driver, car, floor, tyres and fuel. Compare sectors, corner speeds and top speed. **Esc** returns to the tunnel report. The separate **T** test on the wing setup sheet still compares wings with a bare car.
5. Choose **Use model B** to stage the tested trim on that car, then **Apply both** in Career to save the pair. Leave the report with **Esc** to keep the original trim. **L** opens the latest 24 tests. Old reports remain readable after the race or a hardware change.

| Facility | Sweeps per round | Fee | Force resolution |
| --- | ---: | ---: | ---: |
| Rented | 1 | £6k | 25 N |
| Level 1 | 2 | £4k | 10 N |
| Level 2 | 3 | £3k | 5 N |
| Level 3 | 4 | £2k | 2 N |
| Level 4 | 5 | £1k | 1 N |

Every completed career sweep adds two points of Aerodynamics knowledge up to 100. The opening test window includes winter and lasts until the first race result. A repeat of the same test within a window reopens the report without another fee. Track validation is included.

The animated smoke traces are illustrative. The instruments use the race wing equations and, where fitted, the 1977–82 ground-effect floor at its selected ride setting. Readings cover added forces on a level surface in straight flow. They exclude body and cooling drag. Lap tests also include braking, cornering and the driver's response, so a more efficient wing can still lose time on the circuit.

## Manage the factory

In **Career** press **F** from the team office or Development. **Tab** switches between Departments and Facilities. Use the numbered rows or **↑ / ↓** to select an entry. **Enter** reviews a change, a second **Enter** approves it, and **Esc** cancels.

* In winter, choose Junior, Engineer or Senior with **← / →**. Use **H** to recruit or **X** to dismiss. Each department must keep one engineer.
* Between weekends, use **M** to transfer the selected grade. Choose a destination with **[** or **]**. The review shows any revised fit rounds. Work already done stays with the department.
* Press **D** to place a works order. For two simultaneous builds, upgrade the design office to level 1 before registration. Order an engine and chassis, then try moving a senior engineer to Powertrain. The factory updates progress when the race result is recorded.
* Each constructor project uses one slot. The two wing routes share Aerodynamics, and the two cars share the delivered design. Individual engine specifications still use the separate dyno programme. Orders must be ready in time to race.

| Department | Work | Facilities |
| --- | --- | --- |
| Aerodynamics | Wings and refinements from 1968 | Wind tunnel improves pace and wing quality |
| Chassis | 70% of chassis build pace | Machine shop and fabrication |
| Powertrain | Base engine development | Machine shop and engine dyno |
| Suspension | 30% of chassis build pace | Suspension rig |
| Reliability | Durability and brake conversions | Materials lab |

A department at 100% output completes one round of standard work per Grand Prix. Standard and twin-step orders require two rounds of work at that pace, fast-track orders one. Staff grade, knowledge, morale, fatigue and equipment change the forecast. Busy teams tire, idle teams recover and completed projects build knowledge. The design office adds capacity and speeds every department. Levels 3 and 4 open in 1978 and 1990, with space for up to 210 engineers and four independent orders.

The initial ten engineers cost £15k a year, covered by the core factory grant. Junior, regular and senior engineers earn £1k, £2k and £3k respectively. Each facility level costs £1k a year to maintain. The ledger reserves the amount above the grant for year end. Signing fees and construction bills are paid immediately. Check the new annual commitment before spending the winter budget.

## Run the Technical Office

From the garage, open Career with **K**. Press **G** in the team office or Development to meet your technical director and chief designer. Each constructor starts with a pair. Press **1** or **2** to choose a role and **↑ / ↓** to compare candidates against the incumbent. Press **Enter** to review the appointment, then **Enter** again to sign or **Esc** to cancel. You can hire at founding and during winter. Once registered, the pair stays in place for the season.

A hire costs the quoted fee and lowers cohesion by 12 points. Both specialists gain experience and the team recovers cohesion on delivery. A director with strong leadership helps a new pairing settle sooner. Check the fee against the money left for the car.

Press **D** for Development. Choose **1** for engine, **2** for chassis or **3** for reliability. Compare the three quotes for both cars, then press **Enter** to approve the selected build.

| Build | Gain | At 100% output | What affects the price |
| --- | --- | --- | --- |
| **1** Standard | One level | After two rounds | Current level and any brake conversion |
| **2** Fast track | One level | After one round | Better planning lowers the rush premium |
| **3** Twin step | Two levels | After two rounds | The designer's speciality, integration, budgeting and cohesion increase the saving over two separate builds |

Winter builds fit immediately, so fast tracking opens at registration. At 100% output a fast-track order before round one is ready for round two. A twin step ordered at the same time would be ready for round three. The starting workshop takes one order at a time. Expand the design office to run projects in parallel. From 1968, aerodynamics and integration also affect wing quality. Rival designers favour their own specialities while catching up in weaker departments.

## Work with a race strategist

Press **P in the garage** to try six laps at Goldstone in 1996. Both team
cars are booked for lap two. Press **Esc**, then **R**. Open **7** during
the first lap to check the expected queue. Accept the later stop on one
car or keep the original plan and compare the pit losses on **8**.

Press **7** on the grid or pit wall to review both drivers. The clock pauses
while the report is open. Each button changes only its own car. Closing the
report leaves the plans alone. Use **Pit Plan** for manual changes. Your
strategist estimates tyre life, fuel range, stopping windows and the traffic
ahead of a projected rejoin. An undercut brings a stop forward to attack on
fresh tyres. An overcut delays it for clear air. Cover responds to a rival
who has already stopped. Fuel saving selects lean mixture and conservative
pace. Advice can be wrong, particularly under pressure and in changing rain.

In the **career Office**, press **I** to review your strategist or recruit
a specialist at founding or during winter. A hire has a one-time fee.
Experience grows each round. The game's equipment progresses from pit boards
to timing computers in 1976, telemetry in 1986 and race simulation in 1994.
Later equipment improves timing accuracy, forecast range and response time.
Rivals and delegated teams act on their own forecasts.

## Manage your pit crew

Press **U in the garage** for a dry 1995 exhibition. On Goldstone, leave the
crew on **Normal**, press **Esc**, then **R**. Both cars pit at the end of lap
one. Watch the wheel correction and the queue, then try the same race on
**Careful**. The same random draw applies on each attempt.

Press **8 during a weekend** for the pit crew desk. Choose **Careful**,
**Normal** or **Attack** for both cars. Service timing locks at pit entry. The dry
estimate covers a clean four-wheel change. Extra work, rain and consecutive
stops affect the actual service. A wheel nut, jack, fuel coupling, repair or
release mistake puts the car on hold while the crew corrects it. The other
car has to wait for the shared box. Check the desk for the responsible
mechanic, correction time and total loss including lane time and traffic.

If a wheel nut jams, the crew retries before removing any wheels. When the
retry fails and the original set is safe, the race pauses for your decision.
Press **8** and choose **Keep Working** to fetch the backup gun, or
**Release on Current Tyres** to retain the set after a wheel check. Fuel and
repairs still go ahead, and the other car can take the box sooner. If the
original set is unsafe, or you resume without choosing, the crew uses the
backup gun.

As a car approaches its pit entry, the crew brings its assigned set out of
the garage. The crew desk shows the car, set and preparation status. For a
double stack, the crew brings out both sets while the cars still share one
box. A late call can leave the car waiting at its marks. The crew usually
returns a wrong set before fitting it. If they miss the mistake and release
the car, the crew desk shows what was fitted alongside the original order.
Use **Stay Out** to keep racing on the fitted set or **Box for Correct
Tyres** to book the original set for the next available stop. An AI-driven
teammate can occasionally box on a crossed call and be waved through. The
booked car keeps its stop and reserved set.

In the **career Office**, press **U** to manage six working positions and two
reserves. Swap tired mechanics out or restore a specialist to their duty.
Choose one session between rounds. A speed drill costs £4k and builds
cohesion, safety checks cost £3k and improve precision and composure, and
rest is free. Training adds fatigue. Rest helps morale and recovery.
Assignments and training lock once the weekend begins. Experience, mistakes,
morale and fatigue follow each mechanic. All three teams run their own crews.

## Work with your race engineers

Press **9** in the garage for the 1993 exhibition. At Goldstone, Nora Vale
knows Kit Arden well. Theo Lane and Luca Bellini are still getting to know
each other. Compare their suggestions, swap the engineers and apply a pressure
setting to just one car. Press **Esc**, then **R**. Once the lights go out,
press **9** again to compare the two pace calls. The garage exhibition is
independent of your career.

### Run the personnel office

Press **P** in the career office. **7 / 8** selects a car. Browse the current
engineer and four free agents with **Up / Down**. Choose a one to three year
term with **Left / Right**. Press **Enter** to review and again to confirm.
Use **Esc** to cancel. **S** reviews an exchange of assignments between
weekends. Opening a weekend locks the pair until you finish it or discard
the checkpoint.

* The two in-house posts are covered by team overheads, including in older
  saves. You can guarantee an engineer a longer stay on paid terms.
* Sign and renew in winter. A term includes the current year. The first
  salary is payable on signing, with later years charged each winter.
  Replacing a contracted engineer also costs the remaining guaranteed pay.
  An expired deal must be renewed before registration to keep that engineer.
* Chemistry follows each driver and engineer. The same pair can work
  together again after a car swap. They gain experience and improve skills
  as results are recorded, including delegated rounds.
* Broken promises, lost time in the pit queue and preferential treatment
  can cost morale and loyalty. When guarantees end, disaffected engineers
  may leave for a rival. Close partners can follow a driver who signs with
  another team. Vacancies are filled in-house. Check the ledger in winter.

### Read the engineering brief

**9** opens the engineers during a race weekend. On the tyre detail screen
it retains its existing comparison function.

* At the practice or qualifying briefing, **Use pressures** changes that
  session's four cold settings. On the race grid it changes the opening
  stint only. After at least half a lap, engineers use the measured gain
  on each wheel to suggest a trim for matching dry or wet conditions.
* During the race, compare fuel range, tyre life and the distance to the
  next stop. **Call Save**, **Normal** or **Push** changes that driver's
  pace. The pit plan and mixture stay in your hands. A possible fault is
  an engineer's opinion. Check actual damage on **H** before ordering repairs.
* Technical ability and experience shape setup and diagnosis. Strategists
  judge the margin to the next stop. Communication, understanding and
  composure affect confidence, pressure and cooperation with orders.
  Individual engineer calls carry a surname on the radio strip and a
  distinctive synthesised voice. Team broadcasts retain the shared voice.

## Choose your number one

Press **Page Down** in the garage to try the 1991 Goldstone dispute. Kit Arden
has 36 points to Luca Bellini's 27, but Bellini has the number one contract.
Try **Equal status**, **Back for the title** for 07 and **Reassure** for 08.
Press **Esc**, then **R** to race. On **Page Up**, tell 07 to **Hold**.
Reopen **Page Down** to see how Arden reacts. Restart and let him race to
compare the result.

In a career, choose **Equal status**, **07 Number One** or **08 Number One**
when you register the cars in winter. Registration fixes that agreement for
the season. During a weekend, use **Page Down** to set a race policy before
the start. The weekend policy resets to the signed agreement next round.
Changing it can cost trust. A delegated team asks number two to avoid fighting
the other car. When managing the race yourself you still call the strategy.

Each driver gets one private meeting per weekend. Hover over a choice for its
effect. A meeting can take place before the start or during the race.

| Decision | What the driver expects |
| --- | --- |
| Reassure | Less frustration and more trust. |
| Demand professionalism | A cleaner fight between teammates and better cooperation. |
| Promise an upgrade | In career rounds 1–9, fit a newer engine specification on this driver's race grid within three rounds. Building it or fitting it only for practice doesn't count. |
| Back for the title | Protect this driver from hold orders and permanent swaps for this race. |
| Issue a warning | Stronger compliance this weekend at a cost to trust and morale. |
| Allow free racing | Release both drivers from team orders and avoid holds and permanent swaps for the rest of the race. |

Title support and free racing are mutually exclusive. An accepted hold order
or a permanent sacrifice breaks the affected promise. A temporary place loan
is fine if the position is returned. A refusal leaves the promise intact.

Drivers notice salary gaps, engine specifications, waiting for the other car's
pit crew and clashes with their teammate. Dissatisfaction can raise pressure,
make a driver race harder and lead to refusals. Unhappy drivers ask for better
terms over winter. Rivals can pursue an alienated driver whose deal expires.
Guaranteed years are honoured. Older saves start on equal terms.

Run `python tools/benchmark_politics.py` for the Goldstone comparison.

## Manage team relations

Press **Page Up** in the garage to try a 1989 race with two teammates who have
already clashed. At Goldstone, press **Esc**, then **R** to race. Open **Page Up**
again and ask **07** to **Let by**. After the refusal, choose **Clear the air**
and **Lend place**. Close the panel with **Esc** to let them race. Once **08**
has passed, reopen it, choose **Give back** on 08 and let them complete the swap.

During a regular weekend, **Page Up** shows each driver's trust in the team and
their history with the other five drivers. **Insert** opens driver psychology.
Orders are available during the race, including the countdown.

- Close, clean battles build respect and rivalry together. Contact costs respect.
  A familiar rival nearby can increase pressure and make a driver race harder.
- Drivers who distrust the pit wall may reject **Hold** or **Let by**. **Clear the air**
  eases tension once per driver per race. Trust also affects the response to coaching.
- **Let by** requests a permanent swap. Repeated sacrifices cost trust.
  **Lend place** promises the position back. The promise starts when the cars swap
  on track. Use **Free to race** to withdraw a pending request.
- Once a place is owed, return it on track or get the original lender ahead by
  the flag. Keeping the promise builds trust. Breaking it hurts morale, trust and
  respect. A retirement cancels the agreement. Only one loan can be completed per race.

Championship sign-off carries relationships to the next round. In a career,
rivalries cool over winter and follow the drivers through transfers. Trust starts
afresh when a driver joins a different team. Older saves start with a neutral grid.

## Coach both drivers

Press **Insert** or click **Mind** in the garage for the **1988 pressure test**. Kit Arden in 07 starts under pressure. Luca Bellini in 08 is frustrated. Press **Esc**, then **R** to race. Open **Insert**, give Arden **Calm down** and Bellini **Stay focused**, then close the panel. Give them a few corners and check back. The exhibition uses your selected circuit and leaves career progress untouched.

During a race weekend, **Insert** pauses the session and opens both drivers' reports. Read the track cue alongside the driver's words and the engineer's assessment. Practice and qualifying are for observation. In the race, give either active driver one instruction at a time. A call lasts 45 seconds of race time. Wait 12 seconds before giving a new instruction to the same driver. You can cancel immediately with **Leave alone**.

| Call | When to use it |
| --- | --- |
| Encourage | Help a shaken or hesitant driver regain confidence after a mistake. |
| Calm down | Lower mental pressure and ease frustration when a rival closes in. |
| Apply pressure | Ask for a more committed attack. The extra pressure can cost precision. |
| Stay focused | Reduce distraction and frustration without changing your pace order. |
| Bring it home | Leave more margin and favour a safe finish. |
| Leave alone | Withdraw your advice and let the driver make decisions independently. |

All six drivers react to traffic, missed opportunities, contact, bad laps, weather, car trouble and the championship fight. Reactions depend on hidden personality traits. Watch for a reluctant reply, which means the instruction has less effect. Pressure can delay braking and throttle responses, disturb steering and change which overtaking gaps a driver will take. Physical fatigue amplifies these errors. Launch plans, collision avoidance, mechanical protection and explicit team tactics retain priority.

The radio plays pre-rendered Kokoro clips. A driver's pace of speech changes under stress. Urgent warnings take priority, and orders work with sound muted. Some pressure fades between outings. Confidence and morale carry between rounds and returning drivers keep part of their form over winter, including after a transfer. Older saves start with neutral psychology.

Run `python tools/benchmark_psychology.py` for a controlled comparison, a six-car Goldstone race and a save check. The model is tuned for the game's shorter races.

## Manage driver fitness

Press **End** in the main garage for the **1986 stint test**. Car 07 starts with a hot, tired driver and manual drinks. Car 08 starts rested with automatic drinks. Press **Esc** and **R** to race. Press **End** again to compare both drivers. Try **Save** and **Drink Now** on 07, then close the panel to let the drivers continue. This exhibition uses the selected circuit and leaves career progress untouched.

During any race weekend, press **End** or choose **Driver** to inspect your two drivers. Opening the panel pauses the simulation. Practice and qualifying readings are available for inspection. Race orders apply to each driver individually.

- **Before qualifying**, choose a 0.4, 0.8 or 1.2 litre bottle. The standard 0.8 litre load is included in the car weight. A larger bottle adds 0.4 kg and a smaller one saves 0.4 kg. Bottles refill between sessions. The size locks once qualifying sets the grid.
- **During a race**, choose **Save**, **Normal** or **Push**. These are the same pace orders as on the pit wall. Save eases the physical load. Push demands more effort and can cost precision later.
- **Drink Now** delivers up to 100 ml. Absorption takes time and the driver needs a 25-second break before another sip. **Auto Drink** takes a sip when the driver has lost enough fluid. Hydration indicates remaining reserve in the game. Sweat loss counts all fluid lost this session, including fluid since replaced.
- **Watch the body diagram** for arm fatigue from steering effort, leg fatigue from braking, and neck fatigue under sustained lateral and braking loads. Check **Home** to review the steering ratio and available assistance. Engine heat, sunlight, speed and rain affect cockpit temperature.
- **Focus loss** slows neural control reactions, adds steering corrections and affects braking consistency. Tired drivers also take longer to shift and can miss gears. Power steering and paddles reduce the relevant demands. Mechanical failures off still allows fatigue to build.

All six drivers have distinct levels of strength, endurance, heat tolerance, concentration, recovery and experience. They carry some fatigue into the next session after resting. The pit board and team radio report developing problems. Older race saves pick up existing arm fatigue from the steering rack.

The physiology values and recovery rates are gameplay estimates for short GP1 races. Run `python tools/benchmark_physiology.py` to compare driver loads, check a race restart and follow the two drivers at Goldstone.

## Manage the steering rack

For a quick comparison, press **Home** in the opening garage or choose **Steer**. This opens a separate exhibition on the selected circuit with full assistance on **07** and manual steering on **08**. Press **Esc** to return to the entry list, **R** to race and **Home** again to see the live readings. Your career is unaffected.

Press **Home** at weekend entry to set up cars **07** and **08** independently. Choose **Quick (10:1)** for faster changes of direction, **Standard (14:1)** for a balance of effort and response, or **Slow (18:1)** for smaller corrections and lighter steering. The ratio locks once qualifying sets the grid.

Open **Home** during a session to see the steering wheel, rack travel and individual front tyre angles. In a turn, the inside wheel steers more sharply than the outside wheel. A worn pinion introduces free play when the driver changes direction. A bent tie rod can pull one front wheel out of line even with the steering wheel centred. Repeated heavy corrections tire the driver and slow the response.

Steering is manual through 1990. From 1991, switch between **Manual**, **Light** and **Full** assistance in setup or during a race. The servo draws from the same hydraulic supply as the other actuators. More assistance reduces driver effort and increases demand on the pump. If pressure falls or the servo fails, the mechanical link still works. Check **F11** for supply faults.

To try a damaged rack, choose **Goldstone**, **Fault Trial** and **Dry**, then press **R** and **Home**. Car **07** starts with a worn rack and a bent tie rod. Choose **Book Rack** to review a rack and linkage replacement (+12 s). **Book Servo** (+8 s) repairs the assist unit on equipped cars. Apply the strategy to confirm the work. The jobs are separate from suspension and hydraulic supply repairs. A broken rack ends the race for that car.

The introduction year, ratios, loads, wear rates and service times are gameplay settings. Run `python tools/benchmark_steering.py` to exercise the steering model and render the 20-second V12 steering sound test.

## Manage hydraulic pressure

Choose **Goldstone**, **Fault Trial** and **Dry** on the weekend entry list, then press **R**. Once the cars are moving, press **F11** to compare their hydraulic circuits. For fullscreen during a race weekend use **Shift+F11**. The garage keeps **F11** for fullscreen.

1. Check car 08. A leaking clutch or supply line drains its reservoir. The two brake reservoirs are independent. The reserve estimate shows time to the first empty circuit at the current leak rate. Usable pressure can fall sooner.
2. Select **Conserve**, press **Esc** and let the race run for a few seconds. Reopen **F11** to check the reduced supply loss. Gear changes take longer and a leaking brake circuit still needs attention.
3. Select **Lines**, check the lap in the workshop, choose **Repair This Lap** if necessary and **Apply Plan**. Once the repair is complete switch back to **Normal**. The trial also has a worn fuel pump on 08 (**F1**), charging and plug faults on 07 (**F10**, **F12**) and an engine batch defect (**F8**).

| Pit work | Added time | Effect |
| --- | ---: | --- |
| Top up | 4 s | Flushes and fills the reservoirs. Any leaks remain. |
| Lines | 9 s | Seals leaks and includes the fluid service. |
| Pump | 12 s | Renews the pump and accumulator, reconnects the supply and includes fluid. Book Lines as well for a damaged hose. |

In early cars the driver develops clutch pressure with each stroke. Zero bar between shifts is normal. A front or rear brake leak reduces only that axle's braking force. The drivers adjust their braking point and can retire if both circuits fail. Fluid condition, levels and component wear follow each chassis between sessions. Practice, qualifying and results show readings for inspection.

From 1986 an engine-driven pump charges an accumulator. Select **Isolate** to disconnect the pump. Remaining pressure falls with time and each shift. Reconnect before it runs out. A weak accumulator makes repeated shifts more demanding. From 1989, select paddles on **F3** to use hydraulic shift assistance. Pump whine, valve transients, fluid loss and cavitation are synthesised from circuit readings.

The equipment years, pressure targets, wear rates and service times are gameplay calibrations. Run `python tools/benchmark_hydraulics.py` to compare stopping distances, run a six-car race and generate a 20-second V12 audio test.

## Manage the charging system

Press **Enter** in the garage, choose **Fault Trial** and **Dry** at Goldstone, then press **R**. Once the cars are running, open **F10**. Car 07 has thrown its alternator belt and starts with 20% charge. Compare the current on 08. A negative reading means the battery is supplying the shortfall. The reserve clock estimates time to empty at the present load. Voltage can fall too low to keep the car running before that clock reaches zero.

1. Select **Save** on 07, close the panel with **Esc**, run for a few seconds and reopen **F10**. The lighter electrical load buys time at a 2.5% power penalty.
2. Select **Book Charging**. In the workshop, choose **Repair This Lap** if needed, then **Apply Plan**. The ten-second job covers the alternator, belt, regulator and wiring. Add **Battery** for five more seconds if you need a fresh pack. A battery change alone leaves the broken belt in place.
3. Once 07 leaves the pits, switch back to **Normal**. Watch for positive battery current as the alternator recharges the pack. Check **F12** for 07's separate plug fault and **F1** for 08's worn fuel pump.

Before qualifying locks the setup, choose **Light** (8 Ah, −2 kg), **Standard** (14 Ah) or **Endurance** (20 Ah, +3 kg) for each car. The garage recharges the packs between sessions. Battery health and hardware wear stay with the chassis through the weekend, even after an engine swap. Practice and qualifying show live readings. Race orders are independent for each driver.

A slipping belt can squeal, and alternator whine follows engine speed and load. Hard rear and side impacts can damage the belt or wiring. Heat reduces generator output and accelerates wear. If a failing regulator drives voltage above 14.9 V, use **Isolate** to disconnect the alternator until you can service it. The battery then powers the car alone. Falling voltage weakens the fuel pump and spark, slows the starter and can end the race.

The circuit runs at 10 Hz on all six cars. Capacities, loads, temperatures, wear and service times are gameplay calibrations. Run `python tools/benchmark_electrical.py` to compare battery reserves, replay a Goldstone repair and hear a 20-second synthesised V12 demonstration.

## Keep fuel flowing

Press **Enter** in the garage. Choose **Fault Trial** and **Dry** at Goldstone, then press **R** to start. Once the cars accelerate, open **F1**. Car 08 has a worn main pump. Check the pickup first. If it is wet and pressure is low, select **Reserve**, close the panel with **Esc**, let the car run for a second and check pressure again. Car 07 still has its separate ignition fault on **F12**.

| F1 control | When to use it |
| --- | --- |
| Plain, +0 kg | Lightest cell. A small feed cup buffers short interruptions. |
| Baffled, +2 kg | Slows fuel movement under braking and cornering. |
| Collector, +4 kg | Carries a larger local supply through longer turns. It draws from the same fuel allocation. |
| Main / Auto / Reserve | Select either pump directly, or let Auto change to the healthier one after 0.25 seconds of inadequate pump capacity. Both pumps draw from the same pickup. |
| Book Pump | Review an eight-second replacement of both fuel pumps. Use **Repair This Lap** to bring the job forward, then **Apply Plan**. Servicing the pumps leaves the fuel load and oil pump alone. |

Choose the tank on the entry list or briefing before qualifying locks the setup. Pump wear follows the chassis through the weekend. Practice and qualifying show readings on F1. In the race, switch pumps as soon as you spot a problem. A pit order remains a draft until applied. On a no-refuelling weekend the same allocation must last the race.

If the pickup runs dry, a spare pump cannot supply fuel. Ease the pace, check the **F9** mixture and consider a larger fuel margin at your next legal stop. **Worst** remembers brief interruptions after pressure recovers. Listen for pump cavitation and gaps in the exhaust pulses. Losing both pumps ends the race. Turning failures off disables pump wear while retaining fuel movement and starvation.

The game samples signed acceleration, pickup coverage, feed volume and rail pressure 20 times per second. The tank diagram shows the resulting sideways shift. The pressure curves, masses and repair times are gameplay calibrations. Run `python tools/benchmark_fuel.py` to compare all three cells in the same bend, replay a Goldstone service stop and generate a 20-second V12 demonstration.

## Diagnose an ignition fault

On the weekend entry list, choose **Fault Trial**, dry weather and a five-lap race. Start with **R**. Listen to car 07, then press **F12** to inspect cylinder 4. Its worn plug misses intermittently. A V12 can run on eleven cylinders, losing about a twelfth of its torque while that cylinder is out. The intake and valve train keep moving and the unburnt fuel still counts against your range.

The trial also keeps the existing batch fault on both cars. Check **F8** for valve damage. Replacing spark plugs alone leaves that problem unresolved.

| Screen | Decisions |
| --- | --- |
| F12 before a session | Choose cold, standard or hot plugs on each fitted engine. Changing grade fits a fresh set for £300 and 10 preparation minutes. Renew worn electrics for £900 and 20 minutes. Both cars share the workshop budget. |
| F12 on track | Select any cylinder to compare its plug-tip temperature, wear, carbon fouling, missed firings and cylinder damage. Inspect the coil, distributor and wiring. Practice and qualifying allow inspection between changes in the garage. |
| F9 on track | Adjust fuel and spark. Lighten the load or retard the timing if detonation rises. For pre-ignition, ease the pace and cool the engine. The spark can no longer control a charge that lights before the plug fires. |
| F12 during a race | **Book Plugs** adds 6 seconds of work. **Book Electrics** adds 10 seconds. Review the stop, use **Repair This Lap** to move the work forward if needed, then **Apply Plan**. Cancel to leave the plan untouched. **Retire Car** requires a second confirmation. |

Cold plugs shed heat quickly but collect carbon on long, rich, low-load runs. Hot plugs burn deposits away sooner but can overheat under boost. Watch for fouling below 430°C and increased wear above 850°C. A hot spot above 900°C under load can start pre-ignition. Repeated detonation and pre-ignition damage pistons, rings and head gaskets. New plugs preserve cylinder damage. A piston replacement restores the bores' lost compression. A full rebuild includes both ignition jobs.

Wear follows the engine serial through qualifying, engine swaps, saved races and the season. Each outing starts with cool plugs. Each misfire interrupts the actual cylinder's exhaust pulses for a tenth of a second. The missed firing count estimates the number of strokes lost in those intervals. These thresholds and service times are gameplay settings.

Run `python tools/benchmark_ignition.py` to reproduce the Goldstone service test and generate a 20-second V12 comparison. Listen for healthy running, intermittent misses, a dead fourth cylinder and fresh plugs in consecutive five-second sections.

## Tune the mixture and ignition

From the weekend entry list or pit wall, press **F9** for **Fuel + Spark**. Try one change on car 07 and leave 08 alone. Before a session the panel predicts full load at 90% of redline. During a session it pauses the action and shows the current engine speeds and loads. **Esc** returns to the previous screen. Completed runs are read-only.

| Control | What changes |
| --- | --- |
| Fuel map | Choose Lean, Standard or Rich for the race. Practice and qualifying use Standard. Lean saves fuel and limits boost. Rich adds power and heat at a fuel cost. |
| Mixture | Each step adds or removes 3% of the selected map's fuel. Extra fuel cools the charge. Too much fuel can reduce power. |
| Ignition | Each step advances or retards the spark by 2°. Compare the firing angle before top dead centre (BTDC) with the best-torque target. Advancing past it can reduce power and damage pistons. |

The **Spec** column comes from the drawing fitted to that engine. **Weekend trim** follows the car through practice, qualifying and the race, even after an engine swap. Each column allows up to ±6% fuel and ±4° timing. **Total** adds the two columns. Weekend adjustments are free and reset for the next round. The race strategy sheet factors both settings into its fuel estimates and fill targets. Revisit your plan after changing fuel trim.

A lower air–fuel ratio means a richer charge. **Efficiency** estimates the fraction of charge energy burnt usefully during the power stroke. It can fall even as total power rises. **Knock index** measures severity on a scale of 0–100. Hot coolant, boost, high compression and early ignition can make the best-torque angle unsafe. Try retarding the spark or adding fuel. Sustained knock raises heat and wear, especially at the pistons. The index shows how hard the engine is knocking at that instant.

For a permanent setting, open the career dyno with **F9** and press **C** on the Test Bed to switch between hardware and combustion. Start with **+3% fuel** and **+2° ignition**. Hover over the completed trace to compare with Spec A at the same RPM. A knock index of 30 or more during a hold blocks production. Existing drawings from earlier saves start with both offsets at zero.

These are simulation curves for the fictional championship. Run `python tools/benchmark_combustion.py` to compare a 1967 V12 and a 1986 turbo, then follow two different calibrations through a six-car Goldstone weekend.

## Develop and test an engine

Press **K** in the garage to open a career. **F9** opens the dyno from the team office, development, engine supply, registration or calendar. Start in winter for immediate production. If you want a supplier contract, sign it on **F8** before approving your first design. Approving a build fixes the current supplier and induction for the year, including standard supply.

### First test

1. On the **Test Bed**, use **↑ / ↓** to select a setting and **← / →** to change it. Try cam timing **+1**, compression **+1**, moving parts **0**. Select Standard with **2**.
2. Press **Enter** to review the £1,000 test and **Enter** again to pay and start. The rig uses its own test engine. Your race stock keeps its mileage and condition. **Space** skips to the result.
3. Compare the solid power and torque curves with the dashed stock traces. Move the pointer along the chart for readings at each engine speed. Check the fuel flow, oil and coolant temperatures and wear before committing funds.
4. On a successful test, press **Enter** twice to approve production. **Tab** cycles through Test Bed, Test Log and Specifications. In Specifications, use **↑ / ↓** to select a serial and **← / →** to select a released design. Review and confirm the £2,000 installation with **Enter** twice.
5. Fit Spec B to 07-3 and keep 08-3 on Spec A. On the weekend engine sheet, press **F8** and fit those two race engines. Follow them through qualifying and the Grand Prix. The test sheet isolates the engine differences, while traffic, setup and driver skill also affect lap times.

| Setting | Negative steps | Positive steps |
|---|---|---|
| Cam timing | More mid-range torque | More power near redline |
| Compression | Cooler running and lower fuel use | More torque, fuel use and heat |
| Moving parts | Longer service life | Less friction and faster wear |
| Fuel mixture | Less fuel per charge | More fuel and charge cooling |
| Ignition timing | Fire later | Fire earlier |

Each setting has five steps from −2 to +2. **R** resets the draft and **T** repeats a test. **1–4** choose Conservation, Standard, Push and Qualifying. The test map stays on the bench. Pick the race map separately on F8.

The six-second replay covers 25 one-second full-load holds with a 20°C air supply. A temperature, torque or knock warning blocks production. Conservation is for diagnosis. Use Standard, Push or Qualifying to qualify a build. Use the test log to review the last 16 pulls and press **E** to edit a previous design. Retest after changing the engine, supplier or reliability package.

### Production and fitting

* **Spec A** is the standard drawing. Each season can release five additional designs, **B–F**. Production costs £16,000 plus £4,000 per step away from zero across all five settings. Works teams save £4,000.
* Winter production is immediate. After registration, works teams wait one completed race and other teams wait two. Only one specification can be in production at once. The existing Development page still upgrades the constructor's base engine for both cars.
* Fit any available design, including the original, to a serviceable engine outside an active weekend. Factory orders must finish first. Fitting keeps existing wear and mileage. The specification travels with a transferred engine, survives rebuilds and carries over to its replacement.
* Signed rivals can introduce their own tested specifications during the year. Old careers enter the feature with Spec A. The next winter opens a fresh set of designs, with completed work preserved in the season archive.

Prices, thermal response and test limits are gameplay calibrations. Fuel flow on the test bed is an estimate in kg/h. The race tank uses the existing circuit-distance model with the same relative efficiency change. For a 1967 comparison and a six-car Goldstone race run `python tools/benchmark_engine_lab.py`.

## Choose an engine supplier

Press **K** in the garage to start or resume a career. From the team office, registration sheet or calendar, press **F8** to open Engine Supply. Choose a supplier before round one. Use **↑ / ↓** to compare manufacturers and **← / →** to compare Customer and Works terms. Press **Enter** to review, then **Enter** again to sign. **Esc** backs out of a pending order.

The agreement covers both cars through the last race of the year. It fixes the engine layout and induction, so the **Y** screen still lets you set up the chassis but cannot switch a signed engine to another formula. Rivals choose their own deals on the same market. In winter the annual report keeps all three agreements and a new set of engines arrives.

| Manufacturer | Engine | Seasons offered | Customer fee | Replacement lead time |
|---|---|---|---:|---:|
| Hartwell | V8 | 1967–1999 | £16k | 14 days |
| Bellini | V12 | 1967–1995 | £49k | 16 days |
| Adler | Flat-12 | 1967–1982 | £34k | 14 days |
| Westbrook | H16 | 1967–1969 | £25k | 18 days |
| Durand | V6 turbo | 1977–1988 | £44k | 14 days |
| Kessler | Inline-four turbo | 1982–1988 | £51k | 17 days |
| Lenoir | V10 | 1989–1999 | £46k | 15 days |

The existing engine rules apply, including the turbo-only 1986 season. These are fictional suppliers and gameplay prices. **Works** costs an extra £30k for more power and faster deliveries. Each replacement costs £4k less and arrives seven days sooner. The higher tune also wears parts faster. The offer sheet shows peak power for your current design and the supplier's wear multiplier. A reading of 80% means a part wears at four fifths of its ordinary rate under the same load.

**Standard supply** is free. Leave the market without signing and run round one to keep the original formula choices and weekend allowance for that year. Existing careers can finish the season this way. Earlier saves retain their active weekend's readings. Engines start with no recorded mileage for rounds played before the season register existed.

### Plan factory work

Press **Tab** on the supply desk to open Inventory. Each car has three slots. Check the next race date and select a serial with **↑ / ↓**.

| Key | Order | What happens |
|---|---|---|
| **R** | Rebuild | Send a worn spare away. Customer or standard service takes 10 days and £7k. Works service takes 7 days and £5k. The same serial returns with fresh components and its mileage intact. |
| **N** | Replace | Order a new engine. Keep using the outgoing serial until delivery, when it moves to the retired log and its replacement takes the slot. |
| **1 / 2 / 3** | Exchange | Swap with the corresponding slot on the sister car. The serial, wear and history follow the engine. |
| **L** | Logbook | Browse active and retired engines with **← / →**. Scroll entries with **↑ / ↓**. |

Factory orders are paid from team funds after reserving driver pay. Delivery dates advance only when results are recorded, including delegated races. A seven-day gap can leave a customer engine unavailable for the next round. Orders that would arrive after the finale are closed. A suspended weekend locks the factory. Restarting a round restores the pre-weekend inventory.

Both careers and standalone championships carry the whole grid's engines from race to race. The supplier market and factory orders are career features. To reproduce a complete 12-round customer season, run `python tools/benchmark_suppliers.py`.

## Manage weekend engines

Press **F8** on the entry sheet or a session plan to open the engine store. From a time sheet, press **E** to prepare for the next session. On the results sheet, **E** opens the race logbook for review.

Car 07 starts on **07-1**. The practice, qualifying and race labels suggest a use for each engine. Select a spare to inspect it, then choose **Fit** and confirm. Both cars share a weekend spending limit of **£24,000** and **360 minutes** of workshop time. A swap costs **£1,200** and **30 minutes**. You can replace a worn part or spend **£9,000** and **120 minutes** rebuilding the whole unit, including its oil pump.

With a supplier contract, workshop costs come out of the team's available funds at sign-off. The ledger pays in £1,000 blocks and credits any unused pounds toward the next round's work. For example, two swaps use £2,400 of a £3,000 payment and leave £600 credit. Without a contract, the separate weekend allowance resets every round. Preparation time always resets.

The logbook records outings, engine changes, repairs and failures. Mileage and running hours stay with the serial number after a rebuild. An over-rev counts once when the engine crosses 101% of redline. The remaining life estimate starts at 340 km and falls with the condition of the weakest part. Treat it as a guide at standard settings. Heat or a sudden loss of oil pressure can shorten that life considerably.

| Engine mode | Power | Wear rate |
| --- | ---: | ---: |
| Conservation | 85% | 0.5× |
| Standard | 100% | 1× |
| Push | 103% | 1.65× |
| Qualifying | 106% | 3× |

Set a mode for each car in the store or switch during a session on **F8**. The map stays selected when you swap engines. Power is relative to the same engine at Standard, with wear and protection still in effect. The separate **Reduced** order on race day lowers the rev limit. For a first weekend, run practice on 07-1, fit 07-2 for qualifying and save 07-3 for the race. Leave 08 on its first engine to compare wear.

Rivals choose engines and modes for each session. A failed engine left fitted at the next start triggers a replacement, with emergency work if the team has exhausted its resources. Race restarts use the stock and maps from the grid. A suspended race resumes with the actual running engines.

## Inspect the engine

Press **F8** during practice, qualifying or the Grand Prix to pause and compare cars 07 and 08. Select a part to highlight it on the cutaway. The bars show **condition remaining**. The inspection below shows **wear used**, its cause, what can break and how long the job takes. You can revisit the readings on the timing and results sheets.

| Part | What to watch | Failure | Extra pit time |
| --- | --- | --- | ---: |
| Pistons | Heat and high load can score the bores, costing compression and oil. | Piston seizure | 9 s |
| Piston rings | Worn rings burn oil and lose power. Check the level on F7. | Broken piston ring | 7 s |
| Connecting rods | High revs and heavy cylinder loads fatigue the rods. | Thrown rod | 10 s |
| Crankshaft | Watch the pressure when the engine is under load. | Crankshaft fracture | 12 s |
| Valves | Over-revving can quickly damage the valve gear. | Dropped valve | 6 s |
| Head gasket | A failing seal loses coolant and puts more heat into the cooling system. | Blown head gasket | 8 s |
| Main bearings | Sustained oil starvation leaves permanent damage. | Engine seizure | 7 s |

The six new parts turn amber at **30% wear** and red at **65%**. At 100% the car stops. In a race, select **Reduced** to limit revs on that car, then open its **Workshop** from F8 or press **E** in the workshop. Select parts and apply the stop. Replacing just the valves costs six seconds and leaves the rest of the engine as it was. A **14-second rebuild** covers the block, all six parts and the main bearings. The oil pump, oil refill and radiator have their own work orders. These compressed service times are tuned for short races.

A supplier warning can also identify a suspect part on the sister car before it shows much wear. Rivals ease off and compare the cost of a repair with a rebuild. Wear follows each engine between sessions. The crew renews the fluids. Race checkpoints retain part wear, causes, diagnosed faults and work orders. Older checkpoints estimate prior wear from the existing engine damage without adding a second power penalty. Turn damage off to disable wear and failures.

Run `python tools/benchmark_internals.py` for controlled stress tests and a six-car Goldstone run.

## Manage engine lubrication

Open **F7** on the weekend entry sheet or session plan. The standard setup uses **10 litres**, medium grade oil and standard feed and scavenge pumps. Set up 07 and 08 independently, then run practice and compare them on the time sheet. The choices lock when qualifying sets the grid. The team warms the oil and primes the circuit for each session.

| Setting | What to watch |
| --- | --- |
| Oil grade | Light oil reduces friction but loses pressure more easily when hot. Heavy oil resists thinning, at a small power cost. Cold oil can show high pressure and still flow poorly. |
| Fill, 8–12 litres | More oil adds mass and increases the supply available when oil pools in long corners and under braking. |
| Feed pump | A larger pump can sustain higher pressure at the cost of more engine power. |
| Scavenge pump | Higher flow returns oil to the tank sooner. It helps keep the pickup covered when the car is loaded for several seconds. |

On track **F7** pauses the clock. Compare actual pressure in **bar** with the demand at the current revs and throttle. A momentary dip is less serious than one that lasts through a corner. If starvation reaches **35%**, automatic protection reduces the rev limit to **75%**. The cut releases at **8%**. The driver's **Reduced** order on F7 sets an **85%** rev limit, shifts earlier and eases pace until you select **Normal**. **F6** takes you straight to coolant and oil temperatures.

If the engine starts knocking or the warning stays on, open that car's **Workshop**. Pick the affected parts and apply the plan. All three jobs can share a stop.

| Work order | Extra time | Effect |
| --- | ---: | --- |
| Oil & seals | 5 s | Stop a leak and restore the selected fill. |
| Oil pump | 12 s | Replace the worn pressure pump. |
| Bearings | 7 s | Replace the main bearings. A full engine rebuild also includes this work. |

Oil consumption and leaks lower the level. A rear or side impact can rupture a line and spilled oil reduces grip. Prolonged starvation can seize the engine. Pressure recovery quiets temporary distress but permanent bearing damage can still be heard. Turning damage off keeps the gauges and protection active while disabling new wear and failures.

Oil supply and pump durability improve over the 1967–1999 career. These are gameplay calibrations. Older saves start with the standard system and retain known engine leaks. Run `python tools/benchmark_lubrication.py` for the pressure, sustained cornering, recovery and six-car Goldstone checks.

## Manage engine cooling

Press **F6** on the weekend entry sheet or session plan. Set the radiator, inlet opening and oil cooler separately for **07** and **08**. Start with standard cores and a **75%** opening. Try running one car with a smaller radiator and compare the two on a long practice run. Reducing the opening cuts drag but also reduces airflow through both cores. Larger cores add drag and give you more margin in traffic.

Each session starts with warm engines. Your settings carry through the weekend and lock once qualifying sets the grid. Press **F6** on track to pause and compare both cars. Check the gauges again on the time sheet or race result.

| Fluid | Warning | Power cut | Recovery |
| --- | ---: | ---: | ---: |
| Coolant | 103°C | 110°C | 94°C |
| Oil | 125°C | 140°C | 115°C |

- A car tucked closely behind another gets less air through its radiator. Watch **Wake loss** on F6. Higher revs, sustained throttle, boost, Push pace and Rich mixture generate more heat. Rain and cooler air help the cores shed heat.
- At the first warning, choose **Save** on the race gauges or switch to **Lean** on the pit wall. Either limit triggers automatic protection. Power returns when **both** fluids reach their recovery temperatures. Oil often takes longer.
- A front impact can puncture the radiator. Debris and off-track excursions can clog the inlet. From **F6**, open the affected car's **Workshop**, add **Radiator** and apply the plan. The **8 seconds** of extra work clear the inlet, repair the core and top up coolant. Existing engine wear needs a separate repair.
- Sustained extreme heat or coolant loss can end a run. With damage off, cooling and protective power cuts still operate, but thermal failures are disabled.

Saved races preserve fluid temperatures, wake, damage, coolant level and accumulated heat stress. Earlier saves keep their engine reading as coolant and start oil 5°C warmer. Run `python tools/benchmark_cooling.py` for the controlled comparisons and six-car Goldstone test. Temperatures, drag and service times are gameplay calibrations.

## Plan a Grand Prix start

Press **F5** or click **Start** on the entry list or confirmed grid. Set starting revs (3,000–8,500 RPM), clutch bite (30–70%) and a separate approach for each car. The bite point initially follows the **F3** gearbox setup. Your last edit to it takes priority. Press **Enter** or **Esc** to return. Weekend saves remember both sets of instructions.

* **Safe** feeds in power gently and leaves more room in the opening corners.
* **Balanced** uses moderate throttle and the driver's usual passing judgement. Start at 5,000 RPM and 50% bite on a dry grid.
* **Attack** anticipates the lights, applies power earlier and defends more assertively into turn one. An early release costs **10 seconds** at classification. A driver can cross first and lose the win.

The optional **formation lap** takes the six cars around the circuit under a controlled pace. Approach determines how hard each driver weaves to warm the fitted tyres. The lap consumes fuel and tyre life without starting the race clock. Use 2× to 16× to speed it up. Time returns to 1× on the grid. Quick Race defaults to the standing start.

During the lights, press **F5** to pause and revise orders until the last quarter-second. Starting too low with a firm bite can stall the car. High revs can spin the rear tyres and overheat the clutch. Wet conditions reduce the grip advantage of the clean side. Familiarity from practice helps a nervous driver react more consistently.

After green, **F5** compares all six drivers in grid order, including reactions to the lights, peak wheelspin and time to 100 km/h. The sprint timer starts at green and runs for twelve seconds. Penalties feed into the result and championship points. Older saved races continue without launch telemetry. Restart the race to use the new procedure.

Run `python tools/benchmark_launch.py` for the Goldstone starts, stall recovery and penalty checks. The figures and penalty rule are game calibrations.

## Manage the clutch and gear changes

Press **F3** in setup to choose each driver's launch bite (30–70% in steps of five) and gear-change style. Start with **Normal** and **50%**. A firmer bite locks the plates sooner but can stall the engine with too little throttle. A soft launch slips longer and heats the plates. **Gentle** gives the driver more time to match revs. **Attack** shortens the shift and increases the chance of missing the gear, especially with an inexperienced driver or a worn manual gearbox.

Press **F4** in practice, qualifying or the race to pause and compare both transmissions. The panel shows the gear in use, revs, slip, engagement, missed shifts, temperature and wear. Change either driver's style or bite here. The starting setup stays on file, and a saved race retains your live instructions.

A false neutral cuts drive until the driver retries the shift. Listen for grinding as the next gear engages. A stalled engine takes 1.5 seconds to restart. Watch for a hot clutch at 260°C and falling torque capacity above 300°C. A crossed-out gear is lost. Drivers skip that ratio until the crew replaces the gearbox.

Order **Clutch**, **Gearbox**, **Driveshaft** and **Differential** separately in the workshop. A clutch replacement restores cool, unworn plates while the gearbox keeps any damage. Turning damage off disables stalls, missed gears, wear and breakages. Bite, slip, heat and shift timing still affect driving.

Run `python tools/benchmark_clutch.py` for the launch, missed-shift, failure and six-car Goldstone checks.

## Set up the gearbox and differential

Press **F3** or click **Gears** in the garage, on the race weekend entry list or on a session plan. You can also open it from the team office, season setup, calendar and historical engineering screen.

For a first comparison, open **Turbo Era** with **Y**, select **1989** and press **F3**. On car **7**, press **G** to cycle to six gears, **P** for paddles and **1** for the circuit preset. Select **8** and try a four-speed manual with the same preset. Press **Enter** to apply both and start a practice session. Compare several clean laps in the same weather.

| Key or control | Effect |
| --- | --- |
| **7**, **8** or **Tab** | Select a team car. |
| **G** | Change the number of gears. This loads new individual ratios and keeps the final drive and differential. |
| **P** | Switch between manual and paddle operation when available. The base torque cuts are 105 ms and 55 ms respectively. Driver skill and shift style affect the actual time. |
| **− / =**, **D** | Lower or raise the clutch bite point, or cycle the [shift style](#manage-the-clutch-and-gear-changes). |
| **1** | Fit a baseline for this circuit using the neural driver's corner speeds and braking zones. Replaces ratios, final drive and differential. |
| **↑ / ↓**, **← / →** | Select a row and adjust it. You can also drag a slider or the numbered points on the RPM graph. |
| **B** | Recall the setup from this driver's best practice lap in the selected weather. |
| **C**, **R** | Copy to the other car or reset just the selected car to the standard five-speed manual. |
| **Enter**, **Esc** | Apply the pair or discard edits. Qualifying locks both setups for the race. |

**Reading the graph.** Moving a redline point left shortens that gear. A higher final drive shortens every gear. Both increase available wheel torque at a given RPM, but extra changes cost time. Wide gaps drop the engine further down the rev range and can cost boost. Each speed is the gearing limit at 10,500 RPM. The lower graphs estimate full-throttle performance for a 440 hp, 600 kg reference car before tyre slip, shifts and the rev limiter. Drag, fuel, grip, turbo response and the driver affect actual speeds.

**Differential.** Increase power lock to reduce inside-wheel spin under acceleration. Increase coast lock for more stability on entry, or reduce it to help the car rotate. Preload affects both sides of the transition. Excessive locking resists turning and scrubs the rear tyres.

**Reliability.** A hurried downshift can over-rev the engine and damage the gearbox. The gate rejects shifts above 110% of redline. The crew can replace the clutch and gearbox independently. Disabling damage prevents gearbox wear.

**GP1 availability.** Four- and five-speed boxes are available from the start. Six gears unlock in 1977 and semi-automatic paddles in 1989. These are game progression dates. Earlier saves use the standard five-speed manual. Solo and duel use the garage settings for 07, with a separate lap record for a modified gearbox.

Run `python tools/benchmark_gears.py` for a standing start, loaded corner and three-lap six-car race at Goldstone. The report is saved to `output/qa/gears/Gears.txt`.

## Set up the brakes on cars 07 and 08

Press **F2** or click **Brakes** in the garage, on the weekend entry list or on a session plan. You can also open the sheet from the team office, season setup, calendar or historical engineering screen. Select **7** or **8**, then drag a slider or use **↑ / ↓** to choose a row and **← / →** to adjust it. **Enter** applies the pair. **Esc** discards your edits.

| Control | Range | What to watch |
| --- | --- | --- |
| Front bias | 48–72% in 1% steps | More front bias takes load off the rears. Too much can lock the fronts and make turning difficult. Move rearward if the front tyres lock first. |
| Line pressure | 70–120 bar in 5 bar steps | More pressure delivers more force at the same pedal position. Try less pressure on a wet track to reduce lock-ups. |
| Front and rear ducts | 1–5 on each axle | Larger openings cool the discs faster at speed and add drag. Smaller openings keep the brakes warm on long straights. |

**1 Wet**, **2 Sprint** and **3 Long Run** are starting points. **C** copies the selected car to its teammate. **R** resets just the selected car to 60% front bias, 100 bar and 3/3 ducts. **B** recalls the settings from that car's fastest practice lap in the selected weather. Try different duct sizes on the two cars, then compare disc temperature and wear with **F2** on track.

The bench chart shows four two-second brake applications on a dry rig at 144 km/h. Compare the front and rear curves with the shaded operating range for your current disc material. The test keeps speed and pedal input fixed. Track conditions, traffic and the driver will change the result on a real lap.

You can revise settings between practice runs. Qualifying locks both setups through the race. Pit repairs replace worn parts and retain the settings. Season and career saves keep the pair, including separate dry and wet practice records for the current weekend. Older saves use standard brakes. Solo tests and duels use the garage settings for car 07. The rival retains its own settings.

The pressure scale and duct behaviour are gameplay calibrations. Run `python tools/benchmark_brake_setup.py` for controlled stopping and cooling tests and a six-car race with different settings on each team car.

## Manage brake temperatures

Press **F2** or click **Brakes** during practice, qualifying or the Grand Prix. The clock pauses while you compare the four wheels on cars 07 and 08. **F2**, **Esc** or **Enter** closes the report. In a race, **B** and **N** take you straight to each car's pit plan.

* **Cold** discs have less bite. Allow extra stopping distance after a long straight or a shower. Carbon takes the most heat to get working.
* **Fading** brakes recover as they cool. Try Save pace for a lap. The drivers can lift before corners, brake earlier and ease their pace. Extra pedal pressure can lock a cooler wheel when its opposite number fades.
* **Cracks and wear** stay after cooling. Press **H** in the pit plan, select **Brakes** for the stop and apply the plan. The job adds eight seconds and replaces all four discs and pads. A tyre change alone replaces the rims and leaves the brakes in place. A broken disc or fully worn pad ends that car's run. Damage Off keeps heat, fade and wear active while preventing brake failure.

Watch for glowing discs through the spokes in 3D. Listen for changes in brake squeal with heat, worn pads and disc cracks. Even with the pedal released, heat can pass through the rim into the tyre casing and air. Use **O** to follow pressure changes. Each session starts with fresh brakes. Race checkpoints retain heat, wear, cracks and crew warnings. Pre-v0.14.23 checkpoints keep recorded mechanical damage and start the new brake readings at ambient temperature.

| Disc material | Working range | Earliest project | Standard supply | Early conversion for both cars |
| --- | --- | --- | --- | --- |
| Iron | 90–555°C | From the start | 1967 | Included |
| Steel | 125–630°C | 1968 | 1971 | £12k |
| Carbon-carbon | 300–900°C | 1977 | 1984 | £32k |

These are game settings for fictional suppliers. Each Reliability level brings eligibility forward by one year, up to the earliest project date. The Development page shows the fitted material. The Reliability proposal includes the conversion charge when that upgrade unlocks new discs. Deliveries apply to both cars. The regular supply carries no conversion charge.

Run `python tools/benchmark_brakes.py` to compare stopping distances and cooling, then follow the peak disc temperatures and wear through a three-lap Goldstone race.

## Choose a start time and read the heat

On the weekend entry sheet, **click the race time or press K** to cycle through 09:00, 13:00, 15:00 and 17:00. The race defaults to 15:00. The air and track readings beside the circuit map update without disturbing either pit plan. Practice starts at 09:00 and qualifying at 13:00. Each session opens with a temperature field for its own weather and local time. Rubber and tyre inventory carry across the weekend.

**During the race press K or click Heat** to pause and open the temperature report. The map colours the road from cool blue to hot orange. Compare the coolest and hottest sections of each sector, sunlight along the lap and the asphalt under the four tyres of each team car. The tread column shows the mean surface temperature of the tyres themselves. **T** opens the weather forecast, **G** shows rubber and marbles, **B / N** open pit strategy and **Esc** returns to the race. On the qualifying sheet **K** still sets the release time for car 08.

Try two dry races with the same grid and tyres, first at 09:00 and then at 13:00. Watch the per-wheel temperatures with **Y** and the hot pressures with **O**. Warm tarmac heats tread, casing and tyre air at different rates. A hot shoulder can wear sooner even if the rest of the tyre looks healthy. At a mean track temperature of 35°C or higher, a qualifying driver uses at most Normal pace on the out lap. Your pace setting applies on all flying laps.

The moving sun changes the direction and length of shadows in 3D. The simulation follows the same cloud field across the circuit. Exposed asphalt stores heat and dries faster. A shower cools the surface and a passing cloud shades it before it cools. The pit-wall forecast uses the current average evaporation rate. The simulation updates water and heat locally, even in the 2D view or a delegated race.

Local time advances up to eight times faster than the race clock to show the change in light during short races. The solar angle, venue climate and thermal rates are gameplay approximations. The heat model accounts for clouds, slopes, raised ground and barriers. Individual cars, trees and grandstands cast visual shadows only. A suspended race saves the start time, solar clock and stored heat. Older saves default to a 15:00 race and estimate the missing heat from the weather and elapsed time.

Run `python tools/benchmark_sunlight.py --render` for three matched Goldstone grids and a three-lap shower test. Omit `--render` to run without a graphics device. Results go to `output/qa/sun`.

## Read the track and time qualifying

Each Grand Prix weekend opens on a green circuit. The six cars lay down rubber along the paths their tyres actually take. Braking leaves darker marks. Loose fragments called marbles collect on either side, especially through corners. Taking a wide line to pass can cost grip twice, first on the marbles and then as loose rubber sticks to the tyres. Rolling on clean asphalt sheds the pickup. A tyre change clears it immediately. A fuel-only stop keeps it.

**On the qualifying sheet**, click a release time or press **J** for car 07 and **K** for car 08. Both cars default to Early. A delayed car stays in the garage without burning fuel or wearing its tyres. The live timing sheet shows the estimated wait. All drivers still get an out lap and three flying laps.

| Release | When the driver leaves |
| --- | --- |
| Early | Ahead of the four rival cars |
| Normal | After the first two rivals |
| Late | After the four rivals, about a lap and a half into the session if they are still running |

The crew waits for a gap. If the circuit empties, the next driver can go immediately. Try a split at Goldstone. Give both cars the same compound, send 07 early and hold 08 for the more rubbered line. The later car may meet traffic on its flying laps. Practice and qualifying use the selected dry or steady rain conditions. The Grand Prix can have moving showers.

**During the race press G for Track Evolution** or click **Grip**. The report pauses the clock. Compare the sector readings, follow the rubber and marbles traces around the circuit and check pickup on all eight team tyres. **T** switches to circuit weather. **B / N** open the two pit plans. **Esc** returns to the pit wall. The bottom strip shows rubber in dry conditions and water as rain arrives.

Rubber and marbles are local concentration estimates on a 0–100% scale. The report samples the most rubbered strip near the centreline and looks farther out for marbles. The grip column estimates how bonded rubber changes grip compared with clean asphalt at the same water depth. The car samples the actual surface beneath each wheel. The AI considers grip and water on either side before choosing its line, subject to traffic and available room.

Dry rubber improves adhesion. Wet rubber is slippery, so a wider line can be quicker until the traffic dries the usual line. A passing shower washes away loose material faster than bonded rubber. These rates are gameplay settings. The same deposits appear on the 3D road across practice, qualifying and the Grand Prix.

Deposits carry through the weekend and championship checkpoints. Restarting a race restores the pre-grid surface. A new round starts green. A save from before v0.14.21 has no surface record and resumes with a green track and clean tyres. Run `python tools/benchmark_evolution.py` to measure a Goldstone weekend with a split qualifying release and a shower.

## Manage a weekend's tyre allocation

Each driver has **13 sets** for practice, qualifying and the Grand Prix. All six drivers get the same allocation. Set numbers belong to the driver, so car 07's S01 and car 08's S01 are separate tyres. Each round starts with fresh stock.

| Compound | Set numbers | Quantity per driver |
| --- | --- | ---: |
| Hard | H01–H03 | 3 |
| Soft | S01–S04 | 4 |
| Supersoft | SS01–SS03 | 3 |
| Wet | W01–W03 | 3 |

**Open Tyre Store with I** on the entry sheet, a session plan or the pit strategy screen. Choose the driver with **7 / 8** and a row with **Up / Down** or the mouse. Inspect the four tyres, their most worn tread section, last pressures, cumulative distance, heat cycles and session history.

* **Q** holds a set until qualifying. **R** protects it until the race. **F** releases the hold. These are minimum release dates. A qualifying set can still race.
* **Enter** selects the highlighted set for the current run, grid or stop. **A** lets the crew choose a set of the requested compound. **Esc** closes the store. Holds on a session card or the entry sheet take effect immediately. Changes in a pit plan take effect when you apply it.
* During a race, press **B / N** to open the pit plan, select a stop and press **I**. A **Keep** stop leaves the fitted tyres in place. Switch from Keep to a compound to request a change. After the race, **I** opens the final inspection. On the live circuit **I** still calls the engineer.

For automatic selection the crew prefers sound used tyres in practice and saves fresh rubber for qualifying and race day. A later explicit booking takes priority over an automatic grid choice. A set cannot be booked twice on the same plan. Once removed and inspected, a serviceable set can be booked again. Punctures, air leaks, a worn-through tread section or a failed casing rule it out. Fuel-only stops do not remove the tyres. Rivals can change compound if their first choice runs out.

**Heat cycles.** A cycle starts when the mean carcass temperature reaches 65°C on slicks or 50°C on wets. Cooling below 45°C or 35°C respectively, or returning a hot set to storage, completes the cycle. A once-cycled set with up to 3.5 laps is marked Scrubbed and gains a small cold-grip benefit. Each completed cycle costs 0.25 percentage points of peak grip, up to 4.5 points. Stored readings show the last run. A refit assumes the set has cooled, been prepared and inflated to your new cold settings. Tread wear and defects remain.

**Try it at Goldstone.** Reserve SS01 for car 07's race, run one flying practice lap on S01 and qualify on automatic supersofts. Start on S01, then schedule SS01 for the first stop. Compare the retired set with car 08's tyres in the results. Run `python tools/benchmark_allocation.py` to reproduce this weekend.

These quantities and thermal effects are gameplay settings across all years. A race restart restores the pre-grid stock. A saved championship retains the tyre records. Older saves keep the fitted tyres and their recorded damage. The game starts unrecorded stock fresh and reassigns excess legacy pit orders to available compounds.

## Set cold pressure and read the hot tyres

In practice, qualifying or the pit plan, choose a preset and use **− / +** under each wheel to trim it from 13 to 24 PSI in half-pound steps. The readings are gauge pressures at 20°C. A new set starts with the tread at 58°C, the carcass at 40°C and the air at 20°C. You can fit different pressures at every stop. A fuel-only visit keeps the existing set, including any leak.

| Cold setting | Front left / right | Rear left / right |
| --- | --- | --- |
| Low | 16 / 16 PSI | 15 / 15 PSI |
| Standard | 18 / 18 PSI | 17 / 17 PSI |
| High | 20 / 20 PSI | 19 / 19 PSI |

Select a car with **7 / 8** on the session plan or **1 / 2** on the race plan. Use **Left / Right** to select the wheel and **− / +** to adjust. Selecting a preset resets all four corners. The practice best remembers the compound and the four cold settings.

Press **O** on track or on the results sheet for the pressure gauges. Use **7 / 8** for a car and **9** for a side-by-side comparison. Press **O** again for tread temperatures, **U** for damage or **Esc** to close. The race keeps running until you press **Space**.

* **Surface** averages the three tread readings on one tyre. It responds quickly to a loaded corner, a slide or standing water.
* **Carcass** tracks heat in the body of the tyre. The rubber flexes under load and receives heat from the tread and braking. The air inside warms more slowly. A cool surface on the pit straight can still conceal a hot carcass.
* **Live PSI** follows the remaining air charge and its temperature. The gold marker shows the current target as the casing warms, up to 24 PSI at the front and 23 at the rear. Too little support increases flex, rolling resistance and shoulder wear. Too much pressure shifts work towards the middle.
* **Air leak** means the tyre is losing pressure. With failures enabled, sustained underinflation or pressure above 30 PSI under load can damage the casing. A casing at 65% damage begins to leak. A leaking tyre at 12 PSI or a fully failed casing causes a puncture. Call the driver in with **B / N** and fit fresh tyres. Rival teams can advance their own stops.

**Try it at Goldstone.** Run three dry practice laps with both cars on softs at Normal pace. Leave 07 on Standard. Lower 08's left front by 0.5 PSI and raise its right front by 0.5. Compare the cars with **O**, then **9** on the out lap and again after two flying laps. Compare shoulder wear with **Y** before deciding what to fit for qualifying.

The figures are gameplay calibrations. The model uses local surface water, road and air temperatures and heat from each wheel rim. The simulation runs at 120 Hz. Older saves retain tread readings and punctures, with internal temperatures estimated from tyre age and the local tread. Current checkpoints store all four air temperatures, carcass temperatures, pressures and leak rates. Run `python tools/benchmark_pressure.py` to reproduce the six-car Goldstone test.

## Inspect tyre damage

Press **U** or select **Condition** during free practice, qualifying or the race. **7** and **8** inspect your cars. **9** compares them. Press **U** again to see temperature and wear for the same car, or **Esc** to return to the circuit. The clock keeps running until you press **Space**. On the results screen, **U** opens the final set report.

Read each tyre across its width. The inner edge faces the chassis. The coloured marks show the location and severity of the problem. The comparison view shows the worst band on each tyre. Percentages measure damage. The casing figure is accumulated fatigue, so 75% means three quarters of the way to failure in this model.

| Condition | What causes it | What to do |
| --- | --- | --- |
| Graining | Cold rubber slides under load and rolls into ridges. | Reduce sliding while bringing the tyres up to temperature. Smooth running on warm rubber can clear the grains. |
| Blistering | Sustained overheating pits individual sections of tread. | Ease the pace and check compound, pressure and camber. Cooling limits further damage. The existing blisters stay until you fit fresh tyres. |
| Flat spot | A sustained braking lock-up shaves one area of a tyre. The wheel vibrates and the thump speeds up with the car. | Release some brake pressure if driving in practice. Change tyres to remove the flat spot. |
| Puncture | Debris, impacts or a failed casing can deflate a tyre. Bald rubber, extensive blisters, deep flat spots and hard bumps weaken the casing. | Open the pit plan with **B** for 07 or **N** for 08, call the car in and select fresh tyres. In a timed session, the affected car stops and keeps its earlier completed laps. |

The race crew flags graining, blistering and flat spots from 20% severity. At 75% casing damage it recommends a tyre change. With failures enabled, a casing at 100% punctures. Driving more than 1.35 laps on a flat ends the car's race. A fuel-only stop keeps every defect. The **Off** reliability setting prevents punctures while leaving surface damage, vibration and grip loss active.

**Try a controlled test.** Run a short dry practice on softs, then repeat on low-pressure wet tyres at Push pace. Watch the middle and shoulders on **Y**, then press **U** to see how much damage remains after the tread cools. Run `python tools/benchmark_rubber.py` for repeatable cold sliding, lock-up, overheating, puncture and service checks.

The model uses gameplay calibrations. Race saves retain the damage on each wheel, including a partial lock-up and the crew's warnings. Earlier saves keep their recorded tyre readings and any existing puncture. Defects that the old build did not record start at zero.

## Read the tyres

During practice, qualifying or a Grand Prix, press **Y** or select **Tyres** on the pit wall. You can also click a driver's tyre badge. The clock keeps running. Use **Space** to pause while you inspect the readings.

- Use **7** or **8** for a single car, **9** to compare both, and **Y** or **Esc** to return. The controls for pace, fuel and pit calls stay available during the race.
- **Front left, front right, rear left, rear right** are from the driver's seat. The single-car drawing puts each **inner** edge beside the chassis. In comparison view both cars use the column order **inner, middle, outer**. **I−O** is the inner temperature minus the outer temperature in degrees Celsius.
- Coloured cells show temperature. Blue is cold, green is in range, amber is warm and coral is hot. The game uses **82–98°C** for dry tyres and **57–80°C** for wets.
- Each percentage and bar in this panel shows **wear used**. A new section starts at 0%. The small driver cards still show the average percentage **remaining**. Estimated laps left depend on the most worn section and recent usage.
- **Y** on a completed session's time sheet or race result shows the final set and setup feedback for each car. Review the report before leaving the session. Race checkpoints retain all 72 temperature and wear pairs. Old checkpoints use the previous set averages as the starting values for every section.

**Try a pressure test.** Give both drivers the same compound, pace and geometry in free practice. Set 07 to Low pressure and 08 to High. Run at least one flying lap. Compare the middle temperatures against both shoulders. Low pressure works the shoulders harder, while high pressure loads the middle. Negative camber also moves work towards the inner shoulder. Try a second run on standard pressure to see how much of the difference remains.

The simulation updates each section at 120 Hz using wheel load, braking, drive, cornering slip, pressure, camber, toe and surface conditions. Heat moves between neighbouring sections. Each wheel's grip responds to its own tread, including a steeper loss beyond 80% wear. A fuel-only stop keeps the tyre readings. A fresh set starts at 58°C. The pit board identifies the first section to reach 84% and 100% wear. The pit planner projects the fitted set from its limiting section and uses nominal life for future sets.

Thermal response, wear rates and grip windows are game calibrations. Solo tests and duels retain their existing unlimited tyres. Run `python tools/benchmark_tread.py` for seven controlled Goldstone runs.

## Set wheel alignment

Press **L** in the garage or wherever suspension setup is available. Use **7** or **8** to pick a car, then try **1 Endurance**, **2 Balanced** or **3 Attack**. Drag a slider, click its arrows or use **↑ / ↓** to select a row and **← / →** to adjust it. Settings mirror across each axle. Toe is measured per wheel.

| Adjustment | Range and step | What to watch |
| --- | --- | --- |
| Front and rear camber | −5° to +2° in 0.10° steps | Negative camber leans the tops of the tyres inward. Watch the outside tyre under load. Too much lean costs straight-line grip. |
| Front caster | 0° to +12° in 0.25° steps | Positive caster increases steering return and gives the outside front wheel more negative camber as you turn. |
| Front and rear toe | −1° to +1° in 0.05° steps | Negative means toe-out, positive means toe-in. Both add rolling resistance, heat and wear. Try small changes to one axle at a time. |

- **A / D** steer the test rig in 5° steps. **Z** centres it and **Space** runs or pauses a steering sweep. The drawings magnify the angles. The scrub estimates show the extra dry wear rate at static ride height, straight ahead and at the displayed steering angle.
- With angles fitted, press **J** to inspect the wheels in 3D. Use **3** to compare the cars, **A / D** to steer, **L** for the front view and **T** to cycle through views. Check caster from the side and toe from above. Press **Esc** to return.
- **C** copies only the angles to the other car. **R** clears only the angles. **S** opens rates and ride height in the same draft. **Enter** applies both cars and **Esc** discards the draft. The qualifying lock, practice recall and save rules below cover both tabs.

**Try a back-to-back test.** Give both cars Balanced rates and geometry. On car 07, increase caster from 6° to 8°. Steer 15° right. The outside front tyre on 07 should read −4.06° and the same tyre on 08 should read −3.55°. In practice, compare the live camber readings on the pit wall as the suspension compresses and the body rolls.

The game calculates each wheel's camber from the static setting, steering, body roll and suspension travel at 120 Hz. The tyre response and camber gain are gameplay calibrations. Older setups retain their handling until you fit angles. Run `python tools/benchmark_geometry.py` for controlled steering, drag, tyre wear and Goldstone lap comparisons.

## Set up the suspension

Press **S** from the garage, historic entry, career office, championship setup or calendar, weekend entry or session plan. Each driver has separate front and rear adjustments. Garage settings carry into solo tests and duels (car 07), quick races and new weekend entries (07 and 08). Garage settings last for this game session. Championship and career setups are saved with the team.

1. Choose **07** or **08** with **7** or **8**. Pick **1 Soft**, **2 Balanced** or **3 Firm** as a starting point. The stock car keeps its original handling until you choose a preset or change a value. The stock preview shows the starting values for an adjustable setup.
2. Drag a slider or click the arrows for one step. On the keyboard, use **↑ / ↓** to choose a row, **Tab** to change axle and **← / →** to adjust. **C** copies the selected setup to the other car. **R** restores the selected car to stock.
3. Watch the animated bump test. The green line follows the left front wheel, the gold line the left rear. Each trace measures suspension travel in millimetres over a 20 mm bump, at one-third playback speed. Positive travel means compression. **Space** pauses the rig. **J** opens inspection, **T** selects the side view and **3** compares both cars.
4. Press **Enter** to apply both cars or **Esc** to cancel. In the historic entry, apply to the preview first. Confirm the proposed equipment from the entry screen to register it in a career.
5. Run practice, return to the session plan and change settings between runs. Press **B** on the suspension sheet to recall the selected driver's fastest suspension setup for the selected practice weather. The tyre button recalls compound and pressure separately. The suspension locks for qualifying and the race. On the pit wall, the ride meter shows front and rear clearance in millimetres, body roll in degrees and contact with the track.

| Adjustment | Range and increment | What to look for |
| --- | --- | --- |
| Spring rate | 20–160 N/mm, step 5 | Stiffer springs reduce dive and squat. Watch for high wheel loads over kerbs. |
| Bump damping | 500–5,000 N·s/m, step 100 | Controls compression. A hard setting can transmit a sharper strike. |
| Rebound damping | 500–7,000 N·s/m, step 100 | Controls how quickly the suspension extends again after a bump. |
| Anti-roll bar | 0–100 N/mm, step 5 | A stiffer bar reduces body roll and increases that axle’s share of lateral load transfer. Zero disconnects the bar. |
| Ride height | 12–100 mm, step 2 | Front and rear heights set rake. In the 1981 season both ends must clear 60 mm at rest. |

**Try a comparison.** Select 1982 from Ground Effect. Open suspension, set 07 to Balanced and copy it to 08. Increase the front spring rate on 08 from 65 to 130 N/mm. Watch the two cars under braking with matching tyres, pressure and pace. On the floor page, the static front/rear figures replace the single height for tuned cars. A Low, Standard or High floor preset changes both heights together and keeps the other suspension settings.

The simulation uses a sprung body with front and rear vertical motion and roll, four tyre loads, separate compression and rebound forces, bump stops and load-sensitive grip. It runs at the physics clock, including in delegated sessions. Body motion and wheel loads inform 3D presentation. The rig uses the same solver with a 600 kg reference car and no aerodynamic load. Rates are effective wheel rates and the limits are game calibrations. The 2D car art stays unchanged. Cars without a custom setup and older suspended races keep their original handling. Solo lap records for tuned cars are separate from stock records.

Run `python tools/benchmark_suspension.py` for matched braking, cornering, kerb and flying-lap measurements at Goldstone.

## Race the ground effect era

Press **F** in the garage for **Ground Effect**. Choose the year with the arrows. Use **Y** for the engine and **F** to return to the floor without losing the other selection. The year applies to the whole grid.

- **V** fits both cars with Venturi tunnels. **B** returns to a plain floor. Click a height or use **7** and **8** to cycle each car between low, standard and high.
- Use the test-speed arrows or **− / +** to compare both cars on smooth asphalt. The table shows the ride height at rest, the running gap, how well the skirts seal, and the extra downforce and drag in newtons. A low floor seals well until the throat closes. Then the car scrapes and loses suction.
- Press **J** to inspect the cars in 3D, **U** to see the underside of a tunnel car and **Esc** to return. The workshop totals include the wings. The floor screen and pit wall show just the contribution from the tunnels.
- **3** starts a dry three-lap race. **Enter** opens the full weekend. The pit wall shows the selected car’s floor load, gap and seal in practice, qualifying and the race. Watch the numbers when braking, crossing a bump or putting a wheel on a kerb.
- **C** registers the displayed engine and floor for a twelve-round championship. In a career, use **F** from the office or calendar, then **Enter** to confirm both cars before the weekend. Switching floors is free. An active weekend locks the setup until the round ends, including when you save or delegate. Older suspended events keep their original cars.
- For a comparison, select 1982, leave 07 on standard and set 08 low. Raise the test speed to 220 km/h. Look for the loss of seal on 08, then try a practice run and watch what happens in the fast bends.

| GP1 season | Underbody rules and development |
| --- | --- |
| 1977 | Flexible edges seal the first tunnels. One rival adopts them. Career teams can opt in. |
| 1978–80 | Sliding skirts follow the road. A second rival adopts the design in 1979. |
| 1981 | Fixed skirts replace sliding skirts. The lowest setting clears 60 mm at rest. The car settles at speed. |
| 1982 | The last fixed-skirt design has more suction. The simulation uses lower running setups. |
| 1983 onward | All six cars lose the skirted tunnels, their extra load and their drag. Wings and the engine formula continue independently. |

The historical anchors are the [1977 Lotus 78 and the flat-bottom rule for 1983](https://www.formula1.com/en/latest/article/the-key-regulation-changes-in-f1-history-and-the-teams-that-nailed-them.2iq8c5E6S1HOffT5PBLl6i), the [1981 clearance checks](https://www.motorsportmagazine.com/archive/article/june-1981/42/san-marino-grand-prix-5/) and [the FIA’s account of fixed skirts in 1981–82](https://www.fia.com/sites/default/files/appendix_k_-_technical_regulations_for_historic_cars_-_published_on_09.12.2016_-_application_from_01.01.2017.pdf#page=91). Rival adoption, suspension response, heights and aerodynamic coefficients are game calibrations. The model adds tunnel forces to the existing chassis and wing physics. It does not simulate airflow around the entire car.

Run `python tools/benchmark_ground.py` to compare ten dry Goldstone flying laps with the same neural driver, 440 hp atmospheric engine, wings, tyres and fuel. The report checks the ride-height trade-off and verifies that 1976 and 1983 have identical performance under those conditions.

## Race the turbo era

From the garage, press **Y** or click **Turbo Era**. Select any year from 1977 through 1989 with the year buttons or the arrow keys. Choose **T** for a 1.5 L turbo or **N** for a naturally aspirated engine when both are legal. The diagram compares the throttle (gold) with the actual simulated boost response (green) at 85% of the rev limit. The driver lifts at three seconds.

- **3** runs a three-lap dry race at the selected circuit. **Enter** opens its full race weekend with practice, qualifying and race strategy.
- **C** opens a new twelve-round championship using the selected year and engine. The engine choice is fixed for the season. Starting a new season requires confirmation if a previous championship exists. The old season goes into the history folder.
- In a **career**, press **Y** from the team office or calendar. The year follows your career. On standard supply, choose **T** or **N** and press **Enter** to fit both cars, or **Esc** to leave the entry unchanged. A signed supplier fixes induction for the season. Engine and reliability development still use the works budget. A weekend locks its entry through qualifying, the race and any save or resume. A delegated round follows the same rules.
- The ordinary garage modes, including the original championship, retain the unrestricted Sound Lab setup. A lab turbo cannot override a historic entry or a career regulation.

| Season | What changes on the grid |
| --- | --- |
| 1967–76 | Career cars have atmospheric engines. |
| 1977–81 | A rival pioneers the 1.5 L V6 turbo. You can adopt it or keep the 3.0 L engine. Early units have long lag and higher engine and clutch wear. |
| 1982–83 | The other rival starts using a turbo inline four. Refuelling is still available. |
| 1984–85 | Every entry has 220 L. Race refuelling ends. |
| 1986 | All six cars run 1.5 L turbos. Fuel drops to 195 L. |
| 1987 | The atmospheric option returns at 3.5 L. The turbo limit is 4.0 bar absolute, or 3.0 bar on the boost gauge. Both formulas have 195 L. |
| 1988 | The turbo limit falls to 2.5 bar absolute, or 1.5 bar of boost. Turbos have 150 L. Atmospheric cars have no prescribed litre cap. |
| 1989 | The ban automatically removes every turbo. All teams use 3.5 L atmospheric engines. |

**One tank from 1984 to 1993.** A full race allowance is scaled to the chosen race distance. The dry three-lap race and a 50-lap Grand Prix both need fuel management. The pit wall shows litres where a cap applies and tank percentage otherwise. Pit stops can change tyres and repair damage. If the projection goes short, lower the pace or choose Lean. In the career, refuelling returns in 1994 and the atmospheric capacity drops to 3.0 L in 1995.

The car shapes, calendar and teams are fictional. Historic exhibition and championship grids use the existing low wings. Career cars keep their researched wings. The operating targets before the pressure limits, power curves, wear, fuel scaling and rival adoption dates are game calibrations. Garage output is a theoretical peak. The pressure gauge reads above a fixed 1 bar atmosphere.

Career save version 3 records the engine choice for each round. Loading an older career preserves the original file on the first save. An already suspended weekend can finish on the previous rules. Restarting that round or entering the next one applies the historical formula. A dash in an annual report means that the old save did not record the engine.

The historical reference points are drawn from [Formula 1's account of the turbo debut and ban](https://www.formula1.com/en/latest/article/the-key-regulation-changes-in-f1-history-and-the-teams-that-nailed-them.2iq8c5E6S1HOffT5PBLl6i), [the 1986 Williams technical review](https://www.formula1.com/en/latest/article/tech-tuesday-under-the-bodywork-of-1986s-best-f1-car-the-williams-fw11.4vqZ7cKhqMhfYgA6mwXYiu.html), [the FIA's 1987 technical regulations and 1988 amendments](https://historicdb.fia.com/sites/default/files/regulations/1728483251/formula_one_techical_regulations_1987.pdf) and [Honda's engine regulations table](https://global.honda/en/technical-review/PDF/F1-SP2/F1-SP2e.pdf#page=25).

## Fit a turbo in the Sound Lab

Press **B** in the garage, then **U** for Turbo. Choose **Z** for Small, **X** for Race or **C** for Large. Press **F** to fit the setup and **Esc** to return. Try **Space** for a solo run, **3** for a dry three-lap Grand Prix or **Enter** to plan a weekend. To return to stock, reopen the lab and press **F** on the fitted setup.

The two team cars share the settings and spin up independently. Rivals keep their original engines. This fitting applies to unrestricted events. The garage selection lasts until you close the game. A saved weekend keeps its own setup and a suspended race also keeps each rotor's speed, pressure, wastegate position, flutter and recent load. Older weekends stay naturally aspirated. Turbo test laps have their own personal best.

- **Power and lag.** A small turbo picks up quickly on corner exit. A larger one needs more time under load. Watch the boost gauge after a shift or a lift. Pressure falls quickly while the shaft coasts. Reapply the throttle early to use the residual shaft speed.
- **Reading the gauges.** The bar fills towards your target. The torque figure shows the extra torque available at the crank before the clutch, gearing and rear tyre grip limit acceleration. Each bar of actual boost adds 30%. The standard 440 hp car at the Race target of 1.60 bar has a theoretical ceiling of 651 hp. The pit wall shows both cars' pressure beside their temperature bars.
- **Fuel.** Practice, qualifying and race stints consume more fuel under boost. At full load, each bar adds 25% to the instantaneous burn rate. Pressure left after a lift costs no extra fuel. The planner budgets for a mixed lap, then the live range uses measured consumption. Lean limits pressure to 65% of target. The gold tick on the gauge marks a reduced limit.
- **Reliability.** Sustained boost heats the engine, wears the engine and clutch faster and can bring existing faults forward. Ease off or switch to Lean before a hot engine forces the driver to cool it. When coolant reaches 110 °C or oil reaches 140 °C, protection limits boost to 55% until coolant falls to 94 °C and oil to 115 °C. Inspect and repair the engine and clutch through the usual Grand Prix pit controls. Solo tests and duels have no stint or reliability costs.

These values are game settings. The 120 Hz car simulation drives both torque and sound. Muting, changing camera or fast-forwarding leaves the same physics in control.

## Try the Sound Lab

### Hear turbo lag

Press **B** in the garage, **U** on the Engine tab and **Space** to begin a 24-second test. Watch the orange throttle trace rise first. The green boost trace follows as the shaft accelerates. At full boost the wastegate opens and you hear the exhaust bypass. Listen for compressor flutter as the driver lifts at 9 seconds, then compare the short cuts on upshifts at 15 and 16.88 seconds.

Press **I** during the test to hear just the turbo. Press **I** again to bring back the engine. **V** switches between chase and cockpit sound. To try it yourself, hold **W** until the gate opens, release it sharply, then press it again before the shaft has slowed.

| Key | Turbo | Target boost | Spool time constant |
| --- | --- | ---: | ---: |
| **0** | Off | — | — |
| **Z** | Small | 0.80 bar | 0.18 s |
| **X** | Race | 1.60 bar | 0.42 s |
| **C** | Large | 2.40 bar | 0.86 s |

**1–8** selects an engine. The first visit to each layout previews the Race turbo unless you already fitted one. Each has its own settings. **U** returns to the Engine panel with your edits intact. Choose **0** in Turbo to listen to that layout without forced induction.

- In **Mix**, drag **Spool**, **Boost**, **Wastegate** and **Flutter** to balance the shaft whistle, rushing air, bypass exhaust and pulsing releases.
- Press **T** for **Tune**. Set the target gauge pressure between 0.40 and 3.00 bar and the lag between 0.10 and 1.20 seconds. The lag control sets how quickly the shaft accelerates. Time to full boost depends on engine speed, throttle and the charge left after a lift.
- **R** restores the active panel's levels or tuning. **F** applies a snapshot of the selected engine and turbo to both team cars for the current session. Press **F** on the fitted setup to restore the standard V12. The garage shows your team setting.

For a 1.5 L turbo V6, open the lab, press **3**, **T** and drag the displacement slider fully left. Press **U**, choose **X** and use **Space** to hear a pull or **F** to take it to the circuit.

All four layers are generated locally. Each car's shaft speed, pressure, gate opening and flutter respond to the engine and to gear changes. The test stand previews the response. On track the mixer follows each car’s measured pressure, including when that car passes the pits. Changing the mix or isolating a sound has no effect on the car.

### Compare eight engines

Press **B** in the garage and **C** on the Engine tab. The 32-second comparison gives each engine four seconds. It idles, holds 6,000 RPM at 72% throttle, pulls to its own limit, shifts up and lifts. The diagram below the tachometer shows one complete firing cycle in slow motion. Each row represents a separate exhaust group.

| Key | Layout | Capacity | Rev limit | What to listen for |
| --- | --- | ---: | ---: | --- |
| **1** | Inline-4 | 2.0 L | 9,400 | Four large pulses through a single collector. |
| **2** | Inline-6 | 3.0 L | 8,500 | Even intervals and long exhaust pipes. |
| **3** | V6 | 2.4 L | 11,200 | Alternating 90° and 150° gaps between pulses. |
| **4** | V8 | 3.0 L | 9,800 | A cross-plane crank groups successive beats on the same side. |
| **5** | V10 | 3.0 L | 15,500 | Short primaries and a high, rising pitch. |
| **6** | V12 | 3.0 L | 10,500 | The original DF-01, with a pulse every 60°. |
| **7** | Flat-12 | 3.0 L | 12,200 | The same firing rate as the V12 at equal revs, with different pipe resonances. |
| **8** | H16 | 3.0 L | 10,800 | Two offset crankshafts, four collectors and a geared whine. |

For a direct comparison, press **H** and switch between **2** and **3**. Both engines average 300 ignitions a second. Listen for the uneven spacing of the V6. Then switch between **6** and **7** to compare the two twelve-cylinder engines. **H** releases the hold.

Press **T** to open **Tune**. Drag the sliders to set displacement (1.5–4.5 L), rev limit (7,000–17,000 RPM) and primary header length (70–130% of the original). Each layout keeps its edits while the lab is open. **R** resets the selected layout in Tune or the three levels in Mix.

Press **F** to fit the current sound to cars 07 and 08, then **Esc** to return to the garage. You can hear it in solo driving, duels, practice, qualifying, races and the pits. Wren Racing starts with a V12, Vela Corse uses a V8 and Ecurie Nord uses an inline-six. To restore the V12, open the lab and press **F** again with the fitted setup selected. The fitted sound lasts until you close the game.

These are fictional acoustic setups. The mixer maps the simulation's idle and redline to each engine's range. The layout, displacement, sound redline and header length affect the sound. The fitted turbo controls the extra torque, fuel demand and mechanical load. Career development still sets the underlying car's power and durability.

### Start and stop the engines

From the garage press **B**, choose **Ignition** or press **Tab** ten times, then press **Space**. The 48-second sweep starts and stops all eight layouts. Press **1–8** to loop one engine or use **← / →** to change engines. Try **1** for the inline-four, **6** for the V12 and **8** for the twin-crank H16. The test uses your current tuning for each layout.

Each six-second run begins with the relays and fuel pump. Listen for the starter slowing against compression, then watch the cylinder lamps come on in firing order. The revs flare and settle to idle. At 3.48 seconds the spark cuts out. The flywheel coasts to a stop and the hot exhaust ticks as it cools.

| Slider | Sound |
| --- | --- |
| **Electrics** | Switch contacts, starter relay and pump |
| **Starter** | Pinion engagement, motor brushes and compression strokes |
| **Firing** | Cylinders catching, exhaust, induction and uneven idle |
| **Rundown** | Decelerating mechanical noise, final kick and cooling ticks |

**V** changes between chase and cockpit. **R** restores the four faders. The levels carry into the game for the session. The normal engine mix takes over once startup finishes.

In solo driving, let the car sit on the grid to hear the full start. Stop and release the throttle, then press **I** to shut down or restart. Applying throttle immediately returns you to driving. Duels and Grands Prix stagger the starters during the countdown. In the pits, an engine repair cuts the motor and restarts it before the work finishes. These sounds leave the physics, lights and service times unchanged.

### Hear a puncture become a blowout

Press **B** in the garage, open **Tyres** and press **Space** for a 40-second sweep. Use **1–8** to loop a five-second test, **← / →** to switch tests and **V** to compare chase and cockpit. Headphones make it easier to place each wheel. The diagram marks the affected corner and shows estimated air remaining, wheel load and speed.

| Key | Test | What to listen for |
| --- | --- | --- |
| **1** | Slow leak | The front-left hiss fades as the sidewall begins to fold. |
| **2** | Puncture | A sharp front-right release gives way to slower thumps under deceleration. |
| **3** | Flap | The left rear strikes the road once per revolution as the car accelerates. |
| **4** | Corner | The right rear gets louder as the load shifts onto it. |
| **5** | Rim | Metal starts to scrape through the damaged front-left casing. |
| **6** | Pit stop | The right rear falls silent as the car stops and stays quiet on fresh rubber. |
| **7** | Front burst | The right front tears open and loose tread hits the bodywork. |
| **8** | Rear burst | The larger left rear lets go at higher speed with a deeper impact. |

Adjust **Air Loss**, **Carcass**, **Rim** and **Blowout** separately. **R** resets these four levels. In a Grand Prix the first three also follow the **Tyres** fader on the Chassis tab. The race already tracks the punctured wheel and distance driven on it. The mixer estimates air loss from that distance and uses the existing tyre retirement after 1.35 laps on a flat to trigger the final blowout. Fitting fresh tyres clears the fault. The slow leak is a Sound Lab scenario.

### Hear a mechanical failure develop

Press **B** in the garage and choose **Failures**. Press **Space** for the 40-second sweep or **1–8** to loop one five-second test. Use **← / →** to change tests, **I** to mix in the V12 and **V** to move between chase and cockpit. The first seven tests end with a simulated repair. In the last test the engine seizes and vents pressure.

| Test | Listen for | Fader |
| --- | --- | --- |
| **1** Bearing | A low knock that grows under load | Internals |
| **2** Valves | A double tick and one weakening cylinder, easiest to hear with the V12 on | Internals |
| **3** Exhaust | A puff at the header on each affected firing stroke | Leaks |
| **4** Steam | Coolant hissing under pressure | Leaks |
| **5** Clutch | Chatter as the plates take up drive | Running gear |
| **6** Brakes | Disc rub slowing with wheel speed | Running gear |
| **7** Suspension | A loose front-left mount followed by the rear right | Running gear |
| **8** Seizure | Several symptoms building to a metallic stop | Internals, Leaks and Breakdown |

The four faders also control these sounds in a Grand Prix. **R** resets them. Try **Fault Trial** over five dry laps to hear both team engines develop trouble. Engine damage drives the knock, valve noise and leaks, with a stronger hiss at high temperature. These are sound cues for the existing engine condition. Clutch, brake and suspension sounds follow their respective parts. Repairing a part clears its symptoms.

### Compare circuit acoustics

From the garage press **B**, then click **Acoustics** or press **Tab** nine times. **Space** runs a 24-second sweep. Each scene uses the same two short V12 bursts, leaving a gap so you can hear the sound die away. Press **1–8** to loop a scene, **← / →** to change scenes or **V** to switch between chase and cockpit.

| Key | Scene | What to listen for |
| --- | --- | --- |
| **1** | Open field | A dry reference with no reflections |
| **2** | Left wall | The return shifts earlier and gets louder as the wall approaches |
| **3** | Grandstand | A softer repeat from the left |
| **4** | Pit straight | The grandstand and garages answer from opposite sides |
| **5** | Adelaide | Short, bright returns from close concrete walls |
| **6** | Underpass | The second burst sounds beneath a bridge |
| **7** | Tunnel | Repeated bounces between the walls and roof |
| **8** | Hillside | A distinct echo about 370 ms after the original burst |

Turn **Direct** down on **7** to hear the reflected sound alone. **Walls** controls the first rail and concrete returns, **Structures** controls stands, buildings and roofs, and **Echoes** controls hills and later reflections. The chart shows the modelled paths before the faders, with left in green and right in gold. The waveform shows the final mix. **R** restores these four levels. Changes carry into driving and race weekends until you quit.

On track the game samples barriers, spectator positions, terrain and overhead cover at the current microphone. Pit buildings and reflection strengths are estimates. At normal speed, remote cars have a travel delay based on 343 m/s and sound muffled behind ridges. Fast-forward keeps the velocity-based Doppler effect without stretching travel time. The radio, crowd and pit crew have separate mixes.

### Tune in to team radio

From the garage press **B**, **Tab** eight times, then **Space**. The **Radio** tab plays eight short calls over 24 seconds. Press **1–8** to loop one call, **← / →** to change calls or **V** to compare the pit wall with the driver's headset.

| Key | Call | What to listen for |
| --- | --- | --- |
| **1** | Check | The engineer keys the transmitter and checks the shared channel. |
| **2** | Car 07 | The first driver answers through the in-car microphone. |
| **3** | Car 08 | The second driver acknowledges in a higher voice. |
| **4** | Push | The engineer orders car 08 to pick up the pace. |
| **5** | Rain | Car 07 reports rain on the circuit. |
| **6** | Box | The engineer calls car 07 in at the end of the lap. |
| **7** | Crew | The pit crew confirms the tyres are ready. |
| **8** | Release | The crew sends the driver back out. |

Drag **Engineer**, **Driver**, **Crew** and **Static** to set the balance. Turn **Static** down to take out the switch clicks, hiss and interference. **R** resets this tab's levels, **M** mutes the game and **Esc** returns to the garage. Your levels last until you close the game.

The English phrasebook ships with Kokoro voice clips for the engineer, both drivers, the crew and the strategist. The receiver narrows the voice bandwidth and adds a short burst of noise as the transmitter closes. The game plays the clips offline.

After changing radio dialogue, regenerate the clip bank with `python tools/render_radio_clips.py kokoro-v1.0.int8.onnx voices-v1.0.bin` in a development environment with `kokoro-onnx` installed. The model files are available from the [Kokoro ONNX v1.0 release](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0).

### Listen from the grandstand

From the garage, press **B**, **Tab** seven times, then **Space** for a 24-second run through the **Crowd** tab. Press **1–8** to loop an individual scene or **← / →** to switch scenes. **V** compares the grandstand with the driver's seat.

| Key | Scene | What to listen for |
| --- | --- | --- |
| **1** | Bank | Wind catches a loose flag on the grass bank. Listen for the birds between conversations. |
| **2** | Grid | The low murmur rises as the field prepares to start. |
| **3** | Lights out | A wave of cheering rolls through the seats as the field gets away. |
| **4** | Flyby | A V12 sweeps past the rail microphone and the crowd reacts. |
| **5** | Overtake | The front rows call out as the two cars swap places. |
| **6** | Applause | Individual handclaps stand out against the distant rows. |
| **7** | Chequered | A longer roar, whistles and applause greet the winner. |
| **8** | Rain | Rain drums on the canopy as the crowd quietens. |

Drag **Crowd**, **Cheers**, **Claps** and **Trackside** to balance the layers. To hear the hands alone, loop **6** and lower the other three sliders. **R** resets the four levels. **Esc** returns to the garage. The settings carry into races until you close the game. **M** mutes all sound.

Start a dry race with **3** from the garage. Use **V** to switch between cameras. A fixed trackside microphone stays by the rail as cars pass. From the car, spectators approach on the side where the stand sits, then fade behind you. Practice has fewer spectators than qualifying or the race. On circuits without stand positions the crowd gathers by the start line. A nearby collision draws a brief gasp. Passing a rival and taking the flag each get their own response.

The mixer builds the crowd from overlapping vowel sounds, individual calls, whistles and handclaps. Wind, fluttering canvas, birds and rain on the roof share the Trackside slider. The lab adds its own passing V12 on **4**. On track you hear the actual cars. All the sounds are generated as you play.

### Follow a pit stop

From the garage, press **B**, **Tab** six times, then **Space**. The **Pits** tab plays a 24-second sequence. Use **1–8** to loop a test, **← / →** to change tests and **V** to switch between the pit wall and the driver's seat.

| Key | Test | What to listen for |
| --- | --- | --- |
| **1** | Entry | The V12 approaches, blips on the downshift and settles to idle. |
| **2** | Queue | The driver holds behind a busy box and feathers the throttle. |
| **3** | Wheels off | Two jacks lift the car. Four air guns break the nuts loose and spin up as the wheels come off. |
| **4** | Wheels on | The hubs clunk, the guns hammer the nuts tight and the car drops off the jacks. |
| **5** | Fuel | The coupling locks, fuel pulses through the hose and the line vents on release. |
| **6** | Repair | A ratchet and hand tools work on the nose of the car. |
| **7** | Release | The driver pulls away and shifts up past the box. |
| **8** | Garage | The compressor cycles behind the fan, drawers and hand tools. |

Drag **Lane**, **Wheels**, **Service** and **Garage** to mix the four layers. For a close listen to the guns, loop **3** and lower **Lane** and **Garage**. **R** resets these four levels. **Esc** returns to the garage. Your levels carry over for the session, including the workshop sounds in the garage and the **J** inspection view. **M** mutes all sound.

During a Grand Prix, follow a car into the pits. The crew uses the same clock as the pit camera and performs only the work you ordered. A fuel-only stop skips the jacks and guns. If your other car arrives early, you can hear it waiting. The V12 synthesiser models the lane revs from the driver's progress through the stop. The nearest passing car on the straight supplies its own speed, revs and gear. All sounds are generated live, without recordings or changes to race timing.

### Hear a shower cross the circuit

From the garage, press **B**, **Tab** five times, then **Space**. The **Weather** tab plays eight tests over 24 seconds with the engine and other mechanical sounds muted. Press **1–8** to loop a test or **← / →** to switch tests. Headphones make it easier to follow the water across the car.

| Key | Test | What to listen for |
| --- | --- | --- |
| **1** | Drizzle | Individual drops land around a stationary car. |
| **2** | Downpour | The drops merge into a steady rush as the shower intensifies. |
| **3** | Visor | Accelerating into the rain brings more drops against the driver's visor. Press **V** to compare the chase microphone. |
| **4** | Spray | The sky clears. The tyres still throw water as the film on the track gets deeper. |
| **5** | Puddles | The left wheels hit a pool, then the right wheels hit another. Listen for the rear tyre following the front. |
| **6** | Aquaplane | A deeper rush under the floor marks the moment the tyres start to lift on standing water. |
| **7** | Traffic | Another car's spray sweeps across the cockpit while speed and track water stay constant. |
| **8** | Drying line | Spray dies away as the car reaches a dry strip at the same speed. |

Drag **Rain**, **Visor**, **Spray** and **Splash** to mix the four layers. **Visor** is audible only in the cockpit. For a close listen to the puddles, loop **5** and turn **Spray** down. **R** restores all four levels and **Esc** returns to the garage. Your mix carries into race weekends for this session.

Press **4** in the garage to try a wet 3D Grand Prix. Press **V** four times for the driver's seat, then **Z** to expand the view. During practice, qualifying and the race, the mixer samples rain at the microphone and water at each tyre. It estimates how much of the car ahead's spray reaches the driver from the gap, speed, heading, wind and water depth. Droplets, spray and splashes are synthesised live. Audio never changes grip, drainage or the race clock.

### Listen to a crash

From the garage, press **B**, **Tab** four times, then **Space**. The **Crash** tab plays eight tests over 24 seconds with the rest of the car muted. Press **1–8** to loop a test, **← / →** to change tests or **V** to switch between cockpit and chase microphones.

| Key | Test | What to listen for |
| --- | --- | --- |
| **1** | Tap | Two light knocks against the nose. |
| **2** | Wheels | Exposed tyres catch and release on the left, then on the right. |
| **3** | Scrape | A shallow impact starts a sustained grind. Joints in the rail pass more slowly as the car slows. |
| **4** | Rear hit | A low thump through the engine and gearbox mounts. |
| **5** | Crumple | A nose impact buckles the bodywork in a series of snaps. |
| **6** | Barrier | A head-on strike flexes the rail, kicks back through the chassis and scatters fragments. |
| **7** | Debris | Tyres flick loose pieces into the floor. Listen for the second cluster near the rear axle. |
| **8** | Rebound | A car strikes another car and hits the barrier twice while the first fragments are still bouncing. |

Drag **Impact**, **Crumple**, **Scrape** and **Debris** to balance the layers. Try dropping **Impact** to zero in test **6** to hear the panels tear and the pieces bounce. **R** resets the four levels. **Esc** returns to the garage. The levels carry into driving and race weekends for this session.

The mixer synthesises every stroke and bounce in real time. The speed at which the surfaces close drives the impact, while the speed along the surface drives the scrape. A fast brush can sound quite gentle until the wheel catches. For hits at 8 m/s closing speed or above, the mixer estimates how loose fragments might bounce and settle. A tyre picking up debris in a race triggers a separate sound from the actual track hazard. These sounds leave handling, damage and saved games unchanged.

### Hear the air around the car

From the garage, press **B**, **Tab** three times, then **Space**. The 24-second **Airflow** sweep starts in the cockpit with the engine, transmission and tyres muted. Use headphones to hear a gust move between the two sides of the car. Press **V** to compare the chase microphone.

| Key | Test | What to listen for |
| --- | --- | --- |
| **1** | Run-up | Wind rush grows brighter as the car accelerates to 234 km/h. |
| **2** | Crosswind | A gust hits one side of the cockpit, then the other. |
| **3** | Bare car | Air spills off the exposed wheels and suspension of the 1967 car. |
| **4** | High wing | At the same speed, the 1968 rear wing adds a higher whistle and more hiss. |
| **5** | Low wings | Hear the two lower tones from the 1969 front and rear wings. |
| **6** | Wake | The steady rush drops as turbulent air starts pulsing over the screen. |
| **7** | Helmet | A gust shakes the air around the driver's head before braking. |
| **8** | Rattles | The instrument mounts buzz with engine speed and clatter as the wheels hit bumps. |

Press **1–8** to loop a test or **← / →** to switch tests. Drag **Wind**, **Aero**, **Buffeting** and **Cockpit** to balance the layers. For the clearest wing comparison, leave only **Aero** up and switch between **3**, **4** and **5**. The **Cockpit** layer is audible only in the driver's seat. **R** restores the four levels and **Esc** returns to the garage. The settings carry into driving and race weekends for this session.

The mixer generates all four layers without recordings. It uses velocity relative to the air, the fitted wings' loads and drag, engine revs and contact at each wheel. Race weekends estimate ambient wind from the weather front, local rain and elapsed time. Solo and duel runs use still ambient air. In traffic a moving car ahead can disturb the air at a following car. Wind and wake estimates affect audio only. Handling, lap times and saved races are unchanged.

### Listen to the drivetrain

From the garage press **B**, **Tab** twice and **Space**. The 24-second run isolates the transmission and engine mechanics. Press **V** for the cockpit, where you can hear the lever move, the gear engage and the clutch take up the load. Watch the two rear speeds separate in the hairpin.

| Key | Test | What to listen for |
| --- | --- | --- |
| **1** | Launch | Clutch judder fades as the engine and input shaft match speeds. |
| **2** | Upshift | A short clack interrupts the whine at each change. The final drive keeps climbing in pitch. |
| **3** | Overrun | A lift reverses the load on the teeth. Listen for backlash as the driver gets back on the power. |
| **4** | Downshift | The lever crosses the gate, the revs rise and the clutch bites again. |
| **5** | Hairpin | The differential chatters under power as the outside rear runs faster. |
| **6** | Slip | A damaged clutch rasps as the revs flare. |
| **7** | Reverse | The extra idler gives reverse its own whine. |
| **8** | Valves | In neutral the crankcase, timing drive and valve seats are audible on their own. |

Press **1–8** to loop a test, **← / →** to change it and **Space** to stop. Drag **Gearbox**, **Clutch**, **Differential** or **Mechanics** to change their levels. **Mechanics** is shared with the Engine tab. **R** restores the visible controls. Your mix carries into driving and race weekends for the rest of the session.

All four sounds are generated in real time without recordings. Each car supplies its own revs, throttle, gear, road speed and rear contact speeds. Race damage and repairs change the clutch sound. The audio model estimates plate slip, gear tooth counts and differential chatter. It leaves handling and saves unchanged.

### Listen to the chassis

Press **B** in the garage, then **Tab** to select **Chassis**. Press **Space** to hear all eight tests with the engine off. The 24-second sweep uses scripted wheel inputs and the same real-time synthesis as the race. The screen shows each wheel's load and grip state alongside the sound waveform.

| Key | Test | What to listen for |
| --- | --- | --- |
| **1** | Corner | Tyre scrub builds into squeal as side force approaches the grip limit. |
| **2** | Lock-up | Brake rub, a front-left skid and a rhythmic thump as the wheel starts turning again. |
| **3** | Wheelspin | The driven rear tyres break traction under power. |
| **4** | Bumps | Left and right suspension strokes, then a hard landing on the bump stops. |
| **5** | Grass | Individual wheels cross the verge and throw up loose debris. |
| **6** | Rain | Wet tread, water displacement and loss of road contact. |
| **7** | Puncture | Escaping air and the right rear sidewall striking the road once per turn. |
| **8** | Damage | Grinding brakes and a worn front suspension over a rough surface. |

Press **1–8** to loop a test, **← / →** to change it or **Space** to stop. **V** switches listening position. Adjust **Tyres**, **Brakes** and **Suspension** separately. The mix follows you into driving and race weekends until you close the game. **R** resets just the current tab. **M** mutes and **Esc** returns to the garage.

On track, each contact patch supplies speed, wheel load, longitudinal and lateral grip demand, brake pressure, terrain and puncture state. The mixer uses wheel-specific flat spots from the simulation during timed sessions and Grands Prix. It also estimates wheel rotation during slip, suspension travel and bottoming out. The live mixer runs separately from rendering and falls back to local playback if it cannot start.

### Run a single engine

Press **B** in the garage, choose an engine with **1–8** and press **Space** for a repeatable 12-second run from idle through two upshifts, a lift and two downshifts. The oscilloscope shows the outgoing audio. Try the same run in **Chase** and **Cockpit** with **V**. To rev it yourself, hold **W**, move the throttle with the mouse or trim it with **← / →**.

Drag the exhaust, intake and mechanics sliders to hear each part in isolation or adjust the balance. These levels carry into driving and race weekends until you close the game. **R** restores the default levels on the test stand. **M** mutes the game. **Esc** returns to the garage.

For a trackside pass, start a dry Grand Prix with **3** and press **V** three times. The microphone stays beside the circuit as the camera pans. Listen for the pitch falling as the field passes. In solo and head-to-head modes, press **V** twice from chase view for trackside sound.

All engine audio is synthesised locally from the car's revs, throttle, gearing and condition. Each V12 fires six times per crank revolution. Separate exhaust banks, intake pulses, reflected pressure waves and gear whine give the car its voice. The pipe lengths and resonance strengths are tuned by ear. The model has no recorded engine samples and makes no changes to lap timing or vehicle dynamics.

## Graphics quality

Click **Graphics** in the garage or press **F10**. Choose a preset with **1–3** or click its name, then press **Esc** to return. The game saves your choice in `graphics.txt` alongside your personal records.

Under **Pit Crew**, click a portrait or press **4** for Standard, **5** for Catgirls, **6** for Schoolgirls or **7** for Maids. The choice applies to both of your cars in every season from 1967 to 1999, including custom career teams. It works in the 3D and classic overhead pit views. The game saves the choice separately in `pit_crew.txt`, so it carries across races and restarts.

Catgirls, Schoolgirls and Maids wear your car’s colours automatically. The uniforms follow your team’s paint when you switch careers. The DF-89 uses its own navy and gold livery.

| Preset | Render scale | Full 3D view | MSAA | Anisotropic filtering |
| --- | ---: | ---: | ---: | ---: |
| 1 · Standard | 100% | 1280 × 768 | 4× | 8× |
| 2 · High (default) | 150% | 1920 × 1152 | 4× | 16× |
| 3 · Ultra | 200% | 2560 × 1536 | 8× | 16× |

High and Ultra render a larger image and filter it down to the game canvas before adding instruments and text. The same scale applies to smaller 3D views and mirrors. MSAA and filtering are capped by GPU support. Software graphics are unchanged.

On all three presets, look for grandstand roofs, trees, gantries and painted barriers moving across glossy bodywork and helmet visors. Each circuit with trackside scenery captures a set of views along its route at load time. Cars blend the nearest views with the live sky as they travel. These reflections show fixed scenery. Other cars and moving people are absent from the captures.

Perspective race cameras use screen-space ambient occlusion to shade close gaps around wheels, suspension, wings and trackside structures. The shading fades with distance and skips rear cameras, the pedal camera and overhead maps. For a close look at both effects in **Watch 1989**, press **J** for the driver camera and **H** to put on the helmet.

In **Watch 1989**, follow the Adelaide start straight into the first chicane to see resurfacing strips and sealed repairs, tyre scuffs on the kerb crests and water stains along the concrete walls. The wear patterns stay in place as the track gets wet and the sheen changes. These visual details leave grip, kerb height and wall contact unchanged.

Look along the left verge on the same straight for mowing stripes, dry patches and tufts at the foot of the wall. Beyond the fences, the gums have pale, peeling bark and hanging leaves. The reeds around Rymill Park sway from their roots. On the calendar circuits, the same 3D renderer draws layered pines and broadleaf trees, with gaps in the foliage that let sunlight through.

Once the cars leave Victoria Park, look for the hatched median on Wakefield Road and the parking bays along East Terrace. At Flinders Street the traffic lights are switched off for the race. The faded arrows and pedestrian crossings follow the everyday streets, even where the racing line turns away. Slotted drain covers sit between the white lines and the concrete walls. These street details are an interpretation of the period and have no effect on driving.

In Adelaide’s 3D pit lane, the yellow line separates the dark asphalt from brushed concrete at the garages. Look for the slotted drain by the doors and the tyre marks leading into each working box. The close-up pit stop cameras also show worn paint, saw cuts and oil spots around the crew. These details leave grip, pit timing and the car’s route unchanged.

In 3D chase and cockpit views, a very light motion blur fades in above 54 km/h on the road and nearby scenery. It leaves cars, mirrors and instruments sharp on all three presets.

In perspective views, a subtle depth of field softens distant detail beyond 80 metres. Long shots keep the camera's subject in focus. Mirrors, instruments and overhead maps stay sharp.

Look down a long straight in cockpit, chase or trackside view. Atmospheric haze softens distant scenery and takes on a warmer tint towards a low sun. On hot, dry days you can see the air shimmer just above the asphalt. The effect starts beyond 28 metres and leaves mirrors and instruments untouched.

All three presets use the difference between mean track and air temperatures during a race weekend. Rain, surface water and cloud cover reduce the shimmer. Dry drives without a temperature simulation assume sun-warmed asphalt. Both effects pause with the simulation.

When following another car in **Cockpit** or **Chase**, watch the air ripple behind its exhausts as it accelerates. The two trails follow the car through turns and fade as the gap opens. They respond to engine revs and acceleration even on cool asphalt.

Run `python tools/benchmark_graphics.py --seconds 10` to time the Adelaide presets. The benchmark requests chase and cockpit views with rain effects and dry handling. It excludes audio and window presentation. Results, frame timings and screenshots go to `output/qa/graphics/realtime`. Omit `--seconds 10` for a fixed 300-frame run in `output/qa/graphics`.

**Check the scene before comparing frame rates.** With the grid crew installed, the 300-frame run can end during the grid walk. Check the screenshot and the CSV columns `tick` and `spraying_cars`. If the race tick stays at zero, the timings cover the pre-start sequence. For a longer sample, try `--frames 2400` and compare rows where the race clock advances.

## Drive the DF-01 in 3D

Press **Space** for a solo test or **H** for head-to-head racing. On the duel setup screen select the rival’s pace and lap count, then press **Enter**. Hold **W** as the lights go out. You drive the green 07 against the red 09. Both modes run in the dry. The five-speed manual is the default. Car 07 uses your garage engine, gearbox, brake and suspension settings.

Both modes open in chase view. Press **V** once to get behind the wheel. Watch the rev counter and shift lamps, and look in the mirrors before turning in. The two mirrors show overlapping sections of a live rear-facing camera. Press **V** again for a trackside camera that pans as you pass.

In cockpit view, the driver looks slightly into each turn, nods forward under braking and settles back on acceleration. Head movement fades as the car stops. The mirrors and dashboard stay fixed to the car.

| Driving keys | Action |
| --- | --- |
| **W / S**, **A / D** or arrows | Accelerate, brake and steer. |
| **Q / E** | Shift down or up. At rest, shift down twice from first through neutral into reverse. |
| **I** | In solo driving, switch the ignition off or on while stopped with the throttle released. |
| **V** | Cycle through chase, cockpit, trackside, grandstand, overhead and helicopter. |
| **F3** | Fly alongside the TV helicopter or switch to its live feed. |
| **C** | Switch between north-up and car-up overhead views. |
| **+ / −** or scroll | Zoom the external cameras. |
| **Tab / X** | Toggle the map or switch between 3D and software. |
| **Esc / R** | Pause or restart. |

Cross the line forwards to start the timer. Pass each checkpoint in order, then cross the line forwards again. A spin, a trip through the runoff or a scrape against a wall can cost time without invalidating the lap. If you miss a checkpoint or cross the line backwards, the next forward crossing starts a fresh attempt.

Steering moves the front hubs. The suspension follows each wheel over crests and under braking. Tyre compression is a visual estimate from wheel loads. A high-rev shift can produce a brief exhaust flare. Sliding tyres lay rubber on the road. Marks last for the session, including restarts, and stay out of save files.

### Inspect both cars

Press **J** from the garage, wing setup or career office. Use **1** and **2** to focus on a car, or **3** to compare. Drag to rotate, scroll to zoom and right-drag to pan. **T** cycles through technical views. **R** resets the camera and **Esc** returns.

In the standalone inspection, press **W** to cycle car 07 through the 1968 high rear wing, paired wings, the 1969 low mounts and the original 1967 design. Car 08 stays wingless for comparison. The wing setup screen shows your proposed settings and the career office shows your current team's car, drivers and development. Inspection leaves the setup unchanged.

## Run a 3D race weekend

Press **Enter** in the garage to start a Grand Prix. Choose the race distance and forecast, then run practice, qualifying and the race. Select **Rain** on the session briefing to practise on wets. Practice and qualifying share a weather choice that you can change independently of the race forecast. Manage both cars or drive one yourself during practice. Qualifying sets the six-car starting grid.

1. **Practice.** Press **Enter** on the entry sheet. Choose **Manage Both**, **Drive 07** or **Drive 08**. Each driver's first three valid practice laps add 0.3% each to their target pace, up to 0.9%. Press **Enter** during a run to bank the completed laps. On the time sheet, **R** repeats practice and **Q** opens qualifying.
2. **Qualifying.** The AI drives an out lap and three consecutive flying laps. The fastest valid lap sets each driver's time. Check your [release times](#read-the-track-and-time-qualifying) and setup before starting. Once the grid is set, the main setup sheets lock.
3. **Race.** Press **Enter** on the qualifying results to return to the grid. Check both pit plans with **B**, then press **Enter** to apply them. Press **Enter** on the grid to manage the race from the [pit wall](#pit-wall-controls). In a standalone weekend you can skip straight to the race with **R** on the provisional grid.

For a season, press **C** for the championship or **K** for a career and enter the next round. The same cameras follow your team through the weekend. Results count towards the drivers’ and constructors’ standings. You can resume a saved race in either view.

**For a quick start in the rain**, press **4**, then **V** and **Z**. In chase view, watch the reflections and spray as the pack crosses patches of standing water. When a shower ends, the racing line dries as cars pass. Check the road water reading before switching back to slicks.

**Watch the weather from the cockpit.** From the opening garage press **4**, cycle **V** to **Cockpit**, then press **Z** to expand the view. Rain beads creep down the visor at low speed and stream towards the edges as the car accelerates. Look for reflections of the cars and trackside boards in the wet road. The central sightline stays clear of visor drops.

For a dry comparison press **3** in the garage. Clouds cast moving shade across the track, the flags flutter and the trees sway. Look for the sky reflected in the bodywork as the car turns. These 3D effects follow the session clock, so **Space** on the pit wall freezes the weather with the race. They leave grip, lap timing and the software view unchanged.

Watch the 3D crowd at the rail and in the grandstands. Fans clap, cheer and wave 12 different national flags, with Australian flags especially common at Adelaide. For a close look, run `python tools/preview_spectators.py` to save four stills in `output/qa/spectators`. Add `--movie` to record a 12-second clip with `imageio-ffmpeg`.

**Read race commentary.** Press **3** in the garage for a three-lap Grand Prix. During the race, press **J** or click **Commentary** to toggle between **Text** and **Off**. The commentators cover the whole field, and captions advance in real time even at 16×. Team radio takes priority. Press **R** until the radio reads **Off** if you want uninterrupted commentary.

The commentators have their own calls, opinions and occasional Murray-isms. Bert Vale and Jo Finch cover 1967–77, Nell Reed and Len Pike take over in 1978, and Max Rowe and Eva Kent call the races from 1989. They refer to previous winners and rivals who have shared a podium at least twice. In a career, those memories follow drivers across team changes.

**Use the pit-wall radio.** During a live race, practice or qualifying, press **R** or click **Radio** to cycle through **Team**, **07**, **08** and **Off**. Switching the radio off leaves the car and circuit sounds alone. Press **I** or click **Position** to request a report from the tuned car. On Team, the report follows the selected team car or falls back to an active teammate. Before the first valid practice or qualifying time you hear the driver's lap status.

Try **3** from the garage, wait for the start, then change car 07's pace. The engineer calls the order and the driver answers. The captions identify the speaker and car. Only one person speaks at once. Urgent warnings can interrupt routine reports. The engine and crowd recede while someone speaks and return when the transmission ends. Race speed controls do not speed up the voices. The same radio is available throughout the career as a management aid.

Watch for a puncture, a bent wheel, hot brakes or smoke. Press **H** on the pit wall to check the car and choose repairs. During a stop, the camera cuts to the team’s pit box. If both drivers arrive together, the second waits while the crew finishes the first car. The on-track camera returns after the car rejoins.

**Watch a 1989 tyre change.** Follow a car into the pits in a 1989 Grand Prix in 3D. At each wheel, one mechanic kneels with an air gun while two others exchange the tyres. The front fitters steady the car at the sidepods. Watch for the gunners’ raised hands, the two jacks pulling clear and the chief lifting the red **BRAKES ON** board.

The 15-person crew wears white short-sleeved shirts with team colours on the shoulders. The wheel positions and overhead air lines follow [Bernard Bakalian’s overhead view at Jerez](https://www.artphotolimited.com/uk-en/fine-art-photography/sport/sports-cars/formula-1/photo/bernard-bakalian/ayrton-senna-jerez-1989-pit-stop). The kit and brake board draw on [LAT Photographic’s rear view at Hockenheim](https://www.flickr.com/photos/124307229%40N06/14141905310/). The movements fit the game’s seven-second tyre change.

Run `python tools/film_pit_crew.py` for a 15-second Wren stop or add `--detail` for half-speed close-ups. Run `python tools/animate_pit_crew.py` to export the animated GLB. Both tools write to `output/Adelaide 1995/1989/Pit crew v9`.

Choose your crew in [Graphics](#graphics-quality) with **F10** in the garage. The 1989 3D stop uses 15 people. In the other years, six mechanics handle the wheels, fuel and release board. Changing the crew preserves the service schedule, refuelling rules and rival teams. Until you save a choice, you can set `DOWNFORCE_PIT_CREW` to `catgirls`, `schoolgirls` or `maids`. The default is Standard. The 1989 film and GLB tools use their own flags and write to folders under `output/Adelaide 1995/1989`.

| Pit crew | Garage shortcut | 1989 export flag | Folder |
| --- | --- | --- | --- |
| Standard | F10, then 4 | None | `Pit crew v9` |
| [Catgirls](docs/catgirl-pit-crew.md#preview-the-3d-crew) | F10, then 5 | `--catgirls` | `Catgirls` |
| [Schoolgirls · School Motor Club](docs/schoolgirl-pit-crew.md#preview-the-3d-crew) | F10, then 6 | `--schoolgirls` | `Schoolgirls` |
| [Maids · Maid Service](docs/maid-pit-crew.md#preview-the-3d-crew) | F10, then 7 | `--maids` | `Maids` |

### Choose a circuit

[Adelaide race modes](#adelaide-race-modes) · [26-car grid](#the-26-car-grid) · [TV](#pit-wall-and-tv) · [Race control](#race-control-and-recovery) · [Neural drivers](#how-the-adelaide-grid-drives) · [Graphics settings](#graphics-quality)

From the garage, press **A** for the circuit guide. Click a layout or use the arrow keys and **Enter** to select it. Press **3** in the guide to race the highlighted circuit straight away. Back in the garage, **3** starts a dry exhibition and **4** starts a wet one. Both run for three laps in 1968. Manage cars 07 and 08 against four rivals. Arden starts with medium wing angles and Bellini runs wingless. Try following Bellini down the straight, then switch to Arden through the bends. This exhibition leaves your career and championship saves alone.

**Try the climb at High Tor.** From the first garage screen, press **A**, **↑**, then **3**. Press **V** and **Z** for a full-screen chase up the hill. Watch the gold dot move along the elevation profile below the map. The two numbers show altitude in metres and the grade ahead and behind the car as a percentage. High Tor has 25.2 metres between its highest and lowest sections. It is an extra demonstration circuit, separate from the twelve flat championship venues.

**Drive Sussy Circuit II.** In the circuit guide, use the arrows beside the lower card to find the 6.542 km figure eight. Press **3** to race it or **Enter** to select it for solo driving and race weekends. From the command line, run `python run.py --race-3d Sussy_Circuit_II`.

To set your own wings, press **W** in the garage, adjust both cars and press **3**. The selected circuit carries through to the wing tests and exhibition, including imported tracks.

### Six-car race cameras

| Camera key | Action |
| --- | --- |
| **V** | Cycle through grandstand, chase, overhead, trackside, cockpit and helicopter cameras. |
| **F3** | Fly alongside the TV helicopter or switch to its live feed. |
| **Z** | Expand the race view or return to the pit wall. **F11** toggles the whole window between fullscreen and windowed mode. |
| **1–6** | Follow any of the six cars. |
| **Tab** | Toggle the circuit map. |
| **X** | Switch between 3D and the classic software view during practice, qualifying or the race. |

## Adelaide race modes

From the opening garage, press **A** and use the lower circuit card to select [Adelaide 1995](circuits/Adelaide_1995.md). Press **Enter** to return to the garage. All modes use the 3.780 km layout. The **1989** label identifies the cars. The spectator shortcuts **5–8** require the built-in clockwise route with its original start line.

| Garage key | What you'll do | From source |
| --- | --- | --- |
| **Space** | Drive a solo lap. Keep right after the final hairpin to try the pit lane. | `python run.py circuits/Adelaide_1995.json`, then **Enter**, **Space** |
| **3 / 4** | Manage a six-car 1968 exhibition in dry weather or rain. | `python run.py --race-3d Adelaide_1995` or `python run.py --wet-3d Adelaide_1995` |
| **5** | Watch a solo 3.0 L V10 lap. | `python run.py --adelaide-v10` |
| **6** | Watch the 1989 DF-89 attack driver lap alone. | `python run.py --adelaide-1989` |
| **7** | Watch a two-lap sprint between 07 and 09. | `python run.py --adelaide-sprint` |
| **8** | Watch 26 cars race for three laps, starting with the camera on 07. | `python run.py --adelaide-grid` |

In the 3D full-grid exhibition, **Space** skips the grid walk. Before the lights go out, **F5** toggles the safety car and **F7** stages a medical drill. After the start, **F5** opens Race Control, **F1** visits the pit wall and **F10** opens GP1 TV. These keys change function in the [six-car weekend](#run-a-3d-race-weekend).

[Pit wall and TV](#pit-wall-and-tv) · [Race control and recovery](#race-control-and-recovery) · [Cars and cameras](#adelaide-cars-and-cameras) · [Full grid](#the-26-car-grid) · [AI and training](#how-the-adelaide-grid-drives)

### Pit wall and TV

**Watch the flags.** Adelaide has 19 trackside marshals and a finish official in 3D. The post before a hazard waves yellow until it clears. On the original grid the finish official waves the chequered flag on the leader's final approach. The marshals and DF-89 pit crew share a body rig and wear different uniforms. Each marshal has a fixed appearance and looks towards approaching traffic.

**Join the team on the pit wall.** Press **8** in the Adelaide garage to watch the 26-car DF-89 exhibition in 3D. After lights out, press **F1** to visit your driver's team. Each of the 13 teams has a principal, two race engineers and a timekeeper. They follow their cars down the straight, use their headsets, celebrate passes and wins, and react to retirements. For a demonstration, enable **F7** before the start and watch the crew for cars 07 and 08 on lap one.

| Pit wall control | What happens |
|---|---|
| **[** / **]** or **←** / **→** | Change driver in running order. The camera follows the selected driver's team and stays with the crew if that car retires. |
| **T** | Hold a close-up of the selected car's timing monitor. Press again to resume the automatic views of both monitors, the timekeeper's chart and the engineer. |
| **F2** | Call two mechanics out with a slick and wheel gun for a nine-second rehearsal. Both cars keep racing. |
| **F1** | Return to the race view. |

The CRTs and paper chart show the running positions, completed laps and last lap times for both cars. The six-car Grand Prix crews on the original Adelaide layout respond to actual pit visits. The **F1** camera and **F2** rehearsal are exclusive to the DF-89 exhibition.

Run `python tools/preview_wall.py --movie` with `imageio-ffmpeg` installed to record highlights with stereo game audio in `output/Adelaide 1995/Pit wall`. Omit `--movie` for stills only.

**Go behind the cameras with GP1 TV.** Press **8** in the Adelaide garage for the 3D DF-89 exhibition. After lights out, press **F10** to visit the pit reporter. The race continues while you watch.

| Key | View |
|---|---|
| **1** | A reporter interviews your driver's race engineer. A camera operator, boom operator and camera assistant handling the cable film the exchange. |
| **2** | Max Rowe and Eva Kent in the commentary booth follow the leaders and race flags. |
| **3** | A producer, vision mixer and sound technician run TV control. The CRTs show animated illustrations of the leading cars in running order. |
| **[** / **]** or **←** / **→** | Change driver and team in the pit interview. |
| **Space** | Pick the next camera for four seconds before automatic cuts resume. |
| **M** | Toggle sound. Captions stay visible. |
| **F10** | Return to the race. |

On the results screen, choose **Press Conference** or press **F10** to hear the moderator interview up to three actual finishers in front of the press. Each exchange lasts six seconds. **Space** changes the camera, and **Esc** or **F10** returns to the results. You can replay the interviews without changing the classification. The game synthesises the scripted dialogue locally.

Run `python tools/preview_media.py --movie` with `imageio-ffmpeg` installed to record the four scenes with game audio in `output/Adelaide 1995/Broadcasting`. Omit `--movie` for stills only.

### Race control and recovery

**Visit Race Control.** Press **8** in the Adelaide garage to watch the 26-car DF-89 exhibition. In the 3D race, press **F5** after lights out to see the race director, timekeeper and radio operator above the garages. The clock and illuminated board follow the race. The small wall displays are decorative. The camera follows the safety car when it leaves the pits. Press **F5** again to return to your selected driver.

**Black-flag a car.** After lights out, select the car and press **Shift+B**. This also works on the six-car pit wall. The driver returns to the pits and is disqualified. If you're driving the flagged car, press **B** to request pit entry. A driver who misses three chances to pit or reaches the chequered flag with the order outstanding is disqualified.

**Automatic black flags.** Race Control warns a driver for missing a mandatory checkpoint or travelling 15 metres against the circuit at 8 m/s (about 29 km/h) or more. The third offence brings out a black flag. Travelling 45 metres the wrong way at that speed in one episode brings it out immediately. Resuming forward travel ends a wrong-way episode. **Shift+B** can still issue an order before a driver reaches either limit.

| Before lights out | What happens in the DF-89 exhibition |
|---|---|
| **F4** | Stall car 07 during the lights. A marshal holds the field while a mechanic restarts the engine. |
| **F5** | Toggle the optional safety car. It starts switched off. |
| **F7** | Stage a medical response on lap one. Enable **F5** as well to see the safety car lead the field. |
| **F9** | Stage a blocked circuit and red flag in place of the medical drill. The same car retires and the medical crew still attends. |

Press the selected drill key again before it begins to cancel. You can combine the stalled start with either lap-one drill. Restarting the exhibition resets the options. These drills leave your career save unchanged.

- **Local yellow** slows drivers in the affected sector. They give up passing attempts. Two posts show **double yellows** for a serious incident, a tow on the circuit or workers clearing the surface. The first clear post shows green.
- **Safety car** boards and waved yellows appear around the circuit after a serious incident when the option is on. The field holds position. The car waits for a gap ahead of the leader, leaves the pit lane and leads the queue. When the track is clear, the beacons go dark and the car returns to the pits. Green releases the field at the timing line.
- **Red flags** stop the field when two serious crashes occur within 16 metres of one another. This is the game's estimate of a blockage. The response crews and race clock keep running. The cars wait for the obstruction to clear, then restart after a four-second countdown.

Run `python tools/preview_race_control.py --movie` with `imageio-ffmpeg` installed for a silent film of both drills. The film and ten stills go to `output/Adelaide 1995/Race Control`. Omit `--movie` for stills only.

Run `python tools/preview_marshals.py --all-posts` to save the race views, a contact sheet of all 20 officials and three static poses in a single GLB under `output/Adelaide 1995/Marshals`. Add `--movie` with `imageio-ffmpeg` installed for a ten-second 1440p60 Matroska preview with staged signals and a slow-motion finish.

**Watch fire and rescue.** Adelaide has 24 staffed intervention posts in 3D. Look for two helmeted responders under each red FIRE sign. Hard impacts and cars stranded for four seconds after getting underway alert the nearest available crew on that side of the circuit. The preceding marshal waves yellow. If the car rejoins, the crew turns back. Waiting on the starting grid and scheduled pit stops do not call them out.

In a six-car Grand Prix, a terminal engine failure or an impact that retires a car with a leaking engine starts a fire. The car is classified out immediately and shown at the verge during the response. One crew member aims the extinguisher at the engine while the other reports by radio. The pit wall reports the dispatch and when the fire is out. Saving and resuming preserves the response, including its progress during a discharge.

Run `python tools/preview_rescue.py --movie` with `imageio-ffmpeg` installed to stage an engine fire and film the response. The film and stills go to `output/Adelaide 1995/Fire and rescue`.

**Watch a medical response.** In the six-car Adelaide Grand Prix and the 26-car DF-89 exhibition, a heavy impact that retires a car calls out a doctor and ambulance. Eight medical stations cover the circuit. The response car and ambulance make their final approach along the verge once the firefighters withdraw. Watch the doctor assess the driver, then follow the stretcher team to the ambulance. The local yellow stays out and the tow crew waits until the medical vehicles leave. A routine breakdown goes straight from rescue to recovery.

**Try a medical drill.** Press **8** in the Adelaide garage. During the 3D grid walk or countdown, press **F7** to stage a rear-impact retirement for car 08 at East Terrace on lap one. Press **F7** again before the start to cancel. The drill opens the incident camera automatically and counts as a DNF for car 08 in that exhibition. **F6** switches between an active incident and your selected car. Changing car or camera also returns to racing. Restarting clears the drill.

Run `python tools/preview_medical.py --movie` with `imageio-ffmpeg` installed to film the drill. The silent film and nine stills go to `output/Adelaide 1995/Medical`. Omit `--movie` for stills only.

**Watch the emergency specialists.** The **F7** drill includes all six teams. Leave the incident camera open, or press **F6** to rejoin it. The camera follows the race clock, so switching away never rewinds a dispatch.

* The fire engine driver, pump operator and hose crew prepare backup while the incident commander coordinates by radio. Trackside firefighters handle the fire at the car.
* On longer responses, the pilot and flight medic launch from the helipad. The helicopter provides support. The ambulance still transports the driver.
* Two helmeted extraction specialists approach from the barrier side. They work with the doctor and paramedic to lift the driver across to the stretcher.
* After the ambulance leaves, the incident feed visits the medical centre. A doctor and two nurses receive the same driver, check the monitor and update the chart. The ECG is illustrative.

The fire station, helicopter and medical centre are cutaways in the 3D DF-89 exhibition. The extraction and recovery crews work on the circuit in both Adelaide races. The camera prioritises the car when the first responders arrive, so short incidents can skip a cutaway.

Run `python tools/preview_emergency.py --movie` with `imageio-ffmpeg` installed for highlights of the live drill with stereo game audio in `output/Adelaide 1995/Emergency specialists`. Omit `--movie` for stills only.

**Follow a recovery.** In both Adelaide races, the recovery crew takes over once the scene is clear. After a medical response, a driver and winch operator bring a six-wheel recovery truck to collect the empty car. A tractor handles routine breakdowns. Both follow the verge to the nearest crane on that side. Look for the yellow booms at the Senna chicane, East Terrace, Brewery Bend, Britannia and the Victoria Park hairpin. Two riggers attach the slings and step clear. One signals the lift, then a spotter guides the car down behind the fence. Cars assigned to the same crane wait their turn.

Local yellows follow the tow. A separate two-person crew looks for a gap in traffic to collect debris or spread absorbent on oil. They withdraw if a car approaches. Completing the work clears the hazard early. Saving a six-car Grand Prix during treatment, towing, lifting or clean-up preserves the crew's progress. Emergency vehicles use the verge and do not collide with racing cars. Journeys on service roads happen off camera. Solo runs and sprints have no Grand Prix retirements.

Run `python tools/preview_recovery.py --movie` to stage a DF-89 recovery at East Terrace. The film and stills go to `output/Adelaide 1995/Recovery`. Omit `--movie` for stills only.

**Watch the TV crews.** Adelaide has 12 staffed camera towers and three remotely operated crane cameras. Each crew picks up approaching cars independently. The operator turns with the pan bars and the lens tilts to follow the car over changes in elevation. A crew holds one car through a pack, then swings back for the next shot. You can see the cameras working in solo runs and races, including in your mirrors.

Run `python tools/preview_tv.py --movie` with `imageio-ffmpeg` installed for a quarter-speed preview of car 07. The inset in the final shot shows the view through the crane camera as it tracks the car. The film and stills go to `output/Adelaide 1995/TV cameras`.

**Fly with the TV helicopter.** In any 3D driving session or race, press **F3** to fly alongside the crew. Press **F3** again to look through the stabilised camera under the nose. The helicopter banks through the turns while the camera follows your selected car. Scroll to zoom. **V** cycles through the other views and also lets you go straight to the live feed without the exterior shot.

For a ten-second preview of the helicopter following car 07 at Adelaide, run `python tools/preview_helicopter.py --movie` with `imageio-ffmpeg` installed. Run it without flags for stills. Use `--model` to export `VH-DTV.glb` with a four-second loop of the rotors and tracking camera. All three options write to `output/Adelaide 1995/Helicopter`.

**See the press photos.** In 3D at Adelaide, 16 pairs of photographers follow individual cars. One uses a long telephoto on the approach and the other uses a shorter zoom as the car passes. A brief flash marks each exposure.

Press **Shift + F8** in a managed session or **F8** while driving to review the latest 36 photos. Use **←** and **→** to browse, **S** to save a 1152 × 768 PNG and **Esc** or **F8** to return. Save favourites before restarting or leaving the session. On Windows, photos go to `%LOCALAPPDATA%\Downforce\Photos` by default, or to `Photos` under `DOWNFORCE_HOME` if set.

Run `python tools/preview_photographers.py --movie` with `imageio-ffmpeg` installed to see the photographers in slow motion alongside the pictures they take. The film and stills go to `output/Adelaide 1995/Photographers`.

**Read your pit board.** In a 3D Adelaide race, look for your car number on the yellow panel along the pit straight. Beside it, **P** gives your race position. The yellow **↑** shows the gap to the car immediately ahead and the green **↓** shows your cushion over the car behind. **M** means metres, **L** means whole laps and **––** marks an unavailable interval. **LAPS** counts your unfinished laps, including the current one.

Each driver has a separate operator in team colours. The operator lowers the board after each pass and works on the cards behind the wall. When your car is about 100 metres away, the operator sets the final reading and swings the board out. The numbers stay fixed throughout your pass. Try `python run.py --adelaide-grid` for the full field or `python run.py --adelaide-sprint` for cars 07 and 09. The same boards appear in six-car Grands Prix. To inspect the actual readings over two laps, run `python tools/preview_pit_boards.py --movie` with `imageio-ffmpeg` installed. The stills and film go to `output/Adelaide 1995/Pit boards`.

### Adelaide cars and cameras

**Watch the Adelaide V10.** Press **5** in the Adelaide garage. Car 07 starts in cockpit view and runs continuous solo laps on dry roads. Press **V** for another camera, **R** to restart or **Esc** then **G** to return to the garage. The AI keeps its own session times and leaves your personal best and setup alone.

**Try the 1989 car.** Press **6** on the same layout. Wren's DF-89 has a low nose, a six-speed gearbox and a naturally aspirated 3.5 L V10. The attack driver holds each gear longer and picks up the throttle earlier on exit. Watch the live throttle and brake bars beside the timer.

**See SIGMA in #07.** Press **J** during Watch 1989 for a close-up. Press **H** to put on her full-face helmet. The clear visor lets you see her eyes as she turns into a corner. Press **H** again to take it off and see her hair stream back on Brabham Straight. Her hands follow the wheel in both views. Press **J** again to return to your previous camera. The helmet also works in the 3D Adelaide sprint and full grid. Each session starts with the helmet off and remembers your choice through restarts.

SIGMA wears the Wren 07 overalls and matching driving gloves with either helmet setting. Her helmet carries the same Σ badges as her sleeves, with WREN on the brow and 07 above the rear chequer. The game and pit-lane films share the colours and lettering in `downforce/wren.py`.

**Watch the drivers through a corner.** Drivers turn toward the bend while lateral G pushes their heads outward. Braking tips the chin forward, acceleration pushes it back, and the neck settles after a kerb strike or a collision. Engine revs and rough ground add vibration. On a straight, watch for a quick glance at a car drawing alongside. Head turns are automatic. The cockpit camera follows a smaller part of the movement, and the mirrors stay fixed to the car.

The game includes the animated driver. To rebuild her uniform from the original Grand Prix rig, use Python with bpy 4.2, NumPy and Pillow.

```sh
python tools/sigma_uniform.py path/to/SIGMA-Grand-Prix-1989.blend "output/Adelaide 1989/SIGMA/SIGMA - Wren 07.blend" --glb
python tools/import_sigma.py "output/Adelaide 1989/SIGMA/SIGMA - Wren 07.blend"
python tools/sigma_bind.py "output/Adelaide 1989/SIGMA/SIGMA - Wren 07.blend"
```

The first command creates a separate Blender file. The optional `--glb` exports the rigged wardrobe. The second command updates the seated driver for the game. The third rebuilds the full-body rig for the pit-lane films.

Run `python -m tools.export_sigma_helmet` with bpy 4.2 to export the standalone film helmet as Blender and GLB files under `output/Adelaide 1989/SIGMA/Wren 07 helmet`. The visor opens from frame 1 to 25. The exporter uses the project's `.venv` for the game mesh when available. Use `--mesh-python` to select a different interpreter.

From the cockpit, press **V** once for a trackside microphone. Listen along Brabham Straight for the airbox on approach, the valve gear at the rail and the deeper exhaust note as the car pulls away. The microphone and each car use the local road elevation so a ridge can mask a car until it comes into view.

**Read the 1989 dashboard.** The Adelaide grid has [13 instrument layouts](docs/1989-dashboards.md), one per constructor. Try the stacked displays on 09–10, the offset rev counter on 21–22 and the amber display on 31–32. Cycle **V** to return to the cockpit. The external gauges and software cockpit follow the selected car too. The separate 1989 Grand Prix season and its pit-wall view keep the shared DF-89 panel.

Each Adelaide constructor also has its own [steering wheel](docs/1989-steering-wheels.md). Look for the Ferrari's four-bolt hub and orange buttons on 09–10, the Arrows' curved lower bar on 19–20 and the light alloy centre on 27–28. Both teammates use the same design in the cockpit and exterior views.

In the 3D cockpit the wheel, switches and mirrors shift in perspective as the driver leans into a corner or brakes. The driver's gloved hands and sleeves follow the rim as it slides through the gloves in tight turns, including the flatter sections. Look for the WREN cuffs in Adelaide car 07 and team colours across the rest of the grid.

Watch the shadows from the rim and gloves move across the instruments as the car turns. Sunlight picks out the suede grips, leather gloves, brushed metal and carbon weave. Shadows soften under cloud cover. The LCDs respond to the available light while the warning lamps and illuminated digits stay bright.

On a manual change the driver's right hand reaches for the gear lever while the left hand steers. Watch the hand stay near the lever through a quick series of downshifts.

Adelaide cars **09** and **10** have two paddles mounted on the steering column behind the wheel. In 3D, the driver's index and middle fingers pull the right **+** paddle to shift up and the left **−** paddle to shift down. Both hands keep their grip as the wheel turns. In the 1989 Grand Prix season the animation follows each car's gearbox setup.

In any **1989 3D cockpit**, press **0** on the number row to show a live pedal camera under the left mirror. Press **0** again for the full footwell and once more to return to the road. The inset keeps the road visible while you drive. On a manual, the left boot works the clutch and the right boot moves between the accelerator and brake. Watch the right boot roll across both pedals when braking and applying throttle together. Paddle cars use the left foot for braking and the right for throttle. The camera follows the selected car, including AI drivers.

Every panel shows speed in km/h, engine RPM and gear. Bars and round dials read in thousands of RPM. Some scales extend beyond the engine limit. The amber shift lamp comes on at 94% of the fitted engine's limit, labelled **SHIFT**, **GIRI** or **REGIME**. The game's Adelaide limits range from 11,200 to 13,200 RPM. The Grand Prix V8 tops out at 9,800 and the Grand Prix V10 at 15,500.

The red **OIL** lamp responds to measured pressure below demand and lubrication warnings in weekend sessions. It also lights below half idle speed, including during cranking, or when an oil leak is detected. **TEMP** lights at 103°C. In a Grand Prix it follows the pit wall's hot-engine warning and stays lit throughout forced cooling. Practice and qualifying use the same coolant and oil alerts. Standalone Adelaide runs estimate coolant temperature from engine load and airflow for the display alone.

**Listen to the 1989 engines.** In the cockpit you can hear each throttle blip under braking. On the way out, the intake barks and the two exhaust banks growl under load. Each upshift briefly cuts the rasp before the next gear bites. At trackside the selected car and its closest rival stand out from the pack. The same treatment follows the 3.5 L V8s and V10s in the 1989 Grand Prix season, including pit entry and departure. The engine settles at the box so you can hear the wheel guns.

On the Adelaide grid, compare the V8 in car 11, the V10 in 07 and the V12 in 09. Each of the 13 constructor pairs shares a sound. Even teams using the same engine have slightly different intake and exhaust lengths. The layouts follow the [1989 entry list](https://lapledger.org/seasons/1989).

**Compare performance.** The [13 chassis specifications](docs/1989-performance.md) put each constructor halfway between its period figures and the field average. Teammates share the same equipment. Watch the Ferrari twins (09–10) shift into seventh on Brabham Straight and compare their speed with the six-speed McLarens (31–32). The power gap is 41 PS. The drivers choose their own lines and passing opportunities.

From the 1989 grid cockpit, press **V** once for trackside or twice for the grandstand. At trackside, the microphone stays by the rail as the lens pans. Every moving car can be heard passing, even when the selected driver is on the other side of the circuit. After lights out, up to six opponents within 140 m of the trackside microphone get the full engine model. The rest keep their own exhaust note, stereo position and Doppler shift.

Listen for the engines across the circuit between passes. Each car's firing order, exhaust banks, header lengths and collectors shape the background roar. Compare the Minardi (23) and Dallara (27). Both V8s rev to 11,200 RPM, but the Minardi's longer pipes give it a different tone even at the same revs.

**Watch the two-lap sprint.** Press **7** in the Adelaide garage or run `python run.py --adelaide-sprint`. Arden starts 14 metres behind Valli. Car 07 runs the attack plan with the V10 sound and car 09 runs the original corner plan with the V12. The drivers check the gap and closing speed before trying to pass on Brabham Straight. Press **R** for a rematch or **G** to leave the results. These AI sessions leave player records untouched.

### The 26-car grid

Press **8** in the Adelaide garage or run `python run.py --adelaide-grid`. All 26 DF-89s race for three laps on the clockwise 1995 circuit. The camera starts on car 07 in 14th place. Use **[** and **]** or the arrow keys to move through the running order, **V** for cameras, **Tab** for the map and **Esc** to pause. The same grid and driving styles return on restart.

Hard impacts and cars stranded for ten seconds can end a driver's race. A severe rear impact can cause an engine fire. The timing tower marks a retired driver **OUT** and the result sheet shows the reason. If the car you are watching retires, the camera switches to the leader. Press **F6** in 3D to follow the response through to recovery. To see a guaranteed incident, use **F7** before the start for the medical drill.

**Watch the grid crews.** The 3D broadcast opens alongside car 07. Each of the 26 cars has four mechanics checking and rolling up the tyre blankets, an engineer giving the driver final instructions and a mechanic working the external starter. The 13 teams wear their own colours. Four marshals show the 30 and 15 second boards in a condensed TV sequence. Listen for the engines firing in groups as the crew disconnects the starters and walks clear.

**Space** or **Enter** cuts straight to the three-second light sequence. Changing car or camera also ends the grid walk. Classic and software views go directly to the lights. If the walk is missing in 3D, check for all four presenter files in `downforce/data/` — `grid_07.npz`, `grid_blue.npz`, `grid_red.npz` and `grid_pearl.npz`.

**Try a delayed start.** Press **F4** during the 3D grid walk or countdown. When car 07 stalls, watch for the **START DELAYED** board and the mechanic returning with the starter. All 26 cars hold their grid positions. Once the crew clears the track, the lights start again from the beginning. The race clock starts at green. Press **Space** during the delay to skip the repair and go to the new countdown.

Run `python tools/preview_grid_crew.py --movie` with `imageio-ffmpeg` installed to record the crew sequence, stalled start and launch with stereo game audio. Omit `--movie` for just the stills. The files go to `output/Adelaide 1995/Starting grid`.

The first full-grid launch builds about 460 MB of reusable scenery, car and crew data. Source builds keep it under `build/cache/adelaide`. Packaged builds and installs with `DOWNFORCE_HOME` set use `cache/adelaide` in the game data folder. Missing or stale files rebuild automatically. Run `python tools/benchmark_grid_walk.py` twice to compare startup with and without an existing cache. The benchmark runs the High preset offscreen, compares matching camera views with the four characters visible and hidden, and checks the transition to the cockpit and start lights. Its timings exclude audio, video recording and display scaling.

**Compare the 1989 cars.** In trackside view, look for the oval airbox on 07–08, the long curved radiator pods on 09–10 and the twin intakes beside the driver on 11–12. Each pair shares a [body profile](downforce/constructors_1989.py), wing setup and livery. The drivers have individual helmet colours. Run `python tools/preview_1989.py` to render the comparison sheet and 13 front three-quarter and side portraits in `output/Adelaide 1995/DF-89 models/Constructors`.

In a 3D close-up, watch the mirrors and suspension arms cast shadows across the paint and road as the car turns. The curved bodywork reflects the sky, while the slicks show fine scuffing that rotates with each wheel. The rims, carbon fibre and helmet visors each catch the light differently.

The 1989 cars start clean. As the laps go by, road spray dulls the paint and rubber collects on the nose, wings and sidepods. Drop two wheels onto the grass and that side picks up more dirt. A tyre change gives you clean wheels while the bodywork keeps the marks from earlier laps. This effect is cosmetic.

From the driver's seat, look just above the wheel for the curved edge of the clear windscreen. Its height matches the team's exterior design. Retaining clips and bolted mirror mounts sit along the cockpit rim. Wiring runs above the side vents. On manual cars, the shift pattern is inset into the gear knob.

Watch the front tyres in the 1989 cockpit. The lower sidewalls flex under braking and cornering, and the slicks develop scuff marks across the centre and shoulders. A sustained lock-up can leave a pale flat spot that comes round with each revolution. In a Grand Prix, the marks follow the fitted set, including graining and heat blisters. Refit a used set and its wear comes back with it. Standalone Adelaide runs estimate wear from distance, load and slip. These visual effects leave the handling unchanged.

Watch the rear tyres as the 1989 cars leave the grid. A clean getaway leaves the air clear. If a rear tyre spins, smoke curls behind it even before the car has moved a full tyre width. Each side can break traction separately. The smoke lingers over the grid as the tyres regain grip. A damp track produces a fainter trail.

On corner exits, watch the inside rear tyre as the driver gets back on the throttle. If it breaks traction, it can leave a single streak and a trail of smoke while the other rear tyre keeps its grip. As the driver straightens the wheel, the smoke follows each spinning tyre until it grips again.

When a 1989 car locks a wheel under braking, that tyre slows or stops turning and leaves a dark streak. Hold the lock and smoke builds at the contact patch. Release the brake and the wheel spins back up as the smoke drifts away in the mirrors. A wet track cuts down the smoke. These effects leave braking distances unchanged.

Watch the front brake discs from the 1989 cockpit at the end of Adelaide’s long straight. The edges glow red under heavy braking and brighten towards orange as heat builds. Each corner cools separately after the driver releases the pedal. The glow also shows through the spokes in trackside views. Grand Prix and timed sessions use the four simulated disc temperatures. Standalone Adelaide runs estimate heat from braking work and airflow, with no change to stopping distances.

Follow a 1989 car through a fast bend in the chase camera to see the tyres flick pieces of rubber onto the road. Marbles collect beside the racing line as the laps go by, while passing cars sweep a cleaner path through them. In Grand Prix sessions, the visible rubber follows the existing pickup and rain model. Restarting a standalone Adelaide run clears the loose rubber.

Helmet visors pick up fine spray and flecks of rubber too. When the visor gets dirty, the driver waits for a straight, peels off the top film with the left hand and grips the wheel again. You can see the tear-off from the cockpit or in a driver close-up. In **Watch 1989**, press **H** to put on SIGMA’s helmet and **J** for the close-up.

The visual references are drawn from [Carsten Riede’s 1989 Hungarian GP photographs](https://cr-images.de/events_gallery.php?event=1989_01&page=1), [Peter Higham’s chassis histories](https://www.evropublishing.com/pages/extract-of-formula-1-car-by-car-1980-89) and the [1989 Adelaide entry list](https://autosportworld.info/en/f1/seasons/1989/australia/). The models use estimated proportions on the common DF-89 wheelbase. The race numbers, sponsors and pairings belong to DOWNFORCE.

### How the Adelaide grid drives

Each of the 26 drivers has a neural controller and a gated recurrent unit (GRU) network with 128 hidden units tied to the car number. The drivers share the circuit and overtaking models and start from six profiles. Each GRU is fine-tuned on its own car's practice laps. The weights stay fixed during a race. The driver's memory changes as the race unfolds and resets at restart. Moving a car to another grid slot keeps its trained controller.

The GRU reads 88 inputs. The first 76 cover the four wheels, previous controls, engine and chassis, upcoming turns, barriers and nearby cars. Twelve additional inputs describe time to collision, estimated braking margin, distance to the second car ahead and its closing and braking rates, the rate at which cars on either side are moving in, projected clearance to each wall, steering rate and remaining grip at each axle. The estimates use each driver's delayed view. The network trains on two-second sequences.

The 16 outputs cover throttle, braking, steering, gear changes, lateral position, brake anticipation, steering correction, overtaking commitment, defensive positioning, corner-exit risk, following distance, abandoning a pass, emergency braking, steering aggression, throttle recovery after a slide and preferred corner entry speed. The driver blends the three direct control predictions into its existing neural commands at up to 20% after launch. A driver who gives up a pass waits for clearance before merging. Race control retains authority over restricted speeds and contested lanes.

At the start of each live race, each driver gets a random reaction delay in the 140–200 ms range (17 to 24 physics ticks). It stays fixed for that race. Drivers make 30 decisions a second, seeing their own speed, motion and gear and the positions of all rivals at the same delayed instant. They estimate how far they have travelled and turned since that snapshot. They see the stationary grid until their history fills. The start reaction is timed separately. The physics, collision checks, race control and timing stay live at 120 Hz. Solo and two-car Adelaide sessions keep their own drivers.

The new networks learned the corner speed profile with a 100 ms delay. For each additional 100 ms of delay, drivers allow up to 1.35 m/s more room to slow down for corners. The adjustment tapers to zero as the speed profile rises from 42 to 72 m/s. At the 100 ms reference setting the profile is unchanged.

The DF-89 grid has twice the original steering rack speed. A driver can turn from centre to full lock in about 0.16 seconds and unwind in about 0.10 seconds when asking for full travel. Smaller neural commands still move the rack gradually. The maximum wheel angle at each speed is unchanged. Use `--steering-rate 1` in the grid benchmark to compare with the original rack.

### Train and benchmark the Adelaide drivers

The [direct neural training log](docs/1989-neural-training.md) covers the separate 26-driver experiment through Generation 130, including the added sensors, pedal comparison and full race footage.

Training is optional. Keep a copy of the supplied models before rebuilding them. Run `python tools/train_grid_drivers.py` to rebuild the individual steering and pedal models in `downforce/data/grid_drivers.npz`. To rebuild the underlying models first, run `python tools/train_grid_road.py`, `python tools/train_grid_pedals.py` and `python tools/train_grid_racecraft.py`.

The numbered drivers use two 96-unit hidden layers for pedals and hidden layers of 80 and 64 units for steering. The gear selector and shared practice models retain their previous sizes. Each driver's additional units learn to correct the original commands from delayed observations. Training keeps the original units fixed and applies 5% of the learned correction by default. The game evaluates both parts in one network for each control.

Use `python tools/train_grid_drivers.py --record tmp/control.npz --seed 9601` to record a shuffled practice grid. Omit the seed for the standard order or add `--observation-ms 100` for fixed-delay practice. Pass the recordings to `--practice` and a separate recording to `--validation` for a full held-out race. Without a separate recording the trainer reserves the final third of practice. Use `--teacher` with the original 48/48 pedal and 40/32 steering checkpoint to retain individual weights. Without it, training starts from the shared models. Use `--output` to test a candidate separately. The benchmark keeps the wider drivers' crash records separate.

The control trainer accepts `--reduce` followed by car numbers to halve those drivers' learned corrections, and `--brake-gain CAR GAIN` to scale one driver's brake output weights. The trainer applies these settings to the exported network before scoring the validation race. They follow the car number through every grid change. They do not change brake capacity or the steering rack.

To train the GRUs, run `python tools/collect_grid_memory.py tmp/practice.npz` with the game dependencies. This records three laps using the individual drivers with per-driver delays and memory disabled. Practice and benchmark runs keep the same delay for each car number so results can be compared across grids. Then run `python tools/train_grid_memory.py tmp/practice.npz` with NumPy and PyTorch. The trainer reserves the final third of each driver's run to compare prediction errors with memory enabled and with state reset each frame. It writes all 26 networks to `downforce/data/grid_memory.npz`. The game runs them in NumPy and requires no PyTorch installation.

To expand a 76-input checkpoint, keep its `grid_memory.npz` and optional `grid_reinforced.npz` in a separate folder and pass that folder with `--teacher` to both collection and training. Collect several recordings with different `--seed` values. Use `--observation-ms 100` for fixed-delay practice. Supply the remaining recording paths with `--additional` during training to reserve the entire final grid for validation. Transfer training retains each driver's original weights and learns the 12 extra input columns and five new outputs. When a driver has no examples of a rare manoeuvre, the corresponding output starts from the field's pooled examples.

To widen an 88-input, 64-unit checkpoint, use its folder as the training `--teacher`. The trainer retains each driver's original gates and output weights, including any matching reinforcement update. The 64 additional units learn from the inputs and the entire previous state. Each driver trains separately. This grid used `--epochs 24 --blend 0.15` to apply 15% of the new units' predicted corrections. The 128-unit model has 85,776 parameters per driver including the output layer. Benchmarks keep separate crash records for the two memory sizes.

**Reinforcement learning.** In each pair of two-lap races the same drivers start in the same shuffled slots. Each car tries opposite adjustments to the gain and bias of its 16 outputs. The recurrent layers stay fixed. Each driver's update uses their own race time, passes gained and lost, successful defences, slides and recoveries, contacts and retirements. A quick recovery reduces the slide penalty. A crash costs more than a light contact.

Run the following from the project directory to repeat five rounds with the original steering and one with the quicker rack. Each round schedules 20 laps per driver. Omit `--rates` to train five rounds entirely at the current speed. The trainer resumes completed races in the same folder. Use a fresh folder after changing the simulator or reward function.

```text
python tools/train_grid_rl.py tmp/rl --rates 1 1 1 1 1 2 --workers 10
python tools/evaluate_grid_rl.py tmp/rl --select --reduce 9 --workers 10
python tools/report_grid_rl.py tmp/rl tmp/rl/reports --install
```

Validation compares three step sizes on three new two-lap grids. Testing uses the usual grid and four other shuffled grids for three laps each, with both steering speeds. Training incidents are replayed separately. Omit `--install` to write only the reports. The installation check requires at least 100 completed training laps per driver, improved mean reward on both validation and test grids at the new rack speed, and complete, valid races without crash retirements for that version. Each driver's crash rate is reported separately. The new output layers live in `downforce/data/grid_reinforced.npz`. Retraining the GRUs invalidates these layers until the reinforcement step is repeated. The benchmark accepts `--imitation` to load the original GRUs.

The `--reduce 9` option retains a quarter of the selected update for car 09. This choice came from replaying the pile-up on training grid 198936 with individual drivers taking smaller steps. It applies to that car's weights on every grid. Omit the option for a fresh evaluation with the full step for all drivers.

The attack drivers carry more speed out of Turn 3 and look for a gap on the inside at the end of Wakefield Road. They can also challenge at the turn onto Rundle Road and at the final hairpin. Both driving styles can pass on Brabham Straight. Watch for the trailing car easing off if the pair are still alongside as the road narrows. The timing tower tracks the live order, but the pass count waits for a 4.6 m lead. Contacts count separate car-to-car incidents. The first lap time starts as each driver crosses the line. Total race times start at green.

Watch car 07 clip the kerbs through the Senna chicane and get back on the power through East Terrace. The more aggressive drivers brake later for Wakefield and Rundle, then ease off as the rear steps out. Drivers leave room when running side by side. The 3D view shows tyre smoke and rubber laid down during slides.

To collect a classification and pass log without rendering, run `python tools/benchmark_adelaide_grid.py`. It disables live driver variation and replaces `Classification.csv` and `Overtakes.csv` in `output/Adelaide 1995/Grid`. They include the time each driver spent within 15 m of the next car after crossing the start line and the distance along the circuit where each pass was confirmed. The console lists cars that touched raised kerbs and those that exceeded six degrees of sideslip above 36 km/h.

The benchmark checks **0.5% per driver per lap**. Each driver can average one crash retirement per 200 laps they start, including the lap of the crash. A hard impact that ends a driver's race counts once, including rear impacts that damage the engine. Lighter contacts are reported separately. The limit never forces or prevents a crash.

The crash rates CSV keeps each car number's totals across benchmark runs in the same output folder. A driver above the limit is flagged after the race. A short sample is only an early reading of that driver's rate. Use `--output` with a new folder to start a fresh sample or `--laps` to change race length. Use `--feedforward` to compare against the same individual drivers without recurrent memory or `--shared --observation-ms 0` for the original control model. Each controller and delay setting has its own crash history. The 88-input drivers start a separate history from the previous 76-input grid.

For another attack training run, use `python tools/train_adelaide.py --attack --resume downforce/data/adelaide_attack.npz`. To start from the original DF-89 plan, use `python tools/train_adelaide.py --attack --seed 198907 --generations 26 --population 16`. The trainer saves the candidate in `output/training/` and compares the two drivers in car 07.

The DF-89 is an original simulation on the 1995 Adelaide layout. Gear ratios, tyre grip, aero loads and exhaust tuning are game estimates. The attack and regular drivers learn separate corner plans. Continue regular training with `python tools/train_adelaide.py --1989 --resume downforce/data/adelaide_1989.npz`.

The 3.0 L V10 uses the stock 440 hp car with five gears and a 15,500 rpm sound profile. The steering network follows a line learned from timed runs through all 16 turns. To continue training, run `python tools/train_adelaide.py --resume downforce/data/adelaide_v10.npz`. The trainer varies entry, apex and exit positions, corner speeds and braking. It checks standing and flying laps, then repeats the run from two lateral offsets. It saves a faster, validated plan and timing report in `output/training/`. The packaged plan and shared neural weights stay unchanged.

## Run from source

Use Python 3.12 or 3.13 from the project root. The simulation runs locally on the CPU with pygame-ce and NumPy. The 3D view uses ModernGL and needs OpenGL 3.3. The Windows and Linux packages include Python, circuits and drivers. The Linux x86-64 package targets Debian 13 or a compatible system. If graphics acceleration is unavailable, start with `./DOWNFORCE --software`.

**Check the files first.** If you have the twelve calendar PNGs in `circuits/` and `downforce/data/driver.npz`, you can go straight from installing dependencies to launching. If any are missing, follow [Generate missing assets](#generate-missing-assets) before launch.

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py --help
.\.venv\Scripts\python.exe run.py
```

**Linux**

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py --help
.venv/bin/python run.py
```

On later launches, use only the last command. Throughout this guide, substitute your virtual environment's Python path for `python` if the environment isn't active.

Use `python run.py --campaign` to open your career directly. With no existing save it takes you to the founding charter. Go back to choose a team name, origin, colours, distance, weather or damage settings. The same option works with `DOWNFORCE.exe` or `./DOWNFORCE`.

Use `python run.py --race-3d Mizuki`, `DOWNFORCE.exe --wet-3d High_Tor` or `python run.py --race-3d path/to/Valley.png` to jump straight to a race. Omit the name for Goldstone. If the importer cannot trace the loop, it opens the route editor. The renderer runs in a separate process. If 3D is unavailable or the renderer stops, the race continues in the software view. Add `--software` to skip graphics initialisation.

### Generate missing assets

The calendar PNGs are ignored by Git. **Each tool overwrites its own outputs.** Keep custom layouts under distinct names and keep the supplied driver unless you intend to retrain it.

| Missing files | Command from the project root |
| --- | --- |
| Goldstone or Mizuki | `python tools/make_circuits.py` |
| The other ten [calendar](downforce/championship.py) circuits | `python tools/make_calendar.py` |
| High Tor and its height and surface layers | `python tools/make_hill.py --output circuits` |
| `downforce/data/driver.npz` | After generating Goldstone and Mizuki, run `python tools/train_rival.py` to train the shared driver. |

High Tor is optional for normal play. The full project also supplies JSON layouts, Adelaide elevation data, driver models, artwork and character rigs. The tools above cannot recreate those files. If `--help` lacks the [Adelaide spectator options](#adelaide-race-modes), check [which build you have](docs/project-history.md#which-build-do-i-have) before trying to restore assets.

## Get on track

[Pit wall](#pit-wall-controls) · [Championship and career](#championship-and-career) · [Saves](#saves) · [Adelaide race modes](#adelaide-race-modes)

| Garage key | Mode | First move |
| --- | --- | --- |
| **A** | Circuit guide | Choose a circuit or import a PNG or Track Designer JSON with **I**. |
| **T** | Set start | Reopen the current route to move the timing line or reverse direction. |
| **F10** | [Graphics](#graphics-quality) | Choose Standard, High or Ultra. **F11** toggles fullscreen and **M** toggles sound. |
| **J** | Car inspection | Compare your cars and rotate the camera. |
| **S** / **L** | Suspension / alignment | Set spring rates, ride height and geometry for each car. |
| **F2** / **F3** | Brakes / gears | Adjust the brakes, gearbox, clutch and differential before driving. |
| **F** | Ground effect | Compare floors and ride heights. Switch to engines with **Y**. |
| **Y** | Turbo era | Choose a year, engine and either a race weekend or a twelve-round championship. |
| **B** | Sound Lab | Press **U** to test turbos, **C** to compare all eight engines or **Tab** to cycle through Chassis, Drivetrain, Airflow, Crash, Weather, Pits, Crowd, Radio, Acoustics, Ignition, Failures and Tyres. |
| **3** / **4** | Dry / wet 3D Grand Prix | Start a six-car exhibition. Press **V** for the chase camera. |
| **5–8** | [Adelaide spectator runs](#adelaide-race-modes) | Select the original Adelaide 1995 route first. **8** starts the 26-car grid. |
| **W** | 1968 wings | Choose Mozarelli and press **T** to compare the same driver with and without wings. Return to setup and press **Enter** to race. |
| **K** | Career | Resume, or found a team. **F4** opens the full campaign charter on the founding screen and the paddock from the GP1 office. |
| **C** | Championship | Start a 1967 season or resume the active championship, including a historical one. |
| **Enter** | 3D race weekend | Choose the weather and race distance. Run practice and qualifying, or press **R** for a quick race. |
| **Space** / **H** | Solo test / head to head | Drive with WASD or the arrow keys and shift with **Q** and **E**. |

### Pit wall controls

These keys apply during a six-car Grand Prix. The [DF-89 exhibition](#adelaide-race-modes) has its own spectator controls.

| Task | Keys |
| --- | --- |
| Control time | **Space** pauses or resumes. **← / →** change speed from 1× to 16×. **F** toggles automatic pauses. **L** opens the event log. |
| Follow a car | **1–6** select a car. **1** follows 07 and **2** follows 08. **V** changes camera, **Z** expands the view and **Tab** shows the map. |
| Change pace | **Q / W / E** select Save, Normal or Push for 07. **A / S / D** do the same for 08. Use the mixture buttons to change fuel consumption separately. |
| Choose a stop | **B** opens 07's plan and **N** opens 08's. **H** inspects damage when enabled. |
| Check the car | **F2** opens the brake report, **F4** the clutch, **F5** the start report, **F6** cooling and **F7** oil pressure. |
| Read conditions | **T** opens the forecast, **G** shows track grip and **K** shows temperatures. |
| Compare tyres | **Y** shows tread, **U** damage and **O** pressures. Use **7 / 8** for individual cars or **9** for both. These panels leave the clock running. |
| Hear the team | **R** cycles radio channels, **I** requests a position report and **J** cycles commentary. |

**Swap the cars.** If the faster teammate is close behind, choose **Let by** for the leading car. The driver eases off, then switches to **Hold** after the pass. Hold allows racing against rivals while discouraging a pass on the other team car. Check the gaps first, since a rival can slip through too.

**Call an unscheduled stop.** Press **B** or **N**, then choose **Box This Lap**. This brings the next stop forward or adds one if there's room. Check the tyres and fuel before confirming. Where refuelling is allowed, **Refuel To** is the target amount in the tank. Zero leaves the current fuel alone.

If you only need to bring repairs forward, use **H** in the plan and **Repair This Lap** to keep later tyre and fuel stops intact. **Enter** applies both plans. **Esc** discards the edits.

On cars with wings, the **H** workshop lists **Front wing** (+12 s) and **Rear wing** (+20 s) separately. Select **Replace** for either fitted wing or book both. A swap restores aerodynamic load at that end and keeps the current trim. Suspension work is a separate order. Watch the crew remove the old wing and fit a fresh one in the pit view.

### Championship and career

Press **C** for one twelve-round season or **K** to found a constructor. **Quick Career** follows the historical technology calendar. **Full Campaign** adds an evolving field, the federation and the [paddock departments](docs/gp1-campaign.md#find-a-department). For a standalone championship, choose distance, weather and damage, select **Start Season** and go straight to step 3.

1. **Fill the seats.** In a new career, choose a background, name and colours. Use **Sign Driver** for each car. Review the agent's terms, negotiate or **Match Ask**, then **Sign Contract**. Check the ledger with **B**. Each deal reserves a year's salary plus up to twelve win bonuses. Only actual wins pay a bonus.
2. **Prepare the cars.** Press **D** in the office for development. Winter upgrades fit immediately. A mechanical project ordered between races takes two completed rounds. Choose **Enter Season** and **Register Cars** to lock both drivers in for the year.
3. **Run a round.** From the calendar press **Enter**. On the entry sheet, **Enter** opens practice, **Q** opens qualifying and **F** runs qualifying at 16×. Each driver has an out-lap and three consecutive flying laps. The best valid time sets the grid. After qualifying, press **Enter** to see the grid, **B** to review strategy and **Enter** to apply it. Press **Enter** on the grid to race.
4. **Review the result.** Use **D** for drivers, **C** for constructors and **A** for the calendar. Select a completed round to revisit it. After the final race, review the year and open the next winter. **H** opens your history. Quick Career ends in 1999. In the full campaign, open the retrospective to retire or race into 2000.

**Delegate a round.** Before opening a career weekend, choose **Delegate Races** in the office. Choose **Next Race** or **Rest of Season**. The crew skips free practice, runs qualifying and races your current cars. The strategists can react to rain and urgent repairs. Each finished race saves automatically. In the full campaign, stop to suspend an unfinished round and resume it later. In Quick Career, stopping discards the unfinished round.

**Scoring.** Finishers earn **9, 6, 4, 3, 2 and 1** points in order. Retirements score zero. Pole and fastest lap earn no bonus. Each driver's best ten rounds count. Both nominated cars score for their constructor in all twelve rounds, even when a driver drops a result. In a full campaign, use **F4 → Constructor → Race entries** to nominate the pair before qualifying. A guest in an unselected car keeps any driver points. Data packs can change the points scale. Ties go to the most wins across all races, then most seconds and so on, then the most recent differing score and finally entry order.

For example, a driver with ten podiums and two sixths drops both one-point finishes. Those two points can still decide the constructors' title.

### A first experiment

Run car 07 with medium front and rear angles and leave 08 wingless. Compare the speed traces, sector times and peak speeds in the test report. Try a steeper rear angle before the race. The extra rear grip can help on corner exit, but the drag follows you down every straight.

Both cars start wingless. In Quick Career, research opens in 1968 and the championship requires low mounts from round three of 1969. In a full campaign, use **F4 → Engineering** to issue a brief in 1967 and compare proposals for the next car. Follow rival discoveries and changes to the rulebook in **Grid watch** and **Federation**.

### What the AI learns

On an unfamiliar layout, background practice compares the shared [neural driver](downforce/neural.py) in clear air and in traffic. In GP1, each driver learns from attempts to follow, pass and recover. This experience travels with the driver through the junior series, transfers and saved sessions. The [driver training guide](docs/driver-learning.md) explains the CPU and optional CUDA tools. The [Adelaide full grid](#how-the-adelaide-grid-drives) has separate models for its 26 drivers.

In live sessions each AI driver can misjudge continuous readings such as speed, tyre load and traffic gaps by up to 5%. Throttle, braking and steering commands also vary by up to 5% of the requested amount. Errors change smoothly over 0.3 seconds. A released pedal stays released and neutral steering stays centred. Your controls, gear numbers and flags stay exact.

Six-car sessions derive the variation from the event seed. A saved Grand Prix continues with the same variation. Restarting an Adelaide solo demonstration replays its inputs. Restarting the sprint or full grid gives the same drivers fresh errors. The wing comparison and the headless Adelaide grid benchmark use unmodified inputs.

### Paint a circuit

1. Draw a closed loop of white road on coloured runoff. Paint walls black, leaving openings where you want gaps. Each pixel spans half a metre, so a 20-pixel road is 10 metres wide. Leave room at the start for six cars.
2. Save the layout as `Valley.png`. Press **I** in the garage, drop the PNG onto it or run `python run.py path/to/Valley.png`. Import only the base image.
3. Click the road to set the start. If automatic tracing fails, place at least three distinct points in driving order. Every segment, including the last one back to the first point, must stay on the road. Add points around bends, undo with **Backspace** and press **Enter** to close the loop.
4. Press **D** to reverse a closed route, **Enter** to accept it and **3** to race. **T** in the garage reopens the editor. Your start and direction last for the session. To keep the circuit on the list after restarting, place the files in `circuits/` beside the executable or `run.py`.

**If the road disappears**, check the edges with a colour picker. Road pixels have red, green and blue all at least 200. Walls have all three below 50. Other colours and pixels with alpha below 128 count as runoff. Turn off smoothing on narrow roads.

Optional layers go beside the layout at exactly the same pixel dimensions. The game maps the mean of the three colour channels linearly from black to white.

| File | Black | White |
| --- | --- | --- |
| `Valley.height.png` | 0 m | 100 m |
| `Valley.surface.png` | 0.5× grip | 1.5× grip |
| `Valley.bumps.png` | Smooth | 0.10 m bumps |
| `Valley.drainage.png` | Slow drainage | Fast drainage |

Use smooth gradients along the road for hills and across it for banking. Extend slopes into the verges. A circuit without a height map stays level. Mid-grey on the surface layer gives approximately normal grip.

The prebuilt Windows ZIP includes the three High Tor PNGs in **Paint templates**. Copy them together and rename their shared stem to start your own design. The renderer smooths pixel steps for the terrain mesh. Wheels follow that mesh independently and the simulation continues to read the original height layer.

### Design a circuit in JSON

Use [Track Designer](tools/track_designer.md) to create and validate a circuit from corner coordinates, road widths and optional overpasses. Open the layout JSON in the circuit guide or place it in `circuits/`. The bundled [Sussy Circuit II layout](circuits/Sussy_Circuit_II.json) is a working example.

### Saves

**Leave a race.** In a championship or career Grand Prix, press **Esc**, then **G** to save and return to the calendar. From the garage, reopen **C** or choose **K** → **Season Desk**. Select **Resume Round**. The race opens paused. Press **Space** to continue. Standalone weekends and exhibitions have no round save.

**Full campaign.** Pause and press **Ctrl+S** to save, including during [practice and qualifying](docs/timed-checkpoints.md). Under **Open Slots**, **Ctrl+Shift+S** also makes a separate copy. Use **F12** in the office to manage career files. **Ironman** keeps one rolling save with crash recovery and disables copies and round restarts.

**Championship and Quick Career.** Completed sessions and race lap changes save automatically. Leaving practice or qualifying unfinished costs the session times. Tyre use and changes to the road remain. End practice with **Enter** to keep completed laps. **Restart Round** discards the current weekend while preserving earlier results.

**Find a save.** The game stores saves and personal records under `%LOCALAPPDATA%\Downforce` on Windows and `$XDG_DATA_HOME/downforce` on Linux (normally `~/.local/share/downforce`). Set `DOWNFORCE_HOME` before launch to choose another directory.

- **Career** uses `career.json` and **Championship** uses `season.json`. A championship started from **Y** or **F** shares the **C** slot. Replacing a season or career archives the old one under `history/`.
- The game tries the corresponding `.bak` recovery file if the main save cannot be read. The first save after upgrading a v0.9 career also keeps the original under `history/`.

## Development

See the [development history](docs/project-history.md) for release milestones and the [campaign roadmap](docs/campaign-roadmap.md) for the implementation and checks behind the 66 decisions.

The [project roadmap](docs/project-roadmap.md) proposes priorities, releases, and acceptance criteria after v0.15.0.

Use the `fast` speed preset for every video encode. The [video recording guide](docs/video-recording.md)
covers encoder settings and the recording format for footage at 1440p and above.

### GitHub commits

Before committing, review the staged files with `git diff --cached --name-status`
and check their sizes. Exclude all media, including images, audio and video,
as well as large files. Before pushing to GitHub, verify that the outgoing
commits contain only code and documentation.

### Run checks

Use the virtual environment's Python interpreter and the [local assets](#generate-missing-assets). The first two commands run the unit suite and a smoke test. Give the smoke test a fresh output directory. It uses dummy display and audio drivers and stores its own game data, screen captures and `result.txt` there.

```bash
python -m unittest discover -s tests
python run.py --smoke-test output/qa/check
python run.py --campaign --smoke-test output/qa/charter
python tools/benchmark_campaign.py --require-3d
python tools/benchmark_driver_learning.py
```

To check the full Adelaide grid with live driver variation, run `python run.py --adelaide-grid --smoke-test output/qa/grid`. This check requires all 26 cars to finish with valid laps. The [grid benchmark](#train-and-benchmark-the-adelaide-drivers) measures a different outcome, tracking each driver's crash rate across runs.

### Benchmarks

Pick the comparison you need. Without OpenGL, add `--software-only` to the 3D race or weekend benchmark, or `--headless` to the circuit benchmark.

```bash
python tools/benchmark_wings.py
python tools/benchmark_3d.py
python tools/benchmark_circuits.py
python tools/benchmark_driving.py
python tools/benchmark_audio.py
python tools/benchmark_boost.py
python tools/benchmark_era.py
python tools/benchmark_weekend.py --track Goldstone
python tools/benchmark_weekend_3d.py --career
```

The historical benchmark runs seven three-lap Grands Prix at Goldstone. Compare pressure, fuel remaining, race times and the 1988 Rich and Lean runs in `output/qa/era/Era.txt`.

The boost benchmark runs four dry three-lap races at Goldstone with six neural drivers, the same grid and the same starting fuel. Compare both team cars' times, fuel use, temperatures and wear in `Boost.txt`. The report also measures the delay to half boost in fourth gear.

The audio benchmark writes the Sound Lab sweeps, individual layers and a six-car pass to `output/qa/engine/` as stereo WAV files. Play `acoustics.wav` for all eight environments or compare `direct.wav`, `walls.wav`, `structures.wav` and `echoes.wav`. A layer is silent in scenes without that path.

Play `ignition.wav` to compare starts and shutdowns, or listen to `electrics.wav`, `starter.wav`, `firing.wav` and `rundown.wav` individually.

Play `failures.wav` for all eight faults. The separate tracks are `internals.wav`, `leaks.wav`, `running gear.wav` and `breakdown.wav`. The last track only plays during the seizure.

Play `tyres.wav` for the puncture and blowout tests. Compare `air loss.wav`, `carcass.wav`, `rim.wav` and `blowout.wav` to hear how the individual layers change. The two blowouts occur in the final ten seconds.

Play `turbo.wav` for the full turbo test or `isolated.wav` for turbo alone. Listen to `spool.wav`, `boost.wav`, `wastegate.wav` and `flutter.wav` individually. Compare `small.wav`, `race.wav` and `large.wav` under the same throttle inputs.

Play `engines.wav` to compare the full set. Each engine also gets its own 12-second run in `i4.wav`, `i6.wav`, `v6.wav`, `v8.wav`, `v10.wav`, `v12.wav`, `f12.wav` and `h16.wav`. The team channel is in `radio.wav`, with `engineer.wav`, `driver.wav`, `crew.wav` and `static.wav` for the individual layers. For the audience, play `crowd.wav` or its four layers in `murmur.wav`, `cheers.wav`, `claps.wav` and `ambience.wav`. Listen to `pits.wav` for the complete stop, or `lane.wav`, `wheels.wav`, `service.wav` and `garage.wav` in isolation. The dashboard recording is `interior.wav` and the V12 from the driver's seat is `cockpit.wav`. The report gives peak and RMS levels alongside render times per 40 ms of audio. The field test runs two turbo V12s, two V8s and two inline-sixes with different wings through twelve shifts in a crosswind. The pileup test adds six simultaneous strikes and measures the first impact block separately. The storm test takes the same field through heavy rain and a puddle under the left wheels. No sound device is required.

The driving benchmark replays solo and head-to-head laps on Goldstone and High Tor using the same inputs in both renderers. It checks timing gates, positions, recorded times and results. The report and camera shots are in `output/qa/drivecheck/`.

The 3D weekend benchmark runs a wet championship round, saves while a driver waits for the pit crew, then compares the resumed race, classification and points in software and 3D. It also measures the drying line after a shower. The optional `--career` check simulates 1967 and loads the team’s 1968 car and wing settings. See `output/qa/weekend3d/Comparison.txt`.

The circuit benchmark runs all twelve venues and two versions of an imported hill circuit, including a reversed manual route. It checks gate crossings, tyre contact and race state and writes screenshots and a report to `output/qa/circuits3d/`. Use `--headless` for a simulation-only check.

The 3D benchmark compares a full Goldstone race across headless, software and 3D runs, including a pit stop. It writes timing and race checks to `output/qa/goldstone3d/Comparison.txt`. Set `DOWNFORCE_TEST_GL=1` to include a real GPU and renderer recovery test in the unit suite.

### Build a standalone game

Build on the target OS. For the full project, check the inputs listed in [package.py](tools/package.py) before starting.

- All twelve calendar PNGs and `High_Tor.png` in `circuits/`. Generate High Tor with its height and surface layers to include the complete Paint template.
- `Adelaide_1995.json`, `Adelaide_1995.csv`, `Adelaide_1995.hills.npz`, `Adelaide_1995.md` and `Sussy_Circuit_II.json` in the same folder.
- All model and rig files named in the script, plus `campaign.json`, `pit_crews.png` and `spectator_flags/`, under `downforce/data/`. Run `python tools/crew_portraits.py` to regenerate the crew portraits from the 3D models. Retraining the shared driver supplies only `driver.npz`.

```bash
python -m pip install pyinstaller
python tools/package.py
```

The script writes the executable, Paint templates, default campaign settings, example pack, guides and notices under `output/v<version>/Windows/` or `output/v<version>/Linux/`. On the project Windows machine it uses `K:\Archive\Downforce\output` when the archive is available. Pass `--output-root <directory>` to set the parent of the version folder. Rebuilding the same version replaces files there.

### Project files

| Project area | Contents |
| --- | --- |
| [downforce/](downforce/) | Race physics, drivers, circuits, pit wall and career |
| [tests/](tests/) | Simulation, interface and save compatibility checks |
| [tools/](tools/) | Circuit generation, driver training, benchmarks and packaging |

The [game design](DOWNFORCE%20-%20Game%20Design.md) and [design Q&A](DOWNFORCE%20-%20Design%20Q%26A.md) describe the intended campaign. The [original 3D transition plan](DOWNFORCE%20-%203D%20Transition%20Plan.md) preserves the proposed rollout. The source tree also includes [notes.txt](notes.txt) with the early pitch, naming ideas and filming notes.

## Licence

Released under [the Unlicense](LICENSE). See the Adelaide circuit guide for [elevation data](circuits/Adelaide_1995.md#elevation-data-credit) and [geographic reference credits](circuits/Adelaide_1995.md#geographic-reference-credit).
