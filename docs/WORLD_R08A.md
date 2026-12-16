# R08A · winter, verlichting en koppeling van panden

Eén kandidaat binnen R08. De geometrie, het water en de gebakken ondergrond blijven bytegelijk aan [R08](WORLD_R08.md). Gebruik deze start voor de aanvullende lagen. Vier gecontroleerde bestanden, dezelfde Babylon 9.40.0, geen wijziging van de beheerder, releasepointer, lokale checkout of R07E.

## Start en herstel

Vervang SHA door de kandidaatcommit die het manifest bevat. Gebruik op het toestel één keer

```sh
cd ~/CC6 && git fetch --no-tags origin candidate/migration-r00 && git show SHA:tools/start_r08a.py | python - SHA
```

De starter controleert origin, afstamming, reserve van 30 GB plus 200 MB, bestandsnamen en hashes. Hij opent de lokale kandidaat in Chrome met #test. Alleen ontbrekende pakketten worden via rclone uit drive:CC6/evidence hersteld naar Documents/CC6/derived/geodata. Basis R08 blijft op zijn eigen pad. De aanvullende laag van 5.758.407 bytes komt onder R08A. Bestaande afwijkende bestanden blijven behouden en blokkeren de start. Geen registratiebestand of CC5.1 nodig op de telefoon. Stop met Ctrl+C in deze sessie. De updatepagina op 127.0.0.1:8790 houdt R07E beschikbaar. De eerdere R08 start blijft reproduceerbaar op 2cc0fd42886c9411dee3a75b69a9349df96fa461.

## Pandkoppeling

Het register staat in het archief CC6_R08A_PANDEN_c04159e64642.zip. Importeer CC6_R08A_PANDEN.csv met puntkomma als scheidingsteken en behandel alle ID velden als tekst. Het bevat 63.022 actieve BGT panden binnen de bestaande selectie. De eerste 1.554 hebben r08_volume gelijk aan 1. Tik in de wereld op een dak om de CC6 code, BAG code en BGT code te zien. De uitvoer is selecteerbaar.

- cc6_id is CC6P gevolgd door de eerste zestien hextekens van SHA256 over UTF8 van NL.IMGeo/ plus het exacte BGT lokaalID, in hoofdletters weergegeven. Stabiel bij herordening. Een vervangen BGT identiteit vraagt controle van de relatie.
- bag_pand_id bewaart alle zestien cijfers. bag_zoekcode is de afgeleide sleutel NL.IMBAG.Pand. met dit nummer. Deze sleutel ondersteunt zoeken naar 3DBAG gegevens. Beschikbaarheid of overeenkomst met een bepaald model is daarmee onbewezen.
- Lever per model de CC6 code of BAG code en de stabiele model_id volgens het centrale assetcontract. Laat de originele tabel intact. Controleer footprint, eenheden, assen, grondcontact, schaal, rotatie, bron, rechten en versie vóór plaatsing. Geen nieuwe gebouwen, gevels of automatische vervangingen.
- De dakindex in layers.json volgt de driehoeken na export. 23 ontaarde driehoeken vervielen bij R08. De builder toetst volgorde en XZ per overgebleven driehoek en hoogte binnen 1 mm. Een afwijkend register of andere geometrie blokkeert de bouw.

## Herkomst en grenzen

De invoer staat per bestand met Drive ID en SHA256 in config/world_r08a.json. De aanvullende laag bevat layers.json, atlas.png en near.bin. Lokale assen X oost, Y omhoog en Z zuid in meters zoals R08. Geen oude maaiveldhoogtes overnemen.

- R04 levert 8.551 behouden boomplaatsingen met zes categorieën. CC5.1, cc5_labs_world.tgz, labs/world/r25/web levert de oorspronkelijke winteratlas, 3D buffers en metadata uit bomen_atlas_r30 en bomen3d_r30. Zeven van elf modellen gebruikt. Schaal op werkelijke modelhoogte en zichtbare atlasrijen. Dichtbij 3D, verder twee gekruiste vlakken. Modelkeuze blijft een benadering.
- GDAL leest de twee rasters van 50 cm uit R07L in EPSG 28992. Handhaaf maskers, CIR en hoogtesteun. Per 4 m vak minimaal 12 kroonpixels vanaf 2,5 m. Per 2 m vak minimaal vijf lage pixels vanaf 45 cm. Gebruik de hoogste ondersteunde pixel op terrein. Sluit nabije boomposities uit met een straal afhankelijk van de boomhoogte, voor lage begroeiing 1 m. De 691 oude clusterobjecten vervallen. Uitkomsten zijn vegetatievakken in 1,44 km². Lage begroeiing gebruikt een verbrede wintervorm. Soort, dichtheid en exacte zichtbaarheid zijn onzeker.
- BGT paal en straatmeubilair plus Amsterdam OVL leveren 40.657 lichtrecords. Per record één lichtvorm. 139 paren binnen 30 cm blijven expliciet onzeker, waaronder mogelijk meerdere bronnen op één positie. 19 grondhoogtes voor lichtpunten benaderd. Hoofdweg, lokaal en pad volgens echte R04 plaatsingsmatches binnen 1 m. Voor 10.884 masten ontbreekt die klasse. Gebruik een voorlopige mast. De 35.597 oudere punten van lampen_r28.bin dienen ter vergelijking. 7.956 liggen verder dan 3 m van de huidige punten. Geen ongecontroleerde optelling.
- Amsterdam WFS amsterdam_ovl_bovengrondse_kabels geeft 4.946 resultaten bij count en uitlezing. Hiervan 1.634 spandraden. Koppel 2.253 lampen aan 1.455 lijnen binnen 25 cm met controle op ambiguïteit. De rest van de 2.512 hanglampen gebruikt oude of afgeleide lijnen. Neem kabelhoogte in cm boven lokaal terrein over waar gekoppeld. Hoogtenauwkeurigheid onbekend. Bevestiging aan paal of gevel, vorm van de armaturen, montage van spots en val van 55 cm zijn schattingen. De gebakken lichtvlekken van R08 volgen nog de oude selectie.
- Louwesweg toetsstrook in RD van X 116595 tot 116845 binnen 26 m van Y = 484452 + 0,094 × (X − 116600). Negen gemeentelijke spandraden dragen elk twee lichtpunten. Acht op 10 m, één op 8 m. Zes lokale masten en vier lage padmasten apart. Gemodelleerd lichtcentrum minimaal 1,335 m boven het hoogste getoetste contactpunt bij aangenomen 6 m rijdraadhoogte. Geen fysieke vrijgavemeting of uitspraak over de hele straat.
- CC5.1 spoor.json levert 42 actieve tramlijnen als BGT lijnstukken met twee rails per stuk en rijdraad, 40 hoogtepunten geïnterpoleerd of geschat. Overige bovenleidingen en 489 palen uit R08 blijven voorlopig. 105 verkeerslichten als statische vormen. BGT levert aanvullend 37 regelinstallatiepalen, 405 abri’s, 12 haltepalen en 66 reclamezuilen. 19 abrihoeken uit palen_r30.json. De busstops lijst in R04 is leeg. Abri’s bewijzen geen dienstregeling, haltefunctie of reclame. Exacte reclamedragers, actuele haltegegevens, volledige tramdekking en armaturen vragen gerichte broncontrole.

## Toets en acceptatie

Reproduceer offline met /usr/bin/python3 tools/world_r08a.py INPUT NIEUW. Gebruik de bestandsnamen uit config/world_r08a.json. De builder vereist de R08 modules, NumPy, SciPy, GDAL, GEOS, Pillow en lxml. Uitvoer en tests staan in tools/evidence_r08a.json. Controleer de archiefhash en voer tools/test_world_r08a.py uit met wereldarchief en laagarchief. Voer node tools/test_ui_r08a.cjs uit. Gebruik voor node tools/test_geometry_r08a.cjs als argumenten de geverifieerde babylon.js en een map met instances.json, layers.json en near.bin uit de pakketten. NullEngine controleert constructie en matrices zonder GPU of beeld.

Op de S25 één CC6_R08A_NATIVE bundel met twee onafhankelijke backendproeven en zeven beelden per backend. Controleer Git, hashes, omgeving, foutlog, canvas en uitlezing, actieve batches, cameradekking, laadduur, intervallen, beschikbare geheugendata en accustatus. Vergelijk de vier R08 kaders en de drie detailbeelden. Eis zichtbare bossages en kroonvormen zonder zweven, juiste schaal en onderscheid tussen hanglampen, padverlichting en spots. Controleer ID selectie op daken, bediening, naden, oever en overgang, lichtvlekken en objectoverlap. Frustum en aantallen bewijzen geen zichtbaarheid achter andere objecten. Ontbrekend bewijs blijft open. Geen visuele, film of VR180 acceptatie op basis van deze structurele tests.
