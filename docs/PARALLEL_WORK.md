# CC6 actuele werkverdeling

Lees AGENTS, DECISIONS, STATUS en EXECUTION_PLAN. Scope productie: A/B volgens DECISIONS; C–F achtergrondtechniekselectie heeft expliciete ontwerpprioriteit. Bijzondere gebouwen uitgesteld. Dit document verdeelt eigenaarschap, bevat geen alternatieve productkeuzes en claimt geen autonome achtergrondprocessen. Controleer actuele eigen repo/branch/commit, status en bewijs vóór werk.

| Werkstroom | Eigenaarschap | Eerstvolgend resultaat |
|---|---|---|
| Centrale REGIE / GEO / WATER / integratie | cmon87/CC6, candidate/migration-r00 | R09B gerichte terrein/water/infrastructuur volgens WORLD_SURFACE_R09B.md; R09A zonering offline PASS. Behoud bronbasis, runtime, releasepointer en bewijs. Geen nieuwe losse water-/terreindemo. |
| Architectural Building Factory | Afzonderlijke afgebakende modelproductie; Drive CC6/Architectural_Building_Factory | Acht voorlopige modellen ontvangen (SOURCES.housing_interim_20261217); verdere aanpassing en LOD0/LOD1 in afzonderlijke gebouwchat, centrale integratie gebruikt voorlopige kandidaten. LOD1 producentrapport: 19 PASS/6 HOLD, beeld NOT_RUN (SOURCES.building_lod1_report_20261217). Eén catalogus volgens [BUILDING_CATALOG_R01.md](BUILDING_CATALOG_R01.md), bestaande CC6/BAG/BGT sleutels. Geen centrale plaatsing of runtimewijziging. |
| Facade & Lighting Lab | cmon87/CC6-Facade-Lab, candidate/lab | Gevels, glas, ramen, interieur, verlichting, gedeelde materialen en catalogus; compatibele assetlevering. Geen parallelle centrale runtimewijziging. |
| CHOREO | labs/choreography_r01 of expliciet afgebakende opvolger | Onafhankelijke route-, zichtlijn-, camera- en soundtrackanalyse. Behoud 8/8 numerieke fixture als beperkt bewijs. |
| FILM/EXPORT / audio | Afgebakende proef, neutrale scène | Uitgesteld tot filmproductie. Geen CRT-proef als wereldgate. |
| ATMOS / VFX / schepen / VIL | Afgebakende onafhankelijke voorbereiding, bestaande assets en labs | Alleen werk met aantoonbare opbrengst; compositie in gezamenlijke wereld. D1, hero en dropship bounds/rechten; D2 wacht op Simon, R36 referentie behouden. VIL blijft onafhankelijk. |

Centrale REGIE beheert één kandidaatbranch, runtime, assetcontract en actuele status. Specialisten leveren getoetste bestanden en metadata met stabiele model-ID, bron/hash/rechten, lokale herstelroute, afmetingen, footprint/pivot/assen/LOD, materiaal/licht, acceptatie en beperkingen. Centrale repo beheert geografische matching, native integratie, releasepointer en rollback. Geen twee schrijvers in dezelfde bestanden en geen main-promotie zonder acceptatie.

Gebruik RH X oost/Y boven/Z zuid, RD oorsprong volgens config/region_r01.json, NAP-provenance en tijd in seconden. Actuele gepinde Babylon-versie en gedeelde materiaalcontracten. Oude labviewers alleen bij bewezen noodzaak uitbreiden. Geen gelijktijdige zware verwerking/render op dezelfde telefoon; bundel relevante native tests. Parallel alleen werkelijk onafhankelijke opdrachten, geen achtergrondclaims.

Historische werkverdeling en WATER/CHOREO diagnose: [history/INDEX.md](history/INDEX.md). Oude wateroverlap PROJECT_FAIL geldt voor R02/R03; niet als bewezen fout in een nog niet geteste R08 implementatie.
