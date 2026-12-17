# Achtergrondstad C–F: techniekselectie R09F (ontwerp)

Op verzoek Simon eerst de achtergrondtechnieken beoordelen; bijzondere gebouwen worden uitgesteld. Dit document is een ontwerpvoorstel, geen geaccepteerde productiearchitectuur of gewijzigde acceptatiegrens. R09E kandidaat, R08B release, R07E rollback en alle oorspronkelijke zonebesluiten behouden. WebGPU uitsluitend; geen render, nieuwe bronacquisitie of installatie in deze ontwerpstap.

## Geometrie, materiaal en zichtbaarheid

De vierkante zones zijn rond RD 116737,484337 gedefinieerd; werkelijke LOD is camera-afhankelijk, ook tijdens hoge vrijwel verticale afdaling. C 3 km buitenmaat (750–1500 m Chebyshev-afstand centrum), D 7 km (1500–3500 m), E 12 km (3500–6000 m), F daarbuiten. Huidige R08 bronbbox geeft in C 6,75 km², D 37,238631 km², E 2,761369 km², F 0. D heeft een deel zonder bestaande brondekking. C–E bevatten in huidige R08 geen gebouwproxies; de regionale identifierinventaris is géén bewijs van aanwezige 3D geometrie. Geen uitbreiding naar heel E/F zonder zichtbewijs.

| Zone | Hoofdrepresentatie | Werkvoorstel, nog niet gemeten |
|---|---|---|
| C | Vereenvoudigd echt 3D: footprint-extrusie en dakvormen waar zichtbaar; 3DBAG LoD1.2/1.3, LoD2.2 alleen bij zichtwinst. Gemeenschappelijke gevel/dak/sneeuwmaterialen, echte hoogtes of expliciete proxy. | Tiles 250 m; terrein 2–5 m steek, grondmateriaal circa 0,5–1 m/texel; dak- en gevelvensters gebakken in atlas. Bomen kruisvlakken of multiview impostors, bossages gebakken clustermasker. |
| D | HLOD per stadsblok: gebundelde eenvoudige volumes met echte skyline, dakvlak en hoogte; geen afzonderlijke raamgeometrie of individuele lichten. | Tiles 500 m; terrein 5–20 m steek, circa 2–4 m/texel; gebouwgeometrie als eenvoudige geclusterde mesh, nachtverlichting in emissieatlas. Vegetatie als kruinen/vlekken of beperkte silhouetten. |
| E | Hybride 2.5D stadsdichtheid en hoogteprofiel (grove mesh uit DSM/DTM danwel gebouwclusterhoogte, niet dubbelen). Diepte-/multiview-impostors alleen prominente silhouetten en lage kijkhoeken. | Tiles 1–2 km, grof raster/grond circa 4–8 m/texel waar bron beschikbaar. Hoog beeld: terrein met coarse hoogte/grondpatronen; laag beeld: skylinekaarten en sterk atmosferisch perspectief. |
| F | Atmosferische horizon, grof georeferentie-landschap met gebakken kleur/emissie, panoramische verre skyline uitsluitend laag zicht. | Geen massale individuele objecten en geen gedetailleerde stad buiten beeld. Voor hoge blik omlaag grove kaart/mesh onder de camera, niet een verticale kaart. |

Niet inzetten: één billboard per gebouw over alle zones; platte kaarten vertonen verkeerde parallax en falen bij bovenaanzicht. Gaussian splats/NeRF niet als hoofdrepresentatie wegens extra acquisitie, veranderlijke sneeuw/licht en voorspelbaar budget; meshlets, virtuele geometrie, compute-driven culling of volledige 3D-Tiles-runtime pas na bewezen nut. Octahedral/multiview impostors zijn kansrijk op geselecteerde vegetatie en verre skylineobjecten, niet voor de hele stad. Bak vooraf lokale nachtkleuren, gevarieerde emissie, sneeuw en weg-/watermaskers uit bestaande bronlagen; behoud gedeelde atmosfeer over alle zones. Gebruik echte emissie met beperkte bloom, geen 40k dynamische lichtbronnen. Geen live satelliet/online tiles tijdens filmrender.

HLOD selectie via schermruimtefout, tegelbounds en camera-route, hysterese en korte overlap/dither alleen als nodig, consistent licht/terreinranden; geen zichtbare gaten of dubbele dekking. Eerst simpele gedeelde GLB tegels met gepind lokaal manifest, geen extra runtime-engine. Vergelijk KTX2 (GPU compressie) en meshopt/containercompressie pas met native laad-/geheugenbewijs; houd losse bronkwaliteit behouden. Babylon ondersteunt afstand en schermdekking-gebaseerde mesh-LOD; OGC 3D Tiles beschrijft hiërarchie en geometrische fout, niet noodzakelijk een nieuwe loader voor CC6.

Illustratie: bij 1080px verticale master, verticale FOV 50°, benaderde schermhoogte van 10 m object op 1/3/6/12 km is 11,6/3,9/1,9/1,0 px. PAL 576 lijnen geeft ongeveer 6,2/2,1/1,0/0,5 px. Werkelijke kijkafstand, hoek, contrast en silhouet bepalen detail. Werkstart voor HLOD-geometriefout 1–2 masterpixels is een onderzoeksparameter, geen vastgesteld acceptatiecriterium. Test via werkelijke route en meerdere hoeken, niet één screenshot.

## Lokale Blender assetvoorbereiding: functionele proef

S25 Ultra met Blender 5.3.0 Android (ee5957e36dc9), Adreno 830/Vulkan. R02/R03 gebruikersrapporten: decimate 320→80 driehoeken PASS, Cycles CPU bake 128×128 PASS, EEVEE transparant billboard 128×128 PASS, gecontroleerde GLB export/import PASS. R02 exporteerde ook de standaardkubus uit de andere scène; met `use_selection=True, use_active_scene=True` bevat R03 exact één scène en één mesh; bij import blijven 12 driehoeken en 2×2×2 afmetingen behouden. Gebruik deze expliciete exportselectie en controleer GLB-inhoud. Zie SOURCES.blender_android_probe_r03 en tools/evidence_blender_android_r03.json. Dit bewijst de offline gereedschapsfuncties, niet de echte stadsassets, hoge resolutie, prestaties of Babylon WebGPU. Blender is een optionele voorafberekeningsstap, geen nieuwe runtime. Geen herhaling van de synthetische tests nodig zonder relevante verandering.

EEVEE filmproef R01: 3 afzonderlijke camerabeelden 720×540, 32 samples, 66 objecten en 511 raamquads. Native S25 Ultra/Vulkan, 8,439/2,040/1,543 s; PNG's, SHA256 en visuele functie onafhankelijk teruggelezen. Voorbeeld toont verlichte ramen, weglicht en verschillende camera's; geen fotorealisme/film- of langdurige prestatieacceptatie. Zie SOURCES.blender_android_render_r01. Eerst realistische representatieve sector met bestaande assets testen, niet nog een synthetische demo of architectuurwisseling. Babylon WebGPU blijft leidend.

Benchmark R02 bewust gestopt: geen nieuwe extreme synthetische resolutietests. [BLENDER_ASSET_PIPELINE_R01.md](BLENDER_ASSET_PIPELINE_R01.md) legt extra Blender technieken, prioriteiten, rendement en uitvoeringsgates vast. Bronpreflight C-sector: 15 Drive metadata matches over C/D/E brontegels, C pand byte-readback PASS en 118 actuele bbox-kandidaten. Zie SOURCES.background_fixture_preflight_r09f. Dit is geen fysieke hoogte of geometrieacceptatie.

## Volgende uitvoering na techniekkeuze

1. Bestaande R08/R07L/regionale broninventaris en 63.022 identifiers benutten. C bronpreflight is gereed binnen beschreven bewijsgrenzen (config/background_fixture_r09f.json); vijf bronnen teruggelezen in cloud en CPU fixture met 118 panden gebouwd (SOURCES.c_fixture_cpu_r09f); Blender offline materiaalexport PASS (SOURCES.c_fixture_material_r09f), opvolgende WebGPU A/B fixture PASS (SOURCES.c_fixture_ab_native_r09f), B voorkeur; resterend hoogte/grondcontact/naadbewijs expliciet, geen downloadherhaling. Zichtbaarheid van high reveal, duik, cirkel en horizon bepalen; pas dan ontbrekende relevante bronvlakken gericht ophalen. 3DBAG publiceert getegelde LoD1.2/1.3/2.2; specifieke bronbeschikbaarheid en rechten controleren.
2. Eén representatieve C/D-sector met echte footprintvolumes en een E-achtergrondsector als vergelijkingskandidaat. Eerst CPU bewijs (projectie, aantallen, gaten, bounds, bron/assetidentiteit, triangle/texture/geheugenbegroting), daarna één gebundelde native WebGPU-toets. Beoordeel dakzicht, stadsschaal, bewegende parallax, emissie, mistovergang, skyline en 4:3 master/PAL leesbaarheid. Meet frametijd, geheugen, temperatuur volgens bestaande regels; geen nieuwe realtime fps eis voor film. Houd R09E intact.
3. Pas na bewijs opschalen naar zichtbare C–F delen, bijzondere gebouwen A/B vervolgens koppelen. Niet automatisch main/release wijzigen.

## Technische bronnen
- Babylon LOD: https://doc.babylonjs.com/features/featuresDeepDive/mesh/LOD
- OGC 3D Tiles HLOD/SSE: https://docs.ogc.org/cs/22-025r4/22-025r4.html
- 3DBAG getegelde downloads: https://3dbag.nl/nl/download
- Vergelijking impostor/parallax: https://dev.epicgames.com/documentation/unreal-engine/impostor-baker-plugin-in-unreal-engine
- Babylon KTX2: https://github.com/BabylonJS/Documentation/blob/master/content/features/featuresDeepDive/materials/using/ktx2Compression.md

Status: ontwerp, bronverkenning, C bronpreflight, CPU bouwfixture en [offline Blender materiaalfixture](WORLD_C_MATERIAL_R09F.md) gereed binnen bewijsgrenzen; native C fixture PASS, B visueel voorkeurskandidaat (SOURCES.c_fixture_ab_native_r09f); productie-implementatie, Cycles baking en finale acceptatie open. D HLOD is volgende afgebakende proef. Geen productie- of architectuurwijziging.
