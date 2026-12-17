> **HISTORISCH / VERVALLEN:** Simon heeft VR volledig geschrapt op 17 december 2026. Geen actuele uitvoeringsopdracht; zie CRT_PROBE_R09A.md en DECISIONS.md.

# R09A — kleine WebGPU VR180 uitvoerproef

## Doel en grens
Simon kiest WebGPU-only en VR180 afspelen bij voorkeur op zijn Galaxy S25 Ultra in een telefoonbril. Dit is een ketenproef, geen film- of beeldacceptatie. Geen WebGL2-init, fallback of test; R08B/R07E en bronbasis ongewijzigd. B1/B2/B5 van de audit blijven open. Geen aankoop of betaalde inzet. Bij mislukte WebGPU-init/verlies: stop, bewaar bewijs/checkpoint en herstel uitsluitend WebGPU; bij blijvende blokkade HOLD.

## Voorlopige afspeelkeuze
Samsung specificeert 162,8 × 77,6 × 8,2 mm, 6,9 inch, 218 g en gyroscoop. Kandidaten (nominale afmetingen, geen echte pasvormtest):

| Bril | Maximale tele­foonmaat (L × B × D) | Afweging |
|---|---|---|
| [ELECOM VRG-M02BK](https://www.elecom.co.jp/products/VRG-M02BK.html) | 170 × 85 × 14 mm; 7 inch | Voorkeur: 280 g zonder telefoon, aparte focus en verstelbare oogafstand. Zonder hoesje, controle camera-uitstulping, knopdruk, lenscentrering en retourmogelijkheid. |
| [ELECOM VRG-2D3D02BK](https://www.elecom.co.jp/products/VRG-2D3D02BK.html) | 170 × 89 × 14 mm; 7 inch | Meer breedtemarge; 390 g zonder telefoon, verstelbare focus, zwaarder. Extra 2D-inzet niet nodig voor CC6. |

Schermdiagonalen alleen bewijzen geen pasvorm. Geen toestel/bril aangeschaft. Fabrikanten waarschuwen dat vorm ondanks nominale afmetingen de pasvorm kan verhinderen. S25 USB-C, geen 3,5 mm-headsetaansluiting; bestaande eigen oortjes of audio-output gebruiken. Geen controller vereist voor vooraf gerenderde film als de speler recenter en afspelen kan bedienen.

[Tidox VR 360 Video Player](https://play.google.com/store/apps/details?id=online.tidox.player.vr360) is eerste spelerkandidaat: ontwikkelaar vermeldt lokale VR180, SBS/over-under, gyroscoop, Cardboard en projectiemetadata-inspectie/decoderinformatie. [Ultra VR Player](https://play.google.com/store/apps/details?id=com.ultravr.player) is tweede kandidaat met geclaimde lokale 180°/SBS en gyroscoop. Werkelijke compatibiliteit en lenscorrectie, objectaudio/ambisonic en rotatieafhankelijkheid zijn NOT_RUN. Laat de app indien mogelijk eerst zonder bril een lokaal bestand afspelen; pas headset aanschaffen na fysieke ruimtecheck. Geen upload naar YouTube vereist. Gebruik Google Cardboard profielen indien de app die ondersteunt, geen veronderstelde kalibratie.

## Kleine technische proef
1. Preflight gewone Chrome op S25, bestaande gepinde Babylon en lokale dependencies, onafhankelijke WebGPU primitive readback voordat de scene start. Meet adapter/caps waar beschikbaar, contextverlies, opslagreserve ≥30 GB boven tijdelijke piek, encoder/decoder capability en werkelijk ondersteund outputformaat. Geen chatrender. Géén bestaande #test route starten (die initieert historisch ook WebGL2).
2. Gebruik een minimale neutrale scene met grondreferentie, duidelijke asymmetrische 3D-objecten dichtbij/veraf en een bewegend object. Vier seconden op werkdoel 30 fps: 120 unieke tijdstippen, 240 afzonderlijke oogrenders, vaste hoofdpositie en cameraoriëntatie per tijdstip, echte links/rechts oogoffset. Eerst neutrale scene, daarna alleen indien nodig één representatief R08B WebGPU-beeld; geen nieuwe wereld-/modelproductie. De 64 mm oogafstand in CPU-fixture is uitsluitend proefwaarde; echte headset/IPD en comfort toetsen.
3. Kandidatenexport: equirectangular 180° voor beide ogen, side-by-side L/R, eerste codec-proef H.264 MP4, 2048×1024 totaal (1024×1024 per oog), tijdelijk stereo testgeluid. Resolutie/codec geen finale instelling; na werkelijke decoderproef verhogen tot geschikte werkresolutie. Indien handmatige projectiekeuze nodig is, registreer dit afzonderlijk van metadataherkenning. Test VR180 metadata en echte 3D-projection (st3d/sv3d waar passend), geen claim dat iedere speler hetzelfde formaat interpreteert. Render geen 360° buiten het afgesproken 180°-veld; donkere rand bij buitenveld expliciet. Mono filmkader apart uit dezelfde tijdlijn; geen duplicatie van één oog. Ambisonisch testgeluid met gelabelde horizontale bronrichting; test omkering hoofdrotatie, niet slechts vaste stereomix. Indien speler dit niet ondersteunt, markeer INCONCLUSIVE/PROJECT_FAIL passend bij criterium; geen stille downgrade.
4. Frame checkpoint: integer frame-index, exact tijd n/fps, source/commit/settings/seed, beide ogen en segmenthash atomair geregistreerd; hervat na gecontroleerde onderbreking op een framegrens. Nul ontbrekende/duplicaatframes in gevalideerde segmenten. Controleer first/last frame, daadwerkelijke decoder framecount/PTS, parallax, oogvolgorde, audio sync. Bij contextverlies geen bewijs claimen van een ongeldige frame en geen automatische fallback. Bij vier seconden 2048×1024 RGBA is volledig raw circa 1,01 GB; gebruik kleinere tijdelijke segmenten, registreer werkelijke piek, geen volledige film als raw frames bewaren. Niet automatisch uniek bewijs/bron opruimen.
5. In de beoogde speler: controle voor/achter/links/rechts/boven/onder, 180°-begrenzing, correcte oogvolgorde/verschil, hoofdrotatie, bruikbaarheid zonder en daarna met bril, geen overmatige camera-rol of misselijkheid, spatial audio-richting apart. Probeer alleen één exportprofiel tegelijk; meet decoder/render/dropmeldingen en latentie waar beschikbaar. De telefoonbril zelf is passief; speler/telefoon bepalen video en tracking, lensprofiel bepaalt vervorming.

## Acceptatie en bewijs

| Criterium | Vereist bewijs | Huidig |
|---|---|---|
| CPU tijdlijn/oogpaar | `node tools/vr_probe_r09a/test_reference.cjs`: vaste kadertijden, oogoffset, hervatting en hemispheerreferentie | PASS op Windows/Node 22.17.1, uitsluitend CPU-fixture |
| Native WebGPU | onafhankelijke primitive + afgebakende scene, geen fallback/init van WebGL | NOT_RUN |
| Stereo en projectie | twee echte beelden per t, 3D parallax, oogvolgorde en 180° richting/metadata | NOT_RUN |
| Video | werkelijke codec/decode, 120 frames/4 s, juiste PTS, hervatten zonder dubbel frame | NOT_RUN |
| Audio | audiovisuele synchronisatie én hoofdrotatie-afhankelijke audio | NOT_RUN |
| Player/bril/comfort | werkelijk S25-bestand + speler, fysiek bevestigde pasvorm en comfort | NOT_RUN |
| Opslag en herstel | voorspelde/werkelijke piek, segmenthash en checkpoint, geen productiewijziging | NOT_RUN |

Bundel één compact bewijs met commit, vendor/adapter/versie, frame- en oogidentiteit, cameragegevens, codec/metadata, bestandsgrootte/hash, decoder/afspeelresultaten, relevante tijden, accu en temperatuur vóór/na indien beschikbaar. Geen GPU-temperatuurclaim op basis van accu. Voer geen extra tests uit uitsluitend omdat er een nieuwe chat begint. Geen productiepromotie of releasepointerwijziging voor deze proef; eerst scoped proef implementeren met geteste lokale dependencies. De CPU-fixture is geen render-, afspeel- of exportimplementatie.

Bronnen geraadpleegd 17 december 2026: [Samsung afmetingen en scherm](https://news.samsung.com/global/samsung-galaxy-s25-series-sets-the-standard-of-ai-phone-as-a-true-ai-companion), [Samsung specificaties/gyro/USB](https://www.samsung.com/uk/business/smartphones/galaxy-s/galaxy-s25-ultra-titanium-grey-256gb-sm-s938bztdeub/), fabrikant ELECOM en Google Play links hierboven, [Google VR180 formaat](https://github.com/google/spatial-media/blob/master/docs/vr180.md), [Cardboard viewerconfiguratie](https://support.google.com/cardboard/answer/6295046?hl=en). Specificaties/claims zijn niet zelfstandig getest.
