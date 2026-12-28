# Phoenix Street Circuit · 1989–1990

[Open GeoJSON](phoenix_1989-1990.geojson)

The GeoJSON contains a closed WGS84 [longitude, latitude] LineString for the original downtown Formula One course. It has 76 vertices including closure and measures **3.843 km** by summed great-circle segments with a mean Earth radius of 6,371,008.8 m. The reported period distance is **3.800 km**. The difference is 43 m (+1.13%).

The line starts eastbound on West Jefferson Street near South 4th Avenue, at `[-112.078947, 33.447128]`. The schematic places the timing line around this part of Jefferson. Its precise painted position remains unverified.

The route goes south on South 1st Street, east on East Madison Street, north on the former South 2nd Street, then east on the original Jefferson curve. It goes north on 5th Street to Monroe Street, west to 3rd Street, south to Washington Street, then west to 3rd Avenue. It loops north to Adams Street and west to 5th Avenue, returns south to Washington, then curves through the parking block between 6th and 7th Avenues to rejoin West Jefferson. This matches the anti-clockwise 1989–90 street sequence. The prior 4.083 km file extended the first block south to Jackson Street, a street used by the 1991 layout.

### Geographic method

I digitized the 1986 street centrelines in the Flood Control District of Maricopa County's georeferenced aerial. The 1,465 × 700 px export uses EPSG:3857 with bounds `-12477078.146327877, 3954467.248521443, -12475207.978882551, 3955360.8438878106` (west, south, east, north). I interpolated each picked point within that extent and inversely projected it to WGS84. No distance scaling was applied. I checked alignment at surviving intersections against the City of Phoenix street centreline layer.

The 1986 photograph shows the former Madison/2nd Street block and the old Jefferson curve. The pre-race aerial has no temporary course barriers. The linking radius through the western parking block, intersection corner radii and timing line are estimates based on the historical route map, available street space and period descriptions. Semi-rectification and differences between the street centreline and the course through its barriers affect the measured length. Treat the coordinates as a map reconstruction.

### References and attribution

- 1989–90 route, direction and reported distance. The course map shows the relative timing-line and western-loop geometry. [RacingCircuits.info](https://www.racingcircuits.info/north-america/usa/phoenix-street-circuit.html) · [1989–90 diagram](https://www.racingcircuits.info/assets/images/maps/North%20America/USA/Phoenix%20Street/Phoenix-Streets-1989.png)
- Independent street sequence for 1989–90 and 1991. [Guido de Carli](https://www.gdecarli.it/php2/circuit.php?var1=1994&var2=2)
- Contemporary report of the 2.36-mile downtown course. [Los Angeles Times, June 3, 1989](https://www.latimes.com/archives/la-xpm-1989-06-03-sp-983-story.html)
- Georeferenced 1986 aerial photography, Flood Control District of Maricopa County, collected by Rupp Aerial Photography, Inc. and georeferenced by the district. The public service gives no explicit open reuse license. Only independently recorded course coordinates are included. [1986 aerial service](https://gis.maricopa.gov/imagery/rest/services/Aerial1986Jan1986DecMosaic/MapServer) · [Exact export](<https://gis.maricopa.gov/imagery/rest/services/Aerial1986Jan1986DecMosaic/MapServer/export?bbox=-12477078.146327877,3954467.248521443,-12475207.978882551,3955360.8438878106&bboxSR=3857&imageSR=3857&size=1465,700&dpi=96&format=png32&transparent=false&f=image>) · [County data conditions](https://www.maricopacountyaz.org/GIS/GIS-Open-Data-And-Requests.html)
- Present-day centreline cross-check, City of Phoenix Street Transportation Department (STR-GIS). [Street centerlines](https://maps.phoenix.gov/pub/rest/services/Public/STR_StreetCenterline/MapServer/0)
- Convention-center construction changed Jefferson Street later. [ASU Library strip maps](https://lib.asu.edu/news/new-map-collection-and-index-strip-maps-central-phoenix)

