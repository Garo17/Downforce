# Adelaide Street Circuit · 1995

The [layout](Adelaide_1995.json) follows the clockwise **3.780 km, 16-turn Grand Prix course**. Adelaide hosted the Australian Grand Prix from 1985 to 1995. The old route continued past Bartels Road to Rundle Road, giving the cars the full run down Brabham Straight. [RacingCircuits documents the different layouts](https://www.racingcircuits.info/australasia/australia/adelaide.html).

## Driving a lap

| Turns | What to look for |
| --- | --- |
| 1–3 | Leave the pits on your right. Follow the yellow hatching to the left-right Senna chicane, then turn left onto Wakefield Road. |
| 4–6 | Wakefield climbs about 5.2 m on the run into the first right. Leave room for the left and right through the narrow East Terrace streets. |
| 7–9 | Carry speed through Banana Bend. Look for the Fruit and Produce Exchange and the Stag Hotel balcony on the left before turning right onto Rundle Road. |
| 10–11 | Pass the Kent Town silos on the outside of Brewery Bend. Avoid the high kerbs, let the car run down Brabham Straight and use the 150, 100 and 50 m boards to judge the braking point for Britannia. |
| 12–16 | Turn left twice to return to Victoria Park, take the two faster kinks, then brake for the final right hairpin in front of the open stands. |

In 3D the black numbers on white plates count down the metres to turn-in. At the end of the pit straight, look on both sides for 100 and 50 m. The other boards are on the outside of the road. Wakefield Road and Brabham Straight also have 150 m boards.

[David Brabham's lap guide](https://au.motorsport.com/alms/news/a-lap-of-adelaide-with-david-brabham/1853786/) describes the same long course when it returned in 2000.

## Choosing an event

Select Adelaide 1995 in the circuit guide and return to the garage. Press **Space** to drive, **3** or **4** to manage six cars in dry weather or rain, or **Enter** to set up a race weekend.

In the full project, **8** opens the [26-car DF-89 exhibition](../README.md#the-26-car-grid). The [1989 cars](../docs/1989-performance.md) race on this same 1995 layout. The [spectator runs](../README.md#adelaide-race-modes) use the original clockwise route and timing line. A renamed copy of the layout opens as an ordinary Track Designer circuit without the built-in street profiles and scenery.

## Taking the pit lane

In solo driving, keep right as you leave the final hairpin. Follow the yellow line to the right of the black and yellow wall end. The fast lane is beside the low blue wall. The working boxes are further right, next to the garages. Cross the timing stripe and blend left after the wall ends, before the Senna chicane. A lap through the pits still has to pass every checkpoint. Solo runs have no tyre or fuel service.

In 3D, watch the strip between the white line and the garage doors. Mechanics wheel out pairs of spare slicks for inspection. Once the engineer has checked the tyres and made notes, the mechanic lifts them off one at a time and stacks them outside the garage. Sometimes a mechanic walks back with a red dial gauge to check the pressure of the top tyre. Watch for a second reading before the gauge goes back on the trolley. The empty trolley comes back later to collect the tyres. Other engineers walk the service aisle behind the garages.

In a six-car Grand Prix, call the stop **before the final hairpin**. On the original clockwise grid the driver commits on corner exit, about 294 m before the line. The car follows a guided path to its team's box, queues if its teammate is ahead, receives the usual service and checks traffic on the way out. You can watch the approach and departure with the race cameras. During service the pit crew view takes over. A reversed or relocated grid keeps the game's virtual pit scheduling at the new timing line.

The [1995 pit-entry incident](https://www.adelaidemotorsportfestival.com.au/post/ten-most-memorable-moments-of-the-adelaide-grand-prix) illustrates why the approach matters. The fork, divider, box positions and guided speeds are estimates tailored to the game's three teams.

## Building the route

The street directions and intersections were estimated with the [1985–95 geographic reference](https://git.novox.be/jschoubben/f1-circuits/raw/branch/master/circuits/australia/adelaide/adelaide-street-circuit/1985-1995.geo.json) and checked against [Will Pittenger's 2010 long-course map](https://commons.wikimedia.org/wiki/File:Adelaide_(long_route).svg). Turns 7 and 8 sit toward the northern end of East Terrace, in the position used before the [2016 street realignment](https://www.abc.net.au/news/2016-08-28/re-aligned-east-terrace-road-opens-in-adelaide/7792388).

Coordinates are metres east and north of a point near the timing line. The first 16 points are tangent intersections for turns 1–16. The final point splits the straight to position the grid without adding a turn. The standalone designer uses a nominal 12 m width and 2.5 m shoulders. In the built-in circuit, the [road profiles](../downforce/adelaide.py) vary the sealed width from 11.4 m through the chicane to 14.4 m approaching Britannia. East Terrace narrows between junctions. The two wall offsets vary independently, with the deepest escape area outside the final hairpin. The road edges, grip, timing gates, kerb strikes and rendered walls share these profiles.

The public streets have a rounded drainage crown, flatter at the intersections. The added fall varies from 3 to 17 mm per metre, superimposed on the survey's existing side slope. The same profile influences how water clears in the rain. Gutters, drain grates, faded street lines and patched joints mark the transitions. The widths, crown, corner radii, wall offsets, kerbs and joints are reconstruction estimates. No complete 1995 engineering survey was available.

In 3D, look for sealed cracks and iron covers on East Terrace, lock-up marks approaching Britannia and loose rubber outside the bends. The [road texture](../downforce/adelaide_paving.py) also carries the grid boxes and launch marks. These details are illustrative and leave grip, bumps and drainage unchanged. Cars add fresh tyre marks during the session.

The lap drops from about 48.3 m at the grid to 38.0 m along Rundle Road and climbs back to 51.4 m near Britannia. The [height grid](Adelaide_1995.csv) estimates the historic road from modern LiDAR. Sampling along the street keeps the nearby creek from pulling Rundle Road downhill. Resurfacing, changes in street alignment, drainage and the precise crossfall in 1995 remain uncertain.

## Looking towards the Adelaide Hills

On Rundle Road the view opens east across the parklands. Mount Lofty comes into view on the right. Through Brewery Bend it moves left across the windscreen. Halfway down Brabham Straight the summit sits about 7° left of the car's heading and 3.7° above level. Look for the three television masts on the ridge just to its right. The pit straight faces northwest, with the hills behind the driver.

The [regional terrain](Adelaide_1995.hills.npz) uses the same world coordinates and vertical scale as the road. The camera projects the actual geometry in the cockpit, mirrors, chase and trackside views. Trees, stands, buildings and bridges can hide parts of the ridge. The masts use approximate heights and [ACMA transmission sites](https://www.acma.gov.au/sites/default/files/2025-10/8%20Television%20in%20Channel%20Order.pdf). Their 1995 profiles, vegetation, colours and atmospheric haze are illustrative.

## Looking towards the city

On the run west along Wakefield Road, look straight ahead for the vertical ribs of Wakefield House. The turn off Flinders Street, about 950 m into the lap, gives a wider view of the central business district. The rose granite tower at 91 King William Street rises behind 30 Pirie Street and the dark Grenfell Centre, known locally as the Black Stump. From the grid the tallest building is about 2 km away at a bearing of 285.5° from true north.

The [city models](../downforce/adelaide_city.py) use the following [tower inventory](https://en.wikipedia.org/wiki/List_of_tallest_buildings_in_Adelaide#Tallest_buildings) for November 1995. Architectural heights exclude aerials. The buildings are identified by period name or street address. Later towers such as Frome Central and Realm are absent.

| Landmark | Year | Height above street |
| --- | ---: | ---: |
| [91 King William Street](https://www.skyscrapercenter.com/building/westpac-house/10163) | 1988 | 131.6 m |
| [30 Pirie Street](https://announcements.asx.com.au/asxpdf/20170808/pdf/43l7gnlrzjn605.pdf#page=3) | 1987 | 104 m |
| [Grenfell Centre](https://en.wikipedia.org/wiki/Grenfell_Centre) | 1975 | 103 m plus a 10 m aerial |
| Hyatt Regency, North Terrace | 1989 | 91 m |
| [Australis House](https://www.skyscrapercenter.com/building/australis-house/13666) | 1991 | 91 m |
| [AMP Building, 1 King William Street](https://architectsofsa.omeka.net/items/show/3464) | 1968 | 75 m |
| 33 King William Street | 1971 | 75 m |
| Wakefield House | 1980 | 75 m |
| Myer Centre, North Terrace | 1991 | 75 m |

The smaller landmarks include [Adelaide Town Hall](https://sahistoryhub.history.sa.gov.au/places/adelaide-town-hall/), the [GPO](https://sahistoryhub.history.sa.gov.au/places/adelaide-general-post-office/), the [Royal Adelaide Hospital on North Terrace](https://data.environment.sa.gov.au/Content/heritage-surveys/2-Royal-Adelaide-Hospital-Assessment-pt-2-FINAL-2014.pdf#page=111) and the former Queen Victoria Hospital at Rose Park. The [Grand Prix Office archive](https://archival.collections.slsa.sa.gov.au/brg/BRG269_12_GrandPrixOffice_speciallist.pdf#page=34) records photographs taken from that hospital's roof. The model omits the penthouses added during the later apartment conversion. [St Francis Xavier's Cathedral](https://ausmed.arts.uwa.edu.au/items/show/662) has an unfinished tower.

Plan positions and approximate dimensions adapted from © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/), including outlines of the old hospital site. The buildings use ground levels sampled from the Geoscience Australia LiDAR dataset credited below. Surviving footprints help locate the towers. Their facades, plant rooms, lower buildings and the exact state of works in November 1995 are estimates. The smaller East End blocks illustrate the scale of the streetscape.

The city and hills use the actual perspective of each camera. The hills draw first, then the city and the circuit share a depth buffer so the terrain meets the building walls even in a steep overhead shot. The driving, rear, chase and trackside views keep all the circuit scenery loaded with no far clipping plane. Atmospheric haze increases in wet weather.

## From above

Follow the creek through [Rymill Park](../downforce/adelaide_surrounds.py) to the lake. The water turns turquoise in the shallows around the island. Two footbridges lead to a circular flower garden. On the eastern shore, the [boat-hire kiosk](../downforce/adelaide_lakeside.py) faces a timber jetty with four rowing boats. Bartels Road crosses the infield between the lake and the cricket oval.

Look behind the Jones and Brabham stands for striped refreshment booths along the gravel paths. Beyond the Kent Town silos, the sawtooth roofs and loading yards of the [workshops](../downforce/adelaide_suburbs.py) give way to verandahs and small gardens towards Rose Park. On the city side of the circuit, look for the long roof windows of the East End warehouses below the office towers.

At Victoria Park, the [service lane](../downforce/adelaide_paddock.py) behind the garages leads past team marquees and television trucks. Across the track, the paths behind the grandstands lead to the [spectator stalls, wheel and car park](../downforce/adelaide_villages.py). The smaller streets, planting, park facilities and race-day layout are illustrative. The painted overhead view and 3D scene use the same ground plan.

In the 3D views, the grandstands are quieter in the morning and busiest around the afternoon race. Watch the [aisle seats](../downforce/spectator_attendance.py) beside the stairs. Fans arrive from behind the stands, climb to their rows and sit down. Some take a break and come back to the same seat. More leave for the day as the afternoon wears on.

Watch the paths in front of the grandstands and the striped booths behind Jones and Brabham. [Spectators](../downforce/pedestrians.py) stop beside sellers in red aprons, pay with a banknote and take a cup from the seller’s hand. Follow a customer to see them pause for a sip and drop the cup into a green bin. Sellers restock their trays at the red coolers.

## Trackside details

The [seating plan](../downforce/adelaide_grandstands.py) divides the spectator areas on the [1995 programme map](https://i.ebayimg.com/images/g/zOYAAOSwPmRk0GrA/s-l1200.jpg) into 61 trackside sections. The classic map, 3D scene and crowd audio share their positions. Section boundaries, seat counts, hospitality tents and dimensions are reconstruction estimates.

The 23 [corporate stands](../downforce/adelaide_hospitality.py) have paired canvas peaks over each seating block. At Victoria Park, two levels of seating overlook the pit lane from above the garages. Across the service lane, the team marquees have open counters and standing tables. The trim colours, VIP plaques and interior furnishings are period-inspired details.

The programme marks the pit pavilions as corporate facilities. The [corporate boxes](../downforce/adelaide_boxes.py) occupy the upper floor of the six garage buildings beside the podium. Each green gable shelters a lounge opening onto the viewing deck. The three rooms per building, letter codes, timber fittings and CRT timing screens are reconstruction choices. The [nursery supplier’s account](https://www.westtorrens.sa.gov.au/files/sharedassets/public/v/2/objective-digitalpublications/external-website/publications/2023-preserving-memories-lee-prettejohn-oral-history.pdf#page=20) describes supplying greenery and flowers for the boxes.

Look left from the grid for the shallow roof and gold and green seating in this [1995 photograph of the pit straight](https://commons.wikimedia.org/wiki/File:1995_Australian_Grand_Prix_1.jpg). The hospitality stands have peaked canvas awnings and pink petunias, as recalled in the [nursery supplier’s oral history](https://www.westtorrens.sa.gov.au/files/sharedassets/public/v/2/objective-digitalpublications/external-website/publications/2023-preserving-memories-lee-prettejohn-oral-history.pdf#page=20). Beyond the Stag Hotel, the Jones Straight seats lead to the Malthouse stands at Brewery Bend. Brabham Straight starts with low open bleachers and ends with taller banks on the approach to the roundabout.

The footbridges follow the programme map. The yellow merge markings follow the [race start photograph](https://autosportworld.info/en/f1/seasons/1995/australia/). [Mika Häkkinen's account](https://www.mclaren.com/racing/heritage/formula-1/drivers/mika-hakkinen/mikas-australian-highs-and-lows/) informed the kerbs and tyre stacks at Brewery Bend. [EDS sponsored the 1995 race](https://www.afr.com/politics/eds-takes-pole-for-sponsorship-19941006-k64ml). The reconstruction notes below identify what the photographs establish.

The 3D start gantry uses the [red-to-green sequence preceding the 1996 change](https://au.motorsport.com/f1/news/formula-one-faq-modified-96-10-15-part-2-2/1676087/). A marshal waves the chequered flag on the final approach in a race, a nod to [Adelaide's famous finishes](https://artsandculture.google.com/asset/adelaide-grand-prix-chequered-flag/swFq9flVsJVKuQ). Yellow flags signal local GP hazards. TV platforms, photographers, spectators and paddock transporters are staged for the period.

Look for the yellow recovery cranes at the Senna chicane, East Terrace, Brewery Bend, Britannia and the final hairpin. The [recovery crews](../downforce/recovery_cranes.py) can lift stranded cars clear of the circuit. Three blue TV jibs cover the end of Wakefield Road, the Stag Hotel corner and the return to Victoria Park. Their [cameras](../downforce/adelaide_tv.py) follow the cars. On Flinders Street, look left above the rooftops for the East End tower crane. The positions are illustrative.

The scenery uses simplified period models, including the [Stag Hotel](https://d31atr86jnqrq2.cloudfront.net/heritage-places/heritage-place-information-sheet-295-299-rundle-street.pdf), [Fruit and Produce Exchange](https://d31atr86jnqrq2.cloudfront.net/heritage-places/heritage-place-information-sheet-adelaide-fruit-and-produce-exchange.pdf) and [Kent Town Brewery](https://data.environment.sa.gov.au/Content/Publications/10268_Research.pdf). Building dimensions, spectators and advertising are illustrative.

The East End also includes [Dimora](https://d31atr86jnqrq2.cloudfront.net/heritage-places/heritage-place-information-sheet-120-124-east-terrace.pdf), [Rymill House](https://d31atr86jnqrq2.cloudfront.net/heritage-places/heritage-place-information-sheet-91-100-east-terrace.pdf), the [Grenfell Street power station site](https://sahistoryhub.history.sa.gov.au/places/grenfell-street-power-station/) and the [Botanic Hotel](https://sahistoryhub.history.sa.gov.au/places/botanic-hotel-and-chambers/). Look for Stobie poles, verandahs, shop windows, parked cars and closed side streets. The CBD towers have individually modelled rooftop details. The exact state of each frontage in 1995 is uncertain.

Victoria Park was still a horse racing venue. Beyond the white rails, look for the central gable and ironwork of the [1880s grandstand](https://d31atr86jnqrq2.cloudfront.net/heritage-places/heritage-place-information-sheet-victoria-park-grandstand.pdf), the Members' stand and the [Derby stand](https://morphettville.com.au/about/history-2/) facing west across the bend. The [heritage survey](https://data.environment.sa.gov.au/Content/Publications/26393_Summary.pdf) and [parkland guide](https://www.adelaide-parklands.asn.au/park-16-north-tour) informed the gatehouse, nearby facilities and planting. The former betting ring, demolished stands, rail layout, mature gums and November grass colours are approximate. Surviving building positions use the OpenStreetMap attribution above.

Run `python -m downforce.track_design circuits/Adelaide_1995.json` from the project root to validate the circuit.

## Rebuilding the 12 November 1995 setting

The default 3D circuit combines the 1995 reconstruction with DOWNFORCE's original parody advertisements. Look for PMS in the pits, SHITYEAR on Brabham Straight and the original roadside billboards around the lap. Set the environment variable `DOWNFORCE_ADELAIDE_ADS=historical` before launching to see the period signage described below.

The [Adelaide F1 archive](../docs/adelaide-f1/README.md) covers all eleven Grands Prix. Photographs of the final weekend take priority. Earlier views help identify enduring structures, though advertising and temporary works changed between events.

| Place | What to check in DOWNFORCE | Evidence and limits |
| --- | --- | --- |
| Grid and pit wall | White stop bars with short ends, numbered slots, the dark blue ADELAIDE bridge with its red and gold SA mark, and white EDS lettering on blue panels. | [Calistemon’s pit straight](https://commons.wikimedia.org/wiki/File:1995_Australian_Grand_Prix_1.jpg) shows the view from position 26 during setup. In race modes, paint follows the simulated starting slots. |
| Garages and finish | Pale shutters, open hospitality decks, green canopies and a narrow blue fascia. The flowered rostrum has a chequered EDS backdrop and the full event title. Look for the black and gold PARC FERME sign over the closed bays. | [Finish-line photograph](https://www.formulapassion.it/f1/f1-storia/12-novembre-1995-lultima-ad-adelaide-e-il-primo-unico-podio-di-morbidelli) and [podium photograph](https://www.gettyimages.ie/detail/news-photo/damon-hill-1st-position-olivier-panis-2nd-position-and-news-photo/2231921167). The game’s working race-control room forms the upper storey of the timing box. |
| Victoria Park | The stand opposite the pits has green and gold seating under a shallow roof. The City of Adelaide gateway stands behind the gallery. | [View from the public entrance](https://commons.wikimedia.org/wiki/File:1995_Australian_Grand_Prix_2.jpg) shows the arch and rear scaffold. Its position in the central aisle is approximate. [ABC footage](https://www.abc.net.au/news/2024-03-17/final-year-of-the-australian-grand-prix-in-adelaide/103598038) shows the farewell display held across the track during the ceremony. It is absent during racing. |
| Pit exit and first chicane | The yellow island tapers into a broken merge line. White 100 and 50 m plates project from both fences and show EDS on the reverse. | [1995 race start](https://autosportworld.info/en/f1/seasons/1995/australia/) and [Darren House’s 1995 photographs](https://autopics.com.au/open-wheelers-1995/) including 95503. The [1994 view looking forward](https://www.flickr.com/photos/stu_pix/4355229949/) helps identify the fronts of the plates and the windows above the bridge. |
| East Terrace and parkland turns | Pale concrete shows between groups of blue panels. Red, gold and blue kerbs and painted tyre packs mark the escape areas. | [Irvine on East Terrace](https://www.flickr.com/photos/stu_pix/50948842587), [Brundle beside the barrier](https://www.flickr.com/photos/stu_pix/3131673808/) and [Darren House’s photographs](https://autopics.com.au/open-wheelers-1995/) 95512–95520 show concrete, wire fences, tyre colours and the city wordmark. Tyre faces follow the existing collision perimeter. |

At the Stag Hotel, the [earlier Grand Prix view of the balcony](https://www.snaplap.net/adelaide-street-circuit/) informed the deep cornice, iron brackets and red and white parasols. The earlier sponsor boards in that photograph were excluded.

The [sign artwork and placement list](../downforce/adelaide_ads.py) use lettering and shapes drawn in code. The EDS and city designs recur where an individual bridge face or stretch of wall could not be identified. These placements, exact typefaces and colours, dimensions and tyre-bank boundaries remain estimates. The [Grand Prix Office slide register](https://archival.collections.slsa.sa.gov.au/brg/BRG269_12_GrandPrixOffice_speciallist.pdf#page=38) lists a 1995 signage series in box 166. The individual photographs would help verify those placements.

DOWNFORCE retains its selectable cars, liveries, crews, race rules and field sizes on this circuit.

## Elevation data credit

Both elevation datasets are © Commonwealth of Australia (Geoscience Australia), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The game includes the following adaptations.

* [5 metre LiDAR DEM](https://researchdata.edu.au/digital-elevation-model-grid-wcs/3426741). [The road builder](../tools/adelaide_surface.py) samples the centre and 3 m to either side. It filters the longitudinal profile over 14 m and crossfall over 22 m (Gaussian standard deviations), limiting crossfall to 2% either way. It blends this street surface into the surrounding ground over 13–28 m from the centreline. The 113 by 117 grid covers 1,123 by 1,160.5 metres.
* [One arc second SRTM hydrologically enforced DEM](https://pid.geoscience.gov.au/dataset/ga/71498). [The hills builder](../tools/adelaide_hills.py) projects the grid onto the local tangent plane at the timing line (34.929705° S, 138.619890° E), accounting for Earth curvature. It samples at 36 m in the main range and more coarsely on the plain and in the distance. Elevations are stored in decimetres relative to that plane. The grid resolution smooths narrow summits.

Each builder includes the source coverage request. Both grids run west to east in rows from north to south. The game uses the bundled files offline.

## Geographic reference credit

[f1-circuits](https://git.novox.be/jschoubben/f1-circuits) · MIT License

Copyright (c) 2019-2025 Tomislav Bacinger

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
