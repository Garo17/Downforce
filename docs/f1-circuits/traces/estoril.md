# Estoril 1984–1993

[Download the clockwise WGS84 centerline](estoril_1984-1993.geojson)

This is the original Formula 1 alignment used at the 1989 Portuguese Grand Prix. The circuit operator records that the first alignment change in 1994 introduced the Variante (Gancho) in place of Curva do Tanque. The summer 1995 orthophoto shows both branches and retains the original first two turns and long Parabólica. The new chicane is the narrow interior S in the northwest. The historic lap follows the wider, outer left-hand Tanque bend. [Circuit operator history](https://www.circuito-estoril.pt/en/history/) · [Original layout diagram by Mazzo96, public domain](https://commons.wikimedia.org/wiki/File:Circuit_Estoril_1984-1993.png)

Digitized 163 pavement-center points from the georeferenced 1 m false-color imagery and interpolated them into a continuous lap. The conversion uses the WMS request's EPSG:4326 bounding box and pixel centers. The 949-vertex lap measures **4,343 m** by summed haversine distances and has a 5.3 m maximum segment. The project register uses 4,349 m. StatsF1 rounds this to 4,350 m. The coordinates use the map scale directly. The approximate lap origin uses the existing trace's start position on the pit straight, projected onto the visible pavement centerline. The exact position of the 1989 timing stripe and the image's absolute positional uncertainty were not independently surveyed. [1989 race distance and direction](https://www.statsf1.com/en/circuit-estoril.aspx) · [Reference for the approximate lap origin](https://git.novox.be/jschoubben/f1-circuits/raw/branch/master/circuits/portugal/estoril/aut%C3%B3dromo-do-estoril/1984-1993.geo.json)

| Feature | Longitude | Latitude |
| --- | ---: | ---: |
| Main straight, approximate lap origin | -9.3930739 | 38.7490198 |
| Original first-turn approach | -9.3947535 | 38.7461610 |
| Eastern infield hairpin entry | -9.3913597 | 38.7530330 |
| Original Curva do Tanque | -9.3962606 | 38.7535470 |
| Parabólica, northern edge of lap | -9.3911412 | 38.7558287 |

Imagery and its digitized derivative use **Direção-Geral do Território, Ortofotos 1 m – Portugal Continental – 1995, CC BY 4.0**. [DGT dataset and licence](https://dados.gov.pt/en/datasets/ortofotos-1-m-portugal-continental-1995) · [Exact source image request](https://cartografia.dgterritorio.gov.pt/wms/ortos1995?FORMAT=image/png&VERSION=1.1.1&SERVICE=WMS&REQUEST=GetMap&LAYERS=Ortos1995-FalsaCor&STYLES=&SRS=EPSG:4326&WIDTH=1130&HEIGHT=1630&BBOX=-9.3992,38.7430,-9.3862,38.7577)
