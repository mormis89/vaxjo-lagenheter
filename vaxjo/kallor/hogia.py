"""Hogia Bostadsportal (Stubor, ThuleHus): det öppna API:et bakom värdens "lediga bostäder".

Alla värdar delar API; vilken värd det gäller avgörs av sidans Origin. Svaren saknar ort:
antingen har värden bara bostäder i en ort (`ort` i källregeln) eller så står orten som
söktagg på annonsen (`ort_i_taggar`, t.ex. ThuleHus som finns i flera städer).
"""
from __future__ import annotations

from ..modell import annons, heltal, rensa, tal

API = "https://applicant-app-api-fwema7gph3h0g7g0.swedencentral-01.azurewebsites.net/homeinfo"


def _svenska(texter: list[dict] | None) -> str:
    """Ur [{"languageCode": "sv", "text": ...}, {"languageCode": "en", ...}]."""
    texter = texter or []
    for t in texter:
        if t.get("languageCode") == "sv":
            return rensa(t.get("text"))
    return rensa(texter[0].get("text")) if texter else ""


def tolka_detalj(d: dict) -> dict:
    har = {_svenska(f).casefold() for f in d.get("featureTranslations") or []}
    return {"balkong": "balkong" in har or None, "uteplats": "uteplats" in har or None}


def tolka(poster: list[dict], kalla: dict, i_kommunen) -> list[dict]:
    ut = []
    for p in poster:
        ort = kalla.get("ort")
        if kalla.get("ort_i_taggar"):
            ort = next((t for t in p.get("searchTags") or [] if i_kommunen(t)), None)
        if not i_kommunen(ort):
            continue
        adress, _, lgh = rensa(p.get("header")).partition(" lgh ")
        etikett = " ".join(_svenska([t]) for t in (p.get("requirementsProfile") or {}).get("tag") or []).casefold()
        ledig = p.get("vacantFrom") or {}
        ut.append(annons(
            id=f"{kalla['id']}:{p['id']}", kalla=kalla["id"], hyresvard=kalla["hyresvard"],
            typ="student" if "student" in etikett else "bostad",
            adress=adress or None, ort=ort, lgh_nr=lgh or None,
            rum=tal(p.get("numberOfRooms")), yta=tal(p.get("squareMeters")),
            hyra=heltal((p.get("monthlyRent") or {}).get("amount")),
            inflytt=f"{ledig['year']:04d}-{ledig['month']:02d}-{ledig['day']:02d}" if ledig.get("year") else None,
            url=f"{kalla['bas'].rstrip('/')}/bostad/p/{p['id']}",
        ))
    return ut


def hamta(klient, kalla: dict, cache: dict, i_kommunen) -> list[dict]:
    bas = kalla["bas"].rstrip("/")
    huvud = {"Origin": bas, "Referer": bas + "/", "Accept-Language": "sv-SV"}
    poster, sida = [], 1
    while True:
        data = klient.json(f"{API}/filter", metod="POST", headers=huvud,
                           json={"filter": {}, "pageSize": 100, "pageNumber": sida})["data"]
        poster += data["items"]
        if not data["items"] or len(poster) >= data["totalResults"] or sida >= 20:
            break
        sida += 1
    if len({p["id"] for p in poster}) < data["totalResults"]:
        klient.varna(f"Fick {len(poster)} av {data['totalResults']} annonser")
    ut = tolka(poster, kalla, i_kommunen)
    for a in ut:
        pid = a["id"].split(":", 1)[1]
        if a["id"] not in cache:
            cache[a["id"]] = tolka_detalj(klient.json(f"{API}/{pid}", headers=huvud)["data"])
        a.update(cache[a["id"]])
    return ut
