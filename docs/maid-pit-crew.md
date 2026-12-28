# Wren DF-89 · Maid Service

This is the approved portrait for the anime maid pit crew. Use it as the reference for future modelling and artwork.

![Four Wren pit mechanics in navy dresses, white aprons and ruffled headbands](maid-pit-crew.png)

Keep the adult proportions, expressive faces and distinct silhouettes. Each mechanic wears a ruffled headband, puff sleeves, a wing pin on a bow, white apron, dark tights, work gloves and buckled shoes. The dresses use the team's paint with gold piping. Wren's DF-89 crew wear navy and gold.

| Left to right | Distinguishing features |
| --- | --- |
| Wheel gunner | Dark bob, twin gold hairpins, amber eyes and a pneumatic wheel gun |
| Crew chief | Blonde bun, blue eyes, radio headset and a red BRAKES ON board |
| Tyre carrier | Lilac braid, round glasses, gold-rimmed slick and a wheel nut on a silver tray |
| Jack operator | Copper ponytail, green eyes, freckles and a long-handled trolley jack |

## Preview the 3D crew

In the garage, press **F10** to open Graphics. Under **Pit Crew**, click **Maids** or press **7**. The game saves the choice automatically. Press **Esc** to return.

The maids serve both of your cars in every season from 1967 to 1999, including custom careers. Their dresses, sleeves and gloves follow the team paint, with white aprons and gold trim. The DF-89 retains its navy and gold livery. The choice applies to the 3D pit stop, classic overhead view and Sound Lab pit preview.

The models use the same hand, foot and tool positions as the other petite crews. The skirt and apron move together on an extra joint, following the knees as each mechanic steps or crouches. The carrier presents the centre nut on a folded napkin in the studio. During a stop, she uses both hands on the tyre.

With the project environment active, run these commands from the project root. The exports go to `output/Adelaide 1995/1989/Maids`.

| Command | Output |
| --- | --- |
| `python tools/preview_maid_crew.py` | Four posed models in a GLB and a studio PNG |
| `python tools/crew_turntable.py --maids` | 20-second MP4 with full rotations and portraits |
| `python tools/animate_pit_crew.py --maids` | Animated GLB of the 15-person slick-to-wet stop |
| `python tools/film_pit_crew.py --maids --detail --sample` | Close-up stills from the game renderer |

Omit `--sample` from the last command to film the close-ups. Omit both `--detail` and `--sample` for a real-time replay.
