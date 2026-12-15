# Migratie R00
Doel: geen bulkimport; lokale actieve assets, Drive fallback. Fase 1 uitsluitend inventarisatie.
## Classificatie
BEHOUDEN: soundtrack, route/tijdlijn als bron, relevante RADION-modellen, originele RGB/CIR, geselecteerde SFX/VFX, bruikbare geodata, D2-simulatie als referentie.
VERBETEREN: terrain, wintergrond, bossages/bomen, Nederlandse gevels, licht/atmosfeer, RADION, camera/tijdlijn, destructie/audio. Alleen na inspectie en bewijs.
VERVANGEN: ruimteschipselectie incl. D1/D2-mesh, rendererarchitectuur, UI, oude werkprocessen; cockpitfase vervalt.
ARCHIVEREN: unieke niet-actieve bronnen, oude labs/renders, oude cockpit en schepen als referentie; geen actieve CC6-afhankelijkheid.
VERWIJDEREN: alleen geverifieerde duplicaten en niet-benodigde lokale bestanden na acceptatie en veilig herstel. Geen beslissingen op bestandsnaam alleen.
## Lokale layout
Documents/CC6/{assets,geodata,generated,exports,cache,evidence,profiles}; Git ~/CC6. Assets per categorie, manifest met SHA256/bytes/bron/licentie/lokale relatieve locatie/Drive herstelpad.
## Gates
A inventaris lokale kandidaten en Drive CC5, markeer ontbrekende toegang; B exacte bronselectie en hash per gekozen bestand, coverage, afhankelijkheden/licentie; C ruimtecontrole (30 GB + tijdelijke behoefte), back-upcheck, conflictvrije overdracht; D bron/doel hash, herstelproef, minimale native basisomgeving; E migratierapport en acceptatie; F afzonderlijke opruimactie. F nooit voor E. Geen rclone sync of bulkdelete.
## Inventarisatie
tools/inventory.py scant projectgerichte locaties en Drive CC5; geen bronbestanden wijzigen, geen grote inhoud downloaden of hashen in fase A. Extra locaties kunnen later expliciet worden meegegeven. Rapport gzip in Documents/CC6/evidence, poging tot upload naar drive:CC6/evidence. Beschouw ongelezen locaties en mislukte Drive-listing als onvolledig. Hashen van geselecteerde data pas na selectie, tenzij bestaand geverifieerd manifest bruikbaar.
