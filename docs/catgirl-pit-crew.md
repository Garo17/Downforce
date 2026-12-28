# Wren DF-89 · Optional catgirl pit crew

**Approved visual reference** for the optional crew. Use this portrait for future character art and models. It supersedes the earlier sketches.

![Four catgirl mechanics in white, navy and gold Wren kit in the pit garage](catgirl-pit-crew.png)

Keep the adult proportions, expressive anime faces, soft ears and matching tails. The crew wear Wren's 1989 uniform with navy shoulder panels, gold sleeve trim, work gloves and utility belts.

| Left to right | Distinguishing features |
| --- | --- |
| Wheel gunner | Indigo bob, two gold hairpins, amber eyes and a pneumatic wheel gun |
| Crew chief | Pink ponytail, teal eyes, radio headset and red BRAKES ON board |
| Tyre carrier | Silver side ponytail, violet eyes and a relaxed smile |
| Jack operator | Copper braid, green eyes, freckles and a striped ginger tail |

## Preview the 3D crew

In the garage, press **F10** to open Graphics. Under **Pit Crew**, click **Catgirls** or press **5**. The game saves the choice automatically. Press **Esc** to return. Choose **4** for Standard, **6** for Schoolgirls or **7** for Maids.

The crew follows your team in every season from 1967 to 1999, including custom careers and the classic overhead view. The four models cover 15 positions in the 1989 3D pit box and six in the other years.

The shoulder panels, trousers, gloves and shoes match the car’s paint. The white shirt and gold trim stay consistent across teams. The DF-89 retains the reference navy and gold.

The catgirls share the School Motor Club's petite frame, with workwear fitted to the narrower shoulders and shorter limbs. Hair and ears follow the head, and each tail curls from the back of the belt. The tools and tyres stay full size.

### Model and replay exports

Run these commands with the project's Python environment active. The files go to `output/Adelaide 1995/1989/Catgirls`.

| Command | Output |
| --- | --- |
| `python tools/preview_catgirl_crew.py` | Posed four-person GLB and studio PNG |
| `python tools/crew_turntable.py --catgirls` | 20-second turntable with a portrait of each mechanic |
| `python tools/animate_pit_crew.py --catgirls` | Animated 15-second pit stop GLB |
| `python tools/film_pit_crew.py --catgirls --detail` | Half-speed close-ups from the game renderer |
