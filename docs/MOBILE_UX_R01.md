# CC6 mobiel ontwerp R01

Ontwerpvoorstel voor de bestaande Babylon wereld. De audit geldt voor labs/babylon_geo_r08a op e5aae1af9532a86eadcb2a3b6ad4fec25d578f47. Geen implementatie of productbesluit. De S25 blijft het doelapparaat. De versiebeheerder, R07E, alle zeven camera’s, beeldbudget, film, VR180 en locaties blijven intact.

## 1. Diagnose

| Prioriteit | Vindplaats | Getoetst gevolg | Wijziging |
|---|---|---|---|
| Hoog | index.html toolbar, style.css #view | Tien knoppen in de hoofdbalk. Boven het beeld staan ook merk, Updates, vier statusblokken, voortgang en instellingen. De berekening met vaste aftrek past niet bij alle omgelopen rijen. | Gebruik het hele venster voor de wereld. Leg bediening eroverheen. |
| Hoog | app.js setView, camera, syncControls | Boven en Regio kiezen high. Schuin en RADION kiezen low. Bij Louwesweg melden RADION en Schuin beide dat ze zijn gekozen. Na zoomen of draaien kan dezelfde stand niet direct worden hersteld. | Eén actieve stand uit de cameragegevens. Na handmatige beweging Vrij met Herstel als actie. |
| Hoog | ready, immediate, syncControls | Bij een beschikbare bibliotheek zonder geldige wereld zijn twee cameraknoppen actief. Beide acties keren direct terug. De lege wereld zegt nog dat hij wordt voorbereid. | Alleen Herproberen en Details aanbieden bij een fout. Een lege selectie apart melden. |
| Hoog | execute, run, stop | Elke backend stopt de vorige. Als de tweede faalt, kan de eerste geslaagde wereld verdwenen zijn. De test eindigt bij succes op de laatste backend en bij RADION. | Bewaar backend, camera, kwaliteit en lagen. Herstel na afloop, ook bij fouten. Vermijd een extra start als dezelfde sessie nog leeft. |
| Hoog | publish, save, execute, retryFeedback | Bij afgewezen opslag kan het label op lokaal opslaan blijven hangen. Alleen feedback biedt herhaling na een mislukte Drive kopie. De bestandsnaam staat alleen in geheugen. | Eén status per bundel, lokaal herstelbaar. Alleen de ontbrekende stap herhalen. |
| Hoog | inspectView, resizeView, serve.py record | Native bewijs meldt tweemaal PASS bij verschillende formaten van Grondspots. Beeldvariatie bewijst geen gelijke kadering of foutvrije objecten. | Meet afmetingen, cameramatrix en instellingen per beeld. Weiger automatische vergelijking bij verschil. |
| Middel | feedbackForm, save, identity | Tekst wordt pas bij verzenden aan de actuele camera gekoppeld. De wereld blijft tussentijds beweegbaar. Lange identificaties verhogen de kop. | Vergrendel referentie bij openen. Geef een voorbeeld, een knop Huidig beeld gebruiken en losse kopieerbare ID velden. |
| Middel | style.css, index.html | Mobiele werkbalk vanaf 44 CSS pixels, in kort liggend venster vanaf 35. Kleine samenvattingen en Terug vanaf 36. Navigatie en logboek vereisen scrollen. | Minimaal 48 × 48 CSS pixels, ook voor Sluiten en Terug. |
| Middel | forest, update | Na 3 m verplaatsing worden de groepen opnieuw doorlopen en matrices opnieuw aangeboden. Instancing verhelpt geen zwarte vlakken. | Meet de herbouw apart. Behoud hoogte, aantallen en standpunten. Test transparantie gericht. |

### Nulmeting

De bestaande test_ui_r08a.cjs slaagt voor de geteste vergrendeling, volgorde en foutvrijgave. Aanvullend zijn de echte HTML, CSS en acties zonder start() gemeten met een vervangende camera en engine in Chromium 138.0.7204.0, aanraakemulatie en normale tekst. Stand low, WebGPU als tekst, lagen aan, menu dicht en geen scroll. De zichtbare hoogte is het aandeel van het venster waarin #view bij eerste weergave valt. Het zijn geen telefoonmetingen.

| CSS venster | Kop in pixels | Zichtbaar deel van het venster met wereld |
|---|---:|---:|
| 320 × 640 | 343 | 46% |
| 360 × 800 | 343 | 57% |
| 384 × 854 | 343 | 60% |
| 412 × 915 | 343 | 63% |
| 750 × 375 | 240 | 36% |
| 854 × 384 | 240 | 38% |
| 915 × 412 | 240 | 42% |

De aparte ontwerpproef gebruikt de zeven WebGPU stilbeelden uit de eigen bundel. Dezelfde zeven vensters doorliepen standpunt, volledig beeld, zoom, kwaliteit, feedback, gesimuleerde herhaling en herstel. Alle hoofdacties minimaal 48 × 48 CSS pixels en geen horizontale paginaoverloop. PASS uitsluitend voor deze routes in het voorbeeld. Werkelijke GPU, opslag, schermlezer, systeemgebaren en toetsenbord op toestel blijven open.

## 2. Scherm en gedrag

Eén scene met vaste weergave van 100dvh. De bestaande kwaliteitsgrens van 2.500.000 pixels blijft gelden. Panelen en meldingen mogen het canvas niet herschalen. Geef Android systeemranden en de veilige ruimte van iOS vrij. Alleen de bediening onderschept tikken. In liggende stand staan de acties rechtsonder en schuift het paneel van rechts in.

| Onderdeel | Inhoud | Gedrag |
|---|---|---|
| Bovenrand | CC6, werkelijk geladen revisie en backend, alleen beeld | Geen permanent logboek. In beeldmodus één altijd bereikbare knop Terug. |
| Wereld | Camera en geselecteerd pand | Sleep om te draaien, knijp om te zoomen. Tik op dak opent de pandkaart. Geen selectie na slepen. Alternatief via zoekveld en zoomknoppen. |
| Boven de onderbalk | Actueel standpunt of Vrij, alleen relevante voortgang of waarschuwing | Korte status op basis van data. Geen blijvende succesmelding die ruimte inneemt. |
| Standpunt | RADION, Louwesweg, Bossages, Grondspots, Regio. Extra kaders Onthulling en Cirkel. | Actieve rij met vinkje. Eén tik verplaatst de camera en sluit het paneel. Geen wereldherlaadactie. |
| Beeld | Gebouwen en Water, Hoog of Licht, zoom en Herstel standpunt | Zichtbare effecten direct toepassen. Alles zichtbaar alleen als een laag uit staat. Geen schijnschakelaars voor gekoppelde objecten. |
| Vastleggen | Feedback met beeld of alleen bewijs | Eén momentopname met camera, backend, lagen en revisie. Eén lokale bundel per opdracht. Aanvullende uploadstatus apart. |
| Meer | Diagnose, pand zoeken, updates en herstel | Verplaats FPS, resolutie, frametijden, technische logs en alle testknoppen hierheen. Toon actief en geïnstalleerd apart. Open de bestaande beheerder bewust. |

Open nooit twee panelen boven elkaar. Android Terug, Escape, neerwaarts slepen aan de greep en Sluiten hebben een voorspelbare betekenis. Terug keert eerst naar de voorgaande stap en daarna naar de wereld. Herstel focus op de opener. Bewaar onvoltooide tekst bij de juiste opname. Geen trekken om te vernieuwen of veegactie om te wissen in de wereld. Gebruik optionele korte trilling bij bevestigde lokale opslag indien ondersteund en gewenst. Tekst blijft de primaire terugkoppeling.

## 3. Engineering en acceptatie

Eén eigenaar voor de huidige sessie. Scheid toestand van wereld, paneel, camera, bewijs en overdracht. Werk binnen het bestaande manifest met vier bestanden. Maak de onderstaande regels eerst toetsbaar.

- [ ] Opstarten, laden, gereed, leeg, fout en contextverlies zijn wederzijds uitsluitend. Toon het silhouet van de bediening en het echte laadonderdeel. Toon alleen percentages bij bekende totalen. Laat hulpmiddelen bij fouten beschikbaar.
- [ ] Bij ontbrekende wereld of gewijzigde hash geen automatische overschrijving. Meld het bestand en het herstelpad. Bij ontbrekende zoekresultaten blijft de wereld werken. Zonder internet blijven lokale data beschikbaar zolang de lokale server bereikbaar is.
- [ ] Kies uitsluitend WebGPU bij normale start volgens DECISIONS van 17 december 2026; geen WebGL2-terugval. Bij contextverlies geen verdere export van een ongeldig frame. Herstel de laatst bruikbare sessie en voorkom late resultaten van een afgebroken sessie.
- [ ] Diagnose is expliciet. Toon actieve backend, stap en werkelijk kadernummer. Vergrendel tegen dubbele start. Laat tien snelle tikken precies één taak veroorzaken. Bij draaien, toetsenbord of gewijzigde viewport wacht de opname op stabiele afmetingen. Bewaar betrouwbare resultaten. Herhaal alleen getroffen kaders zodra dat technisch kan.
- [ ] Per opname een vaste sleutel en één gecontroleerde lokale schrijfactie. Onderscheid lokaal mislukt, lokaal bewaard, Drive wacht, Drive bevestigd en bevestiging onbekend. Controleer het resultaat na een time out vóór herhaling. Maak de wachtrij op de server herstelbaar na verversen. Upload uitsluitend een geverifieerd eigen archief. Behoud hostcontrole, padenlijst, opslagreserve en rollback.
- [ ] Houd de koppeling tussen tekst en opname vast. Test lege invoer, alleen score, 4.000 tekens, lange bestandsnamen en identifiers met voorloopnul. Breek lange tekst af binnen het paneel en kopieer altijd de volledige code. Meld het als klembordtoegang ontbreekt.
- [ ] Test 200% tekst, TalkBack, VoiceOver, toetsenbord, zichtbare focus, groot contrast en minder beweging. Richtwaarde 4,5 op 1 voor tekst en 3 op 1 voor functionele randen. Gebruik labels naast iconen, een selectiestatus in tekst en een rustige live status. Geen voorlezen van elke FPS wijziging. Houd invoer en verzenden bereikbaar boven het toetsenbord.
- [ ] Schaal van de wereld, testcamera’s, assetkoppeling en bewijsformaat blijven controleerbaar. De vier oude R08 camera’s hebben dezelfde positie, maar het oudere formaat was 1152 × 1200. Vergelijk alleen opnieuw gekaderde beelden met dezelfde instellingen.
- [ ] Fase 1 toetst de fouten in status, bewijs en camerakeuze. Fase 2 past de bediening toe zonder rendererwijziging. De vegetatiefout heeft een afzonderlijke regressietoets. Fase 3 bundelt de gewijzigde routes op S25 in gewone Chrome uitsluitend met WebGPU-proef en accugegevens. Geen losstaande nieuwe viewer. Bij regressie blijft R07E het herstelpunt.
