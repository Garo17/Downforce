# Caesars Palace Grand Prix · 1981–1982

[Open GeoJSON](caesars-palace_1981-1982.geojson)

The GeoJSON is an approximate centreline for the 14-turn Formula One layout, including all of the infield switchbacks. It contains 91 vertices including closure and measures **3.683 km** by summed great-circle segments. The reported distance is **3.650 km**, a difference of approximately 33 m (0.9%). The line closes at `[-115.176378, 36.118110]` on the southern straight and initially travels east-northeast toward Turn 1. The timing stripe is estimated from the course diagram.

### Sources and method

A USGS National High Altitude Photography scan dated June 19, 1983 shows the complete paved F1 course footprint. The track visible in it includes the internal loops dropped for the October 1983 CART race. The 1981–82 turn sequence and pit lane in the RacingCircuits.info plan identify the intended line through the visible asphalt. The southern approach crosses building shadow and parked cars, so the line there is interpolated along the visible straight between the final turn and Turn 1. [USGS crop on Commons](https://commons.wikimedia.org/wiki/File:Caesars_Palace_Grand_Prix_circuit_aerial_photo_1983-06-19.jpg) · [1981–82 course plan and CART comparison](https://www.racingcircuits.info/north-america/usa/caesars-palace.html) · [Independent F1 and CART history](https://www.gdecarli.it/php2/circuit.php?var1=1903&var2=2)

The Commons crop is unlabeled in image coordinates. I retrieved the complete frame `NC1NHAP830081143` through the Esri/USGS historical imagery index, assembled its native 3,360 × 3,033 MRF tiles, and registered the high-resolution crop against the full frame by grayscale image correlation. The original film margin confirms the 1983-06-19 date. [USGS NHAP program](https://www.usgs.gov/centers/eros/science/usgs-eros-archive-aerial-photography-national-high-altitude-photography-nhap?qt-science_center_objects=0) · [Esri index](https://www.arcgis.com/home/item.html?id=b6c87e7a561e42229473bff2bfbe054a) · [Exact index feature](https://services8.arcgis.com/joda3ARQ9znLf0hf/arcgis/rest/services/HistoricalImagery1/FeatureServer/0/38015) · [Full frame MRF](https://s3.amazonaws.com/usgs.historical.imagery/H02/5MGY/5MGY05012/NC1NHAP830081143.mrf)

The local 1983 reference is the native-pixel rectangle `[1400, 1350, 650, 580]` (left, top, width, height), rotated counterclockwise by 90° and expanded by 2× to 1,160 × 1,300 px. For the Commons crop position `(u,v)`, the matching local 1983 position is approximately `(392 + 0.6 × (u−210), 850 + 0.6 × (v−210))`. The correlation score was 0.915.

I used a least-squares similarity transform from the local 1983 reference to the georeferenced Clark County GIS 1990 imagery export. It uses a 1,200 × 1398 px raster with EPSG:3857 bounds `-12822446.86651401, 4316319.264425824, -12820554.435170524, 4318523.946940986` (west, south, east, north). The five alignment points and pixel residuals are below. Route length was computed only after registration. [County imagery layer](https://www.arcgis.com/home/item.html?id=7368814352ef454e9ff78c36214c101e) · [Exact county export](<https://maps.clarkcountynv.gov/arcgis_images/rest/services/CACHED/imagesOrtho90/MapServer/export?bbox=-12822446.86651401,4316319.264425824,-12820554.435170524,4318523.946940986&bboxSR=3857&imageSR=3857&size=1200,1398&dpi=96&format=jpg&transparent=false&f=image>)

| Ground control | 1983 local pixel | 1990 county pixel | Residual in county pixels |
| --- | ---: | ---: | ---: |
| I-15 / Spring Mountain Road | 255, 590 | 374, 331 | 12.5 |
| Railroad / Spring Mountain Road | 351, 602 | 584, 349 | 17.8 |
| Las Vegas Boulevard / Spring Mountain Road | 632, 611 | 1160, 391 | 25.5 |
| I-15 / Flamingo Road | 249, 1048 | 373, 1345 | 20.1 |
| Las Vegas Boulevard / Flamingo Road | 503, 1059 | 925, 1329 | 11.9 |

The fit has a 23 m RMS residual and a 32 m maximum residual at these five controls. Local accuracy can differ because the original aerial is a raw single frame and interchange alignments may have changed. These coordinates support a historical map overlay. Exact barrier geometry and paint markings remain unverified.

The USGS film is public domain and credited to the USGS National High Altitude Photography program. Clark County GIS supplied the comparison map. The GeoJSON contains independently digitized course coordinates. No map or aerial image is included in this deliverable.

