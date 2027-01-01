# CLAUDE.md – Lediga hyreslägenheter i Växjö

Svenska i gränssnitt, kod och svar. Privat bruk.

## Status (2026-12-22)
- 29 källor i `config/kallor.yaml` (~630 förstahandsannonser + ~60 från privatkonton på Qasa). Qasa: bolagens förstahandsannonser finns redan via HomeQ och hoppas över; övriga Qasa-annonser tas med och märks `privat` när kontot inte är ett bolagskonto (där finns både privatpersoner och bolag som Beckers Fastigheter). De visas alltid, märkta "Privat uthyrare" (ägarens beslut 2026-12-23). Inga namn sparas för privatkonton.
- Jämfört 2026-12-22 med Kvalsters 100 senaste annonser: alla bolagskällor där fanns redan hos oss; enda luckan var Qasas privatkonton (nu med). HomeQ-nyproduktion (typ `project`) hämtas per projekt. GBJ Bostads egen lista: källan `gbj` är byggd men avstängd (2026-12-23: en hämtning från molnmiljön går igenom, men GitHub Actions får en spärrsida). Kringgås inte, länkas från värdfliken. Deras annonser länkar till HomeQ och får då samma objekt-ID.
- Hämtning var tredje timme dagtid (06:17–21:17 vintertid, ägarens beslut 2026-12-22) och publicering på GitHub Pages via Actions. Tunga källor kan ha `min_timmar` i `kallor.yaml` (Sveafastigheter: 24 h, ~50 sidor per hämtning) så att de inte belastas oftare. ~55 anrop per körning utöver det. Plattformarna hämtas samtidigt, men källor på samma plattform en i taget: de delar server (Vidingehem och K2A hos Momentum, de med `ledigt` hos Vitec). Dela aldrig upp hämtningen på flera GitHub-jobb.
- Jämfört 2026-12-23 med lagenhet.se, hyrabostad.se och lagenheter24.se (ägarens begäran): saknades Stubor (~100 studentbostäder), CartagenaHem, Sundberg och ThuleHus/Hjalmar Petri (nu egna källor; Stubor och ThuleHus via Hogia Bostadsportal). Edberg har en `bevakning`-källa som larmar när sidan inte längre säger att inget är ledigt. Riksbyggens portal visar inga bostäder alls (bara lokaler och parkering, 2026-12-23). Värdar utan hämtbar lista (Stenlyckebo, TJ Gruppen, Riksbyggen) står som `egen:`-poster i `config/vardar.yaml`. Delade rum på Qasa tas fortfarande inte med. Värdarnas egna studentrum i delade lägenheter (Vidingehem dubblett/triplett, Heimstaden Co-Living, SBS korridor) visas, märkta "Delad lägenhet" (`delad`, ägarens beslut 2026-12-24).
- Jämfört 2027-01-01 med Kvalster (ägarens begäran), tre tysta fel rättade: Nivikas lista ritas med JavaScript (HTML-sidan alltid tom, nu `json_lista`), orten Tjureda saknades i `kommun_orter` och Vidingehems område "Dädesjö" sorterades bort. Därför: en `ledigt`-sida utan både annonser och träffräknare är ett fel, och `endast_kommun: true` gör att orten aldrig gömmer något (Vidingehem, Rappe). Samtrygg hämtas inte: ingen Växjösida, och robots.txt spärrar sökningen. Upprepa vid behov med `python -m vaxjo.jamfor` från en Claude-tråd (verktyg, aldrig en källa; kontrollera alltid hos värden). Det går inte från GitHub Actions: Kvalster visar en spärrsida där, och den kringgås inte.
- Täckningskoll i varje hämtning (`vaxjo/tackning.py`, inga nätanrop): bolag som syns för första gången på HomeQ/Qasa ger en GitHub-issue (etikett `tackning`). Kända bolag i `data/tackning.json`. Månadsvis hyresvärdslista från SCB (provkörd: 170 bolag, näringsgren 68201).
- Sista ansökan förlängs av värden (Vidingehem och K2A: var femte dag) och finns bara på detaljsidan. Cachade detaljer hämtas därför igen när datumet passerat eller efter 7 dagar (`detalj_inaktuell` i `modell.py`). Hittat 2026-12-24: 64 öppna annonser doldes. `data/cache/forst_sedd.json` minns när en annons först sågs (60 dagar), så att en som kommer tillbaka inte märks "Ny". Qasa saknar fast ordning mellan sidor: allt hämtas på en sida och antalet kontrolleras.
- Skydd mot tysta fel (storgranskning 2026-12-24): en källa får inte bli tom utan att vi vet varför. `sidtext`/`radtext` i `kallor.yaml` kontrollerar att listsidan är rätt sida och att alla annonser lästs, Vitec-sidornas eget antal träffar jämförs, spärrsidor med status 200 räknas som fel (`SPARRSIDOR`), och en uppgift som försvinner ur nästan alla annonser ger en varning. Ny HTML-källa ska ha `sidtext` och helst `radtext`. Larm (etikett `hamtfel`) kommer efter två körningar i rad, bevakade sidor direkt. Stannar ett helt arbetsflöde skapar `larma.yml` en issue (`korfel`), och sajten säger själv till när data är äldre än ett dygn.
- HomeQ: hyresvärdens namn tas från annonsens detaljer (söklistans karta saknade 22 av 65), sparas bara när det är ett bolag. `bolagsnamn` i `kallor.yaml` översätter till vårt namn (Stubor, Evedalum).
- 2026-12-24 gicks hela SCB-listan igenom (domänprov på alla ogranskade bolag, sökningar på en del). Ny källa: Hofs Park (kooperativ hyresrätt för 65+, `typ: senior`; hyran är den med insats, därför står "insats" i värdnamnet; husnumret saknas så kartläget är gatans). Övriga träffar står i `config/vardar.yaml`.
- Karta: positioner från källan, annars Växjö kommuns adresspunkter (öppen ArcGIS-tjänst `gis1.vaxjo.se/.../Grundkarta/MapServer/100`, 32 520 punkter, samma källa som OpenAddresses; hittad 2026-12-22), annars OpenStreetMap (exakt husnummer), sist gatans läge märkt ungefärligt (`lage: "gata"`, streckad markör – ägarens beslut). Licens för kommunens lager är inte angiven (ingen villkorssida hittad 2026-12-22); ägaren beslutade att använda det eftersom OpenAddresses gör det sedan länge. Vi frågar bara efter annonsernas adresser, laddar aldrig ner hela registret och visar källa "Växjö kommun". Säger kommunen nej: ta bort steg 1 i `geokod.py`. Lantmäteriet behövs inte längre.
- Sajten: karta (vänster) och lista samtidigt på dator, kartan överst och hopfällbar på mobil. Annonsen visar "Tillagd <datum>" = `forst_sedd` (källorna anger inget publiceringsdatum), dagens annonser "Tillagd idag 22:20" = `forst_sedd_tid` (hämtningens tid i UTC, visas i svensk tid, `null` före 2026-12-27; ägarens önskemål 2026-12-27); "Ny" sätts aldrig på annonser från första spårningsdagen 2026-12-22.
- Sajten hålls till privat bruk tills vidare (ägarens beslut 2026-12-23): `noindex` i `site/index.html`, tas bort när ägaren vill sprida sidan.
- Hela kartan ska synas direkt utan skroll, på dator och mobil (ägarens önskemål 2026-12-24): `.kartkolumn` fyller det som är kvar under sidhuvud och filter, höjderna mäts i `matHojder()`. På mobil stängs filterpanelen med "Visa N lägenheter", som går till listan.
- Listan ritas 40 annonser i taget och fylls på vid skroll (ägarens önskemål 2026-12-24). Hela `annonser.json` läses ändå direkt, eftersom karta, filter och antal behöver alla.
- Filtret följer med vid scroll. Avstånd till centrum = fågelvägen till Speakers Corner, Storgatan 20–24 (ägarens beslut 2026-12-23), räknas i webbläsaren, "ca" när bara gatan är känd.
- Maxhyra, yta och avstånd är reglage (ägarens önskemål 2026-12-26). Rutans text är det som gäller och går att skriva i, handtaget följer med (`REGLAGE` i `app.js`: skalor och tolkning). Ändläget betyder ingen gräns. Avståndet har täta steg nära centrum (100 m upp till 2 km).
- Balkong/uteplats (`balkong`, `uteplats`): bara när källan anger det som egenskap (Momentum, HomeQ, Qasa, Heimstaden, Victoriahem, Sveafastigheter m.fl.), aldrig tolkat ur fritext. Ett gemensamt filter, i rullgardinen "Övrigt" där fler småfilter kan läggas (ägarens önskemål 2026-12-23).
- Hyresvärdsfliken: tät lista i spalter med bara länk till hemsidan och antal lediga, värdar utan annonser hopfällda under. Inga kort och inget filter (ägarens beslut 2026-12-23). "Tipsa om en hyresvärd" skickar till ägarens Google-formulär (fältnummer i `app.js`; ändras frågorna i formuläret måste de uppdateras) – ägarens mejladress får aldrig ligga på sajten. Sidfotens "Hör av dig här" (rättelse eller borttagning, 2026-12-23) skickar till samma formulär, märkt `RÄTTELSE/BORTTAGNING` i länkfältet. Fliken visar bara nåbara värdar (annonser eller webbplats); orgnr och adresser publiceras inte.
- Mejlbevakning (ägarens önskemål 2026-12-28, bara till ägaren): `vaxjo/bevakning.py` körs i hämtningen och mejlar nya träffar via Resend (gratis; testavsändaren når bara Resend-kontots egen adress). Secrets: `RESEND_API_KEY`, `MAIL_TILL`, `BEVAKNING_FILTER` (JSON från sajtens "Mejla mig", som bara syns efter `?bevaka`). Saknas någon skickas inget. Filterreglerna finns både i `app.js` och `bevakning.py`; `tests/test_bevakning.py` jämför dem. Felrapporten blir en publik issue: aldrig adress, filter eller Resends svarstext där. Testmejl: arbetsflödet `testmejl`.
- Ej klart: I `config/vardar.yaml` är 13 värdar granskade (Batten och Värendshem hittades via domänprov och Hyresgästföreningens pressmeddelanden; webbsökning på enskilda småbolag ger nästan inget). De flesta övriga SCB-bolagen är små enfastighetsbolag utan egen webbplats; deras lediga lägenheter syns i regel via HomeQ.

## Filkarta
- `vaxjo/hamta.py` – steg 1, hämtar varje aktiv källa → `data/kallor/<id>.json`, `data/status.json`, `data/cache/<id>.json`
- `vaxjo/geokod.py` – steg 1b, kartposition: Växjö kommuns adresspunkter → OpenStreetMap exakt husnummer → gatans läge (`precision: gata`). Cache `data/cache/geokod.json` (`v` = cacheversion).
- `vaxjo/sla_ihop.py` – steg 2, slår ihop → `data/annonser.json` (sajtens enda datafil för annonser)
- `vaxjo/bygg.py` – steg 3, kopierar `site/` + datafiler till `_site/` och lägger in `config/vardar.yaml` i värdlistan
- `vaxjo/kallor/` – en tolkare per plattform: `momentum` (Vidingehem, K2A), `ledigt` (CA, Brinova, Victoriahem, Sveafastigheter, Nivika, M2, K-Fastigheter), `heimstaden`, `homeq`, `qasa` (öppet GraphQL-API), `hogia` (Stubor, ThuleHus), `smasidor` (SBS, Famera, Rappe, Nordic Care, Batten, Värendshem, CartagenaHem, Sundberg, Hyreshuset, HSB, Evedalum, Axcell, Haglinds, Hofs Park)
- `vaxjo/modell.py` – annonsformatet (`FALT`, inkl. `privat`) och tolkhjälp. `vaxjo/natverk.py` – snäll HTTP-klient.
- `vaxjo/scb.py` – hyresvärdar ur SCB:s företagsregister → `data/vardar.json`, `data/nya_vardar.md`
- `vaxjo/bevakning.py` – mejlbevakningen; läget i `data/cache/bevakning.json`
- `vaxjo/jamfor.py` – jämför `data/annonser.json` med Kvalster vid behov, rapport till stdout, sparar inget
- `vaxjo/larm.py`, `vaxjo/lankkoll.py` – larmtexter till GitHub-issues (lankkoll letar även efter nya annonstyper hos Momentum-värdarna)
- `config/kallor.yaml` (källregler, stäng av med `aktiv: false`), `config/rattelser.yaml` (handrättningar per annons), `config/vardar.yaml` (handrättningar per hyresvärd), `config/scb.yaml`
- `site/` – statisk HTML/CSS/JS som läser `data/annonser.json` och `data/vardar.json`. Karta med Leaflet + markercluster i `site/lib/` (låsta versioner, se `VERSIONER.md`), kartbilder från OpenStreetMap.
- `tests/` – pytest-tester mot `tests/fixtures/` (små sparade svar), `tests/roktest.mjs` (Playwright, dator + mobil)
- `.github/workflows/` – `larma` (issue när ett helt flöde stannar), `hamta` (var tredje timme dagtid), `publicera` (vid sajtändring + efter hämtning), `tester`, `veckokoll`, `scb` (månadsvis)

## Kommandon
```
pip install -r requirements.txt -r requirements-dev.txt
python scripts/snabbtest.py            # tester valda efter ändrade filer (mot HEAD~1)
python -m pytest                       # alla offline-tester
python -m vaxjo.hamta [källa ...]      # hämta (riktiga anrop)
python -m vaxjo.sla_ihop && python -m vaxjo.bygg
python -m vaxjo.jamfor [sidor]         # jämför med Kvalster (20 = hela listan)
npm ci && node tests/roktest.mjs       # röktest av _site/
```

## Regler
- Inget får kosta pengar: inga betaltjänster, inga betalda API-anrop (inte heller via Composio, Google Maps e.d.), inga konton med kortkrav.
- Driften får aldrig bero på AI, en lokal dator eller tillfälliga filer. Allt beständigt ligger i repot; nycklar i GitHub Secrets.
- Ett fel i en källa får inte stoppa andra eller radera data: förra resultatet behålls. Tomt svar från en tidigare full källa godtas först efter 3 körningar i rad (utom `tom_ok`).
- Var snäll mot källorna: paus mellan anrop, respektera Retry-After, cacha detaljsidor och hämta bara nya.
- Slå bara ihop dubbletter vid samma objekt-ID eller exakt adress + lägenhetsnummer. Gissa aldrig. Undantag (koordinatorns val 2026-12-23, lätt att ta bort: `dubblett_mot` i `kallor.yaml`): Hyreshuset göms mot en HomeQ-annons med samma gata, nummer, rum och yta som har hyra; en mot en, och vid tvekan visas båda.
- Saknas en uppgift: `null` i data, "saknas" på sajten. Uppskatta aldrig. Undantag: kartläge på gatan, alltid tydligt märkt som ungefärligt.
- Lagra inga personuppgifter (inga namn, e-post eller telefon från annonser; Rappes inläggstext sparas inte).
- Ny källa på känd plattform = en post i `config/kallor.yaml`. Ny plattform = ny tolkare + fixture + test.
- Tredjepartskod (inofficiella actions) körs i eget jobb utan hemligheter och skrivrätt, med låst version. Alla actions är låsta till commit-SHA.

### SCB:s API (användarvillkor godkända med BankID av ägaren)
- Nyckeln `SCB_API_NYCKEL` är personlig: bara som GitHub Secret, skrivs aldrig ut, delas aldrig.
- Högst 5 anrop/s (vi pausar 0,3 s). Inte 04:00–04:30. Månadsvis räcker.
- Använd bara "urval"-anropen (utan `/full`) – de saknar telefon och e-post.
- Ta bara med tillåtna juridiska former (`config/scb.yaml`) och inget som liknar personnummer. Spara bara bolagsuppgifter.
- Ange källa: "SCB … egen bearbetning". Visa reklamspärr.

## Arbetssätt
- Små ändringar med låg risk får gå direkt till `main` när testerna går igenom. Schema för datafält (`FALT`, datafilernas format), körschema, kostnader och stora riskabla ändringar kräver ägarens godkännande. Meddela kort när något är ute.
- Uppdatera den här filen i samma ändring vid väsentliga beslut.
- Läs bara de rader som behövs; läs aldrig stora datafiler (`data/`) i sin helhet.
- Design bara på begäran, små förslag som bilder, en del i taget.

## Säkerhet: inga agent-skills från skills.sh
- Installera eller hämta aldrig skills från skills.sh eller surge.sh (skadlig kampanj "LeaderboardCoup", dec 2026). Spärrat i `.claude/settings.json`. Bara Anthropics egna skills används.
