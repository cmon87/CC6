# C materiaalfixture R09F R01

Doel: bruikbare A/B asset voor C–F ontwerp, geen productieplaatsing. Ouder 731ef11dfa421fef8ebf399928f67f8cb1be00a3; zelfde 250×250m bbox uit config/background_fixture_r09f.json. Bewijs en bronrechten via SOURCES.c_fixture_cpu_r09f en SOURCES.c_fixture_material_r09f.

## Rendement en keuze
Facade Lab R05 materiaalcatalogus gelezen op 65c4794860af3c912efe84cbed1faebbf0650a47: vier CC0 Poly Haven materialen, 81 MB pack en 12 kaarten van 2048 px. Geschikt voor dichtbij, niet opnieuw kopiëren voor deze proef. Geen nieuwe bronacquisitie of wijziging aan Facade Lab. De bestaande C RGB uitsnede (1m/px) levert een georeferentie dakkaart, gemengd met een voorlopige sneeuwkleur; dit is geen waargenomen wintersituatie of gemeten albedo. Twee gevelsets van 512² (basiskleur + emissie), 4 vakken/4 verdiepingen per herhaling van 12×11,6m; vaste ID-variatie, 30% kans op verlicht raam per patroon, geen unieke gebouwfoto of werkelijk raamregister. Geen extra lichtobjecten of geometrie. 56 grenssneden neutraal (112 triangles), geen emissie op kunstmatige doorsneden. Direkt UV en materiaalexport in Blender 4.3.2 zonder renderer; geen Cycles bake: simpele 2D voorbewerking en UV levert dezelfde beoogde materiaalfunctie zonder runtime of rendertijd. Lightmap/billboard pas als A/B dit rechtvaardigt.

## Uitvoeren
Met gedownloade en hash-gecontroleerde originele CPU fixture, Python Pillow 13.0.0/NumPy 2.3.5 en Blender 4.3.2 in lege procesomgeving. OUT moet een unieke werkmap zijn; geen productiegegevens overschrijven.
```sh
python tools/prepare_c_material_r09f.py FIXTURE OUT
blender -b --factory-startup --python-exit-code 1 --python tools/blender_c_material_r09f.py -- FIXTURE OUT
python tools/validate_c_material_r09f.py FIXTURE OUT
```
## Bewijs en grenzen
118 meshes en 22556 driehoeken (identieke lokale driehoekmultiset op vijf decimalen, node translations en BGT extras identiek). Vijf ingebedde beelden pixelgetrouw teruggelezen; roof UV georeferentie, eindige UV, indexbounds, emissiemasker en niet-degeneratie PASS. 4 materialen, GLB 2.954.060 bytes versus 1.837.020 origineel; geschatte RGBA8 texturen met mipmaps 5.925.739 bytes, geen gemeten VRAM. Blender export 1,171s op host, geen S25 meting. Drive ZIP 1.299.102 bytes, teruggelezen byte-identiek met CRC PASS. Zie tools/evidence_c_material_r09f.json. Geen rendering, geen WebGL2; absoluut NAP, grondcontact, randnaad INCONCLUSIVE. Visuele winst, native compatibiliteit en performance NOT_RUN. 
## Native A/B runner R01
Afzonderlijk labs/c_material_r09f voor twee GLB bestanden; productiecode, R08B, R09E en rollback R07E intact. Gepinde lokale Babylon 9.40.0 vendorbestanden uit ~/CC6_BABYLON_R03/vendor. Herstelt alleen de twee bestaande, gepinde Drive ZIPs als lokale kopie niet aanwezig is; SHA256/CRC, opslagreserve en lokale loopback. Geen installatie of verborgen download tijdens rendering.

Diagnostische DTM: 5m blokmedianen, band1 geldig en band2=1; 174124 geldige pixels, 412/2500 ontbrekende cellen niet ingevuld of in triangles gebruikt. Geen definitieve grondcontact-/naadacceptatie. Identieke grond, voorlopige hemel- en maanverlichting (niet het volledige R08/R09E lichtveld), vaste camera hoog/schuin/laag en korte beweging. PNG 960×720, browser 720×540 vierkante-pixel PAL voorvertoning; geen CRT signaal of definitief masterformaat. Onafhankelijke WebGPU primitive probe, beide 22556 triangles, zes niet-lege frames en GPU readback, foutregistratie, frame-intervallen/CPU submit, JS heap indien beschikbaar, accu voor/na. Geen GPU tijd of VRAM claim.

Start vanuit runner-map: python serve.py --git EXACTE_COMMIT. Chrome opent via termux-open-url, druk Start A/B proef. Bewijs blijft lokaal en wordt naar drive:CC6/evidence gekopieerd met byte-readback; bij uploadfout lokaal behouden. Sluit met Ctrl+C wanneer klaar. CPU/HTTP/syntax PASS (tools/evidence_c_ab_r09f.json); native, beeld en prestaties NOT_RUN. Eerst raamlicht, sneeuw, silhouet, parallax en kosten beoordelen; pas daarna D HLOD en E horizon.
