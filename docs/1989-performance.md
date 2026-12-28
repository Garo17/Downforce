# 1989 Adelaide performance

These figures describe the 13 constructor pairs in the [26-car DF-89 exhibition](../README.md#the-26-car-grid). To watch them, run `python run.py --adelaide-grid`. The [1995 circuit guide](../circuits/Adelaide_1995.md) covers the layout. A 1989 season started from the garage's [Turbo Era](../README.md#race-the-turbo-era) uses the six-car GP1 field and its own engine rules.

## Race trim

The [performance model](../downforce/performance_1989.py) moves each constructor halfway toward the 13-team average for power, car mass and wheelbase. It adds 75 kg for the driver and fuel. The 82 PS power gap becomes 41 PS. Both teammates get the same equipment in every grid slot.

These are simulated results on the dry 1995 Adelaide layout. The same regular AI driver ran a standing lap and one timed flying lap in each chassis, first at full spread and then at the default 50%. All 26 runs were clean. The gap between the fastest and slowest flying laps fell from **1.820 s to 0.919 s**. Traffic and driver style can change the order in a race.

| Chassis | Race power (PS) | Race mass (kg) | Peak (km/h) | Full spread lap (s) | 50% lap (s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Williams FW13 | 647 | 575.4 | 284.1 | 88.000 | 88.333 |
| Ferrari 640 | 642 | 577.9 | 284.2 | 87.733 | 88.181 |
| Benetton B189 | 629 | 575.4 | 281.8 | 88.466 | 88.571 |
| Lotus 101 | 621 | 575.4 | 280.2 | 89.001 | 88.868 |
| Brabham BT58 | 621 | 575.4 | 280.4 | 88.800 | 88.767 |
| Onyx ORE-1 | 614 | 575.4 | 279.2 | 89.200 | 88.966 |
| Arrows A11 | 614 | 575.4 | 279.1 | 89.243 | 89.000 |
| March CG891 | 621 | 575.4 | 280.2 | 88.870 | 88.798 |
| Minardi M189 | 614 | 575.4 | 279.7 | 89.133 | 88.900 |
| Ligier JS33 | 614 | 577.9 | 278.8 | 89.448 | 89.100 |
| Dallara BMS189 | 614 | 575.4 | 279.3 | 89.233 | 88.990 |
| Larrousse Lola LC89 | 616 | 575.4 | 279.4 | 89.168 | 88.934 |
| McLaren MP4/5 | 655 | 575.4 | 285.6 | 87.628 | 88.190 |

The peak speeds above come from the 50% runs. To compare the two trims, construct [`Car1989(*track.spawn, number=number, spread=1.0)`](../downforce/adelaide_1989.py) and repeat with `spread=0.5`, using a fresh `Driver1989` for each run. The [grid benchmark](../README.md#train-and-benchmark-the-adelaide-drivers) measures racing in traffic. Its classification includes overtaking and driver differences, so use the solo laps above to compare chassis.

### What changes on track

- Wheelbase and mass affect how quickly the car rotates. All cars retain the common DF-89 wheel positions, collision geometry, tyre compound and brake hardware.
- Exact aerodynamic coefficients are unavailable. The model uses the team's Adelaide grid time as a rough guide, allowing 0.010 s per PS for the power difference already modelled. Each remaining second of advantage adds 3% to the wing loads and subtracts 0.006 from the drag coefficient in the simulation, before halving the differences. The front-to-rear balance stays constant.
- The final drive varies with the cube root of the power-to-drag ratio. The cars share a normalized torque curve. Delivered wheel torque varies with power and gearing. The Ferrari retains seven gears and an estimated 80 ms shift cut, halfway between the 105 ms manual cut and a modelled 55 ms paddle shift. Gear counts and engine voices stay intact.

## Period references

These are the inputs before balancing. Both cars in each pair share a specification. The numbers identify cars in DOWNFORCE. The last column gives each constructor’s fastest time on the [official 1989 Australian Grand Prix starting grid](https://www.formula1.com/en/results/1989/races/558/australia/starting-grid). Those times also reflect the drivers, tyres and qualifying setups.

| Cars | Chassis | Engine | Power (PS) | Car (kg) | Wheelbase (mm) | Gears | Adelaide (s) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| 07–08 | [Williams FW13](https://www.ultimatecarpage.com/spec/6278/Williams-FW13-Renault.html) | Renault V10 | 669 | 500 | 2920 | 6 | 77.791 |
| 09–10 | [Ferrari 640](https://www.ultimatecarpage.com/spec/174/Ferrari-640-F1.html) | Ferrari V12 | 659 | 505 | 2830 | 7 | 78.313 |
| 11–12 | [Benetton B189](https://www.flyinglap.com.br/benetton-b189/) | Ford HB V8 | 634 | 500 | 2851 | 6 | 77.762 |
| 13–14 | [Lotus 101](https://www.flyinglap.com.br/lotus-101/) | Judd CV V8 | 618 | 500 | 2895 | 6 | 79.392 |
| 15–16 | [Brabham BT58](https://en.wikipedia.org/wiki/Brabham_BT58) | Judd EV V8 | 618 | 500 | 2794 | 6 | 78.750 |
| 17–18 | [Onyx ORE-1](https://www.flyinglap.com.br/onyx-ore-1/) | Ford DFR V8 | 603 | 500 | 2819 | 6 | 79.309 |
| 19–20 | [Arrows A11](https://www.flyinglap.com.br/arrows-a11/) | Ford DFR V8 | 603 | 500 | 2845 | 6 | 79.599 |
| 21–22 | [March CG891](https://www.ultimatecarpage.com/spec/7680/March-CG891-Judd.html) | Judd EV V8 | 618 | 500 | 2794 | 6 | 79.269 |
| 23–24 | [Minardi M189](https://www.flyinglap.com.br/minardi-m189/) | Ford DFR V8 | 603 | 500 | 2927 | 6 | 77.623 |
| 25–26 | [Ligier JS33](https://lapledger.org/cars/ligier-js33) | Ford DFR V8 | 603 | 505 | 2850 | 6 | 80.073 |
| 27–28 | [Dallara BMS189](https://www.flyinglap.com.br/dallara-f189/) | Ford DFR V8 | 603 | 500 | 2921 | 6 | 78.828 |
| 29–30 | [Larrousse Lola LC89](https://www.flyinglap.com.br/lola-lc89/) | Lamborghini V12 | 608 | 500 | 2850 | 6 | 79.568 |
| 31–32 | [McLaren MP4/5](https://www.ultimatecarpage.com/spec/344/McLaren-MP4-5-Honda.html) | Honda V10 | 685 | 500 | 2895 | 6 | 76.665 |

## How to read the figures

Power is in metric horsepower, rounded to the nearest PS after converting published bhp figures. Car mass excludes the game’s driver and fuel allowance. Where weights are unclear, the baseline is the [FIA’s 500 kg minimum](https://historicdb.fia.com/sites/default/files/regulations/1728483267/formula_one_techical_regulations_1989.pdf#page=8).

- [Honda](https://global.honda/jp/F1/machine/1989_McLarenHondaMP45/) gives 685 PS at 13,000 rpm and 500 kg for the McLaren. The Williams uses the [late-season Renault estimate](https://www.ultimatecarpage.com/car/6278/Williams-FW13-Renault.html) of 660 bhp.
- Ferrari’s seven-speed semi-automatic is documented. The model uses a [late-season estimate of 650 bhp](https://www.salracing.com/story/2017/11/gerhard-bergers-ferrari-640-f1-89-is-for-sale) and a [505 kg weight](https://www.f1technical.net/f1db/cars/638/ferrari-f1-89). The [published 600 bhp rating](https://www.ultimatecarpage.com/car/174/Ferrari-640-F1.html) illustrates the variation between sources.
- Cosworth kept the HB’s output private. The Benetton uses the [625 hp estimate for the 1989 HB2](https://www.grandprixengines.co.uk/3rd_Naturally-Aspirated_Era_%283NA%29_Part_1.pdf#page=17). The five DFR teams share a 595 bhp estimate. Brabham uses March’s 610 bhp figure for the same Judd EV engine.
- The Lola uses approximately 600 bhp. [Ultimatecarpage](https://www.ultimatecarpage.com/spec/699/Lola-LC89-Lamborghini.html) lists 599 bhp and Flying Lap lists 600 bhp or more.
