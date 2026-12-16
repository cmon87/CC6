# CC6 — auditbesluiten 2026-12-15
Alle 12 rondes ingevuld door Simon. Dit document beschrijft de productkeuzes; AGENTS.md bevat de werkwijze. Technieken zijn doelen, geen bewezen implementaties.

## 1 Projectdoel
Reguliere film en VR vanuit één project; third person; vaste vliegroute, vrij rondkijken binnen VR-opname; bestaande verhaallijn cinematografisch verbeteren; maximale definitieve beeldkwaliteit ongeacht rendertijd.
## 2 Wereld
Wereld en detailzones volgens het aanvullende besluit van 17 december 2026; 49 km² bestaande bronbasis blijft behouden. Visuele overtuiging boven geografische exactheid; winternacht met plaatselijke sneeuw; bewezen terrein behouden waar zinvol, opnieuw opbouwen bij betere bronnen.
## 3 Geodata
5 cm RGB als bron voor winterse grondtextures; CIR + AHN + BGT voor vegetatiedetectie; alleen relevante actuele bruikbare bronnen; GDAL centrale offline voorbewerking buiten Babylon; natuurlijke vegetatievariatie en realistische hoogtes; AI voor materiaal, sneeuw, details en analyse met kwaliteitscontrole; actieve bronnen lokaal, overige op Drive.
## 4 Modellen
Alle ruimteschepen opnieuw selecteren/vervangen, met uitzondering van de selectie van D2 die Simon zelf levert (zie aanvullend besluit); Imperator D1/D2 opnieuw opbouwen; bestaande gevalideerde D2-simulatie behouden waar overdraagbaar, VFX verbeteren; RADION en beschadigde gebouwen selectief behouden/verbeteren; geografische gebouwbasis met Nederlandse gevels/ramen/materialen; beste winterbomen, schaal en variatie; adaptieve LOD, gedeelde materialen, compressie zonder merkbaar verlies; Blender voor modelbewerking, UV, baking, optimalisatie; alleen gebruikte/geplande VFX/textures lokaal.
## 5 Renderer
Stabiele Babylon.js na compatibiliteitstest, gepinde versie volgens actuele STATUS en releaseconfiguratie; WebGPU primair, WebGL2 gevalideerde fallback; schone modulaire renderer met bewezen hergebruik; preview/VR/filmprofielen dezelfde wereld; resolutie na tests; PBR/HDR/indirect licht/schaduwen/reflecties/volumetrie/post; lokaal laden en vooruitladen langs route; dependencies lokaal gepind; S25 primair, externe rekencapaciteit alleen bij voordeel; nieuwe technieken gecontroleerd invoeren.
## 6 Atmosfeer
Hybride volumetrische wolken, gebakken volumes en LOD; fysisch geïnspireerde verstrooiing/perspectief; hybride gebakken/dynamische verlichting met echte bronnen en artistieke correcties; gebakken indirect licht + lokale dynamiek; omgevingskaarten en lokale reflecties; sneeuwmaskers/baking/materiaalshaders; variabele ramen (bezetting, temperatuur, sterkte, uitstraling); explosies/lasers verlichten nabije wolken/rook/terrein/gebouwen; diepteafhankelijke post tijdens render, andere waar passend achteraf; filmisch fotorealisme met diepe zwartwaarden/natuurlijke contrasten; vaste camera's en filmreferenties.
## 7 Cinematografie
Eén ononderbroken shot; bestaande route als basis verbeteren; vloeiende dynamische third-personcamera rond hero; trage D1-onthulling met schaal/diepte; langdurige dropshipstroom met variatie, afstanden, inhalen; D2 laser/destructie/rook/brand/crash op afstand verbeteren; verbeterde RADION-cirkelvlucht; cockpitfase verwijderen; muziek stuurt momenten; centrale tijdlijn voor camera/animatie/VFX/licht/audio; meerdere film-fps-exportprofielen; stereoscopische VR180 primair. Vrij rondkijken binnen opgenomen veld, geen vrije translatie.
## 8 Audio
Bestaande soundtrack primair; gebruikte/geselecteerde SFX; objectgebaseerd 3D, binaurale en ambisonische uitvoer; luisteraar bij camera; afstand/Doppler/luchtabsorptie/vertraging waar passend; selectieve 8D-passages; centrale tijdlijn, afzonderlijke mix; D2 gelaagd laser/breuken/explosies/brand/crash/afstand; AI voor generatie/herstel/kwaliteit; stereo film en hoofdrotatie-afhankelijke VR180-audio (spelercompatibiliteit nog testen).
## 9 Interface
Nieuwe compacte donkere Blender-geïnspireerde UI; centrale werkruimtes wereld/modellen/VFX/audio/film; vrije inspectiecamera joystick/aanraking/optionele gyro; live preview/herstelbare profielen; lagen aan/uit en A/B; play/pauze/spoelen/frame-voor-frame/markeringen; verborgen diagnose GPU/geheugen/frametijden/laden/fouten; één Termux-startcommando naar Chrome; interface-export met profielen/voortgang/hervatten; Git-standaarden en lokale gebruikersprofielen.
## 10 Opslag
Documents/CC6 vaste categorieën; gecontroleerd verplaatsen na bron/bestemming/back-up; unieke overbodige bestanden op Drive, geverifieerde lokale duplicaten verwijderen; volledige 7 × 7 km RGB/CIR lokaal plus Drive; automatisch detecteren/herstellen met hash; caches veilig automatisch opruimen; minimaal 30 GB vrij; incrementele back-up na validatie; eindfilm archiveren en frames pas na verificatie opruimen; scripts via Git/tijdelijke Drive-map, één commando, tijdelijk exemplaar na succes weg; SHA256 deduplicatie; CC5.1 pas verwijderen na migratie/back-up/herstelcontrole.
## 11 Ontwikkeling
Centrale regie, gedeelde status, gespecialiseerde uitvoerders; dynamisch ChatGPT/Codex/Claude/Work naar rendement; intensieve AI bij architectuur, hardnekkige problemen en esthetiek; compacte status en gerichte inspectie; gedeelde renderer/standaarden; S25 primair, pc waar beter; extern alleen aantoonbaar voordeel, gratis waar mogelijk; betaald alleen expliciete toestemming; zelfstandige veilige beslissingen, wezenlijke keuzes/risico voorleggen; nieuwe technieken geïsoleerd toetsen; automatiseren via scripts/validators/lokale toolchain; Git-overdracht.
## 12 Governance
Main geaccepteerd, één integratiekandidaat; AGENTS gezaghebbend; project- en moduleversies gekoppeld aan commit; promotie na acceptatie en nodige visuele goedkeuring; regressies/rollback; Render Validation Standard; PASS/PROJECT_FAIL/ENV_BLOCKED/INCONCLUSIVE/NOT_RUN; hertest alleen relevant; Simon accepteert wezenlijke esthetiek; geen chatrenderpogingen zolang blokkade bestaat; na twee onvoldoende pogingen aanpak heroverwegen; rollback via Git/manifest/profiel; compacte status; CC3/4/5 read-only archief; migratie pas klaar na assetverificatie, back-up, hersteltest, werkende basis en rapport.

## Uitwerking door REGIE
Git-werkmap privé Termux naast publieke Documents/CC6 assetroot; pad configureerbaar. VR180 vooraf gerenderd; 3D-realtime alleen preview/inspectie. D2-compatibiliteit expliciet testen; geen automatische overname oude mesh. 30 GB is ondergrens naast voorspelde tijdelijke ruimte. Technische uitvoering en actuele bewijsgrenzen staan in STATUS. De huidige 7 × 7 km bronbegrenzing staat in config/region_r01.json; dit is geen verplichte uniforme renderzone; dekking, native acceptatie per wijziging, exports/fps/resolutie en VR-speler blijven afzonderlijk te toetsen. Geen betaalde dienst gekozen.

## Aanvullend besluit Simon — D2
Simon levert later zelf het nieuwe D2-model. De nieuwe mesh hoeft nu niet geselecteerd, gebouwd of gezocht te worden. De bestaande R36-fysica en VFX-referenties blijven bewaard; pas na ontvangst van het model wordt compatibiliteit getoetst. Dit wijzigt niet de eerdere D2-kwaliteitsdoelen of de rest van de modelkeuzes.

## Aanvullende besluiten Simon — afdaling en dropships (15 december 2026)

- Na de hoge D1-onthulling daalt de hero nagenoeg verticaal af, eventueel onder een kleine hoek, rechtstreeks richting de omgeving van RADION. Geen lange horizontale stadsroute of omweg zoals CC5.1 V39. In de buurt van RADION sterk afremmen en vloeiend overgaan in een cirkelvlucht boven RADION; geen landing of cockpitfase. De exacte aanvliegzijde, hoogte, straal, snelheid en timing zijn nog open.
- S03: dropships zijn al onderweg; zij zijn vóór de duik van S04 nog niet zichtbaar. Geen verplichte zichtbare hangaarlancering of start van de vloot op S03.
- Tijdens de steile afdaling haalt de hero dropships in. Toon meerdere herkenbare manoeuvres, bijvoorbeeld zigzaggend en rollend tussen de schepen. Twee of drie dropships krijgen een filmische near miss zonder botsing met de hero; meerdere schepen moeten tijdens het inhalen mooi en voldoende lang leesbaar in beeld zijn. Het inhalen hoeft niet snel: relatieve snelheden, afstanden, aantal overige passages en precieze choreografie volgen uit proefbeelden, niet uit vooraf gekozen maximumsnelheid.
- Camerawerk is een wezenlijk onderdeel van deze scène: één doorlopend third-personshot, met vloeiende dynamische standpunten die de schaal, diepte, manoeuvres en nabije passages overtuigend laten zien. Hero-roll hoeft niet door de camera te worden gekopieerd; filmische framing, zichtbaarheid, botsingsvrije camera en VR180-comfort afzonderlijk toetsen. Geen definitieve camera-afstand of rolhoek gekozen.
- Bewolking blijft een dragend onderdeel van de bestaande verhaallijn en atmosfeer: D1-onthulling, duik/doorbraak en wisselend zicht tijdens de afdaling. Exacte wolkenlagen en timing nog uitwerken. De D2-scène en bestaande audio/filmdoelen blijven behouden.
- Geografisch gevolg: RADION en de directe aanvlieg- en cirkelzone krijgen de hoogste detailprioriteit; de bestaande centrale 7 × 7 km bronbasis blijft ongewijzigd. De nieuwe zonering en de zichtbaarheid van onder meer de D2-crashzone volgen het aanvullende besluit van 17 december. De historische V39-route is niet maatgevend voor de benodigde oostelijke uitbreiding. Geen extra bronwerving daarvoor zonder nieuwe dekkingstoets.
- Het definitieve volledige storyboard is nog niet geaccepteerd. Zie docs/STORYBOARD_R01.md voor de voorlopige scène-indeling en open choreografievragen. Bovenstaande keuzes zijn leidend; oude draaiboeken zijn uitsluitend referentie.

## Aanvullend besluit Simon — water en REGIE prioriteit (16 december 2026)

- Water: kies een representatieve gemiddelde stand. Gebruik beschikbare peilgegevens indien bruikbaar; anders een gecontroleerde schatting uit omgeving en oeverhoogtes, met onderlinge samenhang voor verbonden water en onderscheid tussen peilgebieden. Geen oeverhoogte of DSM als gemeten waterpeil presenteren. Leg per object waarde, NAP-referentie, methode, bron en onzekerheid vast; voorkom zichtbaar water boven land of onbedoelde gaten. Geen algemene bronronde uitsluitend voor peilen.
- Simon heeft de verwerking van het REGIE assessment in de documentatie opgedragen. Uitvoeringsprioriteit is integratie boven verdere algemene inventarisatie. De actuele mijlpalen staan uitsluitend in EXECUTION_PLAN; werkmijlpalen wijzigen geen productdoel of bewijsgrenzen.
- Behoud de bestaande 49 km² bronbasis, renderdetail volgens het aanvullende zonebesluit, de bestaande steile afdaling, cirkelvlucht, film en vooraf gerenderde stereo-VR180. Geen cockpitfase. D2-model volgt van Simon. Filmkwaliteit blijft leidend. Geen betaalde diensten zonder toestemming.

## Aanvullend besluit Simon — zichtgestuurde wereld (17 december 2026)

De afdaling begint rond 5 km hoogte. Alleen rond RADION vliegt de kijker laag. Een volledig gedetailleerde 24 × 24 km wereld is daarvoor niet nodig. Simon heeft de volgende concentrische detailverdeling rond RADION goedgekeurd. De maten zijn buitenmaten van geneste vierkanten, geen optelbare oppervlakten.

| Zone | Buitenmaat | Beoogd zichtbaar detail |
|---|---|---|
| A | 500 × 500 m | Maximale filmkwaliteit voor de lage RADION vlucht, inclusief gebouwen, grond, vegetatie, water, infrastructuur en verlichting die in beeld komen. |
| B | 1,5 × 1,5 km | Hoog detail voor nabije omgeving en zichtlijnen; alleen waar zichtbaar. |
| C | 3 × 3 km | Middeldetail, vereenvoudigde vormen en gebundelde lagen. |
| D | 7 × 7 km | Laag detail voor stadssilhouet en zicht van hoogte. |
| E | 12 × 12 km | Zeer laag detail voor achtergrond indien zichtbaar; geen automatische nieuwe bronwerving. |
| F | Horizon voorbij E | Atmosferische achtergrond en grote vormen, geen volledige gedetailleerde geometrie. |

Kies de werkelijke LOD op basis van schermdekking, vaste route, camera, zichtafstand, wolken en stereoscopische projectie. Geen zichtbare naden, gaten of storende overgangen. Detailkern en overgang toetsen met de werkelijke cirkel, camera, beide ogen en mogelijke D2 zichtlijnen; afwijkingen van het goedgekeurde zoneconcept voorleggen. Geen geometrie- of bronverwijdering op basis van dit besluit. De 49 km² is bestaande bronbasis; 24 × 24 km was een concept, niet bewezen aanwezige brondekking. Zone E/F is geen claim van verworven data. Horizondekking aantonen bij hoge en lage beelden; gebruik waar passend een goedkope atmosferische representatie. Exacte rasterresoluties, objectbudgetten, tilegrenzen, foutenbudget en representaties volgen uit de audit en zijn nog geen geaccepteerde configuratie.

Bestaande filmkwaliteit, storyboard, landschappelijke herkenbaarheid, vooraf gerenderde stereo-VR180, 30 fps film als werkdoel, S25 en opslagreserve blijven behouden. Gebouwmodellen volgen van Simon; behoud de CC6/BAG/BGT koppeling. Hero, D1 en D2 niet als deel van deze overdracht integreren.

Simon wil vooraf een strategische audit van het hele project. De bestaande WebGPU primaire renderer en WebGL2 fallback blijven vooralsnog in stand. Alleen WebGPU gebruiken is een te toetsen voorstel, geen al genomen backendbesluit. Ook andere architectuurvoorstellen met gevolgen voor product, kwaliteit, acceptatie of herstel vereisen een afzonderlijk besluit. Zie EXECUTION_PLAN voor de actuele volgorde.
