# Wren DF-89 · Wren School Motor Club

**Approved visual reference** for the second optional pit crew, the Japanese school motor club. Use this portrait for future character art and models alongside the [catgirl crew](catgirl-pit-crew.md).

![The four Wren School Motor Club members with their pit equipment in the garage](schoolgirl-pit-crew.png)

Keep the expressive anime faces and natural proportions. The club uniform pairs white blouses and striped navy sailor collars with red neckerchiefs, navy pleated skirts and mechanic’s gloves. A gold wing crest sits above the WREN lettering on each breast pocket.

| Left to right | Distinguishing features |
| --- | --- |
| Wheel gunner | Black bob, crossed gold hairpins, amber eyes and a silver pneumatic wheel gun |
| Crew chief | Chestnut ponytail, navy radio headset and red BRAKES ON board |
| Tyre carrier | Dark twin braids, round glasses and a gold-rimmed racing slick |
| Jack operator | Short copper hair, white headband, freckles and a T-handled jack |

## Preview the 3D crew

In the garage, press **F10** to open Graphics. Under **Pit Crew**, click **Schoolgirls** or press **6**. The game saves the choice automatically. Press **Esc** to return. Choose **4** for Standard, **5** for Catgirls or **7** for Maids.

The crew follows your team in every season from 1967 to 1999, including custom careers and the classic overhead view. The four models cover 15 positions in the 1989 3D pit box and six in the other years. The pleated skirts split into two overlapping panels over navy work leggings so the gunners can kneel. Each panel moves with its leg, and the hair and accessories turn with the head. The studio tyre has a gold rim from the portrait. Race wheels retain their team finishes.

The sailor collars, cuffs, waistbands and pleated skirts match the car’s paint. The white blouses, striped trim and red neckerchiefs stay consistent across teams. The DF-89 retains the reference navy and gold.

### Model and replay exports

With the project’s Python environment active, run the following commands from the project root. The files go to `output/Adelaide 1995/1989/Schoolgirls`.

| Command | Output |
| --- | --- |
| `python tools/preview_schoolgirl_crew.py` | Posed four-person GLB and studio PNG |
| `python tools/crew_turntable.py --schoolgirls` | 20-second rotating views and portraits |
| `python tools/animate_pit_crew.py --schoolgirls` | Animated 15-second pit stop GLB |
| `python tools/film_pit_crew.py --schoolgirls --detail` | 28-second half-speed replay from the game renderer |
