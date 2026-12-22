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
const dagarSedan = (iso) => Math.floor((Date.now() - new Date(iso + "T00:00:00")) / 86400000);

function safeUrl(u) {
  try { const x = new URL(u); return x.protocol === "https:" || x.protocol === "http:" ? x.href : null; } catch { return null; }
}

function filtrera() {
  const f = Object.fromEntries(new FormData($("#filter")));
  const sok = f.sok.trim().toLowerCase();
  let lista = data.annonser.filter((a) => {
    if (f.var === "tatort" && !a.tatort) return false;
    if (f.var === "ovriga" && a.tatort) return false;
    if (f.typ && a.typ !== f.typ) return false;
    // Saknas uppgiften visas annonsen inte när man filtrerar på den (null räknas annars som 0).
    if (f.rum && (a.rum === null || a.rum < Number(f.rum))) return false;
    if (f.hyra && (a.hyra === null || a.hyra > Number(f.hyra))) return false;
    if (f.yta_min && (a.yta === null || a.yta < Number(f.yta_min))) return false;
    if (f.yta_max && (a.yta === null || a.yta > Number(f.yta_max))) return false;
    if (sok) {
      const t = [a.adress, a.omrade, a.ort, a.hyresvard, ...a.kallor.map((k) => k.namn)].join(" ").toLowerCase();
      if (!t.includes(sok)) return false;
    }
    return true;
  });
  const nyckel = {
    nyast: (a, b) => (b.forst_sedd || "").localeCompare(a.forst_sedd || ""),
    hyra: (a, b) => (a.hyra ?? Infinity) - (b.hyra ?? Infinity),
    yta: (a, b) => (b.yta ?? -1) - (a.yta ?? -1),
    sista: (a, b) => (a.sista_ansokan || "9999").localeCompare(b.sista_ansokan || "9999"),
  }[f.sortera];
  lista = lista.slice().sort(nyckel);
  return lista;
}

function annonsHtml(a) {
  const url = safeUrl(a.url);
  const titel = esc(a.adress || "Adress saknas");
  const plats = [a.omrade, a.ort].filter(Boolean).map(esc).join(", ") || "Ort saknas";
  const vard = a.hyresvard ? esc(a.hyresvard) : "Hyresvärd saknas";
  const etiketter = [`<span class="etikett">${esc(TYPNAMN[a.typ] || a.typ)}</span>`];
  if (a.forst_sedd && dagarSedan(a.forst_sedd) <= 2) etiketter.unshift('<span class="etikett ny">Ny</span>');
  etiketter.push(`<span class="etikett">via ${esc(a.kallor[0].namn)}</span>`);
  const fler = a.kallor.slice(1).map((k) => {
    const u = safeUrl(k.url);
    return u ? `<a href="${esc(u)}" rel="noopener" target="_blank">${esc(k.namn)}</a>` : esc(k.namn);
  });
  return `<li class="annons">
    <h2>${url ? `<a href="${esc(url)}" rel="noopener" target="_blank">${titel}</a>` : titel}</h2>
    <p class="plats">${plats} · ${vard}</p>
    <ul class="fakta">
      <li><b>Hyra:</b> ${eller(a.hyra, (v) => tal(v) + " kr/mån")}</li>
      <li><b>Rum:</b> ${eller(a.rum, (v) => tal(v))}</li>
      <li><b>Yta:</b> ${eller(a.yta, (v) => tal(v) + " m²")}</li>
      <li><b>Inflytt:</b> ${eller(a.inflytt, datum)}</li>
      <li><b>Sista ansökan:</b> ${eller(a.sista_ansokan, datum)}</li>
    </ul>
    <div class="etiketter">${etiketter.join("")}</div>
    ${fler.length ? `<p class="fler-kallor">Finns även hos ${fler.join(", ")}</p>` : ""}
  </li>`;
}

let kartlage = false;
let karta = null;
let kartlager = null;

function visaAnnonser() {
  const lista = filtrera();
  $("#antal").textContent = `${lista.length} av ${data.annonser.length} lediga lägenheter`;
  if (kartlage) {
    $("#annonser").innerHTML = "";
    ritaKarta(lista);
  } else {
    $("#annonser").innerHTML = lista.map(annonsHtml).join("");
  }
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
  if (karta) return;
  ["lib/leaflet.css", "lib/MarkerCluster.css", "lib/MarkerCluster.Default.css"].forEach(laddaCss);
  await laddaSkript("lib/leaflet.js");
  await laddaSkript("lib/leaflet.markercluster.js");
  karta = L.map("karta", { scrollWheelZoom: true }).setView([56.88, 14.81], 11);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>-bidragsgivare',
  }).addTo(karta);
}

function kartRad(a) {
  const url = safeUrl(a.url);
  const titel = esc(a.adress || "Adress saknas");
  const fakta = [eller(a.hyra, (v) => tal(v) + " kr"), eller(a.rum, (v) => tal(v) + " rum"), eller(a.yta, (v) => tal(v) + " m²")].join(" · ");
  return `<li>${url ? `<a href="${esc(url)}" rel="noopener" target="_blank">${titel}</a>` : titel}<br>
    <small>${fakta}<br>${esc(a.hyresvard || "Hyresvärd saknas")} · ${esc(TYPNAMN[a.typ] || a.typ)}</small></li>`;
}

function ritaKarta(lista) {
  if (!karta) return;
  if (kartlager) karta.removeLayer(kartlager);
  kartlager = L.markerClusterGroup({ showCoverageOnHover: false, maxClusterRadius: 45 });
  const perPlats = new Map();
  for (const a of lista) {
    if (a.lat === null || a.lat === undefined) continue;
    const k = `${a.lat},${a.lon}`;
    if (!perPlats.has(k)) perPlats.set(k, []);
    perPlats.get(k).push(a);
  }
  for (const grupp of perPlats.values()) {
    const n = grupp.length;
    const storlek = n > 9 ? 30 : 24;
    const ikon = L.divIcon({ className: "", html: `<div class="prick" style="width:${storlek}px;height:${storlek}px">${n}</div>`, iconSize: [storlek, storlek] });
    L.marker([grupp[0].lat, grupp[0].lon], { icon: ikon, title: grupp[0].adress || "" })
      .bindPopup(`<ul class="kartlista">${grupp.map(kartRad).join("")}</ul>`, { maxWidth: 280 })
      .addTo(kartlager);
  }
  karta.addLayer(kartlager);
  const medPos = [...perPlats.values()].reduce((s, g) => s + g.length, 0);
  $("#kartnot").hidden = false;
  $("#kartnot").textContent = medPos === lista.length
    ? `Alla ${medPos} visas på kartan.`
    : `${medPos} av ${lista.length} visas på kartan. ${lista.length - medPos} saknar exakt position och finns bara i listan.`;
}

async function bytVy(tillKarta) {
  kartlage = tillKarta;
  $("#visa-lista").setAttribute("aria-pressed", String(!tillKarta));
  $("#visa-karta").setAttribute("aria-pressed", String(tillKarta));
  $("#karta").hidden = !tillKarta;
  $("#kartnot").hidden = !tillKarta;
  if (tillKarta) {
    try {
      await forberedKarta();
      karta.invalidateSize();
    } catch {
      $("#kartnot").hidden = false;
      $("#kartnot").textContent = "Kartan kunde inte laddas.";
    }
  }
  visaAnnonser();
}

function visaKallor() {
  $("#kallor").innerHTML = data.kallor.filter((k) => k.aktiv).map((k) => {
    const nar = k.senast_lyckad ? datum(k.senast_lyckad.slice(0, 10)) : "aldrig";
    return `<li class="${k.fel ? "fel" : ""}">${esc(k.namn)}: ${k.antal ?? 0} annonser, senast hämtad ${esc(nar)}${k.fel ? " – senaste försöket misslyckades, visar förra resultatet" : ""}</li>`;
  }).join("");
}

async function laddaVardar() {
  if (vardar) return;
  try {
    const svar = await fetch("data/vardar.json", { cache: "no-cache" });
    vardar = svar.ok ? await svar.json() : { vardar: [] };
  } catch { vardar = { vardar: [] }; }
  const v = vardar.vardar || [];
  $("#vardar-antal").textContent = v.length ? `${v.length} hyresvärdar` : "Listan är inte byggd än.";
  $("#vardar").innerHTML = v.map((x) => {
    const webb = safeUrl(x.webbplats);
    const antal = x.annonser
      ? `<a class="etikett ny" href="#lagenheter" data-vard="${esc(x.namn)}">${x.annonser} lediga</a>`
      : '<span class="etikett">Inget ledigt just nu</span>';
    const via = x.kallor.length && !webb ? `<span class="etikett">Annonserar via ${x.kallor.map(esc).join(", ")}</span>` : "";
    return `<li class="vard">
      <h2>${webb ? `<a href="${esc(webb)}" rel="noopener" target="_blank">${esc(x.namn)}</a>` : esc(x.namn)}</h2>
      <div class="etiketter">
        ${antal}${via}
        ${x.reklamsparr ? `<span class="etikett sparr" title="Uppgift från SCB">${esc(x.reklamsparr)}</span>` : ""}
      </div>
      ${x.anteckning ? `<p class="fler-kallor">${esc(x.anteckning)}</p>` : ""}
    </li>`;
  }).join("");
  $("#vardar").addEventListener("click", (e) => {
    const l = e.target.closest("[data-vard]");
    if (!l) return;
    const form = $("#filter");
    form.reset();
    form.elements.sok.value = l.dataset.vard;
    visaAnnonser();
  });
  $("#vardar-kalla").textContent = vardar.kalla ? `Bolag från ${vardar.kalla}${vardar.uppdaterad ? ", hämtad " + datum(vardar.uppdaterad.slice(0, 10)) : ""}.` : "";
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
  $("#filter").addEventListener("input", visaAnnonser);
  $("#filter").addEventListener("submit", (e) => e.preventDefault());
  $("#visa-lista").addEventListener("click", () => bytVy(false));
  $("#visa-karta").addEventListener("click", () => bytVy(true));
  window.addEventListener("hashchange", visaVy);
  visaKallor();
  visaAnnonser();
  visaVy();
}
start();
