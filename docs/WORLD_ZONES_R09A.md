# R09A – bestaande wereldzonering

De wereld krijgt voorrang; CRT-proef uitgesteld. Dit is een offline index op de ongewijzigde echte R08/R08A assets, geen nieuwe geometrie of runtime-LOD. Geen VR of WebGL2. R08B blijft release, R07E rollback.

## Resultaat en geometriecontract

De bestaande 500 m pilot-bbox bepaalt het centrum (RD 116737, 484337); de bestaande nauwkeurige RD-oorsprong blijft ongewijzigd. Vierkante zones met buitenmaten 500, 1500, 3000, 7000 en 12000 m, daarna F. Voor driehoek- en gebouwgrenzen krijgt de dichtstgeraakte zone prioriteit; driehoeken worden niet gesplitst. Bounding boxes kunnen conservatief te veel toewijzen. Puntobjecten gebruiken hun anker; volledige model-/schaduwbounds volgen bij integratie. Geen culling of reductie op basis van deze index alleen.

| Zone | Bestaande bronbbox in ring (km²) | Gebouwproxies | Boomankers | R08A lichtrecords |
|---|---:|---:|---:|---:|
| A | 0,25 | 194 | 599 | 344 |
| B | 2 | 1360 | 4340 | 2127 |
| C | 6,75 | 0 | 3612 | 6825 |
| D | 37,238631 | 0 | 0 | 29003 |
| E | 2,761369 | 0 | 0 | 2358 |
| F | 0 | 0 | 0 | 0 |

De zone D buitenmaat is niet identiek aan de bestaande 7 × 7 km bronbbox. 2,761369 km² van die bronbbox valt in E; evenveel ontbreekt binnen D. Geen conclusie over fysieke volledigheid uit bbox-oppervlak. C–E missen gebouwproxies in het huidige pakket, niet noodzakelijk brondata; hergebruik de 63.022 regionale identifiers en bestaande bronnen bij uitwerking. De 194 A-proxies omvatten grensoverschrijdende gebouwen (18); geen gelijkstelling aan een volledige BAG-lijst. R08A extra vegetatie zijn 4.838 A-kandidaten, niet individuele bewezen bomen. Lichtbronnen van de basis en overlay niet optellen.

`config/world_zones_r09a.zip` bevat een compacte byte-index per bronmesh (driehoekvolgorde) of objectlaag (rijvolgorde). Codes 0–5 = A–F. Het rapport bevat aantallen en grensoverschrijdingen; 1.245.465 driehoeken in totaal. R08 oorspronkelijke gebouwbereiken waren vóór filtering; 23 nuloppervlak-dakdriehoeken verdwenen. Gebruik de gecorrigeerde R08A dakbereiken (28.032 driehoeken), zonder oude index of geometrie te herschrijven. Alias voor R08A bomen via oorspronkelijke boomrij.

## Reproductie

Gebruik de reeds lokaal aanwezige, hashgepinde R08 en R08A archieven uit SOURCES. Python 3.12 stdlib; geen installatie of GPU nodig. Kies een nieuwe outputnaam.

```sh
python tools/world_zones_r09a.py WORLD.zip LAYERS.zip zones.zip
python tools/test_world_zones_r09a.py zones.zip
```

In Windows: beide Drive-archieven werkelijk gelezen; bytes, SHA256 en ZIP-CRC PASS. Index CRC, bytewaarden, totalen en 49 km² bbox-verdeling PASS. Drie grens-/fouttests PASS. Bewijs in tools/evidence_zones_r09a.json; bron- en outputhashes in SOURCES. Runtime, zichtbaarheid en native WebGPU NOT_RUN. Niet als filmacceptatie presenteren.

## Volgende stap

R09B: maak de maaiveld-, water-, infrastructuur- en overgangstoets in A/B op de bestaande wereld, behoud de precieze naadcriteria en bronhoogte-onzekerheden. Geen nieuwe bronwerving zonder bewezen tekort voor beeld of geldende gate. Houd doorgaande lijnen en gebouwcontouren heel. Gebruik het zonecontract bij nieuwe afgeleide assets, pas daarna runtime-selectie gecontroleerd toe; toets vaste camera's en LOD-overgang zonder gaten of zichtbare sprongen. Gebouwmodellen volgen van Simon. Geen CRT-uitvoerproef vóór filmfase.
