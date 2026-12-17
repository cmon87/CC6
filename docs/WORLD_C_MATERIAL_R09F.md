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
## Volgende stap
Een gebundelde native WebGPU A/B van origineel en materiaalfixture met dezelfde camera's, licht, terrein, 4:3 master en PAL-schaal volgens BLENDER_ASSET_PIPELINE_R01. Meet zichtbaarheid, emissie, sneeuw, silhouet, laad-/framekosten en werkelijke temperatuur; pas na bewijs D HLOD en E horizon. R08B releasepointer, R09E codekandidaat en R07E rollback ongewijzigd.
