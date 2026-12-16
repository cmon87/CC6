# CC6 bron- en objectaudit R00 — 2026-12-15

Productkeuzes: docs/DECISIONS.md. Werkwijze: AGENTS.md. Dit is een blijvend technisch broncontract met historische bronproeven, geen geaccepteerde dataset of opdracht tot integrale nieuwe acquisitie. RD EPSG:28992, bbox [113000,481000,120000,488000], 49 km²; buitengebied later afhankelijk van route en zichtafstand.

## Doel en toetsbare criteria
- Bronaudit per objectcategorie, niet alleen per aanwezige tegel. Vectorobjecten hebben geen vaste pixelresolutie. Bewaar originele geometrie, bron-ID, actuele versie/datum, attributen, CRS en licentie; geen vector-tiles of WMS als primaire objectbron. Maak verschillen tussen geregistreerd, afgeleid en artistiek toegevoegd expliciet.
- PASS voor een regionale extractie vereist bevestigde bbox/CRS, alle pagina's (geen arbitraire paginalimiet als succes), controle van oorspronkelijke identiteit en zo nodig unieke afgeleide snapshot-ID's (geen bronobjecten stilzwijgend verwijderen), overeenstemming met bron-aantal waar beschikbaar, geldige geometrieën, hash en herstelpad. Unknown count, serverfout, ontbrekende laag of beperkte rechten is INCONCLUSIVE/ENV_BLOCKED, nooit 0 objecten als feit. Een complete extractie is niet bewijs van volledige werkelijkheid. Gebruik verwachte aantallen, ruimtelijke spreiding per km², null-attributen en steekproeven tegen beelden.
- Brondata maximaal zinvol voor beeldkwaliteit; renderdetail afzonderlijk. Geen dubbele bronnen downloaden als bestaand identiek bestand bewezen aanwezig is. Geen grote puntwolken of provinciebrede extracten zonder ruimtecheck en aangetoond nut.

## Bronmatrix
| Categorie | Primaire bron / beoogd niveau | Aanvulling / beperking |
|---|---|---|
| Maaiveld, taluds | AHN DTM 0,5 m, meest recente beschikbare inwinning per tegel | 2 m oude gegevens uitsluitend buiten kern of referentie; controle no-data, water, datum, hoogte NAP |
| Hoogte objecten, boomkronen | AHN DSM 0,5 m, CHM=DSM-DTM | PDOK DSM 20 cm vergelijken waar beschikbaar; LAZ-classificaties alleen gericht bij aantoonbaar voordeel; niet simpelweg DSM als terrein |
| Panden | BAG pandgeometrie, bouwjaar, status, gebruik via koppeling | 3DBAG LoD2.2 daken; ondergrond/grondvlakken controleren; geen exacte ramen/gevels gegarandeerd |
| Wegen, voetpaden, fietspaden, pleinen, bermen | BGT wegdeel en ondersteunendwegdeel incl. relevante kruinlijnen, verharding/functie | OSM tags, gemeentelijke verhardingen; controle stoepranden en niveauverschillen |
| Water, bruggen, tunnels, spoor | BGT waterdelen, kunstwerkdelen, overbruggingsdeel, tunneldeel, spoor, waterinrichtingselement | OSM, AHN; brugdek afzonderlijk van water/maaiveld |
| Lichtmasten en lage lichtpunten | Amsterdam openbare lichtpunten, WFS app:amsterdam_ovl_lichtpunten | BGT paal (lichtmast), straatmeubilair (lichtpunt), OSM highway=street_lamp; bouwtype/mastcode bewaren, geen hoogte uit code gokken |
| Overige masten, verkeerslichten, borden, paaltjes | BGT mast, paal, bord, weginrichtingselement | OSM, gemeentelijke bronnen waar beschikbaar |
| Banken, fietsenrekken, bakken, kasten, abri's, roosters | BGT straatmeubilair, bak, kast, put, installatie | Amsterdam beheerobjecten (afvalbakken, roosters etc.), OSM |
| Hekken, muren, hagen | BGT scheiding, vegetatieobject lijn/vlak | Amsterdam hekken, RGB/CIR, OSM |
| Struiken, bossages, gras | BGT begroeidterreindeel + groenobjecten, CIR/RGB en CHM | Niet alleen individuele bomen gebruiken; bewaar onzekere detecties |
| Individuele bomen | Amsterdam openbare stamgegevens (locatie, soort, actuele hoogteklasse, stamdiameterklasse, opkroonhoogte) | BGT vegetatieobject punt/lijn/vlak, CIR/CHM. Groeiplaatsboom vereist FP/MDW; niet gebruiken zonder autorisatie. Ook particuliere bomen reconstrueren uit beelden/hoogte |
| Dakinstallaties, overkappingen, kleine gebouwen | BGT gebouwinstallatie/overigbouwwerk, BAG/3DBAG | RGB, DSM, gericht modelleren |
| Materialen | RGB/CIR 5 cm 2026, BGT verharding/vegetatie, beheerobjecten | Winterse reconstructie en materiaalkaarten; RGB bevat geen nachtlichtmeting |
| OSM | Indien aantoonbaar nodig: volledige extractie van de relevante scope met tags, nodes/ways/relations | Geofabrik Noord-Holland PBF, lokaal afsnijden met Osmium; controle provinciegrens, ODbL. Geen beperkte Overpass-tagselectie als vervanging voor bronextract |

## Officiële documentatie gecontroleerd
- BGT catalogus: https://api.pdok.nl/kadaster/bgt/ogc/v1/collections?f=html ; oudere route https://api.pdok.nl/lv/bgt/ogc/v1/collections?f=html . BGT paal bevat lichtmast, straatmeubilair bevat lichtpunt; mast is andere klasse (o.a. bovenleiding). Historische collecties niet als actueel tellen. Bulkdownload: https://app.pdok.nl/lv/bgt/download-viewer/
- BAG: https://api.pdok.nl/kadaster/bag/ogc/v2/collections?f=html
- AHN: https://www.ahn.nl/dataroom ; AHN6 2025/2026 beschikbaar in delen; exacte lokale jaargang nog bepalen, geen aanname dat heel gebied AHN6 is.
- PDOK 3D: https://api.pdok.nl/kadaster/3d-basisvoorziening/ogc/v1/collections?f=html ; DSM 20 cm: https://www.pdok.nl/-/nieuwe-data-van-de-3d-basisvoorziening-beschikbaar-op-pdok-1
- 3DBAG: https://docs.3dbag.nl/nl/delivery/webservices/ ; huidige lokale dekking/versie nog te selecteren.
- Lichtpunten: https://api.data.amsterdam.nl/v1/docs/datasets/leidingeninfrastructuur.html ; https://api.data.amsterdam.nl/v1/wfs/leidingeninfrastructuur ; app:amsterdam_ovl_lichtpunten, id, geometry, bereikbaar, bouwtype, eigenaar, mastcode. Geen masthoogte/vermogen/kleurtemperatuur in gedocumenteerde velden. Alleen openbare lichtpunten, geen leidingnet downloaden.
- Bomen: https://api.data.amsterdam.nl/v1/wfs/bomen/ ; app:stamgegevens openbaar; groeiplaatsboom FP/MDW.
- Beheerobjecten: https://api.data.amsterdam.nl/v1/wfs/objectenopenbareruimte/ ; groenobjecten, terreindeel, hekken, roosters, waterobjecten, afvalbakken.
- OSM: https://download.geofabrik.de/europe/netherlands/noord-holland.html ; provincie-extract, geen gegarandeerde volledigheid op straatniveau.

## Historische bronproeven R00–R03 (niet actuele status)
R00: 49 BGT collecties ontdekt, 40 samples PASS, BAG sample PASS, 8 gemeentelijke samples PASS. Aantallen uit hits zijn geen bewijs fysieke volledigheid. R01: 5291 gemeentelijke lamprecords, dekking PASS t.o.v. gemelde hits, bron-ID INCONCLUSIVE. R02: eigen snapshot-ID's; BGT paal/straatmeubilair verzameld, onafhankelijke totaaltelling INCONCLUSIVE. R03: historische versies gefilterd in deze twee lagen; selectie PASS; fysieke volledigheid INCONCLUSIVE. Actuele feiten in STATUS en SOURCES. Voor overige BGT-lagen eerst schema en actuele selectie verifiëren. OSM nog NOT_RUN. Volledige ingest voor andere bronnen pas vanuit pilotbehoefte. Zie EXECUTION_PLAN.

Actuele bronidentiteit, dekking, risico's en prioriteit uitsluitend in STATUS, SOURCES en EXECUTION_PLAN. R07 onafhankelijke BGT vergelijking beperkt tot pand/waterdeel binnen regionale bbox; niet herhalen zonder relevante wijziging. Alleen gerichte aanvulling wanneer bestaande bronnen niet volstaan voor plaatsing, beeld of export.
