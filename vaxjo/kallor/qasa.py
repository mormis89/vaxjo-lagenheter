"""Qasa: portalens öppna GraphQL-API.

Annonser från bolag som själva märkt dem som förstahand finns redan via HomeQ (samma bolag
bakom portalerna) och hoppas över. Resten tas med och märks `privat` när uthyraren inte är
registrerad som bolag – där finns både privatpersoner och bolag med privatkonto (t.ex. Beckers).
Uthyrarens namn sparas bara för bolagskonton; aldrig för privatkonton (personuppgifter).
Rum i delade bostäder tas inte med. Qasas koordinater är avrundade, så de används inte:
kartläget slås upp från gatan i stället.
"""
from __future__ import annotations

from ..modell import annons, heltal, iso_datum, rensa, tal

API = "https://api.qasa.se/graphql"
FRAGA = """query($omrade: [ID!], $offset: Int!) {
  homeSearch(searchParams: {areaIdentifier: $omrade}) {
    filterHomesOffset(limit: 500, offset: $offset) {
      totalCount
      nodes {
        id rent firsthand shared roomCount squareMeters studentHome seniorHome
        duration { startAsap startOptimal }
        location { route streetNumber locality }
        landlord { professional companyName }
        traits { type }
      }
    }
  }
}"""


def typ_for(h: dict) -> str:
    if h.get("studentHome"):
        return "student"
    if h.get("seniorHome"):
        return "senior"
    return "bostad"


def tolka(hem: list[dict], kalla: dict) -> list[dict]:
    ut = []
    for h in hem:
        vard = h.get("landlord") or {}
        bolag = bool(vard.get("professional"))
        if h.get("shared") or (bolag and h.get("firsthand")):
            continue
        plats = h.get("location") or {}
        gata = rensa(plats.get("route"))
        nr = rensa(plats.get("streetNumber"))
        start = (h.get("duration") or {}).get("startOptimal")
        har = {t.get("type") for t in h.get("traits") or []}
        ut.append(annons(
            id=f"{kalla['id']}:{h['id']}", kalla=kalla["id"],
            hyresvard=(rensa(vard.get("companyName")) or None) if bolag else None,
            typ=typ_for(h),
            adress=f"{gata} {nr}".strip() or None, ort=rensa(plats.get("locality")) or None,
            rum=tal(h.get("roomCount")), yta=tal(h.get("squareMeters")), hyra=heltal(h.get("rent")),
            inflytt=iso_datum(start),
            url=f"https://qasa.com/se/sv/home/{h['id']}",
            privat=not bolag,
            balkong="balcony" in har or None, uteplats="patio" in har or None,
        ))
    return ut


def hamta(klient, kalla: dict, cache: dict, i_kommunen) -> list[dict]:
    """Qasa har ingen fast ordning: bläddrar man blir vissa annonser dubbla och andra saknas.
    Därför hämtas allt på en sida, och räcker inte det bläddrar vi tills alla är med."""
    hem: dict[str, dict] = {}
    offset, varv = 0, 1
    while True:
        svar = klient.json(API, metod="POST", json={"query": FRAGA, "variables": {
            "omrade": kalla["omrade"], "offset": offset}})
        if svar.get("errors"):
            raise RuntimeError(f"Qasa: {svar['errors'][0].get('message')}")
        res = svar["data"]["homeSearch"]["filterHomesOffset"]
        hem.update((h["id"], h) for h in res["nodes"])
        if len(hem) >= res["totalCount"]:
            return tolka(list(hem.values()), kalla)
        offset += len(res["nodes"])
        if not res["nodes"] or offset >= res["totalCount"]:
            if varv == 4:
                raise RuntimeError(f"Qasa: fick {len(hem)} av {res['totalCount']} annonser")
            offset, varv = 0, varv + 1
