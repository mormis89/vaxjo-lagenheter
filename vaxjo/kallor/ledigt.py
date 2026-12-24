"""Gemensam uthyrningsplattform med listan på /ledigt/lagenhet
(CA Fastigheter, Brinova, Victoriahem, Sveafastigheter m.fl.). HTML med sidbläddring.
"""
from __future__ import annotations

import re

from bs4 import BeautifulSoup

from ..modell import annons, detalj_inaktuell, heltal, idag, iso_datum, ort_och_omrade, rensa, rum, tal
from ..natverk import HamtFel


def tolka_lista(html_text: str) -> list[dict]:
    soup = BeautifulSoup(html_text, "html.parser")
    ut = []
    for kort in soup.select('[data-cy^="rentalobject-card-"]'):
        oid = kort["data-cy"].removeprefix("rentalobject-card-")
        rubrik = kort.select_one("h2")
        siffror = [rensa(d.get_text(" ")) for d in kort.select(".header3-font")]
        siffror = [s for s in siffror if s and s != "•"]
        hyra = next((s for s in siffror if "kr" in s), None)
        yta = next((s for s in siffror if "m" in s and "kr" not in s), None)
        rumtext = next((p.get_text() for p in kort.select("p") if re.search(r"\brum\b|rok|RK", p.get_text())), None)
        omr_el = kort.select_one('[data-cy^="rentalobject-area-"]')
        if omr_el and omr_el.select_one(".sr-only"):
            omr_el.select_one(".sr-only").decompose()
        ort, omrade = ort_och_omrade(omr_el.get_text() if omr_el else None)
        tillg = kort.select_one('[data-cy^="rentalobject-tag-available-"]')
        ut.append({
            "objekt_id": oid,
            "adress": rubrik.get_text() if rubrik else None,
            "ort": ort,
            "omrade": omrade,
            "hyra": heltal(hyra),
            "yta": tal(yta),
            "rum": rum(rumtext),
            "inflytt": iso_datum(tillg.get_text() if tillg else None),
        })
    return ut


def tolka_detalj(html_text: str) -> dict:
    text = rensa(BeautifulSoup(html_text, "html.parser").get_text(" "))
    m = re.search(r"(?:Publicerad till|Sista anmälningsdag)\s+(\d{4}-\d{2}-\d{2})", text)
    har = set(re.findall(r'data-cy="object-property-([\w-]+)"', html_text))
    return {
        "sista_ansokan": m.group(1) if m else None,
        "balkong": bool(har & {"balkong", "balkong-ja", "inglasad-balkong"}) or None,
        "uteplats": bool(har & {"uteplats", "uteplats-ja"}) or None,
    }


def antal_traffar(html_text: str) -> int | None:
    """Sidans egen räknare ("23 Träffar"). Saknas helt hos värdar som inte har något ute (Nivika)."""
    m = re.search(r"\b(\d+)\s+Träff(?:ar)?\b", BeautifulSoup(html_text, "html.parser").get_text(" "))
    return int(m[1]) if m else None


def hitta_ortfilter(html_text: str, ort: str) -> str | None:
    """Plattformens egen filterlänk för en ort, t.ex. '/ledigt/lagenhet?recursiveparentareas=…&filter=1'."""
    soup = BeautifulSoup(html_text, "html.parser")
    for ruta in soup.select("input[data-href][data-argtype='recursiveareas']"):
        etikett = soup.find("label", attrs={"for": ruta.get("id")})
        if etikett and rensa(etikett.get_text()).casefold() == ort.casefold():
            return ruta["data-href"]
    return None


def hamta(klient, kalla: dict, cache: dict, i_kommunen) -> list[dict]:
    bas = kalla["bas"].rstrip("/")
    sokvag = kalla.get("sokvag", "/ledigt/lagenhet")
    # Använd plattformens ortfilter om det finns; annars bläddra igenom hela listan.
    filt = hitta_ortfilter(klient.text(f"{bas}{sokvag}?filter=1"), kalla.get("ortfilter", "Växjö"))
    lista = f"{bas}{filt}&" if filt else f"{bas}{sokvag}?"
    sett: dict[str, dict] = {}
    traffar = None
    max_sidor = kalla.get("max_sidor", 40)
    for sida in range(1, max_sidor + 1):
        html_text = klient.text(f"{lista}view=gallery&page={sida}")
        poster = tolka_lista(html_text)
        if sida == 1:
            traffar = antal_traffar(html_text)
            if traffar is None and (poster or "Lediga l" not in html_text):
                klient.varna("Hittar inte antalet träffar på listsidan")
        nya = [p for p in poster if p["objekt_id"] not in sett]
        if not nya:
            break
        for p in nya:
            sett[p["objekt_id"]] = p
        if traffar and len(sett) >= traffar:
            break
    else:
        raise RuntimeError(f"Nådde max_sidor ({max_sidor}) utan att listan tog slut")
    if traffar and not sett:
        raise RuntimeError(f"Sidan säger {traffar} träffar men inga annonser gick att läsa")
    if traffar and len(sett) < traffar * 0.95:   # någon enstaka kan försvinna medan vi bläddrar
        klient.varna(f"Läste {len(sett)} av {traffar} annonser")
    ut, dag = [], idag()
    for oid, p in sett.items():
        if not i_kommunen(p["ort"]):
            continue
        url = f"{bas}/ledigt/detalj/id/{oid}"
        if detalj_inaktuell(cache.get(oid), dag):
            try:
                cache[oid] = {**tolka_detalj(klient.text(url)), "hamtad": dag}
            except HamtFel as fel:
                if fel.borttagen:
                    continue  # togs bort medan vi hämtade
                raise
        ut.append(annons(
            id=f"{kalla['id']}:{oid}", kalla=kalla["id"], hyresvard=kalla["hyresvard"],
            typ=kalla.get("typ", "bostad"), adress=p["adress"], omrade=p["omrade"], ort=p["ort"],
            rum=p["rum"], yta=p["yta"], hyra=p["hyra"], inflytt=p["inflytt"],
            sista_ansokan=cache[oid]["sista_ansokan"], url=url,
            balkong=cache[oid]["balkong"], uteplats=cache[oid]["uteplats"],
        ))
    return ut
