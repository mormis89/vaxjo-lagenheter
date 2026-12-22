"""Steg 2: slå ihop alla källor till data/annonser.json.

Regler:
- Dubbletter slås bara ihop vid samma objekt-ID, eller exakt samma adress och
  lägenhetsnummer hos olika källor. Vi gissar aldrig.
- En annons försvinner när dess källa har hämtats utan den, eller när sista
  ansökningsdag har passerat. Fallerar en källa ligger förra resultatet kvar.
"""
from __future__ import annotations

import re
import sys
from datetime import date

import yaml

from .hamta import DATA, ROT, las_config, las_json, nu, skriv_json
from .modell import FALT


def adressnyckel(a: dict) -> tuple[str, str] | None:
    if not a.get("adress") or not a.get("lgh_nr"):
        return None
    adress = re.sub(r"[\s\-.,]", "", a["adress"].casefold())
    return adress, re.sub(r"\D", "", str(a["lgh_nr"])) or str(a["lgh_nr"])


def tillampa_rattelser(annonser: list[dict], rattelser: dict) -> None:
    per_id = (rattelser or {}).get("annonser") or {}
    for a in annonser:
        for falt, varde in (per_id.get(a["id"]) or {}).items():
            if falt in FALT and falt not in ("id", "kalla"):
                a[falt] = varde


def sla_ihop(cfg: dict, kalldata: dict[str, list[dict]], forra: dict, idag: str) -> list[dict]:
    forra_per_id = {a["id"]: a for a in forra.get("annonser", [])}
    ordning = [k["id"] for k in cfg["kallor"]]
    namn = {k["id"]: k["namn"] for k in cfg["kallor"]}

    ut: list[dict] = []
    per_nyckel: dict[tuple, dict] = {}
    sedda_id: set[str] = set()
    for kid in ordning:
        for a in kalldata.get(kid, []):
            if a["id"] in sedda_id:
                continue
            sedda_id.add(a["id"])
            if a.get("sista_ansokan") and a["sista_ansokan"] < idag:
                continue
            lank = {"kalla": kid, "namn": namn[kid], "url": a.get("url")}
            nyckel = adressnyckel(a)
            if nyckel and nyckel in per_nyckel and per_nyckel[nyckel]["kalla"] != kid:
                huvud = per_nyckel[nyckel]
                huvud["kallor"].append(lank)
                huvud["andra_id"].append(a["id"])
                for falt in FALT:  # fyll bara i det som saknas
                    if huvud.get(falt) is None and a.get(falt) is not None:
                        huvud[falt] = a[falt]
                continue
            post = dict(a)
            post["kallor"] = [lank]
            post["andra_id"] = []
            tidigare = forra_per_id.get(a["id"])
            post["forst_sedd"] = (tidigare or {}).get("forst_sedd") or idag
            post["tatort"] = (a.get("ort") or "").casefold() == cfg["tatort"].casefold()
            if nyckel:
                per_nyckel[nyckel] = post
            ut.append(post)
    ut.sort(key=lambda a: (a["forst_sedd"], a["id"]), reverse=True)
    return ut


def main() -> int:
    cfg = las_config()
    status = las_json(DATA / "status.json", {})
    rattelser = yaml.safe_load((ROT / "config" / "rattelser.yaml").read_text(encoding="utf-8"))
    kalldata = {}
    for k in cfg["kallor"]:
        if not k.get("aktiv", True):
            continue
        fil = las_json(DATA / "kallor" / f"{k['id']}.json", None)
        if fil is None:
            continue
        annonser = fil["annonser"]
        tillampa_rattelser(annonser, rattelser)
        kalldata[k["id"]] = annonser

    forra = las_json(DATA / "annonser.json", {})
    annonser = sla_ihop(cfg, kalldata, forra, date.today().isoformat())
    kallor = []
    for k in cfg["kallor"]:
        st = status.get(k["id"], {})
        kallor.append({
            "id": k["id"], "namn": k["namn"], "aktiv": k.get("aktiv", True),
            "senast_lyckad": st.get("senast_lyckad"), "antal": st.get("antal"),
            "fel": bool(st.get("fel")),
        })
    skriv_json(DATA / "annonser.json", {"uppdaterad": nu(), "kallor": kallor, "annonser": annonser})
    print(f"{len(annonser)} annonser efter ihopslagning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
