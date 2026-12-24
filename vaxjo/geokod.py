"""Steg 1b: slå upp kartposition för annonser som saknar koordinater. Svaren cachas i data/cache/geokod.json.

Ordning:
1. Växjö kommuns adresspunkter (kommunens öppna kartserver, samma källa som OpenAddresses använder):
   exakt gata + husnummer (+ uppgång). Precision "hus".
2. OpenStreetMap (Nominatim, högst 1 anrop/s): exakt husnummer. Precision "hus".
3. OpenStreetMap: bara gatan, om den heter exakt likadant. Precision "gata" – visas som ungefärligt läge.
Allt utom exakt hus provas igen efter 30 dagar.
"""
from __future__ import annotations

import re
import sys
from datetime import date, timedelta

import yaml

from .hamta import DATA, ROT, las_config, las_json, skriv_json
from .modell import idag as dagens_datum
from .natverk import Klient

NOMINATIM = "https://nominatim.openstreetmap.org/search"
KOMMUN_ADRESSER = "https://gis1.vaxjo.se/arcgis/rest/services/Kartgenerering/Grundkarta/MapServer/100/query"
CACHE_VERSION = 3   # 3 = kommunens adresspunkter provade, även gatunamn som finns på flera orter
FORNYA_EFTER = timedelta(days=30)
MAX_PER_KORNING = 400   # ~7 minuter; resten tas nästa dag
CACHE = DATA / "cache" / "geokod.json"
# Nominatim kräver en User-Agent som identifierar appen (annars HTTP 629). Pekar på det publika repot.
ANVANDARAGENT = "vaxjo-lagenheter/1.0 (privat bruk; https://github.com/mormis89/vaxjo-lagenheter)"


def nyckel(adress: str | None, ort: str | None) -> str | None:
    if not adress or not ort:
        return None
    return f"{' '.join(adress.split()).casefold()}|{' '.join(ort.split()).casefold()}"


def husnummer(adress: str) -> tuple[str, str] | None:
    """'Vikaholmsallen 2 B' → ('2', 'b'). None om adressen saknar husnummer."""
    m = re.search(r"\s(\d+)\s*([a-zA-ZåäöÅÄÖ])?\s*$", " " + adress)
    return (m.group(1), (m.group(2) or "").lower()) if m else None


def godkand(svar: dict, adress: str, omrade: dict) -> bool:
    nr = husnummer(adress)
    hus = re.sub(r"\s", "", (svar.get("address") or {}).get("house_number", "")).lower()
    if not nr or not hus:
        return False
    m = re.match(r"(\d+)([a-zåäö])?", hus)
    if not m or m.group(1) != nr[0]:
        return False
    if nr[1] and m.group(2) and m.group(2) != nr[1]:
        return False  # annan uppgång i OpenStreetMap
    lat, lon = float(svar["lat"]), float(svar["lon"])
    return omrade["min_lat"] <= lat <= omrade["max_lat"] and omrade["min_lng"] <= lon <= omrade["max_lng"]


def gatunamn(adress: str) -> str | None:
    """'Nydalavägen 24 B' -> 'Nydalavägen'. 'Nygatan' (bara gata, som i privata Qasa-annonser) -> 'Nygatan'."""
    m = re.match(r"\s*(\D+?)\s+\d", adress or "")
    if m:
        return m.group(1).strip()
    s = " ".join((adress or "").split())
    return s if re.fullmatch(r"[A-Za-zÅÄÖåäöÉéÜü .'-]{3,}", s) else None


def godkand_gata(svar: dict, gata: str, omrade: dict) -> bool:
    """Gatan måste heta exakt likadant (skiftläge oräknat) och ligga i kommunen."""
    vag = ((svar.get("address") or {}).get("road") or "").casefold()
    if vag != gata.casefold():
        return False
    lat, lon = float(svar["lat"]), float(svar["lon"])
    return omrade["min_lat"] <= lat <= omrade["max_lat"] and omrade["min_lng"] <= lon <= omrade["max_lng"]


def valj_kommunpunkt(traffar: list[dict], adress: str, ort: str) -> dict | None:
    """traffar: [{'bokstav': 'B'|None, 'ort': 'Växjö', 'lat':…, 'lon':…}] för samma gata + nummer.
    Uppgång i annonsen: samma uppgång, annars huset utan bokstav. Ingen uppgång i annonsen: huset utan
    bokstav, annars mitten av husets uppgångar om de ligger nära varandra (< ~100 m)."""
    nr = husnummer(adress)
    if not nr or not traffar:
        return None
    orter = {t["ort"].casefold() for t in traffar if t.get("ort")}
    if len(orter) > 1 or any(t.get("flertydig") for t in traffar):  # samma gatunamn på flera orter: kräv rätt ort
        traffar = [t for t in traffar if (t.get("ort") or "").casefold() == (ort or "").casefold()]
        if not traffar:
            return None
    bokstav = nr[1]
    if bokstav:
        val = [t for t in traffar if (t.get("bokstav") or "").lower() == bokstav] or \
              [t for t in traffar if not t.get("bokstav")]
    else:
        val = [t for t in traffar if not t.get("bokstav")] or traffar
    if not val:
        return None
    lat = sum(t["lat"] for t in val) / len(val)
    lon = sum(t["lon"] for t in val) / len(val)
    if max(abs(t["lat"] - lat) for t in val) > 0.001 or max(abs(t["lon"] - lon) for t in val) > 0.0015:
        return None  # uppgångarna ligger för långt isär för att vara ett hus
    return {"lat": round(lat, 6), "lon": round(lon, 6), "kalla": "Växjö kommun", "precision": "hus"}


def sla_upp_kommun(klient: Klient, adress: str, ort: str) -> dict | None:
    gata, nr = gatunamn(adress), husnummer(adress)
    if not gata or not nr:
        return None
    # Finns gatunamnet på flera håll i kommunen heter det "Movägen | Braås" i registret.
    sql = gata.replace("'", "''")
    where = (f"(UPPER(STREETNAME)=UPPER('{sql}') OR UPPER(STREETNAME) LIKE UPPER('{sql} | %')) "
             f"AND DESIGNATIONNUMBER='{nr[0]}'")
    svar = klient.json(KOMMUN_ADRESSER, params={
        "where": where, "outFields": "STREETNAME,DESIGNATIONNUMBERLETTER,CITY", "outSR": 4326, "f": "json",
    })
    if svar.get("error"):
        raise RuntimeError(f"Kommunens adresstjänst: {svar['error'].get('message')}")
    traffar = [{"bokstav": f["attributes"].get("DESIGNATIONNUMBERLETTER"), "ort": f["attributes"].get("CITY"),
                "flertydig": "|" in (f["attributes"].get("STREETNAME") or ""),
                "lat": f["geometry"]["y"], "lon": f["geometry"]["x"]} for f in svar.get("features", [])]
    return valj_kommunpunkt(traffar, adress, ort)


def sla_upp(klient: Klient, adress: str, ort: str, omrade: dict, kommun: Klient | None = None) -> dict | None:
    """Kommunens adresspunkter, sedan exakt husnummer i OpenStreetMap, sist gatans läge (precision 'gata')."""
    if husnummer(adress) is None:
        kommun = None  # bara gatan är känd: hoppa direkt till gatuläget
    kommunfel = False
    if kommun is not None:
        try:
            pos = sla_upp_kommun(kommun, adress, ort)
            if pos:
                return pos
        except Exception as e:  # noqa: BLE001 – kommunens tjänst nere: fortsätt med OpenStreetMap
            print(f"{adress}, {ort}: kommunen: {e}", file=sys.stderr)
            kommunfel = True
    pos = sla_upp_hus(klient, adress, ort, omrade) if husnummer(adress) else None
    if pos:
        return pos
    gata = gatunamn(adress)
    if not gata:
        return None
    svar = klient.json(NOMINATIM, params={
        "street": gata, "city": ort, "countrycodes": "se", "format": "jsonv2", "addressdetails": 1, "limit": 5,
    })
    for s in svar or []:
        if godkand_gata(s, gata, omrade):
            return {"lat": round(float(s["lat"]), 6), "lon": round(float(s["lon"]), 6),
                    "kalla": "OpenStreetMap", "precision": "gata",
                    **({"v": 0} if kommunfel else {})}   # v 0: fråga kommunen igen nästa körning
    if kommunfel:
        raise RuntimeError("kommunens adresstjänst svarade inte, provar igen nästa körning")
    return None


def sla_upp_hus(klient: Klient, adress: str, ort: str, omrade: dict) -> dict | None:
    svar = klient.json(NOMINATIM, params={
        "street": adress, "city": ort, "countrycodes": "se", "format": "jsonv2",
        "addressdetails": 1, "limit": 3,
    })
    for s in svar or []:
        if godkand(s, adress, omrade):
            return {"lat": round(float(s["lat"]), 6), "lon": round(float(s["lon"]), 6),
                    "kalla": "OpenStreetMap", "precision": "hus"}
    return None


def behover_uppslag(post: dict, idag: date) -> bool:
    """Exakt hus: klart. Gata eller inget: prova igen efter 30 dagar (OpenStreetMap fylls på).
    Poster från före gatuläget (utan 'precision') och utan position provas direkt."""
    if post.get("lat") is not None and post.get("precision", "hus") == "hus":
        return False
    if post.get("v") != CACHE_VERSION:
        return True
    return idag - date.fromisoformat(post["datum"]) >= FORNYA_EFTER


def main() -> int:
    from .sla_ihop import tillampa_rattelser   # sla_ihop importerar den här modulen
    cfg = las_config()
    rattelser = yaml.safe_load((ROT / "config" / "rattelser.yaml").read_text(encoding="utf-8"))
    omrade = next((k["omrade"] for k in cfg["kallor"] if k.get("omrade")), None)
    if not omrade:
        print("Hittar inget kommunområde (omrade) i config/kallor.yaml", file=sys.stderr)
        return 1
    cache = las_json(CACHE, {})
    idag = date.fromisoformat(dagens_datum())
    att_gora: dict[str, tuple[str, str]] = {}
    for k in cfg["kallor"]:
        annonser = las_json(DATA / "kallor" / f"{k['id']}.json", {}).get("annonser", [])
        tillampa_rattelser(annonser, rattelser)   # en rättad adress eller ort ska också få en position
        for a in annonser:
            n = nyckel(a.get("adress"), a.get("ort"))
            if not n or a.get("lat") is not None or n in att_gora:
                continue
            post = cache.get(n)
            if post and not behover_uppslag(post, idag):
                continue
            att_gora[n] = (a["adress"], a["ort"])
    klient = Klient(paus=1.1, forsok=2)
    klient.session.headers["User-Agent"] = ANVANDARAGENT
    kommun = Klient(paus=0.3, forsok=2)
    kommun.session.headers["User-Agent"] = ANVANDARAGENT
    hittade = pa_gata = 0
    for i, (n, (adress, ort)) in enumerate(list(att_gora.items())[:MAX_PER_KORNING]):
        try:
            pos = sla_upp(klient, adress, ort, omrade, kommun)
        except Exception as e:  # noqa: BLE001 – ett fel stoppar inte körningen
            print(f"{adress}, {ort}: {e}", file=sys.stderr)
            continue
        gammal = cache.get(n) or {}
        if pos is None and gammal.get("lat") is not None:
            pos = {k: gammal[k] for k in ("lat", "lon", "kalla", "precision") if k in gammal}  # behåll gatuläget
        cache[n] = {"v": CACHE_VERSION, **(pos or {"lat": None, "lon": None, "precision": None}),
                    "datum": idag.isoformat()}
        hittade += bool(pos and pos.get("precision") == "hus")
        pa_gata += bool(pos and pos.get("precision") == "gata")
        if i % 25 == 24:
            skriv_json(CACHE, cache)
    skriv_json(CACHE, cache)
    kvar = max(0, len(att_gora) - MAX_PER_KORNING)
    print(f"Geokodning: {min(len(att_gora), MAX_PER_KORNING)} uppslag, {hittade} med exakt husnummer, {pa_gata} bara på gatan"
          f"{f', {kvar} kvar till nästa körning' if kvar else ''}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
