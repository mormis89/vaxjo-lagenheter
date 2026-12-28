"use strict";

const TYPNAMN = {
  bostad: "Bostad", student: "Student", ungdom: "Ungdom", senior: "Senior",
  poangfritt: "Poängfritt", trygghet: "Trygghetsboende",
};
const SAKNAS = '<span class="saknas">saknas</span>';
const $ = (s) => document.querySelector(s);

let data = { annonser: [], kallor: [] };
let vardar = null;

function esc(v) {
  return String(v).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
const tal = (n) => n.toLocaleString("sv-SE");
const datum = (iso) => new Date(iso + (iso.length === 10 ? "T12:00:00" : "")).toLocaleDateString("sv-SE", { day: "numeric", month: "short", year: "numeric" });
const eller = (v, f) => (v === null || v === undefined || v === "" ? SAKNAS : f(v));
const idag = () => new Date().toLocaleDateString("sv-SE");   // ÅÅÅÅ-MM-DD i besökarens tid
const klockslag = (iso) => new Date(iso).toLocaleTimeString("sv-SE", { hour: "2-digit", minute: "2-digit", timeZone: "Europe/Stockholm" });
const dagarSedan = (iso) => Math.floor((Date.now() - new Date(iso + "T00:00:00")) / 86400000);

function safeUrl(u) {
  try { const x = new URL(u); return x.protocol === "https:" || x.protocol === "http:" ? x.href : null; } catch { return null; }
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

function filtrera() {
  const f = lasFilter();
  let lista = data.annonser.filter((a) => passar(a, f));
  const nyckel = {
    nyast: (a, b) => (b.forst_sedd || "").localeCompare(a.forst_sedd || "") || (b.forst_sedd_tid || "").localeCompare(a.forst_sedd_tid || ""),
    hyra: (a, b) => (a.hyra ?? Infinity) - (b.hyra ?? Infinity),
    avstand: (a, b) => (avstand(a) ?? Infinity) - (avstand(b) ?? Infinity),
    yta: (a, b) => (b.yta ?? -1) - (a.yta ?? -1),
    sista: (a, b) => (a.sista_ansokan || "9999").localeCompare(b.sista_ansokan || "9999"),
  }[f.sortera];
  lista = lista.slice().sort(nyckel);
  return lista;
}

// Första dagen med daglig spårning: annonser från den dagen märks aldrig "Ny".
const SPARNING_START = "2026-12-22";

function annonsHtml(a) {
  const url = safeUrl(a.url);
  const titel = esc(a.adress || "Adress saknas");
  const plats = [a.omrade, a.ort].filter(Boolean).map(esc).join(", ") || "Ort saknas";
  const vard = a.hyresvard ? esc(a.hyresvard) : a.privat ? "Privat uthyrare" : "Hyresvärd saknas";
  const etiketter = [];
  if (a.forst_sedd && a.forst_sedd > SPARNING_START && dagarSedan(a.forst_sedd) <= 2) etiketter.push('<span class="etikett ny">Ny</span>');
  if (a.forst_sedd) etiketter.push(`<span class="etikett alder" title="När annonsen först kom in på den här sidan">Tillagd ${a.forst_sedd === idag() ? `idag${a.forst_sedd_tid ? " " + klockslag(a.forst_sedd_tid) : ""}` : esc(datum(a.forst_sedd))}</span>`);
  etiketter.push(`<span class="etikett">${esc(TYPNAMN[a.typ] || a.typ)}</span>`);
  if (a.delad) etiketter.push('<span class="etikett privat" title="Du hyr ett eget rum och delar kök eller badrum med andra.">Delad lägenhet</span>');
  if (a.privat) etiketter.push('<span class="etikett privat" title="Uthyraren är inte registrerad som bolag hos Qasa. Kan vara en privatperson (ofta andrahand eller tidsbegränsat) eller ett mindre bolag.">Privat uthyrare</span>');
  etiketter.push(`<span class="etikett">via ${esc(a.kallor[0].namn)}</span>`);
  if (harPos(a)) etiketter.push(`<button type="button" class="visapakarta" data-id="${esc(a.id)}">${a.lage === "gata" ? "Visa gatan på kartan" : "Visa på kartan"}</button>`);
  const fler = a.kallor.slice(1).map((k) => {
    const u = safeUrl(k.url);
    return u ? `<a href="${esc(u)}" rel="noopener" target="_blank">${esc(k.namn)}</a>` : esc(k.namn);
  });
  const hyra = a.hyra === null || a.hyra === undefined
    ? `<span class="hyra saknas">Hyra saknas</span>`
    : `<span class="hyra">${tal(a.hyra)} <small>kr/mån</small></span>`;
  const d = avstand(a);
  const tillCentrum = d === null ? `${SAKNAS} <span>(avstånd)</span>`
    : `<span class="avstand" title="Fågelvägen till Speakers Corner, Storgatan 20–24${a.lage === "gata" ? ", ungefärligt eftersom bara gatan är känd" : ""}">${a.lage === "gata" ? "ca " : ""}${km(d)} <span>till centrum</span></span>`;
  return `<li class="annons" data-id="${esc(a.id)}">
    <div class="rad1">
      <h2>${url ? `<a href="${esc(url)}" rel="noopener" target="_blank">${titel}</a>` : titel}</h2>
      ${hyra}
    </div>
    <p class="plats">${plats} · ${vard}</p>
    <ul class="fakta">
      <li>${eller(a.rum, (v) => tal(v) + " rum")}${a.rum === null || a.rum === undefined ? " <span>(rum)</span>" : ""}</li>
      <li>${eller(a.yta, (v) => tal(v) + " m²")}${a.yta === null || a.yta === undefined ? " <span>(yta)</span>" : ""}</li>
      <li>${tillCentrum}</li>
      ${a.balkong ? "<li>Balkong</li>" : ""}${a.uteplats ? "<li>Uteplats</li>" : ""}
    </ul>
    <ul class="fakta datum">
      <li><span>Inflytt</span> ${eller(a.inflytt, datum)}</li>
      <li><span>Sista ansökan</span> ${eller(a.sista_ansokan, datum)}</li>
    </ul>
    <div class="etiketter">${etiketter.join("")}</div>
    ${fler.length ? `<p class="fler-kallor">Finns även hos ${fler.join(", ")}</p>` : ""}
  </li>`;
}

let karta = null;
let kartlager = null;
let markorer = new Map();   // annons-id -> Leaflet-markör
let senastFiltrerad = [];

// Listan ritas i omgångar: fler annonser läggs till när man närmar sig slutet av de visade.
const OMGANG = 40;
let visadLista = [];
let antalVisade = OMGANG;   // behålls när filtret ändras, så att sidan inte hoppar
const listslut = new IntersectionObserver((poster) => {
  if (poster.some((p) => p.isIntersecting)) visaFler(antalVisade + OMGANG);
}, { rootMargin: "1500px 0px" });

function bevakaListslut() {
  // Observera på nytt: är slutet fortfarande nära efter en omgång kommer annars ingen ny händelse.
  listslut.disconnect();
  if (antalVisade < visadLista.length) listslut.observe($("#fler-annonser"));
}

function visaFler(till) {
  $("#annonser").insertAdjacentHTML("beforeend", visadLista.slice(antalVisade, till).map(annonsHtml).join(""));
  antalVisade = Math.max(antalVisade, till);
  bevakaListslut();
}

function iUtsnitt(a) {
  return karta && harPos(a) && karta.getBounds().contains([a.lat, a.lon]);
}

function visaLista() {
  let lista = senastFiltrerad;
  const utsnitt = $("#utsnitt").checked && karta;
  if (utsnitt) lista = lista.filter(iUtsnitt);
  $("#antal").innerHTML = utsnitt
    ? `<b>${lista.length}</b> i kartans utsnitt (av ${senastFiltrerad.length} som matchar)`
    : `<b>${lista.length}</b> av ${data.annonser.length} lediga lägenheter`;
  visadLista = lista;
  $("#annonser").innerHTML = lista.slice(0, antalVisade).map(annonsHtml).join("");
  $("#tomt").hidden = lista.length > 0 || !data.annonser.length;
  const baraUtsnitt = utsnitt && senastFiltrerad.length > 0;
  $("#tomt-text").textContent = baraUtsnitt ? "Inga lägenheter i den del av kartan som syns." : "Inga lägenheter matchar det du valt.";
  $("#tomt-knapp").textContent = baraUtsnitt ? "Visa alla, inte bara kartans" : "Rensa filter";
  bevakaListslut();
}

// Mobilens filterpanel. På dator syns filtret alltid och knappen är dold.
let antalFilter = 0;

function filterknapp() {
  const oppen = $("#filter").classList.contains("oppen");
  $("#fler-filter").textContent = oppen ? "Stäng" : antalFilter ? `Filter (${antalFilter})` : "Filter";
  $("#fler-filter").setAttribute("aria-expanded", String(oppen));
}

function oppnaFilter(oppen) {
  $("#filter").classList.toggle("oppen", oppen);
  filterknapp();
  matHojder();
  // Liggande mobil: ryms inte panelen under sidhuvudet flyttas den upp, så att knappen längst ner syns.
  if (oppen && $("#filter").getBoundingClientRect().bottom > window.innerHeight) $("#filter").scrollIntoView({ block: "start" });
}

// Stänger panelen och visar träffarna, som annars ligger gömda under kartan.
function tillTraffarna() {
  document.activeElement?.blur();   // fäller ihop mobilens tangentbord
  if (!matchMedia("(max-width: 860px)").matches) return;
  oppnaFilter(false);
  $(".listhuvud").scrollIntoView({ behavior: "smooth", block: "start" });
}

function rensaFilter() {
  const form = $("#filter");
  const sortera = form.elements.sortera.value;   // sorteringen är inget filter
  form.reset();
  form.elements.sortera.value = sortera;
  visaAnnonser();
}

// Höjderna styr hur stor kartan blir, så att hela syns utan skroll (se .kartkolumn i stil.css).
function matHojder() {
  const filter = $("#filter");
  if (!filter.offsetHeight) return;   // dold när fliken Hyresvärdar visas
  const satt = (namn, px) => document.documentElement.style.setProperty(namn, `${px}px`);
  satt("--topphojd", $(".topp").offsetHeight);
  satt("--filterhojd", filter.offsetHeight);
  if (!filter.classList.contains("oppen")) satt("--filterstangd", filter.offsetHeight);
}

function visaAnnonser() {
  synkaReglage();
  const f = lasFilter();
  const aktiva = ["typ", "rum_min", "rum_max", "hyra", "avstand", "utemiljo"].filter((k) => f[k]).length + (f.yta_min || f.yta_max ? 1 : 0) + (f.var !== "kommun" ? 1 : 0);
  antalFilter = aktiva;
  filterknapp();
  $("#rensa").hidden = !aktiva && !f.sok;
  const ovriga = document.querySelectorAll("#ovrigt input:checked").length;
  $("#ovrigt-val").textContent = ovriga ? `${ovriga} ${ovriga === 1 ? "valt" : "valda"}` : "Inget valt";
  senastFiltrerad = filtrera();
  $("#visa-traffar").textContent = senastFiltrerad.length === 1 ? "Visa 1 lägenhet" : `Visa ${tal(senastFiltrerad.length)} lägenheter`;
  ritaKarta(senastFiltrerad);
  visaLista();
}

function laddaSkript(src) {
  return new Promise((ok, fel) => {
    const s = document.createElement("script");
    s.src = src; s.onload = ok; s.onerror = fel;
    document.head.appendChild(s);
  });
}

function laddaCss(href) {
  const l = document.createElement("link");
  l.rel = "stylesheet"; l.href = href;
  document.head.appendChild(l);
}

async function forberedKarta() {
  ["lib/leaflet.css", "lib/MarkerCluster.css", "lib/MarkerCluster.Default.css"].forEach(laddaCss);
  await laddaSkript("lib/leaflet.js");
  await laddaSkript("lib/leaflet.markercluster.js");
  karta = L.map("karta", { scrollWheelZoom: true }).setView([56.88, 14.81], 11);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>-bidragsgivare · adresser: Växjö kommun',
  }).addTo(karta);
  karta.on("moveend", () => { if ($("#utsnitt").checked) visaLista(); });
  karta.on("popupopen", (e) => {
    e.popup.getElement().addEventListener("click", (h) => {
      const b = h.target.closest("[data-visa]");
      if (b) visaIListan(b.dataset.visa);
    });
  });
}

function kartRad(a) {
  const url = safeUrl(a.url);
  const titel = esc(a.adress || "Adress saknas");
  const fakta = [eller(a.hyra, (v) => tal(v) + " kr"), eller(a.rum, (v) => tal(v) + " rum"), eller(a.yta, (v) => tal(v) + " m²")].join(" · ");
  return `<li>${url ? `<a href="${esc(url)}" rel="noopener" target="_blank">${titel}</a>` : titel}<br>
    <small>${fakta}<br>${esc(a.hyresvard || (a.privat ? "Privat uthyrare" : "Hyresvärd saknas"))} · ${esc(TYPNAMN[a.typ] || a.typ)}${a.delad ? " · Delad lägenhet" : ""}</small><br>
    ${a.lage === "gata" ? '<small class="ungefar-text">Ungefärligt läge – bara gatan är känd</small><br>' : ""}
    <button type="button" data-visa="${esc(a.id)}">Visa i listan</button></li>`;
}

const kortHyra = (n) => (n >= 10000 ? (n / 1000).toLocaleString("sv-SE", { maximumFractionDigits: 1 }) + "k" : tal(n));

function ritaKarta(lista) {
  if (!karta) return;
  if (kartlager) karta.removeLayer(kartlager);
  markorer = new Map();
  kartlager = L.markerClusterGroup({ showCoverageOnHover: false, maxClusterRadius: 40 });
  const perPlats = new Map();
  for (const a of lista) {
    if (!harPos(a)) continue;
    const k = `${a.lat},${a.lon}`;
    if (!perPlats.has(k)) perPlats.set(k, []);
    perPlats.get(k).push(a);
  }
  for (const grupp of perPlats.values()) {
    const n = grupp.length;
    const etikett = n > 1 ? `${n} st` : (grupp[0].hyra ? `${kortHyra(grupp[0].hyra)} kr` : "?");
    const ungefar = grupp.every((a) => a.lage === "gata");
    const ikon = L.divIcon({ className: "", html: `<span class="markor${n > 1 ? " grupp" : ""}${ungefar ? " ungefar" : ""}" title="${ungefar ? "Ungefärligt läge (gatan)" : ""}">${etikett}</span>`, iconSize: [0, 0] });
    const m = L.marker([grupp[0].lat, grupp[0].lon], { icon: ikon, title: grupp[0].adress || "", riseOnHover: true })
      .bindPopup(`<ul class="kartlista">${grupp.map(kartRad).join("")}</ul>`, { maxWidth: 280, maxHeight: Math.max(110, karta.getSize().y - 110), offset: [0, -24] })
      .addTo(kartlager);
    for (const a of grupp) markorer.set(a.id, m);
  }
  karta.addLayer(kartlager);
  const medPos = [...perPlats.values()].reduce((s, g) => s + g.length, 0);
  const gata = lista.filter((a) => harPos(a) && a.lage === "gata").length;
  const delar = gata ? ` (${medPos - gata} exakt, ${gata} ungefärligt på gatan – streckade)` : "";
  $("#kartnot").textContent = medPos === lista.length
    ? `Alla ${medPos} visas på kartan${delar}.`
    : `${medPos} av ${lista.length} visas på kartan${delar}. Resten saknar adress.`;
}

function markera(id, pa) {
  const m = markorer.get(id);
  if (!m || !kartlager) return;
  // Utzoomat ligger lägenheten i en klunga med en siffra: lys upp den i stället.
  const el = (kartlager.getVisibleParent(m) || m).getElement?.();
  if (!el) return;
  el.classList.toggle("lyft", pa);
  el.classList.toggle("aktiv-klunga", pa && el.classList.contains("marker-cluster"));
  el.querySelector(".markor")?.classList.toggle("aktiv", pa);
}

function visaPaKartan(id) {
  const m = markorer.get(id);
  if (!m) return;
  if ($("#kartkolumn").hidden) vaxlaKarta();
  if ($("#filter").classList.contains("oppen")) oppnaFilter(false);   // panelen skulle skymma kartan
  $("#karta").scrollIntoView({ behavior: "smooth", block: "nearest" });
  kartlager.zoomToShowLayer(m, () => m.openPopup());
  // Hinner kartanimationen inte klart (långsam enhet) försöker vi en gång till.
  setTimeout(() => { if (!m.isPopupOpen()) kartlager.zoomToShowLayer(m, () => m.openPopup()); }, 1500);
}

function visaIListan(id) {
  const plats = visadLista.findIndex((a) => a.id === id);
  if (plats >= antalVisade) visaFler(plats + OMGANG);
  const li = [...document.querySelectorAll(".annons")].find((x) => x.dataset.id === id);
  if (!li) return;
  if ($("#filter").classList.contains("oppen")) oppnaFilter(false);   // panelen skulle skymma annonsen
  li.scrollIntoView({ behavior: "smooth", block: "center" });
  li.classList.remove("blink"); void li.offsetWidth; li.classList.add("blink");
}

function vaxlaKarta() {
  const kol = $("#kartkolumn");
  kol.hidden = !kol.hidden;
  $("#vaxla-karta").textContent = kol.hidden ? "Visa karta" : "Dölj karta";
  $("#vaxla-karta").setAttribute("aria-expanded", String(!kol.hidden));
  if (!kol.hidden && karta) karta.invalidateSize();
}

function visaKallor() {
  $("#kallor").innerHTML = data.kallor.filter((k) => k.aktiv).map((k) => {
    const nar = k.senast_lyckad ? datum(k.senast_lyckad.slice(0, 10)) : "aldrig";
    return `<li class="${k.fel ? "fel" : ""}">${esc(k.namn)}: ${k.antal ?? 0} annonser, senast hämtad ${esc(nar)}${k.fel ? " – senaste försöket misslyckades, visar förra resultatet" : ""}</li>`;
  }).join("");
}

// Samma regel som i vaxjo/bygg.py: "JOT Fastigheter AB" och "JOT Fastigheter" är samma värd.
const vardnyckel = (namn) => namn.toLowerCase().replace(/(^|\s)(ab|aktiebolag|aktiebolaget|\(publ\)|publ)(?=\s|$)/g, " ").split(/\s+/).filter(Boolean).join(" ");

function vardradHtml(x) {
  const webb = safeUrl(x.webbplats);
  const antal = `${x.annonser} ${x.annonser === 1 ? "ledig" : "lediga"}`;
  return `<li>
    <span>${webb ? `<a class="webb" href="${esc(webb)}" rel="noopener" target="_blank">${esc(x.namn)} ↗</a>` : esc(x.namn)}
      ${x.reklamsparr ? `<small class="sparr" title="Uppgift från SCB">${esc(x.reklamsparr)}</small>` : ""}</span>
    ${x.annonser ? `<a class="vardantal" href="#lagenheter" data-vard="${esc(x.namn)}" aria-label="${antal} hos ${esc(x.namn)}">${antal}</a>` : ""}
  </li>`;
}

async function laddaVardar() {
  if (vardar) return;
  try {
    const svar = await fetch("data/vardar.json", { cache: "no-cache" });
    vardar = svar.ok ? await svar.json() : { vardar: [] };
  } catch { vardar = { vardar: [] }; }
  const v = vardar.vardar || [];
  const har = v.filter((x) => x.annonser);   // redan sorterade: flest lediga först
  const utan = v.filter((x) => !x.annonser);
  $("#vardar-tom").hidden = v.length > 0;
  $("#vardar-antal").innerHTML = v.length ? `<b>${har.length}</b> hyresvärdar har lediga lägenheter` : "";
  $("#vardar").innerHTML = har.map(vardradHtml).join("");
  $("#vardar-utan").hidden = !utan.length;
  $("#antal-utan").textContent = utan.length;
  $("#vardrader").innerHTML = utan.map(vardradHtml).join("");
  $("#vardar").addEventListener("click", (e) => {
    const l = e.target.closest("[data-vard]");
    if (!l) return;
    const form = $("#filter");
    form.reset();
    form.elements.sok.value = l.dataset.vard;
    $("#utsnitt").checked = false;
    visaAnnonser();
    window.scrollTo(0, 0);
  });
  $("#vardar-kalla").textContent = vardar.kalla ? `Bolag från ${vardar.kalla}${vardar.uppdaterad ? ", hämtad " + datum(vardar.uppdaterad.slice(0, 10)) : ""}.` : "";
}

// Tips om hyresvärdar går till ägarens Google-formulär (fältnumren kommer från formulärets publika sida).
const TIPS_URL = "https://docs.google.com/forms/d/e/1FAIpQLSeRXZEuB1IDX-ZGO3G1aoR2sMmlY88-dLs0_R4IcZRWJD2I0A/formResponse";
const TIPS_FALT = { namn: "entry.392248265", lank: "entry.1215987864" };

// Google tillåter inte att sajten läser svaret (no-cors), så bara nätfel upptäcks här.
const skickaFormular = (uppgifter) => fetch(TIPS_URL, { method: "POST", mode: "no-cors",
  body: new URLSearchParams(Object.entries(TIPS_FALT).map(([n, id]) => [id, uppgifter[n]])) });

// Rättelser och borttagning går till samma formulär som tipsen, märkta "RÄTTELSE/BORTTAGNING" i länkfältet.
function kontaktruta() {
  const ruta = $("#kontakt");
  const form = $("#kontaktform");
  const falt = (n) => form.elements[n].value.trim();
  const status = $("#kontakt-status");
  $("#kontakta").addEventListener("click", () => { status.textContent = ""; ruta.showModal(); });
  form.addEventListener("submit", async (e) => {
    if (e.submitter?.value === "stang") return;
    e.preventDefault();
    if (!falt("namn") || !falt("arende")) { status.textContent = "Fyll i namn och vad det gäller."; return; }
    const knapp = form.querySelector(".primar");
    knapp.disabled = true;
    try {
      await skickaFormular({ namn: falt("namn"),
        lank: `RÄTTELSE/BORTTAGNING: ${falt("arende").replace(/\s+/g, " ")} | Svara till: ${falt("svarsvag") || "inget svar önskas"}` });
      form.reset();
      status.textContent = "Tack! Meddelandet är skickat.";
    } catch {
      status.textContent = "Det gick inte att skicka. Försök igen om en stund.";
    } finally { knapp.disabled = false; }
  });
}

function tipsruta() {
  const ruta = $("#tips");
  const form = $("#tipsform");
  const falt = (n) => form.elements[n].value.trim();
  const status = $("#tips-finns");
  $("#tipsa").addEventListener("click", () => { status.textContent = ""; ruta.showModal(); });
  // Säg till direkt om värden redan finns på sajten.
  form.elements.namn.addEventListener("input", () => {
    const sok = vardnyckel(falt("namn"));
    const finns = sok.length < 3 ? [] : (vardar?.vardar || []).filter((x) => vardnyckel(x.namn).includes(sok)).slice(0, 3);
    status.textContent = finns.length ? `Finns redan här: ${finns.map((x) => x.namn).join(", ")}` : "";
  });
  form.addEventListener("submit", async (e) => {
    if (e.submitter?.value === "stang") return;   // method="dialog" stänger rutan
    e.preventDefault();
    if (!falt("namn")) { status.textContent = "Skriv hyresvärdens namn."; return; }
    const knapp = form.querySelector(".primar");
    knapp.disabled = true;
    try {
      await skickaFormular({ namn: falt("namn"), lank: falt("lank") });
      form.reset();
      status.textContent = "Tack! Tipset är skickat.";
    } catch {
      status.textContent = "Det gick inte att skicka. Prova formuläret via länken nedan.";
    } finally { knapp.disabled = false; }
  });
}

// Mejlbevakning: skickar e-post och valda filter till ägarens Google Apps Script (prenumeration/Kod.gs).
// Tom adress = inte uppsatt än, och då syns ingen knapp.
const PRENUMERATION_URL = "";

function filtertext(f) {
  const val = (n) => $("#filter").elements[n].selectedOptions[0].textContent;
  const delar = [];
  if (f.sok) delar.push(`sökordet "${f.sok}"`);
  if (f.var !== "kommun") delar.push(val("var"));
  if (f.typ) delar.push(val("typ"));
  if (f.rum_min) delar.push(`minst ${val("rum_min")} rum`);
  if (f.rum_max) delar.push(`högst ${val("rum_max")} rum`);
  if (f.hyra) delar.push(`högst ${REGLAGE.hyra.visa(f.hyra)}`);
  if (f.yta_min) delar.push(`minst ${f.yta_min} m²`);
  if (f.yta_max) delar.push(`högst ${f.yta_max} m²`);
  if (f.avstand) delar.push(`högst ${REGLAGE.avstand.visa(f.avstand)} från centrum`);
  if (f.utemiljo) delar.push("balkong eller uteplats");
  return delar.join(", ");
}

function bevakningsruta() {
  if (!PRENUMERATION_URL) return;
  const ruta = $("#bevaka");
  const form = $("#bevakaform");
  const status = $("#bevaka-status");
  let filter = {};
  $("#bevaka-knapp").hidden = false;
  $("#bevaka-knapp").addEventListener("click", () => {
    const { sortera, ...valda } = lasFilter();
    filter = valda;
    $("#bevaka-filter").textContent = filtertext(valda) || "alla nya lägenheter (inget filter valt)";
    status.textContent = "";
    ruta.showModal();
  });
  form.addEventListener("submit", async (e) => {
    if (e.submitter?.value === "stang") return;
    e.preventDefault();
    if (!form.elements.email.checkValidity() || !form.elements.email.value.trim()) { status.textContent = "Skriv din mejladress."; return; }
    const knapp = form.querySelector(".primar");
    knapp.disabled = true;
    status.textContent = "Skickar …";
    try {
      const svar = await (await fetch(PRENUMERATION_URL, { method: "POST", body: new URLSearchParams({
        email: form.elements.email.value.trim(), webbplats: form.elements.webbplats.value, filter: JSON.stringify(filter) }) })).json();
      if (!svar.ok) throw new Error(svar.fel);
      form.reset();
      status.textContent = "Kolla din mejl och tryck på länken där för att bekräfta.";
    } catch {
      status.textContent = "Det gick inte just nu. Försök igen senare.";
    } finally { knapp.disabled = false; }
  });
}

function visaVy() {
  const vardarVy = location.hash === "#vardar";
  $("#vy-lagenheter").hidden = vardarVy;
  $("#vy-vardar").hidden = !vardarVy;
  $("#flik-lagenheter").toggleAttribute("aria-current", !vardarVy);
  $("#flik-vardar").toggleAttribute("aria-current", vardarVy);
  if (vardarVy) {
    $("#flik-vardar").setAttribute("aria-current", "page");
    laddaVardar();
  } else {
    $("#flik-lagenheter").setAttribute("aria-current", "page");
  }
}

// Reglagen: rutans text är det som gäller, handtaget följer med. Tomt eller noll betyder "inget filter".
// Skalan är täta steg där de flesta annonserna finns; null är ändläget utan gräns. Högre värden går att skriva.
const steg = (fran, till, hopp) => Array.from({ length: Math.round((till - fran) / hopp) + 1 }, (_, i) => Math.round((fran + i * hopp) * 10) / 10);
const YTSKALA = [null, ...steg(15, 120, 5), null];
const heltal = (text) => Number(text.replace(/m²|m2/i, "").replace(/\D/g, ""));
const REGLAGE = {
  hyra: { skala: [...steg(2000, 15000, 250), null], tolka: heltal, visa: (v) => `${tal(v)} kr` },
  yta_min: { skala: YTSKALA, tolka: heltal, visa: (v) => `${v} m²` },
  yta_max: { skala: YTSKALA, tolka: heltal, visa: (v) => `${v} m²` },
  avstand: {
    skala: [...steg(0.2, 2, 0.1), ...steg(2.5, 5, 0.5), ...steg(6, 10, 1), 15, 20, null],
    // "200 m", "1,2 km" eller bara siffran: från 100 och uppåt menas meter.
    tolka: (text) => {
      const v = parseFloat(text.replace(/\s/g, "").replace(",", ".")) || 0;
      return /\dm/i.test(text.replace(/\s/g, "")) || (v >= 100 && !/km/i.test(text)) ? v / 1000 : v;
    },
    visa: (v) => (v < 1 ? `${Math.round(v * 1000)} m` : `${v.toLocaleString("sv-SE", { maximumFractionDigits: 2 })} km`),
  },
};
const ruta = (namn) => $("#filter").elements[namn];
const handtag = (namn) => $(`#filter input[data-for="${namn}"]`);
const utanGrans = (namn) => (namn === "yta_min" ? 0 : REGLAGE[namn].skala.length - 1);

function lasFilter() {
  const f = Object.fromEntries(new FormData($("#filter")));
  for (const namn in REGLAGE) f[namn] = REGLAGE[namn].tolka(f[namn]);
  return f;
}

function synkaReglage() {
  for (const [namn, { skala, tolka, visa }] of Object.entries(REGLAGE)) {
    const v = tolka(ruta(namn).value);
    let i = utanGrans(namn);
    if (v) skala.forEach((s, j) => { if (s !== null && (skala[i] === null || Math.abs(s - v) < Math.abs(skala[i] - v))) i = j; });
    handtag(namn).value = i;
    handtag(namn).setAttribute("aria-valuetext", v ? visa(v) : "Ingen gräns");
  }
  for (const spar of document.querySelectorAll("#filter .spar")) {
    const [a, b] = spar.children;
    const andel = (h) => Number(h.value) / Number(h.max);
    spar.style.setProperty("--fran", b ? andel(a) : 0);
    spar.style.setProperty("--till", andel(b || a));
    // Ligger handtagen på varandra ska det som går att dra vara överst.
    if (b) a.style.zIndex = andel(a) > 0.5 ? 2 : 1;
  }
}

function reglage() {
  const andra = (namn, i) => {
    const { skala, visa } = REGLAGE[namn];
    // Ytans handtag kan inte passera varandra.
    if (namn === "yta_min") i = Math.min(i, Number(handtag("yta_max").value) - 1);
    if (namn === "yta_max") i = Math.max(i, Number(handtag("yta_min").value) + 1);
    i = Math.max(0, Math.min(skala.length - 1, i));
    ruta(namn).value = skala[i] === null ? "" : visa(skala[i]);
    synkaReglage();
  };
  const meddela = (namn) => ruta(namn).dispatchEvent(new Event("input", { bubbles: true }));
  for (const [namn, { skala, tolka, visa }] of Object.entries(REGLAGE)) {
    const h = handtag(namn);
    h.min = 0; h.max = skala.length - 1; h.step = 1;
    h.addEventListener("input", () => andra(namn, Number(h.value)));   // bubblar vidare till filtret
    const r = ruta(namn);
    const stega = (hopp) => { andra(namn, Number(h.value) + hopp); meddela(namn); };
    r.addEventListener("focus", () => r.select());
    r.addEventListener("change", () => {
      const [min, max] = ["yta_min", "yta_max"].map((n) => heltal(ruta(n).value));
      if (namn.startsWith("yta") && min && max && min > max) {   // skrivna i fel ordning
        ruta("yta_min").value = visa(max);
        ruta("yta_max").value = visa(min);
      } else {
        const v = tolka(r.value);
        r.value = v ? visa(v) : "";
      }
      meddela(namn);
    });
    r.addEventListener("keydown", (e) => {
      if (e.key !== "ArrowUp" && e.key !== "ArrowDown") return;
      e.preventDefault();
      stega(e.key === "ArrowUp" ? 1 : -1);
    });
    let rullat = 0;
    r.addEventListener("wheel", (e) => {
      // Bara i en vald ruta, så att man inte ändrar filtret av misstag när man skrollar sidan.
      if (document.activeElement !== r || e.ctrlKey) return;
      e.preventDefault();
      rullat += e.deltaMode ? e.deltaY * 40 : e.deltaY;
      if (Math.abs(rullat) < 50) return;   // styrplattor skickar många små steg
      stega(rullat < 0 ? 1 : -1);
      rullat = 0;
    }, { passive: false });
  }
  // Ytans två reglage ligger på varandra och tar bara emot handtagen: ett klick på spåret flyttar det närmaste.
  const spar = handtag("yta_min").parentElement;
  spar.addEventListener("click", (e) => {
    if (e.target !== spar) return;
    const box = spar.getBoundingClientRect();
    const i = Math.round(((e.clientX - box.left - 11) / (box.width - 22)) * (YTSKALA.length - 1));
    const [a, b] = ["yta_min", "yta_max"].map((n) => Math.abs(Number(handtag(n).value) - i));
    const namn = a < b ? "yta_min" : "yta_max";
    andra(namn, i);
    meddela(namn);
  });
}

async function start() {
  try {
    const svar = await fetch("data/annonser.json", { cache: "no-cache" });
    data = await svar.json();
  } catch {
    $("#uppdaterad").textContent = "Kunde inte läsa annonserna.";
    return;
  }
  $("#uppdaterad").textContent = data.uppdaterad
    ? `Senast uppdaterad ${new Date(data.uppdaterad).toLocaleString("sv-SE", { dateStyle: "medium", timeStyle: "short" })}`
    : "Inte uppdaterad än.";
  // Hämtningen går var tredje timme på dagen. Ett dygn utan nytt betyder att något har stannat.
  if (data.uppdaterad && Date.now() - new Date(data.uppdaterad) > 24 * 3600e3) $("#uppdaterad").textContent += " – uppdateringen har stannat, så annonser kan vara gamla";
  reglage();
  tipsruta();
  kontaktruta();
  bevakningsruta();
  // Medan man drar i ett reglage ritas karta och lista om högst var 80:e ms, så att handtaget inte hackar på mobil.
  let vantar = 0;
  $("#filter").addEventListener("input", (e) => {
    if (e.target.type !== "range") { visaAnnonser(); return; }
    vantar ||= setTimeout(() => { vantar = 0; visaAnnonser(); }, 80);
  });
  $("#filter").addEventListener("submit", (e) => { e.preventDefault(); tillTraffarna(); });
  $("#visa-traffar").addEventListener("click", tillTraffarna);
  $("#tomt-knapp").addEventListener("click", () => {
    if (!senastFiltrerad.length) { rensaFilter(); return; }
    $("#utsnitt").checked = false;
    visaLista();
  });
  $("#vaxla-karta").addEventListener("click", vaxlaKarta);
  $("#fler-filter").addEventListener("click", () => oppnaFilter(!$("#filter").classList.contains("oppen")));
  $("#utsnitt").addEventListener("change", visaLista);
  $("#rensa").addEventListener("click", rensaFilter);
  // Rullgardinen "Övrigt" stängs vid klick utanför och med Esc.
  document.addEventListener("click", (e) => { if (!e.target.closest("#ovrigt")) $("#ovrigt").open = false; });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") $("#ovrigt").open = false; });
  const hojder = new ResizeObserver(matHojder);
  hojder.observe($("#filter"));
  hojder.observe($(".topp"));
  new ResizeObserver(() => { if (karta && $("#karta").offsetHeight) karta.invalidateSize(); }).observe($("#karta"));
  const lista = $("#annonser");
  lista.addEventListener("mouseover", (e) => { const li = e.target.closest(".annons"); if (li) markera(li.dataset.id, true); });
  lista.addEventListener("mouseout", (e) => { const li = e.target.closest(".annons"); if (li) markera(li.dataset.id, false); });
  lista.addEventListener("click", (e) => { const b = e.target.closest(".visapakarta"); if (b) visaPaKartan(b.dataset.id); });
  window.addEventListener("hashchange", visaVy);
  const topp = $("#till-toppen");
  const visaTopp = () => { topp.hidden = window.scrollY < 900; };
  window.addEventListener("scroll", visaTopp, { passive: true });
  topp.addEventListener("click", () => window.scrollTo({ top: 0, behavior: "smooth" }));
  visaKallor();
  visaAnnonser();
  visaVy();
  try {
    await forberedKarta();
    visaAnnonser();
  } catch {
    $("#kartnot").textContent = "Kartan kunde inte laddas.";
  }
}
start();
