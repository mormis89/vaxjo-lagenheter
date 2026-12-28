# Mejlbevakning

Besökaren väljer filter på sajten och anger sin mejladress. `Kod.gs` körs i ett Google-konto (Apps Script), läser sajtens `data/annonser.json` varje timme och mejlar nya träffar. Gratis, inget kort. Adresserna ligger i ett privat kalkylark i samma konto.

Ett vanligt Google-konto får skicka till 100 mottagare per dygn. Mejlen har kontots adress som avsändare, så använd gärna ett eget konto för sajten.

## Sätt upp (en gång)
1. Öppna https://script.google.com och välj **Nytt projekt**.
2. Ersätt innehållet i `Kod.gs` med filen `Kod.gs` härifrån och spara.
3. Välj funktionen `installera` i listan högst upp och tryck **Kör**. Godkänn behörigheterna. Google varnar att appen inte är verifierad: **Avancerat** → **Öppna projektet**.
4. **Distribuera** → **Ny distribution** → typ **Webbapp**. Kör som: **Jag**. Vem har åtkomst: **Alla**.
5. Kopiera webbadressen (slutar på `/exec`) och sätt den i `PRENUMERATION_URL` i `site/app.js`. Då syns knappen på sajten.

Ändras `Kod.gs` i repot: klistra in på nytt och välj **Distribuera** → **Hantera distributioner** → pennan → **Ny version** (då behålls adressen).
