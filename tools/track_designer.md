# Track Designer

Run the designer from the DOWNFORCE project root with the game's Python environment. For a hand-painted route, see [Paint a circuit](../README.md#paint-a-circuit).

```sh
python -m downforce.track_design circuits/Sussy_Circuit_II.json
python -m downforce.track_design circuits/Sussy_Circuit_II.json --svg preview.svg --geometry preview.geometry.json
```

The first command checks corner geometry, road-edge overlap and room for bridge ramps. Read the JSON report for the offending legs or coordinates. A valid layout returns exit code 0. A layout or file error returns 1.

The second command also writes a map and a sampled 3D centreline. Use distinct paths in existing folders. Keep the geometry export outside `circuits/` because the game treats every JSON there as an editable layout. To change the course, edit the original JSON and run the validator again.

## Layout format

```json
{
  "name": "Test Circuit",
  "width_m": 12,
  "radius_m": 35,
  "corners": [
    {"x": 0, "y": 0},
    {"x": 240, "y": 0, "radius_m": 50},
    {"x": 240, "y": 160},
    {"x": 0, "y": 160}
  ],
  "start_leg": 0
}
```

- List 3–64 corners in driving order, in metres. Positive X points right and positive Y points up. The route closes automatically. Leg 0 runs from corner 0 to corner 1.
- Choose one road width from 2 to 40 m. A corner can override the default radius. Each radius must be at least 0.01 m greater than half the road width. If a straight disappears, reduce the adjoining radii or move its corners apart.
- The optional `start_leg` puts the timing line at the midpoint of that straight. Keep it off both legs of a bridge crossing and leave room behind the line for six grid slots. Without a start leg, the designer uses the longest straight away from bridges.
- On a layout without bridges, add `"wall_gap_m": 2.5` to put collision walls 2.5 m from each road edge. The gap can range from 0 to 30 m. Each wall occupies a further 1.5 m. Leave enough space for both walls between adjacent roads and make each corner radius larger than half the road width plus the gap and wall thickness. Omit the field for open runoff.
- Declare crossings with `"bridges": [{"over": 0, "under": 19}]`, substituting the leg numbers in your layout. Both legs must cross on straight sections. A bridge can override the defaults of 5 m underside clearance, 0.7 m deck thickness, and 8% maximum grade with `clearance_m`, `deck_depth_m`, and `max_grade` respectively. Express grade as a fraction.

## Test the layout in the game

Save the example as `Test_Circuit.json` and run `python run.py Test_Circuit.json`. You can also press **I** in the garage or drag the file onto it. Check the start, press **D** if you want to reverse the route, then **Enter** to accept and **Space** for a solo lap. To keep the circuit in the guide, put the layout in `circuits/`. The file name supplies its label.

The game also checks the size of the map at two pixels per metre. The bounding rectangle, including the road and surrounding margin, must fit within 8,192 pixels per side and 16 million pixels in total. If a design passes validation but the game reports that its footprint is too large, bring the outermost corners closer together.

For working examples, compare the [overpass at Sussy Circuit II](../circuits/Sussy_Circuit_II.json) with the [street walls at Adelaide](../circuits/Adelaide_1995.json). The [Adelaide guide](../circuits/Adelaide_1995.md) explains the extra road and terrain data used for the built-in venue.
