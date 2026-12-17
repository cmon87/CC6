# R09B – terrein, water en infrastructuur

## Meting op de bestaande wereld

R08 terrein, R08A objectlagen en R07K waterbron zijn op de werkelijke bestanden gelezen, gecontroleerd tegen drie SHA256-hashes en ZIP-CRC. Geen nieuwe bronverwerving, GPU, VR, CRT-proef of productiearchiefwijziging. Exacte bewijsgegevens: `tools/evidence_surface_r09b.json`.

| Criterium | A | B | Bewijsgrens |
|---|---:|---:|---|
| 10 m rasterpunten met land of water | 2500/2500 | 20000/20000 | Rastercentra, geen exhaustieve dekking |
| Waterbron-driehoekzwaartepunten op opgeslagen geschat peil | 7117/7117 | 41015/41042 | Geen officieel peilbewijs |
| Boomankers met landcontact | 599/599 | 4340/4340 | Max 0,77 mm verschil met bestaande mesh |
| Getoetste grondgebonden lichtankers met landcontact | 284/284 | 1917/1917 | Vier B-offsets >5 cm, twee >25 cm |
| Straatobjecten met landcontact | 11/11 | 25/25 | Eén B-offset 29,2 cm |
| Railpunten zonder land, wel water | 11 | 27 | Brug/deksemantiek open, niet omlaag draperen |

De 27 ontbrekende waterzwaartepunten in B komen uit brontriangles met samen 0,0000056343 m² oppervlak, maximaal 0,0000006742 m² per driehoek. Dit is geen gemeten gatoppervlak. Geen kostbare hertriangulatie enkel hiervoor; strikte geometrie-/absolute hoogte-gates blijven open. Geen algemene waterpeilronde. De bestaande rasterbasis voldoet binnen de afgebakende steekproef; niet verwarren met beeldacceptatie.

De twee grootste afwijkingen bij lokale lampen hebben in R08A een ongeldige oorspronkelijke grondmeting (valid=0), 40,49 en 30,94 cm verschil. De abri wijkt 29,23 cm af. Gebruik de concrete IDs in het bewijs, toets lokale AHN/wegdek en eventuele brugsemantiek vóór positiecorrectie. Geen automatische snap van lampen/abri/rails. Legacy wegmasker is een bestaande gebakken textuurlaag; R07K heeft geen actuele afzonderlijke wegpolygonen in het centrale vectorbestand. Onderzoek eerst bestaande weg-/terreingegevens en actuele bronbewijs uit R06/legacy voordat nieuwe bronnen nodig zijn.

## Echte maar kleine naadreparatie

De historische 2 m rand in B heeft twee Y-waarden met 0,108540 mm verschil. De correctiekandidaat gebruikt de bestaande gedeelde hoogte, niet een verzonnen AHN-meting. `tools/repair_seam_r09b.py` verifieert de inputhash, exacte vertex en incidentie; de kandidaat wijzigt één float (Y), geen andere bytes. Twee losse randen worden één exact gekoppelde rand (incidentie 2); lokale ongepaarde randen dalen van 3 naar 1, geen nieuwe nonmanifold rand in betrokken set. XZ, indices en materialen ongewijzigd. De oorspronkelijke GLB, het archief, releasepointer en R07E blijven intact. Kandidaat lokaal gegenereerd en hash teruggelezen; kan bit-identiek worden herbouwd. Nog geen staging of volledige globale naadtoets/natieve acceptatie.

## Reproductie (bestaande archieven, geen GPU)

```sh
python tools/audit_surface_r09b.py WORLD.zip LAYERS.zip K.zip audit.json
python tools/repair_seam_r09b.py WORLD.zip candidate.glb seam.json
python tools/test_surface_r09b.py candidate.glb seam.json
```

Gebruik exacte archieven uit SOURCES. Geef nieuwe uitvoernamen; script weigert overschrijven. Drie CPU regressiechecks plus kandidaat-hash/naadcontrole PASS op Windows. Het contract en bewijs zijn geregistreerd in SOURCES.world_surface_r09b. Bestaande volledige brondecode, absolute hoogte, materiaal/road-coverage en native WebGPU-gates blijven open. Geen visuele claim.

## Vervolg R09B

Rendement: uitsluitend A/B volgens DECISIONS; buiten scope overslaan. Geen volledige terrein- of waterherbouw. Inspecteer de vijf >5 cm licht-/straatobjectafwijkingen gericht en bepaal de echte brug-/dekondersteuning van de 38 railpunten. Hergebruik actuele beschikbare weggegevens voor één centrale terreinmateriaal-/infrastructuurlaag; ontbrekende actuele wegdata alleen gericht verwerven indien aantoonbaar nodig. Pas de kleinste herstelbatch toe, bundel de latere native WebGPU-validatie. Gebouwintegratie R09C mag voorbereid worden zonder reeds geaccepteerde bronnen te wijzigen.
