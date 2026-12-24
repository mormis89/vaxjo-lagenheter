"""Mindre källor med egna sidor: SBS Student, Famera, Rappe Fastigheter m.fl."""
from __future__ import annotations

import re
from urllib.parse import quote, urljoin

from bs4 import BeautifulSoup

from ..modell import annons, delad, heltal, iso_datum, rensa, rum, tal


def las_lista(klient, kalla: dict, tolka) -> list[dict]:
    """Hämtar listsidan och kontrollerar att det är rätt sida, så att en ombyggd sida inte tolkas som
    "inget ledigt". `sidtext` ska alltid finnas på sidan; `radtext` står en gång per bostadsannons."""
    html_text = klient.text(kalla["lista"])
    text = rensa(BeautifulSoup(html_text, "html.parser").get_text(" "))
    if kalla.get("sidtext") and kalla["sidtext"] not in text:
        raise RuntimeError(f"Hittar inte texten {kalla['sidtext']!r} – sidan har nog gjorts om")
    ut = tolka(html_text, kalla)
    vantat = text.count(kalla["radtext"]) if kalla.get("radtext") else 0
    if vantat and not ut:
        raise RuntimeError(f"Sidan verkar ha {vantat} annonser men ingen gick att läsa")
    if len(ut) < vantat:
        klient.varna(f"Läste {len(ut)} av {vantat} annonser")
    return ut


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
            hyresvard=kalla["hyresvard"], typ="student", delad=delad(" ".join(detaljer)),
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
    return [a for a in las_lista(klient, kalla, tolka_famera) if i_kommunen(a["ort"])]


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
    return [a for a in las_lista(klient, kalla, tolka_nordiccare) if i_kommunen(a["ort"])]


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
    return [a for a in las_lista(klient, kalla, tolka_batten) if i_kommunen(a["ort"])]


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
    for a in las_lista(klient, kalla, tolka_varendshem):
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
        gata = GATA.search(text)
        adress = adr.group(1) if adr else f"{gata[1]} {gata[2]}" if gata else titel
        hyra = re.search(r"\bHyran?(?: är)?:?\s*(\d[\d ]*)\s*kr", text, re.I)
        m_rum = re.search(r"består av (\d(?:,5)?) rum och kök", text)
        inflytt = re.search(r"Inflyttning (\d\d)(\d\d)(\d\d)\b", text)
        yta = re.search(r"(\d+(?:[.,]\d+)?)\s*m(?:2|²)", titel + " " + text)
        ort = re.search(r",\s*(Växjö|Braås|Rottne|Gemla|Lammhult|Ingelstad|Åby|Åryd)\b", text)
        ut.append(annons(
            id=f"{kalla['id']}:{p['id']}", kalla=kalla["id"], hyresvard=kalla["hyresvard"], typ="bostad",
            adress=adress, ort=ort.group(1) if ort else None,
            rum=rum(titel) or (tal(m_rum[1]) if m_rum else None), yta=tal(yta.group(1)) if yta else None,
            hyra=heltal(hyra.group(1)) if hyra else None,
            inflytt=iso_datum(f"20{inflytt[1]}-{inflytt[2]}-{inflytt[3]}") if inflytt else None, url=p.get("link"),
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
    return [a for a in las_lista(klient, kalla, tolka_cartagena) if i_kommunen(a["ort"])]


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
    return [a for a in las_lista(klient, kalla, tolka_sundberg) if i_kommunen(a["ort"])]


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
    return [a for a in las_lista(klient, kalla, tolka_hyreshuset) if i_kommunen(a["ort"])]


# ---------- HSB (kommunens hyresrättssida; ett kort per ledig lägenhet) ----------
HSB_TYPER = {"senior*": "senior", "senior": "senior", "ungdom": "ungdom"}


def tolka_hsb(html_text: str, kalla: dict) -> list[dict]:
    soup = BeautifulSoup(html_text, "html.parser")
    lista = soup.select_one("#show-rentals")
    if lista is None:
        raise RuntimeError("HSB: hittade inte annonslistan – sidan har nog gjorts om")
    ut = []
    for kort in lista.select(".apartment-block"):
        detaljer = kort.select_one(".apartment-block__details")
        rubrik = detaljer.select_one("h4")
        lank = rubrik.find_parent("a")["href"]
        plats = rensa(detaljer.select_one(".apartment-block__details-location").get_text())   # "Växjö, Hov"
        rad = rensa(detaljer.get_text(" "))                    # "… 2 rok | 58,0 kvm | Vån 2 | Hyra 10 107 kr …"
        m_yta = re.search(r"(\d+(?:[.,]\d+)?)\s*kvm", rad)
        m_hyra = re.search(r"Hyra\s+(\d[\d ]*)\s*kr", rad)
        inflytt = detaljer.select_one(".apartment-block__details-movedate")
        sista = kort.select_one(".apartment-block__showtimes")
        banner = kort.select_one(".apartment-block__banner")
        har = {rensa(k.get_text()).lower() for k in kort.select(".apartment-block__details-keyworditem")}
        ort, _, omrade = plats.partition(",")
        ut.append(annons(
            id=f"{kalla['id']}:{lank.split('/fastigheter/')[-1].strip('/').replace('/', '-')}", kalla=kalla["id"],
            hyresvard=kalla["hyresvard"],
            typ=HSB_TYPER.get(rensa(banner.get_text()).lower() if banner else "", "bostad"),
            adress=rensa(rubrik.get_text()), ort=ort.strip() or None, omrade=omrade.strip() or None,
            rum=rum(rad), yta=tal(m_yta.group(1)) if m_yta else None,
            hyra=heltal(m_hyra.group(1)) if m_hyra else None,
            inflytt=iso_datum(inflytt.get_text() if inflytt else None),
            sista_ansokan=iso_datum(sista.get_text() if sista else None),
            balkong="balkong" in har or None, uteplats="uteplats" in har or None,
            url=urljoin(kalla["lista"], lank),
        ))
    return ut


def hamta_hsb(klient, kalla, cache, i_kommunen):
    return [a for a in las_lista(klient, kalla, tolka_hsb) if i_kommunen(a["ort"])]


# ---------- Evedalum (öppet Sanity-API bakom evedalum.se) ----------
EVEDALUM_API = "https://vohg1uga.api.sanity.io/v2024-01-01/data/query/production"
EVEDALUM_FRAGA = ('*[_type=="property" && propertyType=="residence" && availability!="rented"]'
                  '{_id,address,area,city,livingArea,rooms,priceOption,moveInDate,slug,propertyFeatures}')


def tolka_evedalum(poster: list[dict], kalla: dict) -> list[dict]:
    ut = []
    for p in poster:
        adress, _, lgh = rensa(p.get("address")).partition(", Lgh ")
        pris = p.get("priceOption") or {}
        har = {f.get("feature") for f in p.get("propertyFeatures") or []}
        ut.append(annons(
            id=f"{kalla['id']}:{p['_id']}", kalla=kalla["id"], hyresvard=kalla["hyresvard"], typ="bostad",
            adress=adress or None, lgh_nr=lgh or None, ort=rensa(p.get("city")) or None,
            omrade=rensa(p.get("area")) or None, rum=tal(p.get("rooms")), yta=tal(p.get("livingArea")),
            hyra=heltal(pris.get("price")) if pris.get("priceDisplayOption") == "price" else None,
            inflytt=iso_datum((p.get("moveInDate") or {}).get("date")),
            balkong="balcony" in har or None, uteplats="patio" in har or None,
            url=f"{kalla['webbplats']}/sv/property/{quote((p.get('slug') or {}).get('current', ''))}",
        ))
    return ut


def hamta_evedalum(klient, kalla, cache, i_kommunen):
    poster = klient.json(EVEDALUM_API, params={"query": EVEDALUM_FRAGA})["result"]
    return [a for a in tolka_evedalum(poster, kalla) if i_kommunen(a["ort"])]


# ---------- Axcell (en sida med grupper per fastighet, i flera städer) ----------
def tolka_axcell(html_text: str, kalla: dict) -> list[dict]:
    grupper = BeautifulSoup(html_text, "html.parser").select("div.group_skal")
    if not grupper:
        raise RuntimeError("Axcell: hittade inga fastigheter – sidan har nog gjorts om")
    ut = []
    for grupp in grupper:
        stad = grupp.select_one(".city_name")
        for rad in grupp.select(".product_wrapper"):
            namn = rensa(rad.select_one(".prod_name").get_text())        # "Köpmansgatan 7, 1104"
            adress, _, lgh = namn.partition(", ")
            text = rensa(rad.get_text(" "))
            mer = rad.find_next_sibling("div", class_="more_info22")
            m_yta = re.search(r"(\d+(?:[.,]\d+)?)\s*kvm", text)
            m_hyra = re.search(r"Hyra:\s*(\d[\d ]*)\s*kr", text)
            m_till = re.search(r"Tillträde:\s*(\d{4}-\d{2}-\d{2}|\d{1,2} \w+,? \d{4})",
                               rensa(mer.get_text(" ")) if mer else "")
            ut.append(annons(
                id=f"{kalla['id']}:{re.sub(chr(92) + 'W+', '-', namn.lower()).strip('-')}", kalla=kalla["id"],
                hyresvard=kalla["hyresvard"], typ="bostad", adress=adress or None,
                lgh_nr=lgh if lgh.isdigit() else None, ort=rensa(stad.get_text()) if stad else None,
                rum=rum(text), yta=tal(m_yta.group(1)) if m_yta else None,
                hyra=heltal(m_hyra.group(1)) if m_hyra else None,
                inflytt=iso_datum(m_till.group(1) if m_till else None), url=kalla["lista"],
            ))
    return ut


def hamta_axcell(klient, kalla, cache, i_kommunen):
    return [a for a in las_lista(klient, kalla, tolka_axcell) if i_kommunen(a["ort"])]


# ---------- Haglinds (egen sida; bostäderna har ett eget avsnitt, bara centrala Växjö) ----------
def tolka_haglinds(html_text: str, kalla: dict) -> list[dict]:
    avsnitt = BeautifulSoup(html_text, "html.parser").select_one("section#bostad")
    if avsnitt is None:
        raise RuntimeError("Haglinds: hittade inte bostadsavsnittet – sidan har nog gjorts om")
    ut = []
    for kort in avsnitt.select('a[href^="/objekt/"]'):
        falt = {rensa(dt.get_text()).lower(): rensa(dt.find_next_sibling("dd").get_text(" "))
                for dt in kort.select("dt") if dt.find_next_sibling("dd")}
        ut.append(annons(
            id=f"{kalla['id']}:{kort['href'].rstrip('/').rsplit('/', 1)[-1]}", kalla=kalla["id"],
            hyresvard=kalla["hyresvard"], typ="bostad", adress=rensa(kort.select_one("h3").get_text()),
            ort="Växjö", yta=tal(falt.get("yta")), url=urljoin(kalla["lista"], kort["href"]),
        ))
    return ut


def hamta_haglinds(klient, kalla, cache, i_kommunen):
    return [a for a in las_lista(klient, kalla, tolka_haglinds) if i_kommunen(a["ort"])]


# ---------- Bevakning: sidor utan något exempel på hur en annons ser ut ----------
def hamta_bevakning(klient, kalla, cache, i_kommunen):
    """Ger inga annonser. Försvinner texten om att inget är ledigt blir det ett fel, och därmed ett larm."""
    if kalla["tomt_nar"] not in rensa(BeautifulSoup(klient.text(kalla["lista"]), "html.parser").get_text(" ")):
        raise RuntimeError(f"{kalla['namn']} kan ha lagt upp något ledigt – titta på {kalla['lista']} "
                           "och skriv en tolkare")
    return []


# ---------- GBJ Bostad (egen lista; varje annons länkar till samma annons på HomeQ) ----------
def tolka_gbj(html_text: str) -> list[dict]:
    """Listsidan: ett kort per annons. Saknas träffraden är det en annan sida (t.ex. en robotspärr)."""
    if "Din sökning gav" not in html_text:
        raise RuntimeError("GBJ: fick inte annonslistan (spärr eller ny sida) – vi går inte runt spärrar")
    ut = []
    for lank in BeautifulSoup(html_text, "html.parser").select("a.card-wrapper"):
        status, ort, rubrik = (lank.select_one(v) for v in (".card-meta", ".meta-place", "h3"))
        if not (status and ort and rubrik) or "ledig hyresrätt" not in rensa(status.get_text()).lower():
            continue
        adress, _, lgh = rensa(rubrik.get_text()).rsplit(",", 1)[0].partition(" lgh ")
        nar = lank.select_one(".when")
        ut.append({"url": lank["href"], "adress": adress.strip(" ,"), "lgh_nr": lgh or None,
                   "ort": rensa(ort.get_text()), "inflytt": iso_datum(nar.get_text() if nar else None)})
    return ut


def gbj_detalj(html_text: str) -> dict:
    soup = BeautifulSoup(html_text, "html.parser")
    text = rensa(soup.get_text(" "))
    antal_bostader = re.search(r"Antal bostäder:\s*(\d+)", text)
    m_rum = re.search(r"Antal rum:\s*(\d+(?:[.,]5)?)", text)
    m_yta = re.search(r"Boarea:\s*(\d+(?:[.,]\d+)?)\s*kvm", text)
    m_hyra = re.search(r"Hyra(?: från)?:\s*(\d[\d ]*)\s*kr", text)
    homeq = next((m[1] for a in soup.select("a[href]")
                  if (m := re.search(r"homeq\.se/lagenhet/(\d+)", a["href"]))), None)
    en = bool(antal_bostader and antal_bostader[1] == "1")   # annars gäller "från"-uppgifterna flera
    return {"homeq": homeq, "rum": tal(m_rum[1]) if m_rum and en else None,
            "yta": tal(m_yta[1]) if m_yta and en else None,
            "hyra": heltal(m_hyra[1]) if m_hyra and en else None}


def hamta_gbj(klient, kalla, cache, i_kommunen):
    ut = []
    for p in tolka_gbj(klient.text(kalla["lista"])):
        if not i_kommunen(p["ort"]):
            continue
        if p["url"] not in cache:
            cache[p["url"]] = gbj_detalj(klient.text(p["url"]))
        d = cache[p["url"]]
        # Länkar annonsen till HomeQ får den samma objekt-ID som därifrån, och visas då bara en gång.
        oid = f"homeq:{d['homeq']}" if d["homeq"] else f"{kalla['id']}:{p['url'].rstrip('/').rsplit('/', 1)[-1]}"
        ut.append(annons(
            id=oid, kalla=kalla["id"], hyresvard=kalla["hyresvard"], typ="bostad", adress=p["adress"],
            lgh_nr=p["lgh_nr"], ort=p["ort"], inflytt=p["inflytt"], rum=d["rum"], yta=d["yta"],
            hyra=d["hyra"], url=p["url"],
        ))
    return ut


# ---------- Hofs Park (kooperativ hyresrätt för 65+, öppet JSON bakom husbilderna) ----------
HOFSPARK_API = "https://hofspark.se/api/hofspark"
HOFSPARK_LEDIG = 40  # 80 = uthyrd


def _hofspark_former(dukar: list) -> list[dict]:
    """Varje hus ritas från två håll, så samma post finns flera gånger: en per id."""
    return list({f["canvasable"]["id"]: f["canvasable"] for d in dukar for f in d.get("shapes", [])}.values())


def hofspark_hus_med_ledigt(projekt: list) -> list[int]:
    hus = _hofspark_former(projekt)
    if not hus:
        raise RuntimeError("Hofs Park: hittade inga hus – sidan har nog gjorts om")
    return [h["id"] for h in hus if any(v for k, v in h.items() if k.startswith("free_"))]


def tolka_hofspark(husdukar: list, kalla: dict) -> list[dict]:
    ut = []
    for lgh in _hofspark_former(husdukar):
        if lgh.get("status") != HOFSPARK_LEDIG or lgh.get("visibility") != "public":
            continue
        titel = rensa(lgh.get("title"))                     # "E 1705 - tillträde 2027-02-01"
        datum = re.search(r"\d{4}-\d{2}-\d{2}", titel)
        nr = re.match(r"([A-Z])\s*(\d+)", titel)
        ut.append(annons(
            id=f"{kalla['id']}:{lgh['id']}", kalla=kalla["id"], hyresvard=kalla["hyresvard"], typ="senior",
            # Husens gatunummer anges inte på sidan: bara gatan, så kartläget märks som ungefärligt.
            adress="Bergövägen", ort="Växjö", lgh_nr="".join(nr.groups()) if nr else None,
            rum=lgh.get("rooms"), yta=lgh.get("size"), hyra=lgh.get("fee"),
            inflytt=datum.group(0) if datum else None, url=kalla["lista"],
        ))
    return ut


def hamta_hofspark(klient, kalla, cache, i_kommunen):
    hus = hofspark_hus_med_ledigt(klient.json(f"{HOFSPARK_API}/projects/1/canvas"))
    dukar = [d for h in hus for d in klient.json(f"{HOFSPARK_API}/buildings/{h}/canvas")]
    return [a for a in tolka_hofspark(dukar, kalla) if i_kommunen(a["ort"])]
