# Geographic trace review

[Open the atlas](index.html) · [Main GeoJSON](geography.geojson) · [Modern comparisons](traces/modern-comparisons.geojson)

The first pass on 20 missing venues added **11 references** to the main collection. Five reconstruct period routes, four follow mapped courses and two locate the modern site. Nine venues still need a suitable trace. Main coverage now stands at **69 of 78 venues**.

## 1989 in race order

[Download the seven period traces](traces/1989.geojson) · [Methods, discrepancies and source maps](period-1989.md)

Nine venues now have a reference prepared for their 1989 layout, including the earlier [Phoenix](traces/phoenix.md) and [Estoril](traces/estoril.md) reconstructions. **Period map** means the coordinates follow a published historic route. **Reconstruction** means the archive derived or revised the geometry from a drawing or aerial. The other seven rows marked **Check** passed the initial date and distance screen but still need corner-by-corner verification. Distances are in kilometres. Hungary uses the 1989 race record. The Jerez row uses the earlier file.

| Round | Venue | 1989 lap | Trace | Decision | What to check |
| ---: | --- | ---: | ---: | --- | --- |
| 1 | [Jacarepaguá](index.html#jacarepagua/0) | 5.031 | 4.961 | Check | Check the last season of the original course against the 1989 photographs. |
| 2 | [Imola](index.html#imola/0) | 5.040 | [5.042](traces/imola_1989.geojson) | Period map | Fast Tamburello and Villeneuve, followed by the Acque Minerali chicane and the old Variante Bassa. Earlier aerials support the riverbank alignment. |
| 3 | [Monaco](index.html#monaco/6) | 3.328 | [3.348](traces/monaco_1989.geojson) | Reconstruction | The original Piscine bends and the approach to La Rascasse follow the old quay. Temporary barriers, tunnel alignment and the exit chicane remain estimates. |
| 4 | [Hermanos Rodríguez](index.html#mexico-city/1) | 4.421 | [4.364](traces/mexico-city_1989.geojson) | Period map | The full Peraltada rejoins the pit straight without visiting the stadium. Moisés Solana and the southern esses use the older route. The line through the tight southern turns is approximate. |
| 5 | [Phoenix](index.html#phoenix/0) | 3.800 | 3.843 | Reconstruction | Verify the western parking lot hairpin and timing stripe. |
| 6 | [Gilles Villeneuve](index.html#montreal/2) | 4.390 | 4.365 | Check | Check the relocated pits and the hairpin approach. |
| 7 | [Paul Ricard](index.html#paul-ricard/1) | 3.813 | [3.771](traces/paul-ricard_1989.geojson) | Period map | The short connector leads directly to the Mistral straight. The western loop is omitted. The mapped line falls 42.5 m short of the published lap. |
| 8 | [Silverstone](index.html#silverstone/3) | 4.778 | [4.780](traces/silverstone_1989.geojson) | Period map | The old perimeter route includes the Bridge chicane before Woodcote. Removed bends are reconstructed from a historical diagram. |
| 9 | [Hockenheimring](index.html#hockenheimring/1) | 6.802 | [6.791](traces/hockenheimring_1989.geojson) | Reconstruction | The forest loop follows the 1989 aerial. Temporary barrier placement at the Ostkurve chicane and the timing stripe remain approximate. |
| 10 | [Hungaroring](index.html#hungaroring/1) | 3.968 | [4.023](traces/hungaroring_1989.geojson) | Reconstruction | The first corner and closing sector follow a registered period drawing. The Turn 3 diversion is bypassed. Check the two rebuilt ends against a period aerial. The archive groups several years at 3.975 km. |
| 11 | [Spa-Francorchamps](index.html#spa-francorchamps/2) | 6.940 | 6.978 | Check | Check the original Bus Stop and La Source approaches. |
| 12 | [Monza](index.html#monza/5) | 5.800 | 5.786 | Check | Verify the first chicane and Roggia against the 1989 layout. |
| 13 | [Estoril](index.html#estoril/0) | 4.349 | 4.343 | Reconstruction | Verify the timing stripe on the original pit straight. |
| 14 | [Jerez](index.html#jerez/0) | 4.218 | 4.334 | Check | Check the original final sector and the 116 m length discrepancy. |
| 15 | [Suzuka](index.html#suzuka/0) | 5.859 | 5.812 | Check | Verify the Degner pair and the final chicane. |
| 16 | [Adelaide](index.html#adelaide/0) | 3.780 | 3.822 | Check | Check the temporary chicanes and pit entrance against the 1989 race. |

## First pass on missing venues

### Phoenix · 1989–1990

**Reconstruction** · [3.843 km GeoJSON](traces/phoenix_1989-1990.geojson) · +43 m against 3.800 km for 1989–1990 · [Map source](https://gis.maricopa.gov/imagery/rest/services/Aerial1986Jan1986DecMosaic/MapServer) · [Course history](https://www.racingcircuits.info/north-america/usa/phoenix-street-circuit.html) · [Method and sources](traces/phoenix.md)

The 1986 county aerial preserves the Madison and 2nd Street block. This lap turns back to Jefferson before Jackson Street. The western parking lot hairpin, temporary barriers and timing stripe are estimates.

### Estoril · 1984–1993

**Reconstruction** · [4.343 km GeoJSON](traces/estoril_1984-1993.geojson) · -6 m against 4.349 km for 1984–1993 · [Map source](https://dados.gov.pt/en/datasets/ortofotos-1-m-portugal-continental-1995) · [Course history](https://www.racingcircuits.info/europe/portugal/estoril.html) · [Method and sources](traces/estoril.md)

The original Curva do Tanque remains visible outside the new Gancho chicane in the 1995 orthophoto. This line follows the outer bend. The timing stripe is approximate.

### Aintree · 1955–1962

**Reconstruction** · [4.796 km GeoJSON](traces/aintree_1955-1962.geojson) · -32 m against 4.828 km for 1955, 1957, 1959, 1961–1962 · [Map source](https://www.openstreetmap.org/way/121110221) · [Course history](https://www.racingcircuits.info/europe/united-kingdom/aintree.html)

The Grand Prix route joins the surviving Club Circuit to the racecourse roads via Waterway, Anchor and Cottage. It omits the Club shortcut. The crossing at Melling Road is interpolated over 125 m. The Anchor connection and start position are approximate.

The [Grand Prix diagram](https://www.racingcircuits.info/europe/united-kingdom/aintree.html) identifies the two branches. Follow OpenStreetMap ways 941485581, 941485587, 121110630, 1280186364 and 1279372042, the eastern portion of 121110221, then 121110988. Two straight connections bridge 18 m at Anchor and 125 m at Melling.

### Caesars Palace · 1981–1982

**Reconstruction** · [3.683 km GeoJSON](traces/caesars-palace_1981-1982.geojson) · +33 m against 3.650 km for 1981–1982 · [Map source](https://commons.wikimedia.org/wiki/File:Caesars_Palace_Grand_Prix_circuit_aerial_photo_1983-06-19.jpg) · [Course history](https://www.racingcircuits.info/north-america/usa/caesars-palace.html) · [Method and sources](traces/caesars-palace.md)

The June 1983 USGS frame retains the F1 infield loops. The five ground controls give a 23 m RMS error. The timing stripe and alignment under the building shadow are approximate.

### Jarama · 1980–1986

**Reconstruction** · [3.349 km GeoJSON](traces/jarama_1980-1986.geojson) · +35 m against 3.314 km for 1981 · [Map source](https://datos.gob.es/es/catalogo/a13002908-vuelo-fotogrametrico-de-la-comunidad-de-madrid-del-ano-1980-a-36cm1) · [Course history](https://www.racingcircuits.info/europe/spain/jarama.html) · [Method and sources](traces/jarama.md)

The 1980 orthophoto shows the revised Bugatti section used in the 1981 Grand Prix. The timing line is approximate. The later extension is excluded.

### Buddh International · 2011–2013

**Mapped course** · [5.136 km GeoJSON](traces/buddh_2011-2013.geojson) · +11 m against 5.125 km for 2011–2013 · [Map source](https://www.openstreetmap.org/relation/2532569) · [Course history](https://www.racingcircuits.info/asia/india/buddh-international-circuit.html)

The full Grand Prix loop joins six mapped ways. It excludes the pit lane and follows the long run from Turn 3. The current map cannot verify kerbs or individual corner radii in 2011.

### Prince George · 1962–1963, 1965

**Mapped course** · [3.900 km GeoJSON](traces/east-london_1962-1963-1965.geojson) · -20 m against 3.920 km for 1962–1963, 1965 · [Map source](https://www.openstreetmap.org/relation/2579523) · [Course history](https://www.racingcircuits.info/africa/south-africa/east-london.html)

Four joined sections include the public road along Molteno Drive on the shorter Prince George course. The modern alignment gives an approximate location for the 1960s corners.

### Watkins Glen · 1971–1974

**Mapped course** · [5.451 km GeoJSON](traces/watkins-glen_1971-1974.geojson) · +16 m against 5.435 km for 1971–1974 · [Map source](https://www.openstreetmap.org/relation/4872325) · [Course history](https://www.racingcircuits.info/north-america/usa/watkins-glen.html)

The long course uses the Boot and the direct back straight past the later Inner Loop. It omits the 1975 Scheckter chicane at the Esses. Use the 1971–74 outline for comparison.

### Yeongam · 2010–2013

**Mapped course** · [5.594 km GeoJSON](traces/yeongam_2010-2013.geojson) · -21 m against 5.615 km for 2010–2013 · [Map source](https://www.openstreetmap.org/way/708763326) · [Course history](https://www.racingcircuits.info/asia/south-korea/korea-international-circuit.html)

The full anticlockwise loop includes the long western straights and the permanent section. A short spur leading to the repeated first node was removed.

### Donington Park · Modern GP

**Site only** · [3.995 km GeoJSON](traces/donington_modern-gp.geojson) · -28 m against 4.023 km for 1993 · [Map source](https://www.openstreetmap.org/relation/51165) · [Course history](https://www.racingcircuits.info/europe/united-kingdom/donington-park.html)

The full GP loop includes the Melbourne hairpin. The chicane was reworked after the 1993 race, so the current line only locates the site.

### Mont-Tremblant · Modern GP

**Site only** · [4.234 km GeoJSON](traces/mont-tremblant_modern-gp.geojson) · -31 m against 4.265 km for 1968, 1970 · [Map source](https://www.openstreetmap.org/way/176774725) · [Course history](https://www.racingcircuits.info/north-america/canada/mont-tremblant.html)

The full course joins seven sections and bypasses the optional chicane. The rebuild changed the first corner and the Hump after the 1968 and 1970 races.


## Kept separate

### Jarama · 1967–1979

**Under review** · [3.514 km GeoJSON](traces/jarama_1967-1979.geojson) · +110 m against 3.404 km for 1968, 1970, 1972, 1974, 1976–1979 · [Map source](https://datos.gob.es/es/catalogo/a13002908-vuelo-fotogrametrico-de-la-comunidad-de-madrid-del-ano-1975-a-50cm) · [Course history](https://www.racingcircuits.info/europe/spain/jarama.html) · [Method and sources](traces/jarama.md)

Digitised from the regional orthophoto. The measured lap differs from the archive distance by more than 3%. Check the period measurement before adopting this line.

### Brands Hatch · Modern GP

**Comparison** · [3.895 km GeoJSON](traces/brands-hatch_modern-gp.geojson) · -312 m against 4.207 km for 1976, 1978, 1980, 1982–1986 · [Map source](https://www.openstreetmap.org/relation/7218462) · [Course history](https://www.racingcircuits.info/europe/united-kingdom/brands-hatch.html)

The modern Grand Prix loop is shorter than either British GP specification. Locate the early Westfield, Dingle Dell and Stirling’s alignments in dated aerials before reconstructing the outer loop.

### Jarama · Modern GP

**Comparison** · [3.906 km GeoJSON](traces/jarama_modern-gp.geojson) · +502 m against 3.404 km for 1968, 1970, 1972, 1974, 1976–1979 · [Map source](https://www.openstreetmap.org/relation/21391190) · [Course history](https://www.racingcircuits.info/europe/spain/jarama.html) · [Method and sources](traces/jarama.md)

The 1990 extension changed the first corner and the Ascari–Portago section. The 1975 photograph shows the original Bugatti esses.

### Le Mans Bugatti · Modern GP

**Comparison** · [4.164 km GeoJSON](traces/bugatti_modern-gp.geojson) · -258 m against 4.422 km for 1967 · [Map source](https://www.openstreetmap.org/relation/2725877) · [Course history](https://www.racingcircuits.info/europe/france/bugatti-circuit.html)

The modern permanent circuit has a different Dunlop approach. Recover the fast 1967 bend and infield from a period aerial of Le Mans. The 24-hour circuit is a separate route.

### Zolder · Modern GP

**Comparison** · [4.001 km GeoJSON](traces/zolder_modern-gp.geojson) · -219 m against 4.220 km for 1973 · [Map source](https://www.openstreetmap.org/relation/6006460) · [Course history](https://www.racingcircuits.info/europe/belgium/zolder.html)

The current line includes the post-F1 Villeneuve chicane. Recover the earlier first corner and distinguish the 1973 final esses from the 1975–84 Jacky Ickx chicane.

## Remaining venue gaps

Brands Hatch, Le Mans Bugatti and Zolder have modern comparisons only. The six other gaps are listed below. Jarama has a reference for 1981, while its earlier layout remains under review.

- **[AVUS](index.html#avus)** · The 17.162 km file follows the wrong extent. The 1959 race used the short 8.300 km loop. Locate the southern return near Hüttenweg and the banked northern turn in period photographs. [Berlin 1964 imagery index](https://daten.berlin.de/datensaetze/luftbilder-1964-massstab-1-10-000-wms-61a1a6ec)
- **[Dallas Fair Park](index.html#dallas)** · The 4.050 km candidate is too long. The Fair Park roads leave the temporary hairpins and paddock bends uncertain. A 1984 barrier plan would fix their positions. [Fair Park course history](https://www.racingcircuits.info/north-america/usa/dallas-fair-park.html)
- **[Monsanto](index.html#monsanto)** · The 7.976 km file is too long. Trace the 1959 motorway connections and park roads using a pre-1961 road plan. The later Montes Claros course omits the motorway. [1995 orthophoto for comparison](https://dados.gov.pt/en/datasets/ortofotos-1-m-portugal-continental-1995)
- **[Riverside](index.html#riverside)** · The 5.089 km file falls short of the 1960 lap. Check the back straight and final turn against a pre-rebuild air photo before fixing the line. [Riverside history](https://www.racingcircuits.info/north-america/usa/riverside.html)
- **[Sebring](index.html#sebring)** · The 8.661 km line exceeds the 8.360 km lap. Identify the 1959 runway turns and service-road links on a period airfield plan. The modern layout omits substantial portions. [Sebring history](https://www.racingcircuits.info/north-america/usa/sebring.html)
- **[Zeltweg Airfield](index.html#zeltweg)** · The 2.503 km candidate is too short. Locate both outbound and return legs on the runway, the apron and the 1964 turning points. The nearby Österreichring is a separate venue. [Motor Sport circuit history](https://www.motorsportmagazine.com/database/circuits/zeltweg/)

## First-pass coordinates, checks and attribution

These are WGS84 longitude and latitude pairs in decimal degrees. The new lines follow race direction. The first point on a mapped circuit can be an arbitrary map node. The reconstructions use approximate lap origins. Each new line was checked for closure, repeated vertices, crossings, direction and proximity to its named venue. Lengths sum great-circle segments using a mean Earth radius of 6,371,008.8 m. The original 66 lines retain their earlier local planar estimates. No coordinates were scaled to match published lengths.

- The [OpenStreetMap subset](traces/openstreetmap.geojson) includes both accepted and comparison lines. © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Features record way IDs and database timestamps. Selected ways were joined, trimmed or reversed to follow the required branch. Aintree also includes two inferred connections.
- The Estoril and Jarama centreline adaptations credit Direção-Geral do Território and Comunidad de Madrid respectively under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See individual files for imagery requests and credits. Phoenix and Caesars Palace are research reconstructions based on historic aerials. Their source notes describe use and uncertainty. No source imagery is bundled.
- The [MIT notice](MIT-traces.txt) applies to the original 66 imported traces. Each new feature records its own credit and terms. These lines support map research. Elevation, surface width, barriers and pits require separate evidence.
