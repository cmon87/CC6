# R08 gezamenlijke wereld

## Start en herstel

SOURCES.r08_integrated_world koppelt het pakket aan de broncommit, de archiefleden, de afgeleide bestanden, de herstelroute en het bewijs. config/world_r08.json bevriest de invoer. Controleer de werkelijke kandidaatcommit in Git. Gebruik in Termux in plaats van SHA de eerste twaalf of meer hextekens van de geverifieerde commit.

```sh
cd ~/CC6 && git fetch --no-tags origin candidate/migration-r00 && git show SHA:tools/start_r08.py | python - SHA
```

De expliciete startactie controleert afkomst, bestanden en reserve. Zij laat de checkout staan en gebruikt alleen de vier vastgelegde bestanden in ~/CC6_R08/releases/<commit>. Alleen het nieuwe afgeleide archief wordt zo nodig vooraf opgehaald via rclone. Het wordt op schijf één keer bewaard. Geen verborgen downloads van de renderer. De zes bestaande Babylon bestanden in ~/CC6_BABYLON_R03/vendor moeten lokaal dezelfde inhoud hebben als in het getoetste R07E rapport. Bij afwijking stopt de start. Ondergrens 30 GB plus 200 MB voor tijdelijke installatie en bewijs. Een bestaand afwijkend archief blijft staan.

De start controleert HTTP health en HTML en opent de gewone browser met #test. Open de getoonde URL in Chrome als de standaardbrowser afwijkt. Eén bundel per proef, afzonderlijke omgevingsproef en dezelfde statische wereld per backend. Zonder #test alleen preview. De beheerder en config/browser_release.json blijven op R07E. Sluit de kandidaat met Ctrl+C en gebruik de bestaande beheerder voor R07E. De kandidaat gebruikt een andere lokale poort en schakelt de actieve release niet uit. Verplaats config/browser_candidate_r08.json pas na gecontroleerde native start en beoordeling via een aparte Git wijziging naar de releasepointer. Geen beheerderupgrade of main promotie.

## Grenzen van de geometrie

* EPSG 28992 en oorsprong volgens config/region_r01.json. Rechtsdraaiend, X oost, Y omhoog en Z zuid in meters. NAP voorlopig voor AHN. 3DBAG EPSG 7415. De tien aangevulde groepen zijn kandidaten met een landrooster van 2 m en wateruitsneden. De oorspronkelijke detailgeometrie blijft intact. De buitenring van 20 m is opnieuw aangesloten en ontbrekende achtergrondcellen hebben een voorlopige afstandsgewogen basis. De som van de oppervlakken is geen zelfstandig bewijs van afwezigheid van overlap.
* De 5 m ring rond 0363100012112975 heeft een mediane afwijking van 0,598 m en haalt de toets van 0,50 m niet. Afzonderlijke lokale steun geldt alleen in de gezamenlijke contour, in gaten en met een nabijgelegen buitenvenster met ten minste 12 procent AHN dekking en minder dan 0,50 m verschil. 73.585 cellen in het ondersteunende raster voldoen. Geen conclusie dat elke cel als vertex is gebruikt. Restschattingen zijn geen metingen. DSM dient alleen voor dakproxies. De eerder onzekere gemeenschappelijke hoogte bij RD 117200, 484400 blijft INCONCLUSIVE. De afwijkende 2 m rand staat in report.json. Geen versoepeling van de bestaande naadgrens.
* Water gebruikt de 98 BGT triangulaties en de 5e percentielen van de R07L oevermonsters. Gedeelde grens langer dan 1 cm geeft voorlopige verbinding. Per groep gewogen gemiddelde met wortel van het monsteraantal als gewicht, begrensd tot het laagste percentiel plus 15 cm, daarna 18 cm vrijboord. Waar nodig extra begrenzing tot 15 mm onder de laagste gekoppelde oeververtex. Gelijke initiële schattingen delen die conservatieve begrenzing. Per object staan waarde, groep, bronspreiding en eventueel oorspronkelijke schatting in report.json. Onzeker bij sluizen, gemalen en peilgrenzen. Verticale oevervlakken sluiten aan op de geschatte waterspiegel. Geen officiële peilen.
* Buiten de detailzone is het landschap een regionale basis. Gebouwen en afzonderlijke watergeometrie zijn centraal, objectlagen volgen hun eigen brondekking. Actuele regionale volledigheid, strikte naden, verticale nauwkeurigheid en bronrechten blijven open. Geen nieuwe algemene gegevensronde.

## Objectcontract

Gebruik de versie en hashes van het pakket en de bronarchieven met de stabiele ID van iedere rij in instances.json. Bronnen blijven afzonderlijk herstelbaar. R04 verwijst hier naar source_recovery_r04. De RD oorsprong van die teruggevonden lagen komt uit files/00030/radion_ground_core_1km.json. De lokale offset is ongeveer +20,664 m in X en −57,500 m in Z. De toets tegen R07I is onafhankelijk voor licht, indirect voor bomen en infrastructuur. Oude Y waarden zijn uitgesloten.

| Laag | Rij en betekenis |
| --- | --- |
| trees | Bronrij, X, maaiveld, Z, categorie 0 tot 5 volgens radion_trees.json, hoogte in m. Afstandstoets 0,8 m. Geen gemeentelijk ID bewezen. |
| clusters | R07L component, X, maaiveld, Z, straal, hoogte. Alleen niet door teruggevonden records verklaarde clusters. Geen telling van extra bomen. |
| lights | R07I ID of bronrij, X, maaiveld, Z, klasse. Eerst Amsterdam en BGT, dan records met real vlag. Nabijheid 1,5 m is een hypothese. |
| poles, signals, lines | R04 bronrij en grondpositie of lijst driedimensionale punten. Hoogtes en bovenleidingen zijn voorlopig. Verkeerslichten komen uit heads. Geen bewegende voertuigen. |
| buildings | BGT ID, BAG verwijzing, optionele cataloguskandidaat, R07I aanwezigheid, basis, dak, methode, eerste dakdriehoek en aantal. BGT contouren bepalen de geometrie. |

Plaatsingen gebruiken driehoeksinterpolatie met uitsluiting van ontbrekende steun. De runtime gebruikt gedeelde voorlopige vormen met voet op Y, metrische schaal en geen geaccepteerd modelniveau. Voor gebouwen zijn wereldcoördinaten al ingebakken. Het materiaal is een eerste onverlichte winternacht met twee gebakken grondatlassen, lichtvlekken, vensters en eenvoudige nevel. Geen filmshader. Speciale bronrecords uit de vastgepinde catalogus blijven auto_place false. Pas modellen en lichtregisters toe na bevestiging van bronhash, rechten, BAG relatie, footprint, schaal, assen, grondpivot, rotatie, detailniveau en materiaalversie. Geen aanname op basis van adres of typologie alleen.

## Reproductie en acceptatie

Offline bouw met de versies in tools/evidence_r08.json. Geef tools/world_r08.py een invoermap en een nieuwe uitvoermap. Gebruik de zeven archieven G.zip tot en met L.zip plus R.zip volgens de SHA256 waarden in config/world_r08.json, en de acht daar geregistreerde AHN bestanden. De builder gebruikt tools/region_transition_r07j.py voor de GLB functies. Geef tools/validate_world_r08.py en tools/test_world_r08.py het afgeleide world.zip. Voer node tools/test_ui_r08.cjs en node tools/validate_documentation.cjs --self-test uit. R07E blijft onafhankelijk herstelbaar. Geen bronbestanden verwijderen.

Native bewijs in Documents/CC6/evidence en na bevestiging drive:CC6/evidence als CC6_R08_NATIVE_*.zip. Controleer Git en bestanden, versie, backend, de omgevingsproef, zeven meshlagen, instanties, foutmeldingen, vier standpunten en tien frameintervallen per standpunt. Beoordeel hoog, onthulling, laag en cirkel op gaten, z fighting, hoogte, helderheid en samenhang. Dit zijn inspectiebeelden en geen definitieve productiecamerabesluiten. Controleer beide backends op dezelfde compositie en bruikbare bediening. Beschikbaar batterijbewijs van Termux:API is geen GPU temperatuur. De schatting omvat GLB en atlasterreinen, geen volledige GPU meting. Ontbrekende beelden, vastlopers, zichtbaar verlies, conflicten of ontbrekende assetrefs blokkeren acceptatie. Geen eis voor realtime filmweergave. Simon beoordeelt esthetiek. VR180, export, audio, schepen en storyboard blijven ongewijzigd.
