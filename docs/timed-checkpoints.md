# Paused practice and qualifying saves

> Use [the native save and conversion guide](native.md#keep-or-recover-a-save) for current file locations, Open Slots and Ironman. This page describes the original timed-session format. Keep the matching circuit, driver policy and data pack with any saves you want to import.

Full GP1 campaigns can reopen an unfinished practice or qualifying run at its saved 120 Hz tick. Reopening the weekend puts the pit wall in the timed session with the simulation paused. Unpause when ready to resume. The same tyre sets remain fitted and the same cars are on track or in the release queue.

The weekend stores the road, stock, learning profiles and bookings from the start of that session. A versioned JSON record then stores the completed tick count, runs of identical driving inputs and orders issued between ticks. Orders cover pace, gear changes, clutch, engine mode and mixture and ignition trim. The restore code reruns the simulation with those inputs to recover timing, wear, rainwater, temperatures and each driver's learning, including unfinished experience windows. It applies orders made on the saved tick before returning control to the player.

Reopening takes longer later in a run because the replay covers more ticks. The save must use the same physical circuit and a compatible simulation. The loader checks the circuit and replay result before opening the timed session. With Open Slots you can restart the round or restore a separate copy. Ironman keeps a single rolling save and disables restarting the round. A timed session on the calendar locks brake, gear and suspension settings until it ends or is restarted.

Existing saves without a timed session record still reopen on the entry sheet. Standalone championships and Quick Careers continue to bank the spent rubber and changed track conditions when leaving an unfinished timed session.
