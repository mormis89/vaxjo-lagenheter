// Kör prenumeration/Kod.gs med låtsade Google-tjänster: anmälan, bekräftelse, utskick, avslut.
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

const tabell = [];
const mejl = [];
const egenskaper = {};
let kvot = 100;
let data = { uppdaterad: null, annonser: [] };
let uuid = 0;
const blad = {
  appendRow: (r) => tabell.push([...r]),
  getDataRange: () => ({ getValues: () => tabell.map((r) => [...r]) }),
  getRange: (rad, kol) => ({ setValue: (v) => { tabell[rad - 1][kol - 1] = v; } }),
  deleteRow: (rad) => tabell.splice(rad - 1, 1),
};
const ark = { getId: () => "ark", getSheets: () => [blad] };
const miljo = {
  SpreadsheetApp: { create: () => ark, openById: () => ark },
  PropertiesService: { getScriptProperties: () => ({ getProperty: (k) => egenskaper[k] || null, setProperty: (k, v) => { egenskaper[k] = v; } }) },
  LockService: { getScriptLock: () => ({ waitLock() {}, releaseLock() {} }) },
  ContentService: { createTextOutput: (t) => ({ setMimeType: () => JSON.parse(t) }), MimeType: { JSON: "json" } },
  ScriptApp: { getService: () => ({ getUrl: () => "https://script.example/exec" }) },
  Utilities: { getUuid: () => `00000000-0000-0000-0000-${String(++uuid).padStart(12, "0")}` },
  MailApp: { sendEmail: (till, amne, text) => mejl.push({ till, amne, text }), getRemainingDailyQuota: () => kvot },
  UrlFetchApp: { fetch: () => ({ getContentText: () => JSON.stringify(data) }) },
};
vm.createContext(miljo);
vm.runInContext(fs.readFileSync(`${__dirname}/../prenumeration/Kod.gs`, "utf8"), miljo);

const anmal = (email, filter, extra) => miljo.doPost({ parameter: { email, filter: JSON.stringify(filter), ...extra } });
const annons = (adress, hyra, tid) => ({ adress, hyra, rum: 2, yta: 50, forst_sedd_tid: tid, kallor: [{ namn: "X", url: "https://x.example/" + adress }], url: null, lat: null, lon: null, tatort: true });
const senare = (min) => new Date(Date.now() + min * 60000).toISOString();

assert.strictEqual(anmal("=fel", {}).ok, false);
assert.strictEqual(anmal("robot@example.com", {}, { webbplats: "spam" }).ok, true);
assert.strictEqual(mejl.length, 0, "fel adress och robotar får inget mejl");

assert.strictEqual(anmal("A@Example.com", { hyra: 7000, var: "kommun", sortera: "x" }).ok, true);
assert.strictEqual(anmal("a@example.com", { hyra: 7000 }).ok, true);
assert.strictEqual(mejl.length, 1, "bara en bekräftelse");
assert.deepStrictEqual(JSON.parse(tabell[1][2]), { var: "kommun", hyra: 7000 });

data = { uppdaterad: senare(1), annonser: [annons("Ett 1", 6000, senare(1))] };
miljo.skicka();
assert.strictEqual(mejl.length, 1, "obekräftad får inga träffar");

assert.match(miljo.svara("bekrafta", tabell[1][0]), /Klart/);
data = { uppdaterad: senare(2), annonser: [annons("Ny 2", 6500, senare(2)), annons("Dyr 3", 9000, senare(2)), annons("Gammal 4", 5000, "2026-01-01T00:00:00+00:00"), annons("Utan 5", 5000, null)] };
miljo.skicka();
miljo.skicka();
assert.strictEqual(mejl.length, 2, "ett utskick, inte två för samma data");
assert.strictEqual(mejl[1].amne, "1 ny lägenhet i Växjö");
assert.match(mejl[1].text, /Ny 2/);
assert.doesNotMatch(mejl[1].text, /Dyr|Gammal|Utan/);
assert.match(mejl[1].text, /g=avsluta&t=/);

kvot = 0;
data = { uppdaterad: senare(3), annonser: [annons("Kvot 6", 6000, senare(3))] };
miljo.skicka();
assert.strictEqual(mejl.length, 2);
kvot = 100;
miljo.skicka();
assert.match(mejl[2].text, /Kvot 6/, "träffen tas när det finns mejl kvar");

assert.match(miljo.svara("avsluta", tabell[1][0]), /avslutad/);
assert.strictEqual(tabell.length, 1, "adressen är borttagen");

for (let i = 0; i < 15; i++) anmal(`p${i}@example.com`, {});
assert.strictEqual(mejl.length, 13, "högst 10 bekräftelser per dygn");
console.log("ok");
