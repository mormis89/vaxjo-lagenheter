// Röktest av den byggda sajten (_site/) i Chromium, på dator och mobil.
// Kör: python -m vaxjo.bygg && node tests/roktest.mjs
import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { extname, join, normalize } from "node:path";
import { chromium, devices } from "playwright";

const ROT = join(process.cwd(), "_site");
const TYPER = { ".html": "text/html; charset=utf-8", ".css": "text/css", ".js": "text/javascript", ".json": "application/json", ".svg": "image/svg+xml" };

const server = createServer(async (req, res) => {
  const sokvag = normalize(decodeURIComponent(new URL(req.url, "http://x").pathname)).replace(/^(\.\.[/\\])+/, "");
  const fil = join(ROT, sokvag.endsWith("/") ? sokvag + "index.html" : sokvag);
  try {
    const data = await readFile(fil);
    res.writeHead(200, { "Content-Type": TYPER[extname(fil)] || "application/octet-stream" });
    res.end(data);
  } catch {
    res.writeHead(404).end();
  }
});
await new Promise((ok) => server.listen(0, "127.0.0.1", ok));
const url = `http://127.0.0.1:${server.address().port}/`;
const allaData = JSON.parse(await readFile(join(ROT, "data", "annonser.json"), "utf8"));
// Privata uthyrare (Qasa) visas alltid, märkta med en etikett.
const data = allaData;
const { vardar } = JSON.parse(await readFile(join(ROT, "data", "vardar.json"), "utf8"));
const antalPrivata = data.annonser.filter((a) => a.privat).length;

const fel = [];
const kontroll = (villkor, text) => { if (!villkor) fel.push(text); };

const browser = await chromium.launch();
for (const [namn, kontext] of [["dator", { viewport: { width: 1280, height: 900 } }], ["mobil", devices["iPhone 13"]]]) {
  const ctx = await browser.newContext({ ...kontext, locale: "sv-SE" });
  const sida = await ctx.newPage();
  // Kartbilder hämtas inte i testet (snällt mot OpenStreetMap och oberoende av nätet).
  await sida.route("https://tile.openstreetmap.org/**", (r) => r.fulfill({ status: 204, body: "" }));
  // Mejlbevakningen testas med en låtsad adress, oavsett om den riktiga är satt.
  const anmalningar = [];
  await sida.route("**/app.js", async (r) => {
    const kod = await readFile(join(ROT, "app.js"), "utf8");
    await r.fulfill({ contentType: "text/javascript", body: kod.replace(/const PRENUMERATION_URL = "[^"]*";/, 'const PRENUMERATION_URL = "https://bevakning.example/exec";') });
  });
  await sida.route("https://bevakning.example/**", (r) => {
    anmalningar.push(new URLSearchParams(r.request().postData()));
    return r.fulfill({ contentType: "application/json", headers: { "access-control-allow-origin": "*" }, body: '{"ok":true}' });
  });
  const konsol = [];
  sida.on("pageerror", (e) => konsol.push(e.message));
  sida.on("console", (m) => m.type() === "error" && konsol.push(m.text()));
  await sida.goto(url);
  await sida.waitForFunction(() => !document.querySelector("#uppdaterad").textContent.includes("Laddar"));
  // Hela kartan ska synas direkt, utan skroll.
  await sida.waitForFunction(() => document.querySelector("#kartnot").textContent.length > 0);
  const [kartTopp, kartBotten, fonster] = await sida.evaluate(() => {
    const r = document.querySelector("#karta").getBoundingClientRect();
    return [r.top, r.bottom, window.innerHeight];
  });
  kontroll(kartBotten <= fonster && kartBotten - kartTopp >= 200, `${namn}: hela kartan syns inte direkt (${kartTopp}–${kartBotten} av ${fonster}px)`);
  // Bevaka: rutan visar valda filter och skickar dem.
  await sida.fill("#filter input[name=sok]", "teleborg");
  await sida.click("#bevaka-knapp");
  kontroll((await sida.textContent("#bevaka-filter")).includes("teleborg"), `${namn}: bevakningsrutan visar inte filtret`);
  await sida.fill("#bevaka input[name=email]", "test@example.com");
  await sida.click("#bevaka .primar");
  await sida.waitForFunction(() => document.querySelector("#bevaka-status").textContent.includes("Kolla din mejl"));
  kontroll(anmalningar.length === 1 && JSON.parse(anmalningar[0].get("filter")).sok === "teleborg", `${namn}: anmälan skickade fel filter`);
  await sida.click('#bevaka button[value="stang"]');
  await sida.fill("#filter input[name=sok]", "");
  // Inga träffar: listan förklarar varför och kan återställas.
  await sida.fill("#filter input[name=sok]", "finnsinteqx");
  kontroll(await sida.isVisible("#tomt"), `${namn}: tom lista saknar förklaring`);
  await sida.click("#tomt-knapp");
  kontroll(await sida.isHidden("#tomt") && (await sida.inputValue("#filter input[name=sok]")) === "", `${namn}: tom lista går inte att återställa`);
  if (namn === "mobil") {
    kontroll(await sida.isHidden("#filter input[name=hyra]"), `${namn}: filtren är inte ihopfällda`);
    await sida.click("#fler-filter");
    kontroll((await sida.textContent("#visa-traffar")).includes(String(data.annonser.length)), `${namn}: knappen i filterpanelen visar fel antal`);
    await sida.click("#visa-traffar");
    kontroll(await sida.isHidden("#filter input[name=hyra]"), `${namn}: filterpanelen stängs inte`);
    await sida.waitForTimeout(1200);
    const huvud = await sida.evaluate(() => document.querySelector(".listhuvud").getBoundingClientRect().top);
    kontroll(huvud >= 0 && huvud < 150, `${namn}: filterpanelens knapp går inte till listan (${huvud}px)`);
    await sida.evaluate(() => window.scrollTo(0, 0));
    await sida.click("#fler-filter");
  }

  kontroll((await sida.textContent("h1")).includes("Växjö"), `${namn}: rubriken saknas`);
  // Listan ritas i omgångar: 40 först, fler vid skroll. Resten av testet körs med hela listan framme.
  const visade = () => sida.locator(".annons").count();
  if (data.annonser.length > 200) {
    kontroll((await visade()) === 40, `${namn}: listan börjar med ${await visade()} annonser i stället för 40`);
    kontroll((await sida.textContent("#antal b")) === String(data.annonser.length), `${namn}: antalet räknar bara de visade annonserna`);
    const langtNer = await sida.evaluate(() => { const { id } = visadLista[120]; visaIListan(id); return id; });
    await sida.waitForTimeout(1500);
    kontroll(await sida.evaluate((id) => {
      const r = document.querySelector(`.annons[data-id="${CSS.escape(id)}"]`)?.getBoundingClientRect();
      return Boolean(r) && r.top >= 0 && r.bottom <= window.innerHeight;
    }, langtNer), `${namn}: "Visa i listan" hittar inte en annons längre ner`);
    kontroll((await visade()) < data.annonser.length, `${namn}: hela listan ritas utan skroll`);
  }
  for (let i = 0; i < 100 && (await visade()) < data.annonser.length; i++) {
    const fore = await visade();
    await sida.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
    await sida.waitForFunction((n) => document.querySelectorAll(".annons").length > n, fore, { timeout: 3000 }).catch(() => { i = 100; });
  }
  const dubbletter = await sida.evaluate(() => { const id = [...document.querySelectorAll(".annons")].map((x) => x.dataset.id); return id.length - new Set(id).size; });
  kontroll(dubbletter === 0, `${namn}: ${dubbletter} annonser visas dubbelt`);
  await sida.evaluate(() => window.scrollTo(0, 0));
  if (namn === "mobil" && (await sida.isHidden("#filter input[name=hyra]"))) await sida.click("#fler-filter");   // "Visa i listan" stänger panelen
  const antal = await visade();
  kontroll(antal === data.annonser.length, `${namn}: visar ${antal} annonser, datafilen har ${data.annonser.length}`);
  kontroll(/\d+ av \d+/.test(await sida.textContent("#antal")), `${namn}: antalstexten saknas`);
  if (antalPrivata) {
    kontroll((await sida.locator(".etikett.privat", { hasText: "Privat uthyrare" }).count()) === antalPrivata, `${namn}: privata saknar etikett`);
  }

  kontroll((await sida.locator(".etikett", { hasText: "Delad lägenhet" }).count()) === data.annonser.filter((a) => a.delad).length,
    `${namn}: delade lägenheter saknar etikett`);

  if (data.annonser.length) {
    kontroll(await sida.isHidden("#rensa"), `${namn}: "Rensa filter" syns utan filter`);
    await sida.selectOption("#filter select[name=sortera]", "hyra");
    await sida.fill("#filter input[name=hyra]", "1");
    await sida.click("#rensa");
    kontroll((await sida.locator(".annons").count()) === data.annonser.length && (await sida.inputValue("#filter input[name=hyra]")) === "",
      `${namn}: "Rensa filter" rensar inte`);
    kontroll((await sida.inputValue("#filter select[name=sortera]")) === "hyra", `${namn}: "Rensa filter" ändrar sorteringen`);
    kontroll(await sida.isHidden("#rensa"), `${namn}: "Rensa filter" göms inte efteråt`);
    await sida.selectOption("#filter select[name=sortera]", "nyast");
    const idag = new Date().toLocaleDateString("sv-SE");
    kontroll((await sida.locator(".annons .alder", { hasText: "Tillagd idag" }).count())
      === data.annonser.filter((a) => a.forst_sedd === idag).length, `${namn}: "Tillagd idag" räknar fel`);
    const medTid = data.annonser.filter((a) => a.forst_sedd === idag && a.forst_sedd_tid).length;
    kontroll((await sida.locator(".annons .alder", { hasText: /Tillagd idag \d\d:\d\d$/ }).count()) === medTid, `${namn}: klockslag på dagens annonser räknar fel`);
    await sida.selectOption("select[name=var]", "tatort");
    const tatort = await sida.locator(".annons").count();
    kontroll(tatort === data.annonser.filter((a) => a.tatort).length, `${namn}: tätortsfiltret räknar fel`);
    await sida.selectOption("select[name=var]", "kommun");
    await sida.fill("#filter input[name=hyra]", "1");
    kontroll((await sida.locator(".annons").count()) === data.annonser.filter((a) => a.hyra !== null && a.hyra <= 1).length,
      `${namn}: hyresfiltret räknar fel`);
    // Reglagen: 0 och ändläget filtrerar inget, tangentbord och handtag ändrar rutans värde, och rutans värde flyttar handtaget.
    const varde = async (ruta) => (await sida.inputValue(`#filter input[name=${ruta}]`)).replace(/\s/g, " ");
    const visas = (villkor, text) => sida.waitForFunction((n) => document.querySelector("#antal b").textContent === String(n),
      data.annonser.filter(villkor).length, { timeout: 3000 }).catch(() => fel.push(`${namn}: ${text}`));
    for (const ruta of ["hyra", "yta_min", "yta_max", "avstand"]) {
      await sida.fill(`#filter input[name=${ruta}]`, "0");
      await visas(() => true, `0 i ${ruta} filtrerar`);
      await sida.fill(`#filter input[name=${ruta}]`, "");
    }
    await sida.press("#filter input[data-for=hyra]", "ArrowLeft");
    kontroll((await varde("hyra")) === "15 000 kr", `${namn}: maxhyrans reglage ger ${await varde("hyra")}`);
    await visas((a) => a.hyra !== null && a.hyra <= 15000, "maxhyrans reglage räknar fel");
    await sida.press("#filter input[data-for=hyra]", "ArrowRight");
    kontroll((await varde("hyra")) === "", `${namn}: ändläget tar inte bort hyresfiltret`);
    await visas(() => true, "ändläget filtrerar fortfarande på hyra");
    await sida.fill("#filter input[name=hyra]", "20000");
    await visas((a) => a.hyra !== null && a.hyra <= 20000, "en hyra över skalan räknas fel");
    await sida.fill("#filter input[name=hyra]", "");
    // Dra i handtagen, även ytans två som ligger på varandra.
    const dra = async (ruta, till) => {
      const h = sida.locator(`#filter input[data-for=${ruta}]`);
      await h.scrollIntoViewIfNeeded();
      const box = await h.boundingBox();
      const x = (andel) => box.x + 11 + andel * (box.width - 22);
      await sida.mouse.move(x(await h.evaluate((e) => e.value / e.max)), box.y + box.height / 2);
      await sida.mouse.down();
      await sida.mouse.move(x(till), box.y + box.height / 2, { steps: 5 });
      await sida.mouse.up();
    };
    const kvm = async (ruta) => parseInt(await varde(ruta), 10);
    await dra("yta_min", 0.3);
    await dra("yta_max", 0.6);
    const [ytaMin, ytaMax] = [await kvm("yta_min"), await kvm("yta_max")];
    kontroll(ytaMin > 15 && ytaMin < ytaMax && ytaMax < 120, `${namn}: ytans handtag ger ${ytaMin}–${ytaMax}`);
    await visas((a) => a.yta !== null && a.yta >= ytaMin && a.yta <= ytaMax, "ytans reglage räknar fel");
    await dra("yta_min", 0.9);
    kontroll((await kvm("yta_min")) === ytaMax - 5, `${namn}: ytans handtag kan passera varandra`);
    await sida.click("#rensa");
    kontroll(await sida.evaluate(() => ["hyra", "yta_max", "avstand"].every((n) => handtag(n).value === handtag(n).max) && handtag("yta_min").value === "0"),
      `${namn}: "Rensa filter" flyttar inte tillbaka handtagen`);
    if (namn === "dator") {
      await sida.click("#filter input[name=hyra]");
      await sida.mouse.wheel(0, 100);
      await sida.waitForFunction(() => handtag("hyra").value < handtag("hyra").max, null, { timeout: 3000 })
        .catch(() => fel.push(`${namn}: mushjulet ändrar inte hyran`));
    }
    await sida.fill("#filter input[name=hyra]", "");
    await sida.fill("input[name=yta_min]", "60");
    await sida.fill("input[name=yta_max]", "80");
    kontroll((await sida.locator(".annons").count()) === data.annonser.filter((a) => a.yta !== null && a.yta >= 60 && a.yta <= 80).length,
      `${namn}: ytfiltret räknar fel`);
    await sida.fill("input[name=yta_min]", "");
    await sida.fill("input[name=yta_max]", "");
    await sida.selectOption("#filter select[name=rum_min]", "2");
    await sida.selectOption("select[name=rum_max]", "3");
    kontroll((await sida.locator(".annons").count()) === data.annonser.filter((a) => a.rum !== null && a.rum >= 2 && a.rum <= 3).length,
      `${namn}: rumsfiltret räknar fel`);
    await sida.selectOption("#filter select[name=rum_min]", "");
    await sida.selectOption("select[name=rum_max]", "");
    const naraAntal = {};
    for (const text of ["200", "200 m", "0,2 km", "1.2", "1200", "1,2 km", "2"]) {
      await sida.fill("#filter input[name=avstand]", text);
      naraAntal[text] = Number((await sida.textContent("#antal b")).replace(/\s/g, ""));
    }
    kontroll(naraAntal["200"] === naraAntal["200 m"] && naraAntal["200"] === naraAntal["0,2 km"]
      && naraAntal["1.2"] === naraAntal["1200"] && naraAntal["1.2"] === naraAntal["1,2 km"]
      && naraAntal["200"] < naraAntal["1.2"] && naraAntal["1.2"] < naraAntal["2"] && naraAntal["2"] < data.annonser.length,
      `${namn}: avståndsfiltret räknar fel (${JSON.stringify(naraAntal)})`);
    await sida.press("#filter input[name=avstand]", "Tab");
    kontroll((await varde("avstand")) === "2 km", `${namn}: avståndet skrivs som ${await varde("avstand")}`);
    await sida.fill("#filter input[name=avstand]", "");
    await sida.selectOption("#filter select[name=sortera]", "avstand");
    const forsta = await sida.locator(".annons .avstand").first().textContent();
    kontroll(/^(ca )?\d+ m /.test(forsta), `${namn}: närmast centrum hamnar inte först (${forsta})`);
    await sida.selectOption("#filter select[name=sortera]", "nyast");
    await sida.click("#ovrigt summary");
    await sida.check("input[name=utemiljo]");
    kontroll((await sida.textContent("#ovrigt-val")) === "1 valt", `${namn}: Övrigt visar inte antalet val`);
    kontroll((await sida.locator(".annons").count()) === data.annonser.filter((a) => a.balkong || a.uteplats).length,
      `${namn}: balkongfiltret räknar fel`);
    await sida.uncheck("input[name=utemiljo]");
    await sida.click("#antal");
    kontroll(await sida.isHidden("input[name=utemiljo]"), `${namn}: Övrigt stängs inte vid klick utanför`);
  }

  if (namn === "mobil") await sida.click("#fler-filter");   // panelen täcker listan tills den stängs
  if (namn === "dator") {
    const [k, l] = await sida.evaluate(() => [document.querySelector("#karta").getBoundingClientRect().left,
      document.querySelector("#annonser").getBoundingClientRect().left]);
    kontroll(k < l, `${namn}: kartan ska ligga till vänster om listan`);
  }
  kontroll((await sida.locator(".annons .alder").count()) === data.annonser.filter((a) => a.forst_sedd).length,
    `${namn}: annonsens ålder saknas`);
  // Lista och karta visas samtidigt.
  await sida.waitForFunction(() => document.querySelector("#kartnot").textContent.length > 0);
  const medPos = data.annonser.filter((a) => a.lat !== null && a.lat !== undefined).length;
  const kartText = await sida.textContent("#kartnot");
  kontroll(kartText.includes(String(medPos)), `${namn}: kartan visar fel antal (${kartText}, väntade ${medPos})`);
  kontroll(await sida.isVisible("#karta"), `${namn}: kartan visas inte`);
  kontroll((await sida.locator(".annons").count()) === data.annonser.length, `${namn}: listan försvinner när kartan laddas`);
  if (medPos) {
    kontroll((await sida.locator(".leaflet-marker-icon").count()) > 0, `${namn}: inga prickar på kartan`);
    // "Visa på kartan" öppnar en popup; "Visa i listan" i popupen hittar tillbaka.
    await sida.locator(".visapakarta").first().click();
    await sida.waitForSelector(".leaflet-popup", { timeout: 15000 }).catch(() => {});
    kontroll(await sida.isVisible(".leaflet-popup"), `${namn}: "Visa på kartan" öppnar ingen popup`);
    // Utzoomat: att hålla över en lägenhet i en klunga lyser upp siffran.
    await sida.evaluate(() => { karta.closePopup(); karta.setView([56.88, 14.81], 9, { animate: false }); });
    const iKlunga = await sida.evaluate(() => [...markorer].find(([, m]) => {
      const p = kartlager.getVisibleParent(m);
      return p && p !== m && p.getElement() && karta.getBounds().contains(p.getLatLng());
    })?.[0]);
    if (iKlunga) {
      await sida.locator(`.annons[data-id="${iKlunga}"] .plats`).hover();
      kontroll((await sida.locator(".aktiv-klunga").count()) === 1, `${namn}: klungan lyser inte när man håller över en lägenhet`);
      await sida.mouse.move(0, 0);
    }
    await sida.check("#utsnitt");
    const iUtsnitt = await sida.locator(".annons").count();
    kontroll(iUtsnitt > 0 && iUtsnitt <= medPos, `${namn}: utsnittsfiltret ger ${iUtsnitt} annonser`);
    await sida.uncheck("#utsnitt");
    kontroll((await sida.locator(".annons").count()) === data.annonser.length, `${namn}: utsnittsfiltret släpper inte`);
  }
  if (namn === "mobil") {
    await sida.click("#vaxla-karta");
    kontroll(await sida.isHidden("#karta"), `${namn}: kartan går inte att dölja`);
    await sida.click("#vaxla-karta");
    kontroll(await sida.isVisible("#karta"), `${namn}: kartan kommer inte tillbaka`);
  }

  kontroll(await sida.isHidden("#till-toppen"), `${namn}: "Till toppen" syns innan man scrollat`);
  await sida.evaluate(() => window.scrollTo(0, 3000));
  const filterTopp = await sida.evaluate(() => document.querySelector("#filter").getBoundingClientRect().top);
  kontroll(Math.abs(filterTopp) <= 1, `${namn}: filtret följer inte med vid scroll (${filterTopp}px)`);
  await sida.waitForSelector("#till-toppen", { state: "visible", timeout: 3000 }).catch(() => {});
  kontroll(await sida.isVisible("#till-toppen"), `${namn}: "Till toppen" syns inte efter scroll`);
  await sida.click("#till-toppen");
  await sida.waitForFunction(() => window.scrollY < 50, null, { timeout: 5000 }).catch(() => {});
  kontroll(await sida.evaluate(() => window.scrollY < 50), `${namn}: "Till toppen" scrollar inte upp`);

  if (namn === "mobil") await sida.click("#fler-filter");
  const bredd = await sida.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  kontroll(bredd <= 1, `${namn}: sidan scrollar i sidled (${bredd}px)`);
  const utanfor = await sida.evaluate(() => {
    const ram = document.querySelector("#filter").getBoundingClientRect();
    return [...document.querySelectorAll("#filter input, #filter select")].filter((e) => e.getBoundingClientRect().right > ram.right + 1).length;
  });
  kontroll(utanfor === 0, `${namn}: ${utanfor} filterfält sticker ut utanför formuläret`);

  await sida.click("#flik-vardar");
  await sida.waitForFunction(() => document.querySelector("#vardar li") || !document.querySelector("#vardar-tom").hidden);
  kontroll(await sida.isVisible("#vy-vardar"), `${namn}: värdfliken visas inte`);
  kontroll(await sida.isHidden("#vy-lagenheter"), `${namn}: lägenhetslistan döljs inte på värdfliken`);
  kontroll((await sida.locator("#vardar > li").count()) === vardar.filter((v) => v.annonser).length, `${namn}: fel antal värdar med ledigt`);
  kontroll((await sida.locator("#vardrader > li").count()) === vardar.filter((v) => !v.annonser).length, `${namn}: fel antal värdar utan annonser`);
  const vardbredd = await sida.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  kontroll(vardbredd <= 1, `${namn}: värdfliken scrollar i sidled (${vardbredd}px)`);

  // Tipsrutan: känner igen värdar som finns och skickar rätt fält till formuläret (stoppas här, inget skickas i testet).
  let skickat = null;
  await sida.route("https://docs.google.com/**", (r) => { skickat = new URLSearchParams(r.request().postData()); return r.fulfill({ status: 200, body: "" }); });
  await sida.click("#tipsa");
  await sida.fill("#tipsform [name=namn]", vardar[0].namn);
  kontroll((await sida.textContent("#tips-finns")).includes(vardar[0].namn), `${namn}: tipsrutan känner inte igen en värd som finns`);
  await sida.fill("#tipsform [name=namn]", "Å & Ö Bostäder");
  await sida.fill("#tipsform [name=lank]", "https://example.se");
  await sida.click("#tipsform button[value=skicka]");
  await sida.waitForFunction(() => document.querySelector("#tips-finns").textContent.includes("skickat"), null, { timeout: 5000 })
    .catch(() => fel.push(`${namn}: tipset bekräftas inte`));
  kontroll(skickat?.get("entry.392248265") === "Å & Ö Bostäder" && skickat?.get("entry.1215987864") === "https://example.se", `${namn}: fel uppgifter till formuläret`);
  await sida.click("#tipsform button[value=stang]");
  kontroll(await sida.isHidden("#tips"), `${namn}: tipsrutan stängs inte`);

  // Kontakt för hyresvärdar i sidfoten: samma formulär, märkt som rättelse.
  await sida.click("#kontakta");
  await sida.fill("#kontaktform [name=namn]", "Å & Ö Bostäder");
  await sida.fill("#kontaktform [name=arende]", "Fel hyra\npå Storgatan 1");
  await sida.fill("#kontaktform [name=svarsvag]", "info@example.se");
  await sida.click("#kontaktform button[value=skicka]");
  await sida.waitForFunction(() => document.querySelector("#kontakt-status").textContent.includes("skickat"), null, { timeout: 5000 })
    .catch(() => fel.push(`${namn}: meddelandet från hyresvärd bekräftas inte`));
  kontroll(skickat?.get("entry.1215987864") === "RÄTTELSE/BORTTAGNING: Fel hyra på Storgatan 1 | Svara till: info@example.se", `${namn}: fel uppgifter i meddelandet från hyresvärd`);
  await sida.click("#kontaktform button[value=stang]");
  kontroll(await sida.isHidden("#kontakt"), `${namn}: kontaktrutan stängs inte`);

  const vardlank = sida.locator("[data-vard]").first();
  if (await vardlank.count()) {
    const vard = await vardlank.getAttribute("data-vard");
    await vardlank.click();
    await sida.waitForFunction(() => !document.querySelector("#vy-lagenheter").hidden);
    const visade = await sida.locator(".annons").count();
    kontroll(visade > 0 && visade === data.annonser.filter((a) => vard.toLowerCase().split(/\s+/).every((ord) => [a.adress, a.omrade, a.ort, a.hyresvard, ...a.kallor.map((k) => k.namn)]
      .join(" ").toLowerCase().includes(ord))).length, `${namn}: länken från värden till annonserna fungerar inte`);
  }

  kontroll(konsol.length === 0, `${namn}: fel i konsolen: ${konsol.join(" | ")}`);
  await ctx.close();
}
await browser.close();
server.close();

if (fel.length) {
  console.error("Röktestet misslyckades:\n- " + fel.join("\n- "));
  process.exit(1);
}
console.log(`Röktest OK (dator och mobil, ${data.annonser.length} annonser, varav ${antalPrivata} privata).`);
