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
const dagarSedan = (iso) => Math.floor((Date.now() - new Date(iso + "T00:00:00")) / 86400000);

function safeUrl(u) {
  try { const x = new URL(u); return x.protocol === "https:" || x.protocol === "http:" ? x.href : null; } catch { return null; }
}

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

// Om en annons passar filtret. Används av både lägenhetslistan och hyresvärdsfliken.
function passar(a, f) {
  if (f.utemiljo && !(a.balkong || a.uteplats)) return false;
  if (f.var === "tatort" && !a.tatort) return false;
  if (f.var === "ovriga" && a.tatort) return false;
  if (f.typ && a.typ !== f.typ) return false;
  // Saknas uppgiften visas annonsen inte när man filtrerar på den (null räknas annars som 0).
  if (f.rum_min && (a.rum === null || a.rum < Number(f.rum_min))) return false;
  if (f.rum_max && (a.rum === null || a.rum > Number(f.rum_max))) return false;
  if (f.avstand && (!harPos(a) || avstand(a) > Number(f.avstand))) return false;
  if (Number(f.hyra) > 0 && (a.hyra === null || a.hyra > Number(f.hyra))) return false;
  if (Number(f.yta_min) > 0 && (a.yta === null || a.yta < Number(f.yta_min))) return false;
  if (Number(f.yta_max) > 0 && (a.yta === null || a.yta > Number(f.yta_max))) return false;
  const sok = (f.sok || "").trim().toLowerCase();
  return !sok || [a.adress, a.omrade, a.ort, a.hyresvard, ...a.kallor.map((k) => k.namn)].join(" ").toLowerCase().includes(sok);
}

function filtrera() {
  const f = Object.fromEntries(new FormData($("#filter")));
  let lista = data.annonser.filter((a) => passar(a, f));
  const nyckel = {
    nyast: (a, b) => (b.forst_sedd || "").localeCompare(a.forst_sedd || ""),
    hyra: (a, b) => (a.hyra ?? Infinity) - (b.hyra ?? Infinity),
    avstand: (a, b) => (avstand(a) ?? Infinity) - (avstand(b) ?? Infinity),
    yta: (a, b) => (b.yta ?? -1) - (a.yta ?? -1),
    sista: (a, b) => (a.sista_ansokan || "9999").localeCompare(b.sista_ansokan || "9999"),
  }[f.sortera];
  lista = lista.slice().sort(nyckel);
  return lista;
}

const harPos = (a) => a.lat !== null && a.lat !== undefined;

// Första dagen med daglig spårning: annonser från den dagen märks aldrig "Ny".
const SPARNING_START = "2026-12-22";

function annonsHtml(a) {
  const url = safeUrl(a.url);
  const titel = esc(a.adress || "Adress saknas");
  const plats = [a.omrade, a.ort].filter(Boolean).map(esc).join(", ") || "Ort saknas";
  const vard = a.hyresvard ? esc(a.hyresvard) : a.privat ? "Privat uthyrare" : "Hyresvärd saknas";
  const etiketter = [];
  if (a.forst_sedd && a.forst_sedd > SPARNING_START && dagarSedan(a.forst_sedd) <= 2) etiketter.push('<span class="etikett ny">Ny</span>');
  if (a.forst_sedd) etiketter.push(`<span class="etikett alder" title="Dagen då annonsen först kom in på den här sidan">Tillagd ${a.forst_sedd === idag() ? "idag" : esc(datum(a.forst_sedd))}</span>`);
  etiketter.push(`<span class="etikett">${esc(TYPNAMN[a.typ] || a.typ)}</span>`);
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
  $("#annonser").innerHTML = lista.map(annonsHtml).join("");
}

function visaAnnonser() {
  const f = Object.fromEntries(new FormData($("#filter")));
  const aktiva = ["typ", "rum_min", "rum_max", "hyra", "yta_min", "yta_max", "avstand", "utemiljo"].filter((k) => f[k]).length + (f.var !== "kommun" ? 1 : 0);
  $("#fler-filter").textContent = aktiva ? `Filter (${aktiva})` : "Filter";
  $("#rensa").hidden = !aktiva && !f.sok;
  const ovriga = document.querySelectorAll("#ovrigt input:checked").length;
  $("#ovrigt-val").textContent = ovriga ? `${ovriga} ${ovriga === 1 ? "valt" : "valda"}` : "Inget valt";
  senastFiltrerad = filtrera();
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
    <small>${fakta}<br>${esc(a.hyresvard || (a.privat ? "Privat uthyrare" : "Hyresvärd saknas"))} · ${esc(TYPNAMN[a.typ] || a.typ)}</small><br>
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
  $("#karta").scrollIntoView({ behavior: "smooth", block: "nearest" });
  kartlager.zoomToShowLayer(m, () => m.openPopup());
  // Hinner kartanimationen inte klart (långsam enhet) försöker vi en gång till.
  setTimeout(() => { if (!m.isPopupOpen()) kartlager.zoomToShowLayer(m, () => m.openPopup()); }, 1500);
}

function visaIListan(id) {
  const li = [...document.querySelectorAll(".annons")].find((x) => x.dataset.id === id);
  if (!li) return;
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

function spann(lista, falt) {
  const v = lista.map((a) => a[falt]).filter((n) => n !== null && n !== undefined);
  return v.length ? [Math.min(...v), Math.max(...v)] : null;
}

const sparrHtml = (x) => (x.reklamsparr ? `<p class="etiketter"><span class="etikett sparr" title="Uppgift från SCB">${esc(x.reklamsparr)}</span></p>` : "");

// Avståndet till värdens närmaste lediga lägenhet (null när ingen har position).
function narmast(lista) {
  const med = lista.filter(harPos);
  return med.length ? med.reduce((b, a) => (avstand(a) < avstand(b) ? a : b)) : null;
}

function vardkortHtml(x, lista) {
  const rum = spann(lista, "rum");
  const hyra = spann(lista, "hyra");
  const fakta = [
    rum && `${rum[0] === rum[1] ? tal(rum[0]) : `${tal(rum[0])}–${tal(rum[1])}`} rum`,
    hyra && `från ${tal(hyra[0])}\u00a0kr`,
    lista.length && lista.every((a) => a.typ === "student") && "endast student",
  ].filter(Boolean).join(" · ");
  const nara = narmast(lista);
  const webb = safeUrl(x.webbplats);
  return `<li>
    <h3>${esc(x.namn)}</h3>
    <p class="vardfakta">${fakta || SAKNAS}${nara ? `<br>${lista.length > 1 ? "närmast centrum: " : "till centrum: "}${nara.lage === "gata" ? "ca " : ""}${km(avstand(nara)).replace(" ", "\u00a0")}` : ""}</p>
    ${sparrHtml(x)}
    <div class="vardlankar">
      <a class="lediga" href="#lagenheter" data-vard="${esc(x.namn)}">${lista.length} ${lista.length === 1 ? "ledig" : "lediga"}</a>
      ${webb ? `<a class="webb" href="${esc(webb)}" rel="noopener" target="_blank" aria-label="${esc(x.namn)}, webbplats">Webbplats ↗</a>`
        : x.kallor.length ? `<span>Via ${x.kallor.map(esc).join(", ")}</span>` : ""}
    </div>
  </li>`;
}

function vardradHtml(x) {
  const webb = safeUrl(x.webbplats);
  const text = x.anteckning ? esc(x.anteckning[0].toUpperCase() + x.anteckning.slice(1)) : "";
  return `<li>
    <h3>${webb ? `<a href="${esc(webb)}" rel="noopener" target="_blank">${esc(x.namn)} ↗</a>` : esc(x.namn)}</h3>
    ${text ? `<p>${text}</p>` : ""}${sparrHtml(x)}
  </li>`;
}

function visaVardar() {
  const f = Object.fromEntries(new FormData($("#vardfilter")));
  const perVard = new Map();
  for (const a of data.annonser) {
    if (!a.hyresvard || !passar(a, f)) continue;
    const k = vardnyckel(a.hyresvard);
    if (!perVard.has(k)) perVard.set(k, []);
    perVard.get(k).push(a);
  }
  const v = vardar.vardar || [];
  const alla = v.filter((x) => x.annonser);
  const avst = (l) => { const n = narmast(l); return n ? avstand(n) : Infinity; };
  const lagst = (l) => spann(l, "hyra")?.[0] ?? Infinity;
  // Infinity - Infinity blir NaN, därför "|| 0". Vid lika avgör namnet.
  const ordning = {
    antal: (a, b) => b.lista.length - a.lista.length,
    hyra: (a, b) => lagst(a.lista) - lagst(b.lista),
    avstand: (a, b) => avst(a.lista) - avst(b.lista),
    namn: () => 0,
  }[f.sortera];
  const har = alla.map((x) => ({ x, lista: perVard.get(vardnyckel(x.namn)) || [] })).filter((r) => r.lista.length)
    .sort((a, b) => (ordning(a, b) || 0) || a.x.namn.localeCompare(b.x.namn, "sv"));
  $("#vardar-har").hidden = !alla.length;
  $("#antal-har").textContent = har.length === alla.length ? alla.length : `${har.length} av ${alla.length} värdar`;
  $("#vardar-inget").hidden = har.length > 0;
  $("#vardar").innerHTML = har.map((r) => vardkortHtml(r.x, r.lista)).join("");
}

async function laddaVardar() {
  if (vardar) return;
  try {
    const svar = await fetch("data/vardar.json", { cache: "no-cache" });
    vardar = svar.ok ? await svar.json() : { vardar: [] };
  } catch { vardar = { vardar: [] }; }
  const v = vardar.vardar || [];
  const utan = v.filter((x) => !x.annonser);
  $("#vardar-tom").hidden = v.length > 0;
  $("#vardar-utan").hidden = !utan.length;
  $("#antal-utan").textContent = utan.length;
  $("#vardrader").innerHTML = utan.map(vardradHtml).join("");
  visaVardar();
  $("#vardfilter").addEventListener("input", visaVardar);
  $("#vardfilter").addEventListener("submit", (e) => e.preventDefault());
  // Knappen "x lediga" visar just de lägenheterna: värdens namn och samma filter följer med.
  $("#vardar").addEventListener("click", (e) => {
    const l = e.target.closest("[data-vard]");
    if (!l) return;
    const form = $("#filter");
    form.reset();
    form.elements.sok.value = l.dataset.vard;
    for (const falt of ["typ", "rum_min", "hyra"]) form.elements[falt].value = $("#vardfilter").elements[falt].value;
    $("#utsnitt").checked = false;
    visaAnnonser();
    window.scrollTo(0, 0);
  });
  $("#vardar-kalla").textContent = vardar.kalla ? `Bolag från ${vardar.kalla}${vardar.uppdaterad ? ", hämtad " + datum(vardar.uppdaterad.slice(0, 10)) : ""}.` : "";
}

// Tips om hyresvärdar. Sajten har ingen server: tipset blir ett förifyllt GitHub-ärende eller kopieras.
const TIPS_URL = "https://github.com/mormis89/vaxjo-lagenheter/issues/new";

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
    const val = e.submitter?.value || "github";
    if (val === "stang") return;   // method="dialog" stänger rutan
    e.preventDefault();
    const titel = `Tips om hyresvärd: ${falt("namn")}`;
    const text = [`Hyresvärd: ${falt("namn")}`, falt("lank") && `Länk: ${falt("lank")}`, falt("text")].filter(Boolean).join("\n\n");
    if (val === "github") {
      window.open(`${TIPS_URL}?${new URLSearchParams({ title: titel, body: text })}`, "_blank", "noopener");
      ruta.close();
      form.reset();
      return;
    }
    try {
      await navigator.clipboard.writeText(text);
      status.textContent = "Tipset är kopierat.";
    } catch { status.textContent = "Det gick inte att kopiera. Markera texten och kopiera själv."; }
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

// Sifferrutorna: noll betyder "inget filter", och mushjulet stegar värdet i den ruta man klickat i.
function sifferrutor() {
  for (const ruta of document.querySelectorAll("#filter input[type=number], #vardfilter input[type=number]")) {
    const tomNoll = () => {
      if (ruta.value !== "0") return false;
      ruta.value = "";
      return true;
    };
    // Pilar och mushjul ger händelser utan inputType; det man skriver själv rörs inte.
    ruta.addEventListener("input", (e) => { if (!e.inputType) tomNoll(); });
    // Står rutan redan på 0 ändrar pilen ner ingenting och ingen input-händelse kommer.
    for (const typ of ["click", "change"]) {
      ruta.addEventListener(typ, () => { if (tomNoll()) ruta.dispatchEvent(new Event("input", { bubbles: true })); });
    }
    ruta.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown" && tomNoll()) { e.preventDefault(); ruta.dispatchEvent(new Event("input", { bubbles: true })); }
    });
    let rullat = 0;
    ruta.addEventListener("wheel", (e) => {
      // Bara i en vald ruta, så att man inte ändrar filtret av misstag när man skrollar sidan.
      if (document.activeElement !== ruta || e.ctrlKey) return;
      e.preventDefault();
      rullat += e.deltaMode ? e.deltaY * 40 : e.deltaY;
      if (Math.abs(rullat) < 50) return;   // styrplattor skickar många små steg
      if (rullat < 0) ruta.stepUp(); else ruta.stepDown();
      rullat = 0;
      ruta.dispatchEvent(new Event("input", { bubbles: true }));
    }, { passive: false });
  }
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
  sifferrutor();
  tipsruta();
  $("#filter").addEventListener("input", visaAnnonser);
  $("#filter").addEventListener("submit", (e) => e.preventDefault());
  $("#vaxla-karta").addEventListener("click", vaxlaKarta);
  $("#fler-filter").addEventListener("click", () => {
    const oppen = $("#filter").classList.toggle("oppen");
    $("#fler-filter").setAttribute("aria-expanded", String(oppen));
  });
  $("#utsnitt").addEventListener("change", visaLista);
  $("#rensa").addEventListener("click", () => {
    const form = $("#filter");
    const sortera = form.elements.sortera.value;   // sorteringen är inget filter
    form.reset();
    form.elements.sortera.value = sortera;
    visaAnnonser();
  });
  // Rullgardinen "Övrigt" stängs vid klick utanför och med Esc.
  document.addEventListener("click", (e) => { if (!e.target.closest("#ovrigt")) $("#ovrigt").open = false; });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") $("#ovrigt").open = false; });
  new ResizeObserver(() => {
    document.documentElement.style.setProperty("--filterhojd", `${$("#filter").offsetHeight}px`);
    if (karta) karta.invalidateSize();
  }).observe($("#filter"));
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
