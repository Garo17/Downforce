# GP1 driver training

Every GP1 AI driver starts with the same small neural network for steering, throttle and braking. The network learns from the conventional driver's demonstrations on Goldstone and Mizuki. Road geometry, projected traffic overlap and the current car state supply the observations. The strategy and pit systems handle race decisions separately.

## Before the first session

The background worker runs the standard shakedown to estimate lap pace. It then compares three bounded adjustments to the shared network's inputs in six sections of the circuit. Each adjustment drives the same rolling start in clear air and while pursuing a slower rival. These short runs use the standard GP1 pack and car physics. Scoring rewards forward progress and clean passes and charges for contacts, time off the road and recoveries.

Practice adopts an adjustment only when it beats the shared policy on that section and traffic condition by a minimum margin. It stores the resulting twelve choices and signals that the circuit is ready. A bounded in-memory cache reuses results for the same route, direction, start and surface layers. Editing those inputs forces new practice.

## Competitive experience

Each driver updates their own estimate of how well the three adjustments work in clear air and in traffic. The circuit's suggested adjustment supplies a starting preference. The driver periodically tries a less-used adjustment and uses the observed result to refine future choices. Rewards accumulate over two seconds of competitive driving. Each driver learns a personal set of weights against the 32 values in the shared network's last hidden layer. These weights estimate the return from each adjustment in clear air and traffic. They can change a close choice. An overtaking attempt also depends on space and the network's pedal response to following versus passing.

The driver's estimates and unfinished two-second intervals carry across sessions. A checkpoint stores the current adjustment, observed features, progress, passes and penalties. Moving from qualifying to the race clears contact with the previous group of cars. The learning record follows a person across car numbers, teams and promotion from the junior series.

## Compare on a held-out circuit

Run `python -B tools/benchmark_driver_learning.py`. The default circuit is Sandwort, which supplied no demonstrations for the shared network. The benchmark runs the conventional reference, the shared imitation policy and the race-prepared policy on the same course and car. It reports training time, clean laps, contacts, recoveries and the result of a separate wall-recovery challenge. Use `--track <path>` with another circuit.

The Sandwort check recorded three clean laps per policy with zero contacts or recoveries during those laps. The best lap was 65.037 s for the conventional driver, 65.032 s for the imitation policy and 64.263 s for the race-prepared policy. The latter recovered in 14.800 s during the wall challenge. Training took between 1.4 and 2.7 seconds on the test computer, depending on concurrent work.

## Train a local policy on your circuit

From the source distribution, run the player trainer in a separate terminal while you play or leave the game closed. Give it a routed circuit PNG or Track Designer JSON. The trainer takes conventional-driver demonstrations on that layout, including any surface layers it loads, and adds them to the shared training examples. It reports the demonstration laps and fitting progress.

```console
python -B tools/driver_training.py train circuits/Sandwort.png --device auto --output sandwort.npz
python -B tools/driver_training.py play sandwort.npz --circuit circuits/Sandwort.png
```

CPU training is the default. Choose `--device auto` or `--device cuda` to use an NVIDIA CUDA GPU with a compatible CuPy installation in the trainer's Python environment. The trainer keeps the batches and optimizer on the GPU during network fitting. It restarts fitting from the same seed on the CPU if CUDA is unavailable or fails. Demonstration laps, races and in-game practice use the CPU. Use `--start X Y` to choose a start near the given coordinates in metres, and `--reverse` to train in the opposite direction. Set the same start and direction in GP1's circuit editor to drive that layout.

In the Sandwort benchmark, network fitting took 6.89 seconds with NumPy and 4.66 seconds in an already initialized CUDA process on an RTX 5060 Ti. In a fresh process with cached kernels, CUDA initialization took 9.19 seconds and the first fit took 6.55 seconds. An empty kernel cache brought setup and fitting to 26.64 seconds. These times exclude demonstration laps. The CUDA-trained driver completed three clean Sandwort laps with no contact or recovery.

Launch with `play` each time you want to use the trained driver. Its weights get a dedicated save folder under `trained-drivers` in the normal DOWNFORCE data directory. The command prints the path. Keep the policy file to resume this profile and place any `gp1.json`, `circuits` or `portraits` mods you want to use in the printed folder. Training a different policy creates its own profile. Start GP1 normally to open your usual campaign.

## Reproduce the shared policy

Run `python -B tools/train_rival.py --output <path>.npz` to reproduce the shared imitation network with NumPy on the CPU. This command supports the same optional CUDA fitting backend.
