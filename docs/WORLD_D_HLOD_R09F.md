# R09F D HLOD R01

Doel: geïsoleerde 500 × 500 m sector binnen D, RD [114250,484250,114750,484750]. Geen productie, nieuwe bronacquisitie of individuele gebouwbewerking. Uitsluitend bestaande vijf geodata uit config/background_hlod_r09f.json (hash/bytes teruggelezen) en vier bestaande C gevel-/emissietextures. D dakkaart 500 px uit bestaande RGB met voorlopige sneeuwblend. Zelfde CPU hoogteproxies als C, NAP niet onafhankelijk bewezen. Gebouwen blijven geografisch identificeerbaar via ownership.json; één HLOD tegel, vier materialen. Geen nieuwe renderer/Blender bake nodig: GLB rechtstreeks vanuit bestaande driehoeken, gedeelde UV, normals en materiaaldata.

## Criteria vooraf / bewijs
- A per pand versus B één tegel: zelfde geprojecteerde positie, winding, triangle count, normals, UV en materiaal/data; individuele GLB-readback versus bron en exact gereconstrueerde materiaaltriangles tussen A/B. 824 gebouw-ID's; 28.376 triangles beide; bronpositieverschil maximaal 0,000007584 m door floatconversie. Roof-area afwijking maximaal 0,000151 m². PASS.
- Meshes 824 → 1, primitives 2472 → 4, vertexrecords 85128 → 47564; 5.431.932 → 2.546.140 bytes (53,1% reductie). 5 identieke ingebedde textures. Geen triangle-reductie: gekozen voor behoud silhouet; geen GPU draw-call of frametijdclaim. B heeft grovere culling-eenheid, per 500m tegel. PASS CPU opslag/structuur; native/prestaties nog niet gemeten.
- 869 bbox-kandidaten, 824 gebouwd, 45 overgeslagen: 43 relatieve hoogte buiten bereik, 1 onvoldoende roof samples, 1 bbox zonder oppervlakte; 186,09 m² geclipte oppervlakte van weggelaten kandidaten. 48 grenssneden. Dekking, uiteindelijke grondcontact, hoogte en naad INCONCLUSIVE. Geen onzichtbaarheid van weggelaten panden claimen.
- 2 negatieve controles (verkeerde index/gemanipuleerde UV) PASS. Drive archief teruggelezen byte-identiek met CRC PASS, SOURCES.d_hlod_r09f.

## Herhaalbaar
Gebruik exact gepinde geodata uit manifest, in nieuwe outputmappen. C builder hergebruikt voor D; bestandsnaam C_fixture_buildings.glb blijft intern in d_cpu, bbox bepaalt scope.
```sh
python tools/build_c_fixture_r09f.py --root SOURCE_ROOT --manifest config/background_hlod_r09f.json --out D_CPU
python tools/build_d_hlod_r09f.py D_CPU C_MATERIAL_ARCHIVE D_MATERIAL
python tools/validate_d_hlod_r09f.py D_CPU D_MATERIAL --self-test
```
GDAL 3.10.3, GEOS/NumPy volgens CPU-rapport; Pillow 11.1.0, NumPy 2.2.4. Archief bevat beide GLBs, CPU referenties, bron- en ownershiprapport en onafhankelijke validatie. Volgende E achtergrondsector met grove 3D hoogte + geselecteerde 2.5D; daarna gebundelde native WebGPU A/B op HOOG, identieke camera/preset, geen herhaling C proef. Geen nieuwe live bronwerving zonder zichtbewijs; R08B/R07E en R09E ongewijzigd.
