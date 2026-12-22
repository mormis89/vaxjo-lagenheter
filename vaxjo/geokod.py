"""Steg 1b: slå upp kartposition för annonser som saknar koordinater.

Använder OpenStreetMaps Nominatim (gratis, högst 1 anrop/s, svaren cachas i data/cache/geokod.json).
Bara träffar där OpenStreetMap har exakt samma husnummer och som ligger inom kommunen godtas.
Hittas bara gatan lämnas positionen tom – vi placerar aldrig ut en gissning.
Misslyckade uppslag provas igen efter 30 dagar (OpenStreetMap fylls på hela tiden).
"""
from __future__ import annotations

import re
import sys
from datetime import date, timedelta

from .hamta import DATA, las_config, las_json, skriv_json
from .natverk import Klient

NOMINATIM = "https://nominatim.openstreetmap.org/search"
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


def sla_upp(klient: Klient, adress: str, ort: str, omrade: dict) -> dict | None:
    svar = klient.json(NOMINATIM, params={
        "street": adress, "city": ort, "countrycodes": "se", "format": "jsonv2",
        "addressdetails": 1, "limit": 3,
    })
    for s in svar or []:
        if godkand(s, adress, omrade):
            return {"lat": round(float(s["lat"]), 6), "lon": round(float(s["lon"]), 6), "kalla": "OpenStreetMap"}
    return None


def main() -> int:
    cfg = las_config()
    omrade = next((k["omrade"] for k in cfg["kallor"] if k.get("omrade")), None)
    if not omrade:
        print("Hittar inget kommunområde (omrade) i config/kallor.yaml", file=sys.stderr)
        return 1
    cache = las_json(CACHE, {})
    idag = date.today()
    att_gora: dict[str, tuple[str, str]] = {}
    for k in cfg["kallor"]:
        for a in las_json(DATA / "kallor" / f"{k['id']}.json", {}).get("annonser", []):
            n = nyckel(a.get("adress"), a.get("ort"))
            if not n or a.get("lat") is not None or n in att_gora:
                continue
            post = cache.get(n)
            if post and (post.get("lat") is not None or idag - date.fromisoformat(post["datum"]) < FORNYA_EFTER):
                continue
            att_gora[n] = (a["adress"], a["ort"])
    klient = Klient(paus=1.1, forsok=2)
    klient.session.headers["User-Agent"] = ANVANDARAGENT
    hittade = 0
    for i, (n, (adress, ort)) in enumerate(list(att_gora.items())[:MAX_PER_KORNING]):
        try:
            pos = sla_upp(klient, adress, ort, omrade)
        except Exception as e:  # noqa: BLE001 – ett fel stoppar inte körningen
            print(f"{adress}, {ort}: {e}", file=sys.stderr)
            continue
        cache[n] = {**(pos or {"lat": None, "lon": None}), "datum": idag.isoformat()}
        hittade += pos is not None
        if i % 25 == 24:
            skriv_json(CACHE, cache)
    skriv_json(CACHE, cache)
    kvar = max(0, len(att_gora) - MAX_PER_KORNING)
    print(f"Geokodning: {min(len(att_gora), MAX_PER_KORNING)} uppslag, {hittade} med exakt husnummer"
          f"{f', {kvar} kvar till nästa körning' if kvar else ''}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
