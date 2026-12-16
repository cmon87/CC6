# CC6 migratie en opslag

AGENTS en DECISIONS zijn leidend; actuele voortgang en acceptatie in STATUS. Migratie is geen nieuwe inventarisatiefase: bronfundament en pilot vergevorderd, volledige productie-/migratieacceptatie niet aangetoond. Geen algemene bronronde of bulkimport.

## Classificatie
BEHOUDEN: soundtrack, route/tijdlijn als bron, relevante RADION-modellen, originele RGB/CIR, geselecteerde SFX/VFX, geodata en D2-simulatie als referentie.
VERBETEREN: terrein, wintergrond, bossages/bomen, Nederlandse gevels, licht/atmosfeer, RADION, camera/tijdlijn, destructie/audio. Alleen na inspectie en bewijs.
VERVANGEN: ruimteschipselectie, rendererarchitectuur, UI, oude werkprocessen; cockpitfase vervalt. Nieuwe D2 mesh wordt door Simon geleverd.
ARCHIVEREN: unieke niet-actieve bronnen, oude labs/renders, cockpit en schepen als referentie; geen actieve legacy-afhankelijkheid.
VERWIJDEREN: alleen expliciet gescopeerde aantoonbaar overbodige lokale bestanden conform AGENTS.

## Layout
Git ~/CC6 (privé Termux). Actieve grote bestanden Documents/CC6: assets, geodata, derived, generated, exports, cache, evidence, profiles en bestaande geregistreerde subpaden. Geen padwijzigingen zonder manifest/afhankelijkheidscontrole. Canonieke originele luchtfoto's in geodata/PDOK_2026_ORIGINEEL. Drive back-up en herstel, niet runtime. Manifest met SHA256, bytes, bron, rechten, lokale locatie en herstelpad; bescherm historische CC5 Drive herstelpaden.

## Gates per overdracht
Inventaris → classificatie/bronselectie → ruimtecontrole (minimumreserve in config/region_r01.json plus tijdelijke behoefte) → conflictvrije overdracht → byte/hashcheck → duurzame back-up en herstelproef → acceptatie van gescopeerde overdracht → expliciete lokale opruiming. Geen rclone sync of bulkdelete. Geen naamgebaseerde verwijdering. Voor een duplicaat binnen CC6 mag een afzonderlijke overdracht/duplicaatbatch worden geaccepteerd zonder volledige projectacceptatie; alle per-bestand controles blijven verplicht. Bescherm originele assets, unieke bestanden, actieve runtime, huidige bewijsbestanden en rollback; oudere lokale bewijskopie alleen bij expliciete scope en bewezen identieke duurzame kopie. Verwijder CC5.1 als geheel pas na volledige migratieacceptatie, back-up en herstelcontrole. Geen algemene automatische opruiming.

Gebruik bestaande inventarisrapporten, SOURCE_AUDIT en SOURCES; tools/inventory.py is historische eenmalige inventarisatie, geen verplichte herhaling. Ongelezen locaties en mislukte listings blijven onzeker. Native cleanup R01/R02 status uitsluitend in STATUS/SOURCES. Dit document verandert geen bestanden op de telefoon.
