# CC6 status R00
- Audit: 12/12 afgerond 2026-12-15. Productkeuzes docs/DECISIONS.md; regels AGENTS.md.
- Fase: migratie-inventarisatie. Geen geaccepteerde renderer, film of native test. Geen CC5.1-bestanden gewijzigd/verplaatst/verwijderd.
- CC5.1 referentie: cmon87/CC5 branch CC5.1 commit 31adfd94c91cfa845e84c31d5ac4f09c08b3981f eerder gecontroleerd 2026-12-15; herverifiëren vóór imports. Geen oude code geïmporteerd.
- RGB/CIR: assets/SOURCES.json bevat historische 4 × 4 km detailbbox en archiefrapport, niet definitieve 7 × 7 km grens. Lokale aanwezigheid, 7 × 7 km coverage, ontbrekende CIR-tegel, pixeldecodering NOT_RUN. Drive MD5 volgens gebruikersrapport, geen nieuwe verificatie.
- Volgende batch: voer read-only inventaris op telefoon uit, vergelijk met Drive en Git. Selecteer benodigde bronversies per categorie, bepaal dekking en SHA256; nog geen migratie.
- Blockers: lokale telefoonopslag niet direct toegankelijk vanuit chat; rapport vereist. Native GPU en VR-speler NOT_RUN. D2-overdracht NOT_RUN.
- Kandidaat candidate/migration-r00; main blijft bestaande beleidsbasis tot acceptatie. Geen automatische promotie.
