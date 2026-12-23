"""Mindre källor med egna sidor: SBS Student, Famera, Rappe Fastigheter m.fl."""
from __future__ import annotations

import re

from bs4 import BeautifulSoup

from ..modell import annons, heltal, iso_datum, rensa, rum, tal


# ---------- SBS Student (WordPress, ?paged=N) ----------
def tolka_sbs(html_text: str, kalla: dict) -> list[dict]:
    ut = []
    for kort in BeautifulSoup(html_text, "html.parser").select("a.card--listing"):
        stad = kort.select_one(".listing__city")
        titel = rensa(kort.select_one(".card__title").get_text()) if kort.select_one(".card__title") else ""
        adress, _, lgh = titel.partition(" lgh ")
        detaljer = [rensa(li.get_text()) for li in kort.select(".listing__details li")]
        inflytt = kort.select_one(".listing__date-vacancy")
        url = kort.get("href")
        ut.append(annons(
            id=f"{kalla['id']}:{url.rstrip('/').rsplit('/', 1)[-1]}", kalla=kalla["id"],
            hyresvard=kalla["hyresvard"], typ="student",
            adress=adress or None, ort=rensa(stad.get_text()) if stad else None, lgh_nr=lgh or None,
            hyra=heltal(next((d for d in detaljer if "kr" in d), None)),
            yta=tal(next((d for d in detaljer if "m²" in d), None)),
            rum=rum(next((d for d in detaljer if "rum" in d), None)),
            inflytt=iso_datum(inflytt.get_text() if inflytt else None),
            url=url,
        ))
    return ut


def hamta_sbs(klient, kalla, cache, i_kommunen):
    alla, sett = [], set()
    for sida in range(1, kalla.get("max_sidor", 20) + 1):
        nya = [a for a in tolka_sbs(klient.text(f"{kalla['lista']}?paged={sida}"), kalla) if a["id"] not in sett]
        if not nya:
            break
        sett.update(a["id"] for a in nya)
        alla += nya
    return [a for a in alla if i_kommunen(a["ort"])]


# ---------- Famera (egen sida, allt på en sida) ----------
def tolka_famera(html_text: str, kalla: dict) -> list[dict]:
    ut = []
    for kort in BeautifulSoup(html_text, "html.parser").select("article.listing-card"):
        lank = kort.select_one("a[href]")
        delar = [d.strip() for d in rensa(kort.select_one(".listing-card__address").get_text()).split(",")]
        adress = delar[0] if delar else None
        ort = delar[-1] if len(delar) > 1 else None
        omrade = delar[1] if len(delar) > 2 else None
        hyra = kort.select_one(".listing-card__hyra")
        yta = kort.select_one(".listing-card__area")
        storlek = kort.select_one(".listing-card__size")
        url = kalla["bas"].rstrip("/") + lank["href"]
        ut.append(annons(
            id=f"{kalla['id']}:{lank['href'].rstrip('/').rsplit('/', 1)[-1]}", kalla=kalla["id"],
            hyresvard=kalla["hyresvard"], typ="bostad", adress=adress, omrade=omrade, ort=ort,
            hyra=heltal(hyra.get_text() if hyra else None), yta=tal(yta.get_text() if yta else None),
            rum=rum(storlek.get_text() if storlek else None), url=url,
        ))
    return ut


def hamta_famera(klient, kalla, cache, i_kommunen):
    return [a for a in tolka_famera(klient.text(kalla["lista"]), kalla) if i_kommunen(a["ort"])]


# ---------- Nordic Care (egen sida, alla annonser på en sida) ----------
def tolka_nordiccare(html_text: str, kalla: dict) -> list[dict]:
    ut = []
    for kort in BeautifulSoup(html_text, "html.parser").select('a[href^="/lediga-lagenheter/"]'):
        rubrik = kort.select_one("h2")
        if not rubrik:
            continue
        texter = [rensa(p.get_text(" ")) for p in kort.select("p")]
        plats = texter[0] if texter else ""          # "Växjö Ryttartorpet 1" (ort + fastighet)
        typtext = texter[1] if len(texter) > 1 else ""  # "Bostad · 1 rum och kök · 34 m²"
        hyrtext = texter[2] if len(texter) > 2 else ""  # "5 450 kr/mån · Tillträde 1 mars 2027"
        if not typtext.lower().startswith("bostad"):
            continue  # lokaler hoppas över
        ort = plats.split(" ")[0] if plats else None
        m_rum = re.search(r"(\d+(?:[.,]5)?)\s*rum", typtext)
        m_yta = re.search(r"(\d+(?:[.,]\d+)?)\s*m²", typtext)
        m_hyra = re.search(r"([\d\s]+)\s*kr/mån", hyrtext)
        m_till = re.search(r"Tillträde\s+(.+)$", hyrtext)
        ut.append(annons(
            id=f"{kalla['id']}:{kort['href'].rstrip('/').rsplit('/', 1)[-1]}", kalla=kalla["id"],
            hyresvard=kalla["hyresvard"], typ="bostad", adress=rensa(rubrik.get_text()), ort=ort,
            rum=tal(m_rum.group(1)) if m_rum else None, yta=tal(m_yta.group(1)) if m_yta else None,
            hyra=heltal(m_hyra.group(1)) if m_hyra else None,
            inflytt=iso_datum(m_till.group(1)) if m_till else None,
            url=kalla["bas"].rstrip("/") + kort["href"],
        ))
    return ut


def hamta_nordiccare(klient, kalla, cache, i_kommunen):
    return [a for a in tolka_nordiccare(klient.text(kalla["lista"]), kalla) if i_kommunen(a["ort"])]


# ---------- Batten (WordPress, alla lediga på en sida) ----------
GATA = re.compile(
    r"\b([A-ZÅÄÖ][\wåäöé]+(?:gatan|vägen|gränd|stigen|backen|torget|allén)|[A-ZÅÄÖ][\wåäöé]+ [A-ZÅÄÖ][\wåäöé]+ [Vv]äg)"
    r"\s+(\d+(?:\s?[A-Z]\b)?)"
)


def tolka_batten(html_text: str, kalla: dict) -> list[dict]:
    """Adressen står i fritext; saknas den blir den null. Ort: Öjaby om gatan eller texten säger det."""
    ojaby = set(kalla.get("ojaby_gator", []))
    ut = []
    for kort in BeautifulSoup(html_text, "html.parser").select("div.col-sm-6"):
        ansok = kort.select_one("a.ansok-link[data-ansok]")
        rader = [rensa(li.get_text(" ")) for li in kort.select("li")]
        if not ansok or not rader:
            continue
        rubrik = rader[0]
        falt = {}
        for r in rader[1:]:
            if ":" in r:
                k, v = r.split(":", 1)
                falt[k.strip().lower()] = v.strip()
        m_adr = GATA.search(rubrik)
        gata = m_adr.group(1) if m_adr else None
        ort = "Öjaby" if ("Öjaby" in rubrik or gata in ojaby) else "Växjö"
        m_yta = re.search(r"(\d+(?:[.,]\d+)?)", falt.get("storlek", ""))
        m_hyra = re.search(r"(\d[\d ]*)\s*sek", falt.get("hyra", ""), re.I)
        m_lgh = re.search(r"lgh\s*(\d{4})", rubrik, re.I)
        ut.append(annons(
            id=f"{kalla['id']}:{ansok['data-ansok']}", kalla=kalla["id"], hyresvard=kalla["hyresvard"],
            typ="bostad", adress=f"{gata} {m_adr.group(2).replace(' ', '')}" if m_adr else None, ort=ort,
            lgh_nr=m_lgh.group(1) if m_lgh else None,
            rum=None if "/" in falt.get("antal rum", "") else rum(falt.get("antal rum")),  # "1/2 RoK" är oklart
            yta=tal(m_yta.group(1)) if m_yta else None,
            hyra=heltal(m_hyra.group(1)) if m_hyra else None,
            inflytt=iso_datum(falt.get("tillträde")), url=kalla["lista"],
        ))
    return ut


def hamta_batten(klient, kalla, cache, i_kommunen):
    return [a for a in tolka_batten(klient.text(kalla["lista"]), kalla) if i_kommunen(a["ort"])]


# ---------- Värendshem (WordPress-kort; gatuadressen står bara på detaljsidan) ----------
def tolka_varendshem(html_text: str, kalla: dict) -> list[dict]:
    ut = []
    for lank in BeautifulSoup(html_text, "html.parser").select("a[href]"):
        kort = lank.select_one(".properties-place")
        if not kort or "hyresrätt" not in rensa(lank.get_text(" ")).lower():
            continue
        falt = {}
        for p in lank.select(".properties-item"):
            t = rensa(p.get_text(" "))
            if ":" in t:
                k, v = t.split(":", 1)
                falt[k.strip().lower()] = v.strip()
        plats = rensa(kort.get_text(" "))          # "Bredvik, Växjö"
        storlek = falt.get("storlek", "")          # "2 Rok, 53,5 kvm"
        m_yta = re.search(r"(\d+(?:[.,]\d+)?)\s*kvm", storlek)
        m_hyra = re.search(r"(\d[\d ]*)\s*sek", falt.get("månadshyra", ""), re.I)
        ut.append(annons(
            id=f"{kalla['id']}:{lank['href'].rstrip('/').rsplit('/', 1)[-1]}", kalla=kalla["id"],
            hyresvard=kalla["hyresvard"], typ="bostad", adress=None,
            ort=plats.rsplit(",", 1)[-1].strip() if "," in plats else None,
            omrade=plats.split(",")[0].strip() if "," in plats else None,
            lgh_nr=falt.get("lägenhets nr"),
            rum=rum(storlek), yta=tal(m_yta.group(1)) if m_yta else None,
            hyra=heltal(m_hyra.group(1)) if m_hyra else None,
            inflytt=iso_datum(falt.get("ledig från")), url=lank["href"],
        ))
    return list({a["id"]: a for a in ut}.values())


def varendshem_adress(html_text: str) -> str | None:
    """Detaljsidans titel: 'Högövägen 5 - 1303 - Värendshem' -> 'Högövägen 5'."""
    titel = BeautifulSoup(html_text, "html.parser").title
    m = re.match(r"\s*(.+?\s\d+\s?[A-Za-z]?)\s+-\s", titel.get_text() if titel else "")
    return m.group(1) if m else None


def hamta_varendshem(klient, kalla, cache, i_kommunen):
    ut = []
    for a in tolka_varendshem(klient.text(kalla["lista"]), kalla):
        if a["id"] not in cache:
            cache[a["id"]] = {"adress": varendshem_adress(klient.text(a["url"]))}
        a["adress"] = cache[a["id"]]["adress"]
        if i_kommunen(a["ort"]):
            ut.append(a)
    return ut


# ---------- Rappe Fastigheter (WordPress-inlägg med etiketten "ledig") ----------
def tolka_rappe(inlagg: list[dict], kalla: dict) -> list[dict]:
    """Bara rubrik, länk och siffror sparas; inläggstexten innehåller kontaktpersoner."""
    ut = []
    for p in inlagg:
        titel = rensa(BeautifulSoup(p["title"]["rendered"], "html.parser").get_text())
        text = rensa(BeautifulSoup(p["content"]["rendered"], "html.parser").get_text(" "))
        adr = re.match(r"([A-ZÅÄÖ][\wåäöÅÄÖ ]+? \d+ ?[A-Za-z]?)\s*,", text)
        hyra = re.search(r"Hyra:?\s*(\d[\d ]*)\s*kr", text, re.I)
        yta = re.search(r"(\d+(?:[.,]\d+)?)\s*m(?:2|²)", titel + " " + text)
        ort = re.search(r",\s*(Växjö|Braås|Rottne|Gemla|Lammhult|Ingelstad|Åby|Åryd)\b", text)
        ut.append(annons(
            id=f"{kalla['id']}:{p['id']}", kalla=kalla["id"], hyresvard=kalla["hyresvard"], typ="bostad",
            adress=adr.group(1) if adr else titel, ort=ort.group(1) if ort else None,
            rum=rum(titel), yta=tal(yta.group(1)) if yta else None,
            hyra=heltal(hyra.group(1)) if hyra else None, url=p.get("link"),
        ))
    return ut


def hamta_rappe(klient, kalla, cache, i_kommunen):
    bas = kalla["bas"].rstrip("/") + "/wp-json/wp/v2"
    tagg = klient.json(f"{bas}/tags?slug=ledig")[0]["id"]
    kat = [k["id"] for k in klient.json(f"{bas}/categories?slug={','.join(kalla['kategorier'])}&per_page=20")]
    inlagg = klient.json(
        f"{bas}/posts?tags={tagg}&categories={','.join(map(str, kat))}&per_page=50&_fields=id,link,title,content"
    )
    return [a for a in tolka_rappe(inlagg, kalla) if i_kommunen(a["ort"])]


# ---------- CartagenaHem (en sida med en tabell per ledig lägenhet; bara Växjö) ----------
def tolka_cartagena(html_text: str, kalla: dict) -> list[dict]:
    ut = {}
    for kort in BeautifulSoup(html_text, "html.parser").select("section.available-apartments .block"):
        rubrik = kort.select_one("h4")
        falt = {}
        for rad in kort.select("tr"):
            celler = [rensa(td.get_text(" ")) for td in rad.select("td")]
            if len(celler) == 2:
                falt[celler[0].lower()] = celler[1]
        if not rubrik or "hyra" not in falt:
            continue
        adress = re.sub(r"(\d+) ?([a-zA-Z])$", lambda m: m[1] + m[2].upper(), rensa(rubrik.get_text()))
        nyckel = re.sub(r"\W+", "-", f"{adress} {falt.get('våning', '')} {falt.get('rum', '')}".lower()).strip("-")
        ut[nyckel] = annons(
            id=f"{kalla['id']}:{nyckel}", kalla=kalla["id"], hyresvard=kalla["hyresvard"], typ="bostad",
            adress=adress, ort="Växjö", rum=rum(falt.get("rum")), yta=tal(falt.get("boarea")),
            hyra=heltal(falt.get("hyra")), inflytt=iso_datum(falt.get("tillträde")), url=kalla["lista"],
        )
    return list(ut.values())


def hamta_cartagena(klient, kalla, cache, i_kommunen):
    return [a for a in tolka_cartagena(klient.text(kalla["lista"]), kalla) if i_kommunen(a["ort"])]


# ---------- Sundberg Fastigheter (egen sida, en artikel per ledigt objekt; bara Växjö city) ----------
def tolka_sundberg(html_text: str, kalla: dict) -> list[dict]:
    ut = []
    for kort in BeautifulSoup(html_text, "html.parser").select('article.object[id^="lgh-"]'):
        falt = {rensa(dt.get_text()).lower(): rensa(dt.find_next_sibling("dd").get_text(" "))
                for dt in kort.select("dt") if dt.find_next_sibling("dd")}
        adress, _, lgh = falt.get("adress", "").partition(", lgh ")
        storlek = falt.get("storlek", "")          # "1 RoK, 18 kvm"
        m_yta = re.search(r"(\d+(?:[.,]\d+)?)\s*kvm", storlek)
        ut.append(annons(
            id=f"{kalla['id']}:{kort['id']}", kalla=kalla["id"], hyresvard=kalla["hyresvard"], typ="bostad",
            adress=adress or None, ort="Växjö", lgh_nr=lgh or None, rum=rum(storlek),
            yta=tal(m_yta.group(1)) if m_yta else None, hyra=heltal(falt.get("hyra")),
            inflytt=iso_datum(falt.get("inflytt")), url=f"{kalla['lista']}#{kort['id']}",
        ))
    return ut


def hamta_sundberg(klient, kalla, cache, i_kommunen):
    return [a for a in tolka_sundberg(klient.text(kalla["lista"]), kalla) if i_kommunen(a["ort"])]


# ---------- Hyreshuset (startsidan: en rubrik per hus och en rad "4a på 89 kvm • …") ----------
HUS = re.compile(r"^(.+?)\s+[-–]\s+(.+?\s\d+\s?[A-Za-z]?)(?:\s*,\s*(.+))?$")   # "VÄXJÖ - LONDONVÄGEN 1, TELEBORG"
STORLEK = re.compile(r"(\d+(?:,5)?)\s*:?a\s+på\s+(\d+(?:[.,]\d+)?)\s*kvm", re.I)


def tolka_hyreshuset(html_text: str, kalla: dict) -> list[dict]:
    """Bara storleksraden läses. Hyra och inflytt står i löptext och lämnas tomma."""
    ut, hus = {}, 0
    for rubrik in BeautifulSoup(html_text, "html.parser").select("h4"):
        m = HUS.match(rensa(rubrik.get_text()))
        if not m:
            continue
        hus += 1
        ort, adress, omrade = (d.title() if d else None for d in m.groups())
        for el in rubrik.find_all_next(["p", "h4"]):
            if el.name == "h4":
                break
            storlekar = STORLEK.findall(rensa(el.get_text(" ")))
            if not storlekar:
                continue
            for antal, yta in storlekar:
                nyckel = bas = re.sub(r"\W+", "-", f"{adress} {antal} {yta}".lower())
                n = 1
                while nyckel in ut:
                    n += 1
                    nyckel = f"{bas}-{n}"
                ut[nyckel] = annons(
                    id=f"{kalla['id']}:{nyckel}", kalla=kalla["id"], hyresvard=kalla["hyresvard"], typ="bostad",
                    adress=adress, omrade=omrade, ort=ort, rum=tal(antal), yta=tal(yta), url=kalla["lista"],
                )
            break
    if not hus:
        raise RuntimeError("Hyreshuset: hittade inga husrubriker – sidan har nog gjorts om")
    return list(ut.values())


def hamta_hyreshuset(klient, kalla, cache, i_kommunen):
    return [a for a in tolka_hyreshuset(klient.text(kalla["lista"]), kalla) if i_kommunen(a["ort"])]
