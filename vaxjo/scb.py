"""Hyresvärdar i kommunen ur SCB:s allmänna företagsregister (API).

Villkor vi följer (se CLAUDE.md):
- Nyckeln läses från miljövariabeln SCB_API_NYCKEL (GitHub Secret) och skrivs aldrig ut.
- Högst 5 anrop/s; vi pausar 0,3 s mellan anrop. API:t är nere 04:00–04:30.
- Inga personuppgifter: vi använder bara "urval"-anropen (utan telefon/e-post),
  tar bara med tillåtna juridiska former (bolag, föreningar, stiftelser, kommuner),
  tar bort allt som ser ut som ett personnummer,
  och sparar bara bolagsnamn, organisationsnummer, juridisk form och besöksadress.
- Reklamspärr sparas och visas. Källa anges: "SCB, egen bearbetning".

Kör: SCB_API_NYCKEL=... python -m vaxjo.scb
"""
from __future__ import annotations

import os
import re
import sys
from collections import Counter

import yaml

from .hamta import DATA, ROT, las_json, nu, skriv_json
from .natverk import Klient

BAS = "https://apiafr.scb.se/v1"
KALLA = "SCB (Statistiska centralbyrån), allmänna företagsregistret, egen bearbetning"


def bara_siffror(s) -> str:
    return re.sub(r"\D", "", str(s or ""))


def ar_personnummer(nr) -> bool:
    """Organisationsnummer har 20 eller mer i siffra 3–4; personnummer har en månad (01–12)."""
    s = bara_siffror(nr)[-10:]
    return len(s) == 10 and int(s[2:4]) < 20


def kod_utan_punkt(kod) -> str:
    return str(kod or "").replace(".", "").strip()


def klartexter(tabell: list[dict]) -> dict[str, str]:
    return {str(r.get("kod")): r.get("klartext") or "" for r in tabell}


def valj_arbetsstallen(ae: list[dict], naringsgrenar: set[str], aktiva: set[str] | None) -> list[dict]:
    ut = []
    for a in ae:
        gren = kod_utan_punkt((a.get("primarNaringsgren") or {}).get("naringsgren"))
        if gren not in naringsgrenar:
            continue
        if aktiva is not None and str(a.get("aeStat")) not in aktiva:
            continue
        if ar_personnummer(a.get("peOrgNr")):
            continue
        ut.append(a)
    return ut


def bygg_vardar(ae: list[dict], je_per_nr: dict[str, dict], jurformer: dict[str, str],
                reklam: dict[str, str], uteslut_jurform: set[str], handrattat: dict,
                anstallda: dict[str, str] | None = None) -> list[dict]:
    vardar: dict[str, dict] = {}
    for a in ae:
        je = je_per_nr.get(a["peOrgNr"])
        if not je:
            continue
        orgnr = bara_siffror(je.get("orgNr") or je.get("peOrgNr"))[-10:]
        if ar_personnummer(orgnr) or str(je.get("jurform")) in uteslut_jurform:
            continue
        v = vardar.setdefault(orgnr, {
            "orgnr": f"{orgnr[:6]}-{orgnr[6:]}",
            "namn": (je.get("namn") or "").strip() or None,
            "juridisk_form": jurformer.get(str(je.get("jurform"))) or None,
            "adresser": [],
            "benamningar": [],
            # Storleksklass för antal anställda (t.ex. "0 anställda"). Säger hur sannolikt det är
            # att bolaget sköter uthyrningen själv; enfastighetsbolag har ofta 0 och en förvaltare.
            "anstallda": (anstallda or {}).get(str(je.get("anstKl"))) or None,
            "reklamsparr": None,
        })
        ben = " ".join((a.get("ben") or "").split())
        if ben and ben.casefold() != (v["namn"] or "").casefold() and ben not in v["benamningar"]:
            v["benamningar"].append(ben)
        bel = a.get("belagenhetsadress") or {}
        adress = ", ".join(x for x in (bel.get("bGatuAdress"), bel.get("bPostOrt")) if x)
        if adress and adress not in v["adresser"]:
            v["adresser"].append(adress)
        # Reklamspärr: på bolaget eller något av arbetsställena räcker. Kodtabellen har även
        # ett värde för "Tar emot reklam", så bara koder vars klartext inte säger det räknas.
        for typ in (je.get("reklamSparrTyp"), a.get("reklamSparrTyp")):
            text = reklam.get(str(typ))
            if text and "tar emot" not in text.lower():
                v["reklamsparr"] = text
    for v in vardar.values():
        v["adresser"].sort()
        tillampa_handrattning(v, handrattat)
    return sorted(vardar.values(), key=lambda v: (v["namn"] or "").casefold())


def tillampa_handrattning(v: dict, handrattat: dict | None) -> dict:
    """Lägger in webbplats, annonskälla och anteckning från config/vardar.yaml."""
    extra = (handrattat or {}).get(v["orgnr"]) or {}
    v["webbplats"] = extra.get("webbplats")
    v["annonskalla"] = extra.get("annonskalla")
    v["anteckning"] = extra.get("anteckning")
    v["granskad"] = v["orgnr"] in (handrattat or {})
    return v


class Scb:
    def __init__(self, nyckel: str):
        self.klient = Klient(paus=0.3, forsok=4, timeout=60)
        self.huvud = {"X-API-Key": nyckel, "Accept": "application/json"}

    def get(self, sokvag: str, **param):
        return self.klient.json(f"{BAS}{sokvag}", headers=self.huvud, params=param or None)

    def alla(self, sokvag: str, falt: str) -> list[dict]:
        rader, markor = [], None
        while True:
            svar = self.get(sokvag, limit=5000, **({"cursorId": markor} if markor else {}))
            rader += svar.get(falt) or []
            sid = svar.get("pagination") or {}
            if not sid.get("hasMore"):
                return rader
            markor = sid["nextCursorId"]


def main() -> int:
    nyckel = os.environ.get("SCB_API_NYCKEL", "").strip()
    if not nyckel:
        print("SCB_API_NYCKEL saknas. Lägg den som GitHub Secret (se README).", file=sys.stderr)
        return 1
    cfg = yaml.safe_load((ROT / "config" / "scb.yaml").read_text(encoding="utf-8"))
    handrattat = yaml.safe_load((ROT / "config" / "vardar.yaml").read_text(encoding="utf-8")) or {}
    scb = Scb(nyckel)

    grenar_tabell = klartexter(scb.get("/kodtabeller/naringsgrenkoder"))
    grenar = {kod_utan_punkt(k) for k in cfg["naringsgrenar"]}
    kanda = {kod_utan_punkt(k): t for k, t in grenar_tabell.items()}
    saknas = grenar - set(kanda)
    if saknas:
        forslag = [f"{k}: {t}" for k, t in grenar_tabell.items() if "bostäder" in t.lower()]
        print(f"Näringsgrenskoder saknas i SCB:s kodtabell: {sorted(saknas)}. "
              f"Koder med 'bostäder': {forslag}", file=sys.stderr)
        return 1
    for k in sorted(grenar):
        print(f"Näringsgren {k}: {kanda[k]}")

    jurformer = klartexter(scb.get("/kodtabeller/jurformkoder"))
    tillatna = {k for k, t in jurformer.items() if any(o in t.lower() for o in cfg["tillat_juridisk_form"])}
    uteslut = set(jurformer) - tillatna
    print(f"Tillåtna juridiska former: {sorted(jurformer[k] for k in tillatna)}")
    reklam = klartexter(scb.get("/kodtabeller/reklamsparrtypkoder"))
    aestat = klartexter(scb.get("/kodtabeller/aestatkoder"))
    anstallda = klartexter(scb.get("/kodtabeller/anstklkoder"))
    aktiva = {k for k, t in aestat.items() if t.strip().casefold() == cfg["aktiv_status"].casefold()}
    if not aktiva:
        print(f"Hittade ingen arbetsställestatus {cfg['aktiv_status']!r}: {aestat}", file=sys.stderr)
        return 1

    ae = scb.alla(f"/arbetsstallen/kommun/{cfg['kommunkod']}", "arbetsstallen")
    print(f"{len(ae)} arbetsställen i kommunen")
    ae = valj_arbetsstallen(ae, grenar, aktiva)
    print(f"{len(ae)} med rätt näringsgren och aktiv status")

    je_per_nr = {}
    for nr in sorted({a["peOrgNr"] for a in ae}):
        je_per_nr[nr] = scb.get(f"/juridiskaenheter/{nr}")
    vardar = bygg_vardar(ae, je_per_nr, jurformer, reklam, uteslut, handrattat, anstallda)
    print(f"Anställda: {dict(Counter(v['anstallda'] for v in vardar))}")
    bortvalda = Counter(jurformer.get(str(j.get("jurform")), "okänd") for j in je_per_nr.values()
                        if str(j.get("jurform")) in uteslut)
    print(f"Bortvalda juridiska former (antal enheter): {dict(bortvalda)}")

    forra = {v["orgnr"] for v in las_json(DATA / "vardar.json", {}).get("vardar", [])}
    nya = [v for v in vardar if v["orgnr"] not in forra and not v["granskad"]]
    skriv_json(DATA / "vardar.json", {"uppdaterad": nu(), "kalla": KALLA, "vardar": vardar})
    (DATA / "nya_vardar.md").write_text(
        "".join(f"- {v['namn']} ({v['orgnr']}, {v['anstallda'] or 'anställda okänt'})"
                f"{' – ' + ', '.join(v['benamningar']) if v['benamningar'] else ''} – {'; '.join(v['adresser'])}\n"
                for v in nya), encoding="utf-8")
    print(f"{len(vardar)} hyresvärdar ({len(nya)} nya, ej granskade). {scb.klient.anrop} anrop.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
