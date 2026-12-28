# Seven Grand Prix circuits in 1989

[Compare the routes in the atlas](index.html#1989) · [All seven GeoJSON lines](traces/1989.geojson) · [Review all 16 rounds](trace-notes.md)

The solid green line in the viewer shows the 1989 reference. Toggle the dashed line to check it against the file previously available for that venue. Both lines share one north-up scale. Each venue link below opens the corresponding race layout.

| Round | Venue | Reference lap | Mapped line | Difference | Geometry |
| ---: | --- | ---: | ---: | ---: | --- |
| 2 | [Imola](index.html#imola/0) | 5.040 km | [5.042 km](traces/imola_1989.geojson) | +2.2 m | Period map |
| 3 | [Monaco](index.html#monaco/6) | 3.328 km | [3.348 km](traces/monaco_1989.geojson) | +19.9 m | Reconstruction |
| 4 | [Hermanos Rodríguez](index.html#mexico-city/1) | 4.421 km | [4.364 km](traces/mexico-city_1989.geojson) | -57.0 m | Period map |
| 7 | [Paul Ricard](index.html#paul-ricard/1) | 3.813 km | [3.771 km](traces/paul-ricard_1989.geojson) | -42.5 m | Period map |
| 8 | [Silverstone](index.html#silverstone/3) | 4.778 km | [4.780 km](traces/silverstone_1989.geojson) | +1.7 m | Period map |
| 9 | [Hockenheimring](index.html#hockenheimring/1) | 6.802 km | [6.791 km](traces/hockenheimring_1989.geojson) | -11.5 m | Reconstruction |
| 10 | [Hungaroring](index.html#hungaroring/1) | 3.968 km | [4.023 km](traces/hungaroring_1989.geojson) | +54.7 m | Reconstruction |

The distances above sum horizontal great-circle segments using a mean Earth radius of 6,371,008.8 m. Differences use unrounded measurements. Each line closes exactly, follows race direction, has no repeated interior positions or detected self-crossings, and lies within 1.4% of the comparison lap. No line was stretched to the stated race distance. Similar distances cannot establish where a barrier or apex stood.

The files store WGS84 longitude and latitude pairs. Select `year = 1989` in the main GeoJSON to isolate these seven additions. Phoenix and Estoril remain under their earlier multi-year labels. Use the lines for map research. The first vertex is approximate, and elevation, road width, kerbs and barrier positions require independent evidence.

## Source notes

### Imola

[1989 GeoJSON](traces/imola_1989.geojson) · [Layout history](https://www.racingcircuits.info/europe/italy/imola.html) · [Race result](https://www.formula1.com/en/results/1989/races/544/san-marino/race-result)

The 23 April 1989 San Marino Grand Prix used Imola’s 5.040 km anticlockwise route. It retained the fast Tamburello and Villeneuve bends, the Acque Minerali chicane and the Variante Bassa. [1989 race record](https://en.wikipedia.org/wiki/1989_San_Marino_Grand_Prix) · [Circuit history and layout chronology](https://www.racingcircuits.info/europe/italy/imola.html)

The centerline is the single track feature from Circuit Atlas’s geographically located 1981–1994 San Marino GP layout. Its original longitude/latitude vertices and traversal order are preserved. The historical imagery overlay confirms the course follows the 1976–78 pavement where the layouts coincide, including the fast riverbank sweep through Tamburello and the approach to Tosa. The 1976–78 coverage predates the 1981 Acque Minerali changes, so that chicane is supported by the historical layout guide. A May 1990 aerial photograph independently shows the western part of the 1989-era layout. [Circuit Atlas layout](https://circuitatlas.app/circuits/autodromo-internazionale-enzo-e-dino-ferrari/gp-1981) · [Source GeoJSON](https://circuitatlas.app/data/circuits/it-1953-imola/tracks/gp-1981.geojson) · [Emilia-Romagna 1976–78 orthophoto, CC BY 4.0](https://geoportale.regione.emilia-romagna.it/servizi/servizi-ogc/elenco-capabilities-dei-servizi-wms/cartografia-di-base/service-37) · [May 1990 aerial photograph](https://www.gettyimages.be/detail/nieuwsfoto%27s/an-aerial-view-of-part-of-the-imola-circuit-featuring-the-nieuwsfotos/2231902878)

The loop has 916 coordinates including the repeated closure point, zero endpoint gap and zero detected self-crossings. Its summed horizontal great-circle distance is 5,042.2 m, about 2.2 m longer than the published lap. The starting vertex is on the pit straight. The geometry is suitable as an approximate period map centerline. [Circuit Atlas terms](https://circuitatlas.app/terms) · [Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/)

### Monaco

[1989 GeoJSON](traces/monaco_1989.geojson) · [Layout history](https://www.racingcircuits.info/europe/monaco/monte-carlo.html) · [Race result](https://www.formula1.com/en/results/1989/races/545/monaco/race-result)

The 1986-labelled [Circuit Atlas line](https://circuitatlas.app/data/circuits/mc-1929-monaco/tracks/gp-1986.geojson) retained the later harbour alignment. Its vertices around the pool and the approach to La Rascasse lay within about half a metre of the previous archive route. The [Automobile Club de Monaco](https://acm.mc/archives-gph/10e-grand-prix-de-monaco-historique/evenement/presentation-de-lepreuve/) dates the first Piscine change to 1997 and the quay extension to 2002–03. The [layout history in Motor Sport](https://www.motorsportmagazine.com/articles/single-seaters/f1/monaco-grand-prix-circuit-layout-how-its-changed-since-1929/) also records the later change at Tabac.

The revised line retains source positions 0–103 and 146–160, counting from zero. Across the intervening sector, 49 manually placed positions follow the old waterfront from Tabac, around the pool and along the quay to La Rascasse. They use pixel centres from the [IGN historical orthophoto](https://data.geopf.fr/wms-r/wms?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=ORTHOIMAGERY.ORTHOPHOTOS.1965-1980&STYLES=&FORMAT=image%2Fpng&CRS=EPSG%3A3857&BBOX=826035.1494824073%2C5424030.991035768%2C826480.4274455804%2C5424909.161131288&WIDTH=695&HEIGHT=1367) in EPSG:3857. The older 1965–80 mosaic shows the pool and the old shoreline. It supplies pavement locations only. The Nouvelle Chicane and the exit towards Anthony Noghès use the course reference. Temporary racing lines and the exact 1989 barriers are uncertain. The [1990 Monaco imagery catalogue](https://www.arcgis.com/home/item.html?id=8069f665b4004bf19684c4e899a5c3d0) reserves its data for the government comparison application. No geometry was taken from that image.

IGN BD ORTHO Historique, 1965–1980 layer, accessed 28 December 2026. [IGN open data information](https://www.ign.fr/institut/des-donnees-et-logiciels-ouverts-au-service-de-la-nation). The combined line retains the Circuit Atlas credits below.

### Hermanos Rodríguez

[1989 GeoJSON](traces/mexico-city_1989.geojson) · [Layout history](https://www.racingcircuits.info/north-america/mexico/mexico-city.html) · [Race result](https://www.formula1.com/en/results/1989/races/546/mexico/race-result)

The [1986 Grand Prix route](https://circuitatlas.app/circuits/autodromo-hermanos-rodriguez/gp-1986) follows Moisés Solana, the earlier southern complex and the uninterrupted Peraltada. The 2015 file instead enters the stadium. Only the track was taken from the [source GeoJSON](https://circuitatlas.app/data/circuits/mx-1959-hermanos-rodriguez/tracks/gp-1986.geojson). The separate pit lane was excluded. The [1989 Mexican race record](https://www.statsf1.com/en/1989/mexique.aspx) gives 4.421 km. The 57 m shortfall warrants closer work around Horquilla and the esses. The published path has been retained at its original scale.

### Paul Ricard

[1989 GeoJSON](traces/paul-ricard_1989.geojson) · [Layout history](https://www.racingcircuits.info/europe/france/paul-ricard.html) · [Race result](https://www.formula1.com/en/results/1989/races/549/france/race-result)

The 9 July 1989 French Grand Prix used the 3.813 km clockwise short Grand Prix circuit. Cars turned right off the pit straight to join the Mistral, omitting the western loop of the full circuit, and continued through Signes and the period Beausset, Bendor and Virage du Pont section. [Contemporary race preview and plan, *Plaça Gran*, 6 July 1989, p. 20](https://arxiumunicipal.granollers.cat/ArxiuDigital/high.raw?attachment=Pla%C3%A7a+Gran%2C+6%2F7%2F1989.pdf&id=0000147568&name=00000001.original.pdf#page=20) · [Circuit history and layout chronology](https://www.racingcircuits.info/europe/france/paul-ricard.html)

The centerline is the single track feature from Circuit Atlas’s geographically located 1986–1999 Short Grand Prix layout. Its original longitude/latitude vertices and traversal order are preserved. The IGN 1965–80 mosaicked orthophoto confirms the alignment against the surviving period pavement, including the western connector, the short Mistral and the eastern corners. The 1980–95 IGN layer returned a blank image at this extent. The 1989 plan and the Circuit Atlas historical layout establish the actual race path. [Circuit Atlas layout](https://circuitatlas.app/circuits/circuit-paul-ricard/short-1986) · [Source GeoJSON](https://circuitatlas.app/data/circuits/fr-1970-paul-ricard/tracks/short-1986.geojson) · [IGN BD ORTHO Historique metadata](https://geobretagne.fr/geonetwork/srv/api/records/IGNF_BD-ORTHO-HISTO)

The loop has 255 coordinates including the repeated closure point, zero endpoint gap and zero detected self-crossings. Its summed horizontal great-circle distance is 3,770.5 m, about 42.5 m (1.11%) shorter than the published lap. The starting vertex is on the pit straight. The geometry is suitable as an approximate period map centerline. [Circuit Atlas terms](https://circuitatlas.app/terms) · [Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/)

### Silverstone

[1989 GeoJSON](traces/silverstone_1989.geojson) · [Layout history](https://www.racingcircuits.info/europe/united-kingdom/silverstone.html) · [Race result](https://www.formula1.com/en/results/1989/races/550/great-britain/race-result)

`silverstone_1989.geojson` is a clockwise WGS84 LineString for the 1987–1990 Grand Prix circuit. The route follows the old airport perimeter through the original Maggotts, Becketts, and Chapel sequence, then Hangar Straight, Stowe, Club, Abbey, the Bridge chicane, and Woodcote. RacingCircuits.info confirms the period layout and its 4.778 km published length. The archived 1988 circuit history includes a diagram of the same layout.

- [Circuit Atlas layout page](https://circuitatlas.app/circuits/silverstone/gp-1987)
- [Circuit Atlas source GeoJSON](https://circuitatlas.app/data/circuits/gb-1948-silverstone/tracks/gp-1987.geojson)
- [RacingCircuits.info Silverstone history and layouts](https://www.racingcircuits.info/europe/united-kingdom/silverstone.html)
- [40 Silverstone Years, 1988, p. 28](https://porschecarshistory.com/wp-content/old/biblio6/51/40_Silverstone_years_the_home_of_British_motor_racing_-1988_-_Motor_Racing_Publications_Ltd.pdf#page=28)

Circuit Atlas reports that it traced Tom McKay's to-scale evolution diagram and registered it to OpenStreetMap with iterative closest point fitting. The source describes a 4.4 m RMS fit. That is the publisher's registration statistic and does not quantify the uncertainty of the removed corners. This export extracts the race LineString and preserves its original coordinates and direction. Start/finish remains at the source's coordinate on the old pit straight.

The trace contains 694 positions including the closing point. Its summed great-circle length is 4,779.7 m, 1.7 m above the published length. The closure is exact and there are no interior segment crossings.

Geometry credit goes to Circuit Atlas and © OpenStreetMap contributors under [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). The source drawing is by Tom McKay under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

- [Circuit Atlas data reuse terms](https://circuitatlas.app/terms)
- [OpenStreetMap copyright](https://www.openstreetmap.org/copyright)
- [Tom McKay's Silverstone evolution diagram](https://commons.wikimedia.org/wiki/File:Evolution_of_Silverstone_Grand_Prix_Circuit_1949_to_present.png)

### Hockenheimring

[1989 GeoJSON](traces/hockenheimring_1989.geojson) · [Layout history](https://www.racingcircuits.info/europe/germany/hockenheimring.html) · [Race result](https://www.formula1.com/en/results/1989/races/551/germany/race-result)

`hockenheimring_1989.geojson` is a clockwise WGS84 LineString for the 6.802 km Grand Prix layout in use from 1982 to 1991. The route includes Nordkurve, both forest braking chicanes, the original Ostkurve chicane, and the Motodrom through Sachs-Kurve and Südkurve.

The main source is the `1989` orthorectified aerial layer from the Landesamt für Geoinformation und Landentwicklung Baden-Württemberg (LGL-BW). Imagery was requested as WMS 1.3.0 with `CRS=EPSG:4326` and bounding box `49.3238,8.5620,49.3486,8.6125` at 1,950 by 1,650 pixels. Higher-resolution crops confirmed the path at the Motodrom and Ostkurve. 

- [LGL-BW historical orthophoto WMS capabilities](https://owsproxy.lgl-bw.de/owsproxy/ows/WMS_LGL-BW_HIST_DOP_1980-1989?SERVICE=WMS&REQUEST=GetCapabilities&VERSION=1.3.0)
- [LGL-BW 1980–1989 orthophoto metadata](https://www.geoportal-bw.de/geonetwork/srv/ger/catalog.search#/metadata/e4637678-7d4b-43d1-82f3-4e496180b01b)
- [1982–1991 circuit diagram by Pitlane02, used as a layout reference](https://commons.wikimedia.org/wiki/File:Circuit_Hockenheimring-1982.svg)
- [RacingCircuits.info layout history and description of the 1992 chicane change](https://www.racingcircuits.info/europe/germany/hockenheimring.html)
- [Circuit Atlas event and published lap length](https://circuitatlas.app/circuits/hockenheimring-baden-wurttemberg/gp-1982)

The asphalt midpoint was digitized by hand. Where trees obscured a road edge, the line was fitted across the visible approaches. The trace passes through the marked inner apron at Ostkurve to reflect the original right-left deflection shown in the 1982–1991 layout diagram. The exact barrier placement and resulting apex position are approximate. The export starts on the old pit straight near start/finish, where the exact stripe is indistinct. A centripetal Catmull–Rom spline interpolates between observed points. The geographic coordinates retain the WMS registration and scale.

Circuit Atlas was checked as a possible source for the lap geometry. Its `gp-1982` and `gp-1992` GeoJSON responses were byte-identical despite the change to Ostkurve, and the published line was also offset from the old asphalt in several sections. The delivered line was digitized from the historical WMS imagery independently.

The trace has 1,026 positions including the exact closing position. Its summed great-circle length is 6,790.5 m, 11.5 m shorter than the published lap length. The longest segment is about 9 m and there are no interior segment crossings.

Imagery and geographic reference from LGL-BW (2026) Datenlizenz Deutschland - Namensnennung - Version 2.0, www.lgl-bw.de. [Data license](https://www.govdata.de/dl-de/by-2-0)

### Hungaroring

[1989 GeoJSON](traces/hungaroring_1989.geojson) · [Layout history](https://www.racingcircuits.info/europe/hungary/hungaroring.html) · [Race result](https://www.formula1.com/en/results/1989/races/552/hungary/race-result)

This is the most provisional reconstruction. [StatsF1](https://www.statsf1.com/en/1989/hongrie.aspx) records 77 laps of 3.968 km in 1989, or 305.536 km. The project register groups 1989–2002 at 3.975 km, a value also cited in the [venue history](https://hungaroring.hu/site/en/aboutus2). The original register remains unchanged. The [Circuit Atlas candidate](https://circuitatlas.app/data/circuits/hu-1986-hungaroring/tracks/gp-1989.geojson) measures 4.140 km, about 172 m over the race record. Its 1989 and 1998 files repeat the same coordinates.

The replacement uses the [Jules Roy / F1DB drawing](https://github.com/f1db/f1db/blob/a43ad466ad021bece4d84d0136b1a5958c08173c/src/assets/circuits/black/hungaroring-2.svg) of the route after removal of the Turn 3 diversion. It was sampled at 1,200 intervals and fitted to the unchanged middle of the [modern geographic trace](https://git.novox.be/jschoubben/f1-circuits/raw/branch/master/circuits/hungary/budapest/hungaroring/2003-.geo.json) by rotation, translation and one uniform scale. The fitting procedure discarded distant matches and kept 754 samples on the central section. The RMS fit there was 1.65 m. This measures agreement over the fitted section only. The first and last sectors rely on the drawing and need a period aerial check, especially around the [2003 alterations](https://www.vezess.hu/hirek/2003/07/21/hivatalosan-is-atadtak-az-atepitett-hungaroringet/). The lap begins near the old file’s start on the pit straight.

Adapted from Jules Roy and F1DB contributors under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The geographic reference by Tomislav Bacinger and jschoubben/f1-circuits contributors carries the [MIT notice](MIT-traces.txt).

## Reuse and attribution

The [five Circuit Atlas lines](traces/1989-odbl.geojson) include the revised Monaco route. Geometry by Circuit Atlas, partly based on © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), is available under [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). See the [publisher’s terms](https://circuitatlas.app/terms). Hockenheim and Hungary have separate credits above. The collection includes no source photographs.
