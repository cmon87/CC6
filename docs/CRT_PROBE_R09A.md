# R09A – CRT-filmproef (uitgesteld tot filmproductie)

## Doel en uitgangspunten
Simon kiest uitsluitend film voor de Denver TVD-1401UOC. Samsung Galaxy S25 Ultra / Termux / Chrome blijft de productieomgeving; uitsluitend WebGPU. Geen VR, stereoscopische camera's of headsetroutes. De eerdere proef blijft als historie, niet opnieuw uitvoeren.

Toestelgegevens opgegeven door Simon: PAL/SECAM, tuner B/G en D/K, 220–240 V AC, 50 Hz, nominaal 74 W; 14 inch, 4:3. PAL-doel: 625 lijnen / 576 actieve lijnen, 50 velden/s, 25 beelden/s, 15,625 kHz lijnfrequentie. 720 × 576 is de digitale exportrepresentatie, geen fysiek pixelraster. Rec. 601 voor SD-video. [ITU-R BT.601-7](https://www.itu.int/rec/R-REC-BT.601) bevestigt digitale SD-parameters; de [gevonden TVD-1401-handleiding](https://www.manualslib.com/manual/3647944/Denver-Tvd-1401.html?page=26) vermeldt 80 W, dus niet zonder meer hetzelfde toestel. Exacte modelvariant, fysieke ingangen en audioweergave nog niet onafhankelijk bevestigd.

## Werkprofiel (voorgesteld, niet gemeten)

| Stap | Doel |
|---|---|
| Render master | 1440 × 1080, 4:3, vierkante pixels, 25p, één camera. Oversampling ten opzichte van SD; kwaliteitswinst nog te toetsen. |
| PAL-bestand | 720 × 576, met 4:3 display-aspect; bij volledig gevuld digitaal raster SAR 16:15; bij 704 actieve samples passende 4:3-signalering en padding volgens keten. |
| Signaal | PAL 576i50 via bewezen speler/uitgang, twee velden per filmframe voor 25p-master. Geen vooraf ingebakken interlace tenzij de concrete keten dit vereist; veldvolgorde toetsen. |
| Kleur | SDR master; correcte omzetting naar BT.601 SD, videoniveaus volgens encoder/afspeelketen. Geen overdreven CRT-filter, ingebakken scanlijnen of kunstmatige vervorming. |
| Audio | 48 kHz stereo mix, mono-compatibiliteit toetsen; geen VR-audio. |

Masterresolutie is een werkvoorstel (geen extra 4K-proef). Een kleiner renderprofiel alleen selecteren op aantoonbaar gelijkwaardig CRT-beeld en meetbare tijd-/geheugenwinst. 50p/correcte temporele 50i alleen overwegen bij storende beweging en aantoonbare verbetering; geen 30-naar-25 conversie als standaard. Het bestaande verhaal/tijdlijn in seconden behouden.

## Eerste end-to-end proef
1. Gebruik neutrale 4:3 WebGPU-scène, één camera, 4 seconden/100 frames op t=n/25. Bevat fijne lijnen, contrast, bewegende geometrie, tekst, randmarkeringen en audio-sync puls. Bestaande onafhankelijke native preflight hergebruiken waar geldig; geen WebGL2.
2. Deterministische bronframes/manifest, herstart op checkpoint, encodeer master en 4:3 SD-proef. Meet frametijd, geheugen waar beschikbaar, opslag, accustatus/temperatuur via Termux API. Controleer frameaantal, tijdstempels, DAR/SAR, kleurmetadata, audio-sync en decoder. Geen GPU- of codecclaim uit CPU-checks.
3. Bevestig fysieke aansluiting met foto/labels van achterzijde of bestaand afspeelapparaat. Kies daarna DVD-Video PAL 4:3 (MPEG-2) als de ingebouwde DVD-speler bruikbaar blijkt, of een daadwerkelijk ondersteunde externe PAL-ingang/omzetter. MP4 is geen gegarandeerd CRT-afspeelformaat. Geen aankoop zonder besluit.
4. Afspelen op Denver: geen onbedoelde zwarte balken/afsnijding of aspectfout; bepaal fysieke overscan met randen/testkaart, houd belangrijke inhoud voorlopig binnen middelste 80% van beeld, pas op gemeten zichtbare ruimte aan. Check beweging, flikkering, schaduwdetail/witclipping, kleur, audio en synchronisatie. Visuele opname/foto plus instellingen; bewijs per criterium en versie. Vergelijk niet met een schermfoto als numerieke kleurmeting.
5. Native R08B vegetatietoets waar bundeling zonder extra belasting mogelijk is. CRT-resultaat bepaalt zichtbare detailprioriteit, niet automatische schrapping van bestaande geo-gates of bronnen.

Status: contract opgesteld; fysieke aansluiting INCONCLUSIVE. WebGPU/render/encode/CRT-weergave NOT_RUN. Geen productie- of releasewijziging. 30 GB reserve en rollback blijven.
