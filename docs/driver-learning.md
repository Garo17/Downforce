# GP1 driver training

> Train a GP1 policy with [DOWNFORCE-Pilot](native.md#compare-new-specialists) and run its Sandwort benchmark. Use [the Adelaide guide](native.md#try-the-in-game-field) for the separate 26-driver field. This page records the original learning design.

Every GP1 AI driver starts with the same small neural network for steering, throttle and braking. The network learns from the conventional driver's demonstrations on Goldstone and Mizuki. Road geometry, projected traffic overlap and the current car state supply the observations. The strategy and pit systems handle race decisions separately.

## Before the first session

The background worker runs the standard shakedown to estimate lap pace. It then compares three bounded adjustments to the shared network's inputs in six sections of the circuit. Each adjustment drives the same rolling start in clear air and while pursuing a slower rival. These short runs use the standard GP1 pack and car physics. Scoring rewards forward progress and clean passes and charges for contacts, time off the road and recoveries.

Practice adopts an adjustment only when it beats the shared policy on that section and traffic condition by a minimum margin. It stores the resulting twelve choices and signals that the circuit is ready. A bounded in-memory cache reuses results for the same route, direction, start and surface layers. Editing those inputs forces new practice.

## Competitive experience

Each driver updates their own estimate of how well the three adjustments work in clear air and in traffic. The circuit's suggested adjustment supplies a starting preference. The driver periodically tries a less-used adjustment and uses the observed result to refine future choices. Rewards accumulate over two seconds of competitive driving. Each driver learns a personal set of weights against the 32 values in the shared network's last hidden layer. These weights estimate the return from each adjustment in clear air and traffic. They can change a close choice. An overtaking attempt also depends on space and the network's pedal response to following versus passing.

The driver's estimates and unfinished two-second intervals carry across sessions. A checkpoint stores the current adjustment, observed features, progress, passes and penalties. Moving from qualifying to the race clears contact with the previous group of cars. The learning record follows a person across car numbers, teams and promotion from the junior series.

## Compare on a held-out circuit

In the Windows folder, run `.\DOWNFORCE-Pilot.exe benchmark` to compare a conventional driver with the shared policy before and after practice at Sandwort. To assess a policy on an unfamiliar track, select one outside its training set.

## Train a local policy

Choose a new file for the weights. In PowerShell, from the published Windows folder, run the commands below.

```powershell
$policy = Join-Path $env:TEMP ('downforce-' + [guid]::NewGuid().ToString() + '.npz')
.\DOWNFORCE-Pilot.exe train --output $policy --circuits .\circuits --device auto
.\DOWNFORCE-Pilot.exe verify $policy .\circuits\Goldstone.png --cars 6 --laps 1
.\DOWNFORCE-Pilot.exe benchmark --policy $policy --laps 3
.\DOWNFORCE-GL.exe --driver-policy $policy
```

Training on the full calendar includes Sandwort. Use the benchmark to check changes in pace, contacts and recoveries. See the [native training guide](native.md#compare-new-specialists) for the separate Adelaide controllers.
