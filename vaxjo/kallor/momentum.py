"""Momentum (Vidingehem, K2A): öppet JSON-API bakom "Mina sidor".

API-nyckeln är publik och står i sajtens egen app-settings.json, så den hämtas
vid varje körning i stället för att lagras här.
"""
from __future__ import annotations

from ..modell import annons, delad, detalj_inaktuell, heltal, idag, iso_datum, ort_och_omrade, rum, stor_bokstav, tal
from ..natverk import HamtFel


def tolka_lista(objekt: dict, typkod: str) -> list[dict]:
    """Läser listsvaret. Ger delposter som kompletteras med detaljer."""
    ut = []
    for o in objekt.get("items", []):
        plats = (o.get("location") or {}).get("areaPath") or []
        ort, omrade = ort_och_omrade(plats[-1]["displayName"]) if plats else (None, None)
        storlek = o.get("size") or {}
        ut.append({
            "objekt_id": o["id"],
            "typkod": typkod,
            "adress": o.get("displayName"),
            "ort": ort,
            "omrade": omrade,
            "hyra": heltal((o.get("pricing") or {}).get("price")),
            "yta": tal(storlek.get("area")),
            "rum": rum(storlek.get("roomsDisplayName") or storlek.get("shortRoomsDisplayName")),
            "delad": delad(storlek.get("roomsDisplayName")),
            "inflytt": iso_datum((o.get("availability") or {}).get("availableFrom")),
        })
    return ut


def tolka_detalj(d: dict) -> dict:
    """Uppgifter som bara finns på detaljnivå. Cachas, se detalj_inaktuell."""
    plats = d.get("location") or {}
    adr = plats.get("address") or {}
    har = {(x.get("displayName") or "").casefold() for x in d.get("included") or []}
    return {
        "balkong": bool(har & {"balkong", "inglasad balkong/uterum"}) or None,
        "uteplats": "uteplats" in har or None,
        "adress": adr.get("address"),
        "ort": stor_bokstav(adr.get("city")),
        "lgh_nr": plats.get("officialApartmentNumber"),
        "sista_ansokan": iso_datum((d.get("application") or {}).get("openTo")),
    }


def okanda_typer(klient, kalla: dict) -> dict[str, int]:
    """Annonstyper hos värden som varken hämtas (`typer`) eller medvetet hoppas över (`andra_typer`)."""
    minasidor = kalla["minasidor"].rstrip("/")
    inst = klient.json(f"{minasidor}/assets/app-settings.json")
    svar = klient.json(f"{inst['apiBaseUrl'].rstrip('/')}/v2/market/objects?limit=5000",
                       headers={"x-api-key": inst["xApiKey"]})
    kanda = set(kalla["typer"]) | set(kalla.get("andra_typer", []))
    ut: dict[str, int] = {}
    for o in svar.get("items", []):
        if o.get("type") not in kanda:
            namn = f"{o.get('type')} ({o.get('queueTypeDisplayName') or o.get('rentalObjectType') or 'okänt namn'})"
            ut[namn] = ut.get(namn, 0) + 1
    return ut


def hamta(klient, kalla: dict, cache: dict, i_kommunen) -> list[dict]:
    minasidor = kalla["minasidor"].rstrip("/")
    inst = klient.json(f"{minasidor}/assets/app-settings.json")
    api = inst["apiBaseUrl"].rstrip("/") + "/v2/market/objects"
    huvud = {"x-api-key": inst["xApiKey"]}

    poster = []
    for typkod, typ in kalla["typer"].items():
        svar = klient.json(f"{api}?type={typkod}&limit=1000", headers=huvud)
        if svar.get("count", 0) > len(svar.get("items", [])):
            raise RuntimeError(f"{typkod}: fick {len(svar['items'])} av {svar['count']} objekt")
        for p in tolka_lista(svar, typkod):
            p["typ"] = typ
            poster.append(p)

    ut, dag = [], idag()
    for p in poster:
        oid = p["objekt_id"]
        if p["ort"] and not i_kommunen(p["ort"]):
            continue  # Listan visar redan att objektet ligger utanför kommunen.
        if oid in cache and cache[oid].get("ort") and not i_kommunen(cache[oid]["ort"]):
            continue  # Känt sedan tidigare. K2A:s lista saknar ort och omfattar hela landet.
        if detalj_inaktuell(cache.get(oid), dag):
            try:
                cache[oid] = {**tolka_detalj(klient.json(f"{api}/{oid}", headers=huvud)), "hamtad": dag}
            except HamtFel as fel:
                if fel.borttagen:
                    continue  # togs bort medan vi hämtade
                raise
        det = cache[oid]
        if not i_kommunen(det["ort"] or p["ort"]):
            continue
        ut.append(annons(
            id=f"{kalla['id']}:{oid}",
            kalla=kalla["id"],
            hyresvard=kalla["hyresvard"],
            typ=p["typ"],
            adress=det["adress"] or p["adress"],
            omrade=p["omrade"],
            ort=det["ort"] or p["ort"],
            lgh_nr=det["lgh_nr"],
            rum=p["rum"],
            delad=p["delad"],
            yta=p["yta"],
            hyra=p["hyra"],
            inflytt=p["inflytt"],
            sista_ansokan=det["sista_ansokan"],
            balkong=det["balkong"], uteplats=det["uteplats"],
            url=f"{minasidor}/market/{p['typkod']}/{oid}",
        ))
    return ut
