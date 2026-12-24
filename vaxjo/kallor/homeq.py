"""HomeQ: portalens öppna sök-API. Samlar många små hyresvärdar."""
from __future__ import annotations

import re

from ..modell import annons, heltal, iso_datum, rensa, tal
from ..natverk import HamtFel

# Bara namn som tydligt är bolag eller organisationer sparas. Privatpersoner som hyr ut
# via HomeQ syns med namn i portalen, men vi lagrar inga personuppgifter.
BOLAGSORD = re.compile(
    r"\b(AB|Aktiebolag|HB|KB|Handelsbolag|Kommanditbolag|Stiftelse(n)?|Kommun|Region|Brf|Ek\.? ?för\.?)\b"
    r"|fastighet|bostad|bostäder|hem\b|hem |förvaltning|housing|propert|invest|bygg|samhällsbyggnad|PM\b",
    re.IGNORECASE,
)


def ar_bolag(namn: str | None) -> bool:
    return bool(namn and BOLAGSORD.search(namn))


SOK = "https://api.homeq.se/api/v3/search"
OBJEKT = "https://api.homeq.se/api/v1/object/{}"
VARDAR = "https://homeq-media-live.s3.eu-north-1.amazonaws.com/landlords-in-area/municipality-landlord-mapping.json"


def vardnamn(karta: dict, kanda: set[str] | frozenset = frozenset()) -> dict[str, str]:
    """Plockar ut {företags-id: namn} ur HomeQ:s kartfil, var den än ligger."""
    namn: dict[str, str] = {}

    def gå(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if isinstance(v, dict) and "name" in v and "tier" in v:
                    namn[str(k)] = v["name"]
                gå(v)
        elif isinstance(o, list):
            for v in o:
                gå(v)

    gå(karta)
    return {k: v for k, v in namn.items() if ar_bolag(v) or v in kanda}


def typ_for(malgrupp) -> str:
    s = str(malgrupp).lower()
    if "student" in s:
        return "student"
    if "senior" in s or "55" in s:
        return "senior"
    if "young" in s or "ungdom" in s or "youth" in s:
        return "ungdom"
    return "bostad"


def tolka(resultat: list[dict], kalla: dict, namn: dict[str, str], kommun: str) -> list[dict]:
    ut = []
    for r in resultat:
        if r.get("type") != "individual" or rensa(r.get("municipality")) != kommun:
            continue
        foretag = str((r.get("references") or {}).get("company", ""))
        plats = r.get("location") or {}
        ut.append(annons(
            id=f"{kalla['id']}:{r['id']}", kalla=kalla["id"],
            hyresvard=namn.get(foretag),
            typ=typ_for(r.get("audience")),
            adress=r.get("title"), ort=rensa(r.get("city")) or None,
            rum=tal(r.get("rooms")), yta=tal(r.get("area")), hyra=heltal(r.get("rent")),
            inflytt=iso_datum(r.get("date_access")),
            url="https://www.homeq.se" + r["uri"] if r.get("uri") else None,
            lat=tal(plats.get("lat")), lon=tal(plats.get("lon")),
        ))
    return ut


PROJEKTADRESS = re.compile(r"^\s*(.+?\d+\s?[A-Za-z]?)\s*,\s*\d{3}\s?\d{2}")


def projektannonser(projekt: dict, svar: dict) -> list[dict]:
    """Lägenheter i ett nyproduktionsprojekt saknar titel och kommun; de ärvs från projektet.
    Adressen tas ur beskrivningen ("Mörners väg 64E, 35237 - LGH 1407"); annars null."""
    ut = []
    for r in svar.get("results", []):
        if r.get("type") != "individual":
            continue
        m = PROJEKTADRESS.match(r.get("description") or "")
        ut.append({**r, "title": m.group(1) if m else None,
                   "municipality": projekt.get("municipality"), "city": projekt.get("city")})
    return ut


def tolka_detalj(svar, kanda: set[str] | frozenset = frozenset()) -> dict:
    """Uppgifter som bara finns på objektet, inte i söklistan. Hyresvärden kan vara en privatperson,
    så namnet sparas bara när det tydligt är ett bolag."""
    o = (svar or {}).get("object_ad") or {}
    vard = rensa(o.get("landlord_company"))
    return {
        "balkong": o.get("has_balcony") is True or None, "uteplats": o.get("has_patio") is True or None,
        "hyresvard": vard if ar_bolag(vard) or vard in kanda else None,
        "adress": rensa(f"{o.get('street') or ''} {o.get('street_number') or ''}") or None,
    }


def hamta(klient, kalla: dict, cache: dict, i_kommunen) -> list[dict]:
    kanda = set(kalla.get("kanda_bolag", []))
    try:
        namn = vardnamn(klient.json(VARDAR), kanda)
    except Exception:  # noqa: BLE001 – namnen är bara ett tillägg; använd förra körningens
        namn = cache.get("vardnamn", {})
    resultat, sida = [], 1
    while True:
        fraga = {"sorting": "publish_date.desc", "geo_bounds": kalla["omrade"], "page": sida, "amount": 100}
        svar = klient.json(SOK, metod="POST", json=fraga)
        resultat += svar.get("results", [])
        if not svar.get("results") or len(resultat) >= svar.get("total_hits", 0) or sida >= 20:
            break
        sida += 1
    unika = {(r.get("type"), r.get("id")): r for r in resultat}
    if len(unika) < svar.get("total_hits", 0):
        klient.varna(f"Fick {len(unika)} av {svar['total_hits']} annonser i området")
    resultat = list(unika.values())
    kommun = kalla.get("kommun", "Växjö")
    for p in [r for r in resultat if r.get("type") == "project"]:
        if rensa(p.get("municipality")) == kommun and p.get("active_ads"):
            resultat += projektannonser(p, klient.json(SOK, metod="POST", json={"project": p["id"], "amount": 100, "page": 1}))
    ut = tolka(resultat, kalla, namn, kommun)
    detaljer = cache.get("objekt", {})
    fel_i_rad = 0
    for a in ut:
        oid = a["id"].split(":", 1)[1]
        if "adress" not in detaljer.get(oid, {}) and fel_i_rad < 3:
            try:
                detaljer[oid] = tolka_detalj(klient.json(OBJEKT.format(oid)), kanda)
                fel_i_rad = 0
            except (HamtFel, ValueError):  # tillägg: annonsen visas ändå, utan uppgiften
                fel_i_rad += 1
        det = detaljer.get(oid, {})
        a.update(balkong=det.get("balkong"), uteplats=det.get("uteplats"))
        a["adress"] = a["adress"] or det.get("adress")
        vard = a["hyresvard"] or det.get("hyresvard")
        a["hyresvard"] = (kalla.get("bolagsnamn") or {}).get(vard, vard)
    sedda = {a["id"].split(":", 1)[1] for a in ut}
    cache["objekt"] = {k: v for k, v in detaljer.items() if k in sedda}
    # Spara bara namnen som faktiskt används i kommunen.
    anvanda = {a["hyresvard"] for a in ut}
    cache["vardnamn"] = {k: v for k, v in namn.items() if v in anvanda}
    return ut
