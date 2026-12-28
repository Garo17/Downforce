# DOWNFORCE

## Grand Prix One (GP1) · 1967–1999

This is the original interview. All 66 choices describe the intended game. The [game design document](DOWNFORCE%20-%20Game%20Design.md) brings the decisions together and defines the first playable milestone. See the [development history](docs/project-history.md) for what reached the prototype and the [player guide](README.md) for current controls.

### Confirmed design decisions

| Choice | Decision |
| --- | --- |
| 1A · Team principal | Manage both cars during championship races. Take the wheel in testing, practice and standalone Grands Prix. |
| 2A · Team founder | Start your own small two-car constructor at the beginning of the career. |
| 3B · Generated grid | Generate a fresh field of rival teams and drivers for each new career. |
| 4B · Design authority | Set performance targets and approve or reject proposals from the engineering department. |
| 5C · Invention | Engineers propose ideas based on their intelligence, creativity, experience and funding. Rivals can make a breakthrough first. |
| 6B · Regulations | Teams vote, lobby and protest. The governing body responds to accidents, excessive speeds and dominant technologies. |
| 7A · Custom tracks | Paint the road, runoff and barriers in a PNG. Mark the start line and direction, then let the game trace the lap. |
| 8A · Neural drivers | The neural network steers, accelerates, brakes and avoids collisions. |
| 9C · Track learning | AI drivers train on unfamiliar circuits in background simulations before the player encounters them. |
| 10A · Race presentation | Watch live top-down 2D racing with pause, adjustable speed and automatic pauses for important events. |
| 11A · Tyre wear | Temperature, driving style, track surface and setup affect tyre degradation. See 24C for fuel strategy. |
| 12C · Period danger | Accidents can cause serious injuries, permanent disabilities, career-ending injuries and fatalities. Safety technology and regulations improve over the decades. |
| 13C · Hidden ability | Judge drivers from results, lap times, interviews and engineer feedback. Skill and potential ratings stay hidden. |
| 14C · Personalities | Drivers have ambitions, fears, grudges, friendships, confidence and relationships throughout the paddock. |
| 15B · Team orders | Drivers can disobey orders based on personality, trust and championship position. |
| 16C · Ownership and finance | Manage wages, travel, manufacturing, repairs, sponsorship and prize money alongside loans, shares, investors, bankruptcy, acquisitions and hostile takeovers. |
| 17C · Sponsor influence | Negotiate livery space, bonuses, appearances and exclusivity. Sponsors can demand particular drivers, nationalities, suppliers or race entries. |
| 18C · Engines | Buy or lease engines, negotiate works partnerships, develop engines in-house and supply rival constructors. |
| 19B · Factory management | Run departments, hire specialists and allocate research budgets, testing facilities, manufacturing capacity and production time. |
| 20C · Industrial espionage | Teams can study and copy designs, recruit rival staff and obtain information through suppliers, informants, bribery or stolen blueprints. Investigations can lead to fines and championship disqualifications. |
| 21C · Alternate history | Engineering decisions, competition and regulation shape the technology that succeeds. Entire technologies can fail to catch on. Safety still improves across the career. |
| 22C · Vehicle physics | Simulate each wheel, suspension travel, ride height, aerodynamic forces and their distribution, kerbs and bumps beneath the top-down view. |
| 23B · Individual driving styles | Drivers start from a shared trained network and develop their own styles through individual training and experience. |
| 24C · Fuel and engine management | Fuel load affects acceleration, braking and handling. Driving style, mixture and engine settings affect consumption, cooling needs and wear within the technology and regulations of the period. |
| 25C · Mechanical failures | Heat, over-revving, impacts and stress wear parts. Design flaws, manufacturing defects and faulty batches can affect multiple cars. |
| 26C · Collision damage | Impact location, angle and force determine damage and handling changes. Detached parts, debris, punctures, fluid spills and hidden damage can cause further problems. |
| 27C · Race control | Officials assess conditions and recovery operations. Teams can withdraw or dispute decisions. Drivers can protest or boycott races. Investigations can change safety rules and circuits. |
| 28C · Wet weather | Local rainfall, drainage, standing water, aquaplaning, evaporation and passing cars determine grip and the emerging dry line. |
| 29C · Circuit development | Circuit owners manage finances, negotiate hosting contracts and fund changes to layouts, runoff and facilities. Venues can lose their Grand Prix. |
| 30C · Pit wall | Keep the top-down race visible alongside a period interface that progresses from stopwatches, pit boards and paper records to radio, computer timing and live telemetry. |
| 31C · Championship scoring | Drop each driver's two worst results. Count all points finishes from the two cars nominated before qualifying for the constructors' title. See 60B and 61A. |
| 32A · Qualifying | Each driver gets three consecutive flying laps. Their fastest valid lap determines their grid time. |
| 33C · Entries | Privateers can buy customer chassis and engines and enter selected races. Local competitors, one-off entries, guest drivers and additional factory cars are allowed. |
| 34C · Team origins | Choose a founding background with distinct resources, connections, advantages and obligations. |
| 35C · Racing history | Simulate decades before the 1967 start to establish champions, retired drivers, failed constructors, manufacturers, engineering rivalries and contracts. |
| 36C · Feeder series | Simulate junior championships with independent teams, staff, finances and results. The player can establish a junior programme. |
| 37B · Setting | The entire racing world uses the fictional UBV countries. |
| 38B · Modding | Support editable names, portraits, liveries, sponsors, calendars, tracks and rosters, plus external data files for engines, components, technology, regulations and scoring. |
| 39C · Visual identity | Give departments distinct period interfaces. Evolve the office from paper and drafting tables to computer displays and CAD. Preserve archived documents in their original styles. |
| 40C · Governing body | A federation of UBV national motoring clubs runs the championship. Delegates form alliances and negotiate hosting rights. |
| 41B · Regulation votes | Each registered team gets one vote, including privateers and customer teams, regardless of how many cars it enters. |
| 42C · Technical disputes | Contested cars can compete provisionally. Hearings and appeals can uphold results, impose retrospective disqualifications or lead to regulation changes. |
| 43C · Driver contracts | Negotiate pay, bonuses, duration, guaranteed races, status, testing, performance clauses and equipment priority. Agents, buyouts, rival offers, disputes and compensation can affect a deal. |
| 44C · Media | Individual journalists have sources, national allegiances, reputations and relationships. Interviews, rumours and inaccurate stories can influence team morale, reputation and sponsors. |
| 45C · Commentary | Generations of commentators bring their own personalities, opinions and memorable phrases. They draw on previous races and rivalries in this career. |
| 46C · Archives | Preserve results, records, period coverage, photographs, contracts, drawings and personnel careers. Trace chassis, owners, manufacturers and teams through sales, rebuilds and mergers. |
| 47C · Career goals | Players choose their own ambitions. The retrospective assesses sporting success, finances, innovation and contributions to safety. |
| 48C · Beyond 1999 | Offer an optional continuation into an alternate future with new competitors, inventions and evolving regulations. |
| 49B · Game software | Build the game in Python with pygame-ce. |
| 50C · Rendering | Render 3D cars in real time through a top-down orthographic camera. Show suspension travel, turning wheels and moving or detached parts. |
| 51B · Platforms | Target Windows and Linux. |
| 52C · Training method | Start with imitation of competent driving demonstrations. Use reinforcement learning and competitive racing to develop traffic handling and overtaking. |
| 53B · Training hardware | Support CPU training with optional acceleration on compatible GPUs. |
| 54A · Simulation fidelity | Every race in every championship uses full vehicle physics and neural drivers, including unattended races and the decades simulated before 1967. |
| 55C · Career saves | Allow unrestricted saving, including mid-race, preserving cars, conditions, decisions and individual driver learning. Offer optional Ironman mode with one rolling save and crash recovery. |
| 56B · Circuit data | Generate defaults from the three-colour track PNG. Accept optional matching image layers for elevation, surface grip, drainage and bumps. |
| 57A · First playable build | Load a custom circuit, drive one car with WASD or the arrow keys, collide with barriers and record valid lap times. |
| 58B · Series name | Grand Prix One (GP1) is the championship inside DOWNFORCE. |
| 59C · UBV geography | National geography shapes travel, freight, home support and sponsorship. Industries, racing traditions and political ties influence suppliers, junior programmes and federation alliances. |
| 60B · Dropped scores | Exclude each driver's two worst results every season. In a 12-round season, ten results count. |
| 61A · Nominations | Declare two scoring cars before qualifying. A non-nominated guest can score for the drivers' title but contributes no constructors' points. |
| 62B · First test car | A wingless 1967 single-seater with a 3.0-litre V12, 440 hp, 600 kg and rear-biased weight distribution. |
| 63C · Keyboard driving | Progressive steering, unassisted throttle and braking, and manual gear changes on Q/E. |
| 64A · Circuit scale | One pixel in the track PNG represents 0.5 metres. A 20-pixel road measures 10 metres across. |
| 65C · Camera | Switch between a north-up circuit and a car-up view. Zoom out to see the entire circuit. |
| 66A · Lap validity | Missing a mandatory checkpoint or crossing the timing line backwards invalidates the lap. Runoff use and barrier contact alone do not. |

**Example.** A guest wins a Grand Prix in a third car. If the team nominated its regular pair before qualifying, only their results count for the constructor. The guest keeps the win and its driver points. The team cannot change its nominations after seeing the result.

### A Friday decision

It's Friday at Goldstone in 1968. Your lead driver is four tenths quicker through the fast bends with your new rear wing. They give three tenths back on the straights and say the front feels light. Rain has cut testing short. You have one wing, two cars and a rival photographer outside the garage.

**Do you race it, change it, or put it back in the van?** That's the sort of decision I'd build the game around.

The times in this example are illustrative. The interview below keeps the other options for reference. Only the choices in the table are confirmed.

### 01 / The team

**1. What's your job on race day?**  ·  **Selected A**

**A · Team principal.** Both drivers race for you. Drive either car with WASD or the arrow keys in practice, testing and standalone Grands Prix. Your own test laps help you understand what the drivers are complaining about.

**B** Race one car as an owner-driver while an engineer runs the other.  
**C** Switch freely between the pit wall and either cockpit during the race.

**2. Where does your career begin?**  ·  **Selected A**

**A · Found a small two-car constructor.** Pick a name, colours, engine supplier and drivers. Your first big signing could be a veteran who can diagnose a bad chassis, or a quick rookie whose backer will pay for a second engine.

**B** Take a job at a struggling team and earn better offers.  
**C** Race through karts and feeder series before founding a team.

**3. Who else is on the grid?**  ·  **Selected B**

**A · A fictional grid with familiar faces.** Call the series *Formula Grand Prix* (FGP). Joe Clerk and Jackson Stalwart race in the early years. Allen Frost and Aaron Sienna arrive later, alongside generated talent. Their contracts, rivalries and results belong to this save. Keep names, teams, liveries and calendars in editable season files.

**B** Generate the entire field for each career.  
**C** Use a fixed period roster and follow historical team changes closely.

### 02 / The drawing office

**4. How much of the car do you design?**  ·  **Selected B**

**A · Choose the layout and tune key dimensions.** Select an engine, chassis, suspension and aero package. Adjust wing angle, gearing and cooling, then compare test runs. Use the annotated drawing in your concept art as the working car screen. Click a part to see its cost, condition, test notes and alternatives.

**B** Set performance targets and approve the engineering department's proposals.  
**C** Build the car part by part with mounting points, dimensions and packaging limits.

**5. If you already know wings work, where's the challenge?**  ·  **Selected C**

**A · Let the player experiment early.** In 1967 you can spend your winter budget on a wing prototype or a reliable gearbox. A wing changes drag, corner speed and front-to-rear balance. Your design team determines how closely the finished part matches its prediction. Test it against the bare car on the same fuel and tyres. A good wing might earn its keep at Goldstone and stay in the van at Mozarelli.

Rivals can photograph the shape once you race it. They still have to develop their own mounts, balance the car and test it. Waiting protects your idea but costs race results.

**B** Open research in the year each technology appeared.  
**C** Engineers independently propose innovations based on intelligence, creativity, experience and research funding. Rival teams may discover them first.

**6. Who writes the rules?**  ·  **Selected B**

**A · Use historical rule changes with an editable rulebook.** Publish next year's rules early enough to affect this year's budget. A team with a winning ground-effect car has to decide when to move engineers onto its replacement. Keep the 50-lap format, refuelling, compound choices and bonus points from the notes as a separate custom preset.

**B** Teams vote, lobby and protest. The governing body responds to accidents, excessive speeds and dominant technologies.  
**C** Let the player set every rule and decide when it changes.

### 03 / Paint a circuit, teach a driver

**7. What should I have to do after drawing a track in Paint?**  ·  **Selected A**

**A · Mark the start and direction.** Import a three-colour PNG for road, barriers and runoff. Draw a start line and point down the straight. The game traces the lap and previews its route. Add a checkpoint if it takes a shortcut. For pit races, mark pit entry, pit boxes and exit. A simple loop should be ready for a test drive immediately.

**B** Require only the image and let the game infer everything.  
**C** Draw the centreline, sectors, grid and pit route by hand.

**8. What should the neural network actually do?**  ·  **Selected A**

**A · Drive the car.** Give it local road edges, upcoming bends, vehicle motion, available grip and nearby cars. It operates steering, throttle and brakes through the same physics as the player. A separate strategist decides when to pit. Build a simple computer driver first so you can measure whether the learned driver improves.

**B** Learn a racing line from laps you demonstrate.  
**C** Use conventional steering and let the network decide when to attack, defend or yield.

**9. How good should the AI be on a circuit nobody has seen?**  ·  **Selected C**

**A · Competent on lap one, quicker after practice.** It should finish a clean lap on a new circuit without retraining. Practice teaches braking points and tyre behaviour. Cap the benefit of repeated runs so unlimited practice stays optional. Keep one hand-drawn track out of training to test this.

**B** Start cautiously and make learning each circuit a major part of the weekend.  
**C** Let the field train on a new circuit in background simulations before the first session begins.

### 04 / Race day

**10. How much attention does a Grand Prix need?**  ·  **Selected A**

**A · Run a live, pausable top-down race.** At 50 laps of roughly 30 seconds, a dry race takes about 25 minutes at normal speed. Fast-forward until a pit window, weather change, mechanical warning or close fight. Early on, send brief pit-board instructions once a lap. Later, radio and telemetry let you react sooner.

**B** Set the strategy and watch highlights at decision points.  
**C** Run in real time with no pause during races.

**11. How realistic should tyre and fuel management be?**  ·  **Selected A**

**A** Model tyre degradation using temperature, driving style, track surface and car setup.  
**B** Keep predictable tyre lives of 25, 20 and 10 laps.  
**C** Simulate tyre pressure, blistering, graining, flat spots, fuel mixtures and vehicle weight in detail.

**Proposed balance test.** On the original numbers, two 25-lap hard stints fit the 30-lap tank. Compare that with two 20-lap soft stints and 10 laps on supersofts. If the extra stop costs 18 seconds, the quicker tyres need to gain more than **0.36 seconds per lap on average** over 50 laps. Test whether different drivers, setups and conditions can change which plan wins.

**12. How should the game handle the danger of the period?**  ·  **Selected C**

**A · Injuries, recovery and reserve drivers.** Drivers can raise concerns or decline to race. Give the team practical responses such as testing a repaired part, withdrawing a car or backing circuit improvements. Treat mandated protection as a condition of entry. Keep real accidents out of the script.

**B** Limit consequences to car damage and retirements.  
**C** Include serious injuries, permanent disabilities, career-ending accidents and fatalities. Safety technology and regulations improve over the decades.  
**D** Let the player customise the severity of consequences.

### 05 / Drivers and team politics

**13. How do you spot a future champion?**  ·  **Selected C**

- **A** See exact attributes and potential.
- **B** Scouts estimate ability. Test days narrow the estimates.
- **C** Judge drivers through results, lap times, interviews and engineer reports. No visible ratings.

**14. What shapes a driver's personality?**  ·  **Selected C**

- **A** Stable traits such as aggression, patience and loyalty.
- **B** Traits evolve with experience, accidents, success and personal rivalries.
- **C** Drivers have ambitions, fears, grudges, friendships, confidence and relationships throughout the paddock.

**15. Your drivers are running first and second. Who decides whether they race?**  ·  **Selected B**

- **A** The principal gives binding orders.
- **B** Drivers can disobey based on personality, trust and championship position.
- **C** Contracts establish team status. Breaking a promise risks a dispute or departure.

### 06 / Money and engine suppliers

**16. How do you keep the team afloat?**  ·  **Selected C**

- **A** Allocate a fixed annual budget.
- **B** Manage cash race by race, including wages, travel, prize money and repairs.
- **C** Manage cash flow plus loans, investors, shares, bankruptcy, acquisitions and hostile takeovers.

**17. What can sponsors demand in return for funding?**  ·  **Selected C**

- **A** Branding and finishing targets.
- **B** Negotiate bonuses, exclusivity, appearances and livery space.
- **C** Sponsors can also insist on particular drivers, nationalities, engine suppliers or race entries.

**18. Where do your engines come from?**  ·  **Selected C**

- **A** Buy or lease customer engines each season.
- **B** Compete for a factory partnership with exclusive upgrades and joint development.
- **C** Also allow a well-funded constructor to start its own engine programme and supply rival teams.

### 07 / Factory, rivals and history

**19. How do you expand the factory?**  ·  **Selected B**

- **A** Purchase facility upgrades with predictable benefits.
- **B** Manage departments, specialist recruitment, research budgets, manufacturing capacity, testing facilities and production schedules.
- **C** Also plan the factory layout, machinery and production lines.

**20. How can a rival catch up after your breakthrough?**  ·  **Selected C**

- **A** Observe visible features and try to reproduce them through testing.
- **B** Also recruit your engineers or learn through shared suppliers.
- **C** Include bribery, stolen blueprints, informants, investigations, fines and championship disqualifications.

**21. How far can a career diverge from history?**  ·  **Selected C**

- **A** Major technologies appear in their historical years. Teams compete to develop them first within each year.
- **B** Broad eras guide what is feasible. Discoveries can arrive years early or late.
- **C** The simulation determines the technical direction. Entire technologies may never catch on.

All three approaches retain the generated grid, dynamic rulemaking and improving safety across the career.

### 08 / Cars and neural drivers

**22. How much physics should run beneath the top-down view?**  ·  **Selected C**

- **A** Model acceleration, braking, cornering grip and drag for the car as a whole.
- **B** Model front and rear grip separately so weight transfer and aero balance affect understeer and oversteer.
- **C** Simulate each wheel, suspension movement, ride height and aerodynamic forces, including the effects of kerbs and bumps.

**23. What should make one neural driver race differently from another?**  ·  **Selected B**

- **A** One shared network takes each driver's hidden traits as inputs.
- **B** Drivers share a trained foundation, then develop individual habits through personal training.
- **C** Each driver trains a separate network from scratch, with the greatest training cost and widest potential variation.

**24. How should fuel strategy work?**  ·  **Selected C**

- **A** Plan stints using predictable fuel consumption per lap.
- **B** Fuel weight changes handling and pace. Drivers can save fuel by lifting early.
- **C** Add engine settings, mixture, cooling and engine wear where the car's technology permits. The rules determine whether refuelling is allowed.

### 09 / Reliability and accidents

**25. What causes mechanical failures?**  ·  **Selected C**

- **A** Each component has a failure probability based on its design and mileage.
- **B** Heat, over-revving, impacts and sustained loads wear individual parts.
- **C** Add shared design flaws and faulty production batches. A failure on one car can warn you about the other.

**26. How should a collision damage a car?**  ·  **Selected C**

- **A** Impact severity determines time lost, repair needs or retirement.
- **B** Contact location and force determine which components break and how the car handles.
- **C** Add detached parts, debris, punctures, fluid on the track and hidden damage that worsens later.

**27. Who decides what happens after a serious accident?**  ·  **Selected C**

- **A** Race control automatically applies the current flag and restart rules.
- **B** Officials assess the obstruction, weather and recovery effort. Teams can withdraw a car or challenge a restart.
- **C** Add driver protests, collective boycotts and accident investigations that can force circuit or rule changes.

### 10 / Circuits and presentation

**28. How should a rain shower change the race?**  ·  **Selected C**

- **A** The whole track gets wet and dries at the same rate.
- **B** Sectors get wet and dry independently, so one end of the track can stay dry.
- **C** Simulate local rainfall, drainage, standing water, aquaplaning, evaporation and a drying line shaped by passing cars.

**29. How should circuits change over 33 seasons?**  ·  **Selected C**

- **A** Keep layouts fixed. Venues can join or leave the calendar.
- **B** Give circuits alternate layouts that can replace older versions as safety and speed change.
- **C** Circuit owners manage finances, negotiate hosting contracts and fund changes such as chicanes, runoff or new pits. A venue can lose its race.

**30. What should you see during a live race?**  ·  **Selected C**

- **A** The whole circuit, both team cars and a timing tower.
- **B** A zoomable top-down view with driver tracking, split times and incident replays.
- **C** A period pit wall that evolves from stopwatches and handwritten lap charts to radio and live telemetry, with the top-down race always available.

### 11 / Championship and qualifying

**31. How should the first season's championships be scored?**  ·  **Selected C**

- **A** Count every race, with one bonus point each for pole and fastest lap as in the original notes.
- **B** Count only each driver's or team's best results, such as the best eight of twelve races.
- **C** Count each driver's best results but every points finish by both cars for the constructors' title.

**32. How should drivers qualify for a limited grid?**  ·  **Selected A**

- **A** Give each driver three consecutive flying laps and take the fastest, as in the original notes.
- **B** Hold two timed sessions. Each driver's quickest lap across both counts.
- **C** When entries exceed capacity, hold pre-qualifying for newcomers and lower-ranked entrants before the main timed session.

**33. Who can enter a Grand Prix alongside full-season constructors?**  ·  **Selected C**

- **A** Only full-season teams with two cars each.
- **B** Allow independent teams to buy customer cars and enter selected races.
- **C** Also allow local one-off entries and factory teams to bring a third car for a guest driver.

### 12 / Founders and drivers

**34. How should you finance your first two cars?**  ·  **Selected C**

- **A** Start with modest savings and retain full ownership.
- **B** Negotiate with investors, trading shares and control for a stronger starting budget.
- **C** Choose a founding background with its own advantages and obligations. Examples include an independent engineer, wealthy enthusiast, former driver, manufacturer subsidiary or sponsor-backed constructor.

**35. How much racing history should exist when you arrive in 1967?**  ·  **Selected C**

- **A** Generate driver biographies and reputations. Detailed results begin with your first season.
- **B** Generate several years of results and rivalries so you can compare drivers against former teammates.
- **C** Simulate earlier decades before the campaign starts. Results, team failures, contracts and driver relationships determine who reaches the 1967 grid.

**36. How involved should you be in the feeder series?**  ·  **Selected C**

- **A** Scout prospects through standings, reports and private tests.
- **B** Fund individual prospects, place them with junior teams and negotiate first refusal on their services.
- **C** Simulate junior championships with independent teams, staff, finances and results. The player can establish a junior programme.

### 13 / World, mods and visual identity

**37. Where should the championship take place?**  ·  **Selected B**

- **A** Real countries with fictional circuits such as Goldstone and Mozarelli.
- **B** A fictional world using the UBV countries mentioned in the notes.
- **C** A mixed calendar where real and UBV countries host races and produce drivers, sponsors and manufacturers.

**38. What should modders be able to change beyond importing circuit PNGs?**  ·  **Selected B**

- **A** Names, portraits, liveries, sponsors, calendars and rosters.
- **B** Also edit scoring, regulations, components, engines and technology through data files.
- **C** Package complete championships with custom eras, art, starting histories and rules that can be selected when starting a career.

**39. How should the management screens look as the decades pass?**  ·  **Selected C**

- **A** Retain the concept art's cream drafting paper, technical drawings, dark ink and red annotations throughout.
- **B** Keep the drawing board for engineering. Give each department its own period paperwork, photographs and equipment.
- **C** Give each department its own interface and let the office evolve from paper records and drafting tables to CRT monitors and computer-aided design. Keep old documents in their original styles.

### 14 / Governing the sport

**40. Who runs the championship?**  ·  **Selected C**

- **A** A permanent independent commission with a consistent approach to enforcement.
- **B** An elected president and officials who campaign on priorities such as cost, safety or technical freedom.
- **C** A federation of UBV national motoring clubs whose delegates form alliances and negotiate the calendar.

**41. A proposal would replace three flying laps with an open qualifying session. Whose votes count?**  ·  **Selected B**

- **A** Each full-season constructor gets one vote.
- **B** Each registered team gets one vote, including independent customer teams.
- **C** Constructors, privateers, drivers and circuit owners each elect representatives to a voting council.

**42. A rival takes pole with a device the rulebook never anticipated. How is the dispute settled?**  ·  **Selected C**

- **A** The device stays legal until a new rule explicitly prohibits it.
- **B** Officials issue a binding interpretation before the race, even if the team must remove the device overnight.
- **C** Let the team race provisionally. A later hearing can uphold the result or exclude the car, with a right of appeal. The case may lead to a rule change.

### 15 / Contracts and the press

**43. Your junior driver wants a guaranteed race seat next year. What can you put in writing?**  ·  **Selected C**

- **A** Salary, bonuses and contract length. Team management chooses the line-up.
- **B** Include guaranteed starts, driver status, testing time, performance clauses and preferential equipment.
- **C** Also negotiate through agents, with buyouts, rival offers and compensation for broken promises.

**44. A UBV newspaper reports that your two drivers refuse to share test data. What can you do?**  ·  **Selected C**

- **A** Read the coverage and deal with the dispute privately.
- **B** Address it in interviews, knowing the answer can affect morale and sponsorship.
- **C** Individual journalists have their own sources, reputations, relationships and national allegiances. They can publish rumours or inaccurate stories independently.

**45. What should race commentary sound like?**  ·  **Selected C**

- **A** Brief factual updates from the pit wall.
- **B** An excitable commentator with original comic slips and a deadpan technical analyst.
- **C** Generations of commentators with distinct personalities, opinions and memorable phrases who remember earlier races and rivalries.

### 16 / History and the end of a career

**46. What should you be able to revisit in the archives?**  ·  **Selected C**

- **A** Standings, results, records and career statistics, including the simulated years before 1967.
- **B** Also browse period newspaper clippings, contracts, car drawings and team photographs.
- **C** Also follow the history of individual chassis, people and organisations across sales, rebuilds, transfers and mergers.

**47. What counts as a successful career?**  ·  **Selected C**

- **A** Winning the constructors' championship is the main objective. Play can continue after victory.
- **B** Choose a founding ambition, such as winning with a home-built engine or taking a junior driver to the title.
- **C** Set your own goals. The closing retrospective covers sporting results, financial survival, innovations and influence on safety.

**48. What happens after the 1999 finale?**  ·  **Selected C**

- **A** End the campaign with a retrospective and an archive you can keep exploring.
- **B** Offer an optional continuation under the final season's regulations and technology, with new drivers and teams.
- **C** Offer an optional continuation into an imagined future with new generations of competitors, inventions and evolving rules.

### 17 / Building the game

**49. Which engine and language would you prefer for the game itself?**  ·  **Selected B**

- **A** Godot with C# for the simulation, racing and management screens.
- **B** Python with pygame-ce for a code-driven 2D game.
- **C** C++ with SDL and a custom simulation and interface.

**50. How should the cars look from above?**  ·  **Selected C**

- **A** Modular 2D sprites. Swap wings, wheels, bodywork and liveries as the design changes.
- **B** Render 3D models into 2D sprites ahead of time, including damaged variants.
- **C** Draw 3D models live with a fixed overhead camera and no perspective, so suspension and loose parts move visibly.

**51. Which desktop platforms should the first release target?**  ·  **Selected B**

- **A** Windows.
- **B** Windows and Linux.
- **C** Windows, Linux and macOS.

### 18 / Training and simulation speed

**52. How should the shared neural network first learn to drive?**  ·  **Selected C**

- **A** Imitate recorded laps from people or a conventional computer driver.
- **B** Learn by trial and error in simulated races, rewarding clean progress, control and finishing.
- **C** Imitate clean laps first, then practise against other cars to learn traffic and overtaking.

**53. What hardware should background training use on a player's machine?**  ·  **Selected B**

- **A** CPU only, with a limit on how much processing time it can use.
- **B** Support CPU training and optionally use a compatible GPU to accelerate it.
- **C** Require a compatible GPU for local training on new tracks.

**54. How should the game simulate decades of history and races you do not watch?**  ·  **Selected A**

- **A** Run every car with full physics and neural drivers in every race, including history generation and unattended championships.
- **B** Use full physics for live weekends, lap-by-lap simulation for other active series and quicker event simulation for pre-1967 history.
- **C** Use full physics for live weekends and calculate other races from key events such as starts, pit stops, weather changes and failures.

Each option preserves the driver careers, team finances and chassis histories needed by the archives.

### 19 / Saves, track imports and the first playable build

**55. When should you be able to save a career?**  ·  **Selected C**

- **A** Between sessions, with automatic backups.
- **B** Also during a paused race, preserving cars, weather, pending decisions and learned driver behaviour.
- **C** Offer both unrestricted saves and a single rolling career save with crash recovery.

**56. How should the importer add bumps, drainage and grip to a three-colour PNG?**  ·  **Selected B**

- **A** Generate them automatically from a repeatable seed.
- **B** Generate defaults and accept optional matching images to specify height, drainage, bumps and surface grip.
- **C** Generate defaults and let the player paint corrections directly in a track editor.

The original three-colour PNG is sufficient to drive a lap in every option.

**57. What should the first playable build let you do?**  ·  **Selected A**

- **A** Draw a loop in Paint, load it, drive with WASD or the arrows, collide with barriers and record a valid timed lap.
- **B** Add a ghost of your best lap and compare braking, speed and corner lines.
- **C** Add one computer rival and compare its learned driving with a simple reference driver on your circuit.

## Final interview

### 20 / The UBV championship

**58. What should the series be called inside DOWNFORCE?**  ·  **Selected B**

- **A** Formula Grand Prix (FGP).
- **B** Grand Prix One (GP1).
- **C** World Grand Prix Championship (WGPC).

**59. How should UBV geography affect a career?**  ·  **Selected C**

- **A** Use UBV countries, flags and naming conventions for the generated field and calendar.
- **B** Also model travel distances, freight costs, local sponsors and home crowds.
- **C** Also let national industries, racing traditions and political relationships influence suppliers, junior programmes and federation alliances.

**60. Which finishes should count towards the drivers' title?**  ·  **Selected B**

- **A** Keep the best two-thirds of results, rounded up. That is eight of twelve races.
- **B** Drop the worst two results each season. That leaves ten of twelve.
- **C** Drop one result from each half of the season. Two retirements in the same half would still cost the driver one scoring opportunity.

### 21 / Entries and the first car

**61. A guest drives your third car and wins. Which cars score constructors' points?**  ·  **Selected A**

- **A** The two nominated before qualifying. The guest's win counts only for the driver if the guest was not nominated.
- **B** The team's best two finishers, including the guest.
- **C** The two fastest qualifiers from the team, even if one later retires.

**62. Which fictional wingless car should you test first?**  ·  **Selected B**

- **A** A balanced 3.0-litre V8, 400 hp and 550 kg.
- **B** A powerful 3.0-litre V12, 440 hp and 600 kg, with more weight over the rear wheels.
- **C** A light 2.5-litre inline-four, 320 hp and 475 kg, designed for tight circuits.

The V12 in option B is the selected starting point for handling tests.

**63. How should keyboard driving feel?**  ·  **Selected C**

- **A** Speed-sensitive steering, automatic gears and gentle assistance with wheelspin.
- **B** Speed-sensitive steering and automatic gears. The driver manages wheelspin and brake lockups.
- **C** Progressive steering, manual gears on Q/E, unassisted braking and throttle.

### 22 / The first timed lap

**64. How should a painted track get its physical scale?**  ·  **Selected A**

- **A** Fixed at 0.5 metres per pixel. A 20-pixel road is 10 metres wide.
- **B** Enter the intended lap length. Scale the image using the traced centreline.
- **C** Mark the two edges of a straight and enter its width in metres. Scale the entire circuit from that measurement.

**65. How should the overhead camera follow the car?**  ·  **Selected C**

- **A** Keep the map north-up and follow the car.
- **B** Rotate the circuit so the car always points up the screen.
- **C** Switch between both views and allow zooming out to see the full circuit.

**66. What should invalidate a timed lap?**  ·  **Selected A**

- **A** Miss a route checkpoint or cross the timing line backwards.
- **B** Also invalidate a lap when all four tyres leave the road.
- **C** Also invalidate a lap after barrier contact, making it a clean-lap challenge.

## First playable milestone

**Acceptance test.** Load a three-colour PNG at 0.5 metres per pixel and mark the start and direction. Drive the 600 kg, 440 hp V12 with WASD or the arrow keys and change gear manually with Q/E. Switch between north-up and car-up and zoom out to the full circuit. Verify that barriers block passage, runoff and barrier contact alone preserve a lap, and missing a required checkpoint or crossing the timing line backwards invalidates it. A subsequent valid lap can improve the best time. Repeat on Windows and Linux.

**Proposed technical split.** Use Python and pygame-ce for the application, input and menus. Test a separate real-time 3D renderer for the overhead view. The rendering library remains open. Keep simulation updates independent of drawing frames.

**Performance test for the later campaign.** Run a race with graphics disabled and compare it with a displayed race using the same initial conditions, driver models and random seed. Check that the same physics and neural decisions run in both. Measure simulated hours per wall-clock hour before estimating the time to generate decades of history. The first playable build covers manual driving only.

## Proposed development sequence

1. **A lap you drew yourself.** Complete the first playable milestone above using a three-colour PNG, one car and a lap timer.
2. **A rival on a new circuit.** Import a previously unseen PNG and run background training. Compare the trained neural driver with a basic computer driver. Record training time, clean laps, collisions and recoveries. Test another car alongside before filling the grid.
3. **One complete Grand Prix.** Three teams, two cars each, unlimited practice, best of three consecutive qualifying laps, then 50 laps. Run a dry race with fuel and tyre stops before introducing rain, wet tyres and damage.
4. **One winter, 1967 to 1968.** Set a performance target. Give two design teams the same budget and compare their proposals. Test the prototypes at two contrasting circuits. Can the player use the test reports to decide which proposal to fund and explain why?

## Why these dates?

**1967–1999 gives 33 seasons.** The opening marks the year before [wings spread through F1 in 1968](https://www.motorsportmagazine.com/archive/article/march-2003/12/simon-taylor-23/). The [ground-effect breakthrough in 1977](https://www.formula1.com/en/latest/article/re-writing-the-f1-rule-book-part-1-from-wing-cars-to-flat-bottoms.EJZ73Lnn0c6EgcMKMAWOU) gives the middle of the career a second engineering revolution.

[Drivers were already campaigning for safer racing in the 1960s](https://www.formula1.com/en/information/drivers-hall-of-fame-jackie-stewart.18715uErEG7LS83UDkeqP4). The final seasons cover the [post-1994 safety reforms](https://www.fia.com/news/legacy-safety-how-fia-responded-tragedy-imola-1994-and-launched-drive-safer-racing), including higher cockpit sides in 1996 and wheel tethers and extractable seats in 1999. The earlier and later eras in the original notes could become separate campaigns.
