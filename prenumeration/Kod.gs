// Mejlbevakning för Lediga hyreslägenheter i Växjö. Körs i ägarens Google-konto (Apps Script), gratis.
// Uppsättning: prenumeration/README.md. Mejladresserna finns bara i ett privat kalkylark där, aldrig i repot.

const SAJT = "https://mormis89.github.io/vaxjo-lagenheter/";
const MAX_BEVAKARE = 40;       // Google tillåter 100 mottagare per dygn för ett vanligt konto
const MAX_BEKRAFTELSER = 10;   // per dygn, så att formuläret inte kan användas för att skräpposta
const MAX_I_MEJL = 20;
const SKRAP_DAGAR = 7;         // obekräftade anmälningar tas bort
const KOLUMNER = ["token", "email", "filter", "bekraftad", "senast", "skapad"];

/** Körs en gång för hand: skapar kalkylarket och timkörningen. */
function installera() {
  blad();
  ScriptApp.getProjectTriggers().forEach((t) => ScriptApp.deleteTrigger(t));
  ScriptApp.newTrigger("skicka").timeBased().everyHours(1).create();
}

function blad() {
  const egenskaper = PropertiesService.getScriptProperties();
  const id = egenskaper.getProperty("ark");
  if (id) return SpreadsheetApp.openById(id).getSheets()[0];
  const ark = SpreadsheetApp.create("Bevakningar – lägenheter Växjö");
  egenskaper.setProperty("ark", ark.getId());
  ark.getSheets()[0].appendRow(KOLUMNER);
  return ark.getSheets()[0];
}

const rader = () => blad().getDataRange().getValues().slice(1)
  .map((v, i) => Object.assign({ rad: i + 2 }, Object.fromEntries(KOLUMNER.map((k, j) => [k, v[j]]))));

function medLas(jobb) {
  const las = LockService.getScriptLock();
  las.waitLock(30000);
  try { return jobb(); } finally { las.releaseLock(); }
}

const json = (svar) => ContentService.createTextOutput(JSON.stringify(svar)).setMimeType(ContentService.MimeType.JSON);

/** Bara kända filter med rimliga värden sparas. */
function rensaFiltret(f) {
  const ut = {};
  ["sok", "var", "typ", "rum_min", "rum_max", "utemiljo"].forEach((n) => { if (typeof f[n] === "string") ut[n] = f[n].slice(0, 80); });
  ["hyra", "yta_min", "yta_max", "avstand"].forEach((n) => { if (Number.isFinite(f[n]) && f[n] > 0) ut[n] = f[n]; });
  return ut;
}

/** Anmälan från sajten. Svaret avslöjar inte om adressen redan bevakar. */
function doPost(e) {
  const p = (e && e.parameter) || {};
  if (p.webbplats) return json({ ok: true });   // dolt fält: bara robotar fyller i det
  const email = String(p.email || "").trim().toLowerCase();
  if (email.length > 100 || !/^[a-z0-9_][a-z0-9._+-]*@[a-z0-9-]+(\.[a-z0-9-]+)+$/.test(email)) return json({ ok: false, fel: "adress" });
  let filter;
  try { filter = rensaFiltret(JSON.parse(p.filter || "{}")); } catch (fel) { return json({ ok: false, fel: "filter" }); }
  // Länkarna i mejlen går till den här webbappen. Adressen sparas för timkörningen.
  const app = ScriptApp.getService().getUrl();
  PropertiesService.getScriptProperties().setProperty("app", app);
  return medLas(() => {
    const alla = rader();
    const nu = new Date();
    const dygn = alla.filter((r) => nu - new Date(r.skapad) < 864e5);
    if (dygn.some((r) => r.email === email && !r.bekraftad)) return json({ ok: true });   // redan skickat
    if (dygn.length >= MAX_BEKRAFTELSER) return json({ ok: false, fel: "full" });
    if (!alla.some((r) => r.email === email) && new Set(alla.map((r) => r.email)).size >= MAX_BEVAKARE) return json({ ok: false, fel: "full" });
    const token = Utilities.getUuid();
    blad().appendRow([token, email, JSON.stringify(filter), "", "", nu.toISOString()]);
    MailApp.sendEmail(email, "Bekräfta din bevakning av lägenheter i Växjö",
      `Någon, förhoppningsvis du, vill ha mejl om nya hyreslägenheter till den här adressen.\n\nBekräfta här:\n${app}?g=bekrafta&t=${token}\n\nVar det inte du? Gör ingenting, så händer inget mer.`,
      { name: "Lediga lägenheter Växjö" });
    return json({ ok: true });
  });
}

/** Länkarna i mejlen visar en knapp. Inget ändras förrän den trycks (mejlfilter öppnar länkar av sig själva). */
function doGet(e) {
  const p = (e && e.parameter) || {};
  const gor = p.g === "avsluta" ? "avsluta" : "bekrafta";
  const token = String(p.t || "");
  const sida = /^[a-f0-9-]{36}$/.test(token)
    ? `<p><button onclick="this.disabled=true;google.script.run.withSuccessHandler(function(t){document.body.textContent=t}).svara('${gor}','${token}')">${gor === "avsluta" ? "Avsluta bevakningen" : "Bekräfta bevakningen"}</button></p>`
    : "<p>Länken är inte hel.</p>";
  return HtmlService.createHtmlOutput(`<meta charset="utf-8"><body style="font-family:sans-serif;padding:2em">${sida}</body>`)
    .addMetaTag("viewport", "width=device-width, initial-scale=1");
}

function svara(gor, token) {
  return medLas(() => {
    const alla = rader();
    const min = alla.find((r) => r.token === token);
    if (!min) return "Länken gäller inte längre.";
    if (gor === "avsluta") {
      taBort(alla.filter((r) => r.email === min.email));
      return "Bevakningen är avslutad och din adress är borttagen.";
    }
    const ark = blad();
    ark.getRange(min.rad, KOLUMNER.indexOf("bekraftad") + 1).setValue("ja");
    if (!min.senast) ark.getRange(min.rad, KOLUMNER.indexOf("senast") + 1).setValue(new Date().toISOString());
    taBort(alla.filter((r) => r.email === min.email && r.token !== token));   // en bevakning per adress
    return "Klart! Du får mejl när det kommer in nya lägenheter som matchar.";
  });
}

function taBort(lista) {
  const ark = blad();
  lista.map((r) => r.rad).sort((a, b) => b - a).forEach((rad) => ark.deleteRow(rad));
}

// --- filterlogik (samma text i prenumeration/Kod.gs, kontrolleras av tests/test_prenumeration.py) ---
// Fågelvägen till Speakers Corner, Storgatan 22 (ägarens val av mittpunkt). Saknar annonsen position finns inget avstånd.
const CENTRUM = [56.87895, 14.8046];
function avstand(a) {
  if (!harPos(a)) return null;
  const rad = Math.PI / 180;
  const x = (a.lon - CENTRUM[1]) * rad * Math.cos(CENTRUM[0] * rad);
  const y = (a.lat - CENTRUM[0]) * rad;
  return Math.hypot(x, y) * 6371;
}
const km = (d) => (d < 1 ? `${Math.max(1, Math.round(d * 10)) * 100} m` : `${d.toLocaleString("sv-SE", { maximumFractionDigits: 1 })} km`);

function passar(a, f) {
  if (f.utemiljo && !(a.balkong || a.uteplats)) return false;
  if (f.var === "tatort" && !a.tatort) return false;
  if (f.var === "ovriga" && a.tatort) return false;
  if (f.typ && a.typ !== f.typ) return false;
  // Saknas uppgiften visas annonsen inte när man filtrerar på den (null räknas annars som 0).
  if (f.rum_min && (a.rum === null || a.rum < Number(f.rum_min))) return false;
  if (f.rum_max && (a.rum === null || a.rum > Number(f.rum_max))) return false;
  if (f.avstand && (!harPos(a) || avstand(a) > f.avstand)) return false;
  if (f.hyra && (a.hyra === null || a.hyra > f.hyra)) return false;
  if (f.yta_min && (a.yta === null || a.yta < f.yta_min)) return false;
  if (f.yta_max && (a.yta === null || a.yta > f.yta_max)) return false;
  return matchar(a, f.sok);
}

// Alla ord ska finnas med, i valfri ordning ("kungsvägen växjö"). "2 b" hittar även "2B".
function matchar(a, sok) {
  const ihop = (s) => s.toLowerCase().replace(/(\d) +(?=[a-zåäö]( |$))/g, "$1").replace(/\s+/g, " ").trim();
  const text = ihop([a.adress, a.omrade, a.ort, a.hyresvard, a.privat ? "Privat uthyrare" : "", a.delad ? "Delad lägenhet" : "", ...a.kallor.map((k) => k.namn)].filter(Boolean).join(" · "));
  return ihop(sok || "").split(" ").every((ord) => text.includes(ord));
}
const harPos = (a) => a.lat !== null && a.lat !== undefined;
// --- slut filterlogik ---

const eller = (v, f) => (v === null || v === undefined || v === "" ? "saknas" : f(v));

function annonsText(a) {
  return `${eller(a.adress, String)}${a.omrade ? ", " + a.omrade : ""}\n`
    + `${eller(a.rum, (v) => String(v).replace(".", ",") + " rum")} · ${eller(a.yta, (v) => String(v).replace(".", ",") + " m²")} · hyra ${eller(a.hyra, (v) => v + " kr")}`
    + ` · ${a.privat ? "Privat uthyrare" : eller(a.hyresvard, String)}${a.delad ? " · Delad lägenhet" : ""}\n`
    + `${eller(a.url || (a.kallor[0] || {}).url, String)}`;
}

/** Timkörningen. Ny annons = först sedd efter bevakarens förra utskick. */
function skicka() {
  const data = JSON.parse(UrlFetchApp.fetch(SAJT + "data/annonser.json").getContentText());
  if (!data.uppdaterad) return;
  const tid = (t) => new Date(t).getTime();
  medLas(() => {
    const app = PropertiesService.getScriptProperties().getProperty("app");
    const alla = rader();
    taBort(alla.filter((r) => !r.bekraftad && Date.now() - tid(r.skapad) > SKRAP_DAGAR * 864e5));
    let kvar = MailApp.getRemainingDailyQuota();
    // Den som väntat längst först, om dygnets mejl inte räcker till alla.
    rader().filter((r) => r.bekraftad && tid(r.senast) < tid(data.uppdaterad)).sort((a, b) => tid(a.senast) - tid(b.senast)).forEach((r) => {
      const filter = JSON.parse(r.filter);
      const nya = data.annonser.filter((a) => a.forst_sedd_tid && tid(a.forst_sedd_tid) > tid(r.senast) && passar(a, filter));
      if (nya.length) {
        if (kvar < 1) return;   // tas i nästa körning
        kvar -= 1;
        const antal = nya.length === 1 ? "1 ny lägenhet" : `${nya.length} nya lägenheter`;
        MailApp.sendEmail(r.email, `${antal} i Växjö`,
          nya.slice(0, MAX_I_MEJL).map(annonsText).join("\n\n")
          + (nya.length > MAX_I_MEJL ? `\n\n… och ${nya.length - MAX_I_MEJL} till.` : "")
          + `\n\nAlla annonser: ${SAJT}\nKontrollera alltid uppgifterna hos hyresvärden.\n\nAvsluta bevakningen: ${app}?g=avsluta&t=${r.token}`,
          { name: "Lediga lägenheter Växjö" });
      }
      blad().getRange(r.rad, KOLUMNER.indexOf("senast") + 1).setValue(data.uppdaterad);
    });
  });
}
