# Your first Grand Prix One campaign

> In the C++ game, start with **K** and then **F4**, or launch `DOWNFORCE-GL.exe --campaign`. See [the current career controls](native.md#run-a-constructor) for weekend, save and retirement options. The pages below document the original campaign.

Grand Prix One begins in 1967. You run the constructor, hire the drivers and decide what to put on the grid. The drivers race both cars in the championship. You can [drive in testing, practice and a standalone Grand Prix](standalone-driving.md).

## Found a team

1. In the garage press **K**. If an existing file opens, use **New Career** when you are ready to start a different team. The game archives the previous career when you replace it.
2. Choose a name, colours, origin, race length, weather and reliability. Try three laps to learn the desks or 50 for a full strategy race. **F4** opens **Full Campaign**. **Quick Career** goes directly to the original 1967 winter.
3. On the charter use **← / →** to choose your home country and **↑ / ↓** for your ambition. Your home affects freight, suppliers and local support. The charter shows the obligation tied to your founding background. **1** selects Open Slots, **2** Ironman. Press **Enter** to sign.
4. Watch the championship history come in. From 1947 through 1966, six drivers race twice a year in one-lap heats. All 40 heats run the car simulation and neural drivers. On the test PC this took about eight minutes. **Esc** saves your place. Reopen with **K** to pick up the unfinished heat.
5. In your first winter, check the ledger with **B**. Use **T** to sign a driver for each seat. Check the terms of any guarantees before agreeing. Keep enough cash for freight, parts and the first payroll. **Enter Season** leads to registration.

The Drivers page lists the most recent classified result or retirement, including junior starts and races before 1967. Asking pay reflects the driver’s record. Start with **Personnel → Timesheets** to compare drivers in the same race. **Driver file** lets you interview a candidate before making an offer.

For a direct launch, use `DOWNFORCE-GL.exe --campaign` in the Windows folder. It opens your current file, or the charter if you have no save. **Esc** on the charter returns to the founding page.

## Find a department

Press **F4** from the GP1 office. Choose a department by number or move between them with **Tab**. Use **↑ / ↓** to change pages, **← / →** to change a selection and the labelled buttons to act. **F4** returns to your previous desk.

| Key | Department | A useful first visit |
| --- | --- | --- |
| **1** | Constructor | Check the freight bill, choose a tyre supplier, enter a guest or nominate your two scoring cars. Sponsor a junior team and follow its three heats. |
| **2** | Commercial | Compare borrowing with selling shares. Check a sponsor's conditions, negotiate a power unit or offer a customer chassis. |
| **3** | Engineering | Set a design brief, test two proposals, release a prototype and follow rivals' discoveries. Intelligence work can bring a disciplinary hearing. |
| **4** | Federation | Visit a national club, lobby for a regulation or bring a protest. Check [hosting rights and circuit works](campaign-venues.md). Each registered team gets one vote. |
| **5** | Personnel | Compare lap sheets, comments and relationships. Negotiate race guarantees and equipment priority, respond to a rival bid or settle a dispute. |
| **6** | Media | Check who wrote a story, give an interview or open earlier [press coverage](campaign-press.md). A report can be wrong. |
| **7** | Archives | Follow a winning chassis through a sale or rebuild. Revisit results, drawings, team photographs, contracts and pre-1967 records. |

The team office has its own shortcuts. **P** opens race engineers, **U** the pit crew, **I** strategy and **G** technical leadership. Use **D** for development, **V** for the factory, **R** for experimental research, **F6** for materials, **F7** for parts, **F8** for engine supply and **F9** for the dyno.

In **Archives → Chassis register**, choose **Our first winning chassis** to see the driver who last raced it. Follow the serial number through rebuilds, sales and changes of name. **Photographs** reconstructs a separate period print for each car from its last recorded position, livery, wing and track surface. **Contracts** keeps earlier signed terms when you replace a driver or renegotiate. The signature journal lists the fees.

## Try the first winter experiment

In **Engineering → Design brief**, ask for speed through fast bends. Compare the rear aerofoil with the spring and damper kit. Approve both test articles if the budget allows. In **Track trials**, select Goldstone and Mozarelli and run the same driver on both circuits. Each comparison starts with the same fuel, tyre compound and temperature.

Check the lap time against the control lap at each circuit. Look at top speed and the driver's notes. A gain at Goldstone can disappear on the straights at Mozarelli. In **Prototypes**, release one design, check its delivery date and assign it to a car when it becomes eligible in 1968. Read the other driver's equipment clause before promising the part. A spare adds cost but protects the next start after an accident.

From the team office, press **J** to inspect the cars and **3** to compare them. The build sheet shows the fitted parts, mass and peak power under the current rules. Different values appear in car-number order, 07 followed by 08.

## Run a weekend

- Before qualifying, check **Constructor → Race entries**. Only the nominated pair can score for the team. A guest in the other car still scores for the drivers' title.
- On the calendar, **Enter** opens the round. Use practice to test setups. **Q** opens qualifying and **F** runs it at high speed. After the out-lap, each driver has three consecutive flying laps. The quickest valid time counts.
- Review the grid and press **B** to plan stops. Apply the plan, then start the race. The [pit wall](period-timing.md) opens with the circuit map. **1 / 2** follow 07 and 08, **Tab** returns to the map, **V** selects 3D cameras and **X** switches views. **Space** pauses, **← / →** adjust speed and **F** toggles automatic pauses. **J** changes commentary.
- In 1967, the driver reads a new pit board at the timing line. Allow for that delay. **B / N** open the two service plans. When rain arrives, compare the current surface with the likely conditions at pit exit. Check [damage and warnings](incident-damage.md) before committing the crew.
- To leave a round to the team, select **Delegate Races** before starting it. Qualifying and the race still run at 120 physics updates per simulated second. You can suspend a delegated round and resume it from disk.

The standard points are **9, 6, 4, 3, 2, 1**. Each driver drops their two worst rounds. The constructor keeps every points finish by its nominated cars. If an unselected guest wins and your selected cars finish third and fifth, the guest takes nine points and the constructor takes six. A protest or appeal can change the published result.

## Save, continue or retire

Pause and press **Ctrl+S** to save the current state. In Open Slots, **Ctrl+Shift+S** makes a copy and **F12** opens Career Files in the office. Ironman uses one rolling save with a recovery file. It disables separate copies and restarting the round. To leave a Grand Prix, press **Esc** then **G**. Reopen the season desk and choose **Resume Round**. [Timed sessions](timed-checkpoints.md) replay the saved inputs before returning control. Keep your custom circuits and selected driver policy available.

Press **A** in the office to check the retrospective and your ambition. At the end of 1999 review the titles, finances, inventions and safety record. **R** starts retirement and **Enter** confirms. You can still browse the archives. To continue, choose the next year and confirm with **Enter**. New competitors, inventions and regulation changes continue beyond 1999. The physical systems use the last historical era as their baseline.

For custom campaigns, see the [data pack guide](modding.md). For the shared driver, personal learning and optional CUDA training, see [driver training](driver-learning.md).
