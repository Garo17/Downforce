# Circuito del Jarama

| GeoJSON | World Championship Grands Prix | Orthophoto | Vertices | Trace length | Published lap length |
| --- | --- | --- | ---: | ---: | ---: |
| [1967–1979](jarama_1967-1979.geojson) | 1968, 1970, 1972, 1974, 1976–1979 | [Madrid 1975, 50 cm][1975] | 777 | 3.514 km | 3.404 km |
| [1980–1986](jarama_1980-1986.geojson) | 1981 | [Madrid 1980, 36 cm][1980] | 725 | 3.349 km | 3.312 km |

The 1980 image shows the rebuilt Bugatti section before the 1981 Grand Prix. The 1980 race lost its championship status. The 1990 extension and first-corner revision fall outside Jarama's F1 years. [Circuit history][layouts] · [FIA Spanish Grand Prix record][fia]

## Sources and method

The 1975 orthophoto is credited to Comunidad de Madrid and the Comisión de Planeamiento y Coordinación del Área Metropolitana de Madrid. The 1980 orthophoto is credited to Comunidad de Madrid. Both datasets are available under [CC BY 4.0][cc]. Each GeoJSON includes its catalog record, attribution and WMS request.

The two georeferenced 850 × 1133 images use the same longitude and latitude extent from −3.5912, 40.6108 to −3.5811, 40.6210. The lines interpolate visible pavement midpoints. The archive uses 3.314 km for the 1981 lap.

## Checks and limitations

- The 1975 overlay and 1980 overlay were visually checked against the pavement, including the two Bugatti alignments.
- Both lines are simple closed clockwise loops. Their longest segments are 5.4 m and 5.5 m, respectively. The lap origin is approximate and sits on the pit straight.
- The original centerline runs 110 m (3.2%) longer than the FIA homologation length. Jarama's operator also gives 3.432 km for the original physical track. The digitized centerline is about 82 m longer than that figure. The available sources establish the two historical reference lengths. The cause of the residual difference is unresolved. [Jarama operator history][race]
- The revised centerline runs 37 m (1.1%) longer than the FIA's 3.312 km figure for 1981. Some circuit histories give 3.314 km. Both traces retain their image-derived geography and are approximate historical centerlines. [FIA Spanish Grand Prix record][fia] · [Circuit history][layouts]

[1975]: https://idem.comunidad.madrid/catalogocartografia/catalogocartografia/api/records/spacm_vuelo1975_50cm
[1980]: https://idem.comunidad.madrid/catalogocartografia/catalogocartografia/api/records/spacm_vuelo1980_36cm
[cc]: https://creativecommons.org/licenses/by/4.0/
[race]: https://www.jarama.org/el-circuito/historia-del-jarama
[layouts]: https://www.racingcircuits.info/europe/spain/jarama.html
[fia]: https://www.fia.com/sites/default/files/media_kit_eng.pdf#page=58
