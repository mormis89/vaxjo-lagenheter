"""Steg 2: slå ihop alla källor till data/annonser.json.

Regler:
- Dubbletter slås bara ihop vid samma objekt-ID, eller exakt samma adress och
  lägenhetsnummer hos olika källor. Vi gissar aldrig.
- Undantag för källor med `dubblett_mot` (Hyreshuset mot HomeQ): samma gata och
  nummer, rum och yta, och den andra annonsen har hyra.
- En annons försvinner när dess källa har hämtats utan den, eller när sista
  ansökningsdag har passerat. Fallerar en källa ligger förra resultatet kvar.
"""
from __future__ import annotations

import re
import sys
from datetime import date, timedelta

import yaml

from .hamta import DATA, ROT, las_config, las_json, nu, skriv_json
from .modell import FALT, idag as dagens_datum
from .geokod import nyckel as nyckel_for_plats


def adressnyckel(a: dict) -> tuple[str, str] | None:
    if not a.get("adress") or not a.get("lgh_nr"):
        return None
    adress = re.sub(r"[\s\-.,]", "", a["adress"].casefold())
    return adress, re.sub(r"\D", "", str(a["lgh_nr"])) or str(a["lgh_nr"])


def lagenhetsnyckel(a: dict) -> tuple | None:
    """Gata + nummer (utan portbokstav), rum och yta. För källor som saknar port och lägenhetsnummer."""
    m = re.match(r"\s*(.+?)\s*(\d+)\s*[a-z]?\s*$", (a.get("adress") or "").casefold())
    if not m or a.get("rum") is None or a.get("yta") is None:
        return None
    return m[1], m[2], (a.get("ort") or "").casefold(), a["rum"], a["yta"]


def tillampa_rattelser(annonser: list[dict], rattelser: dict) -> None:
    per_id = (rattelser or {}).get("annonser") or {}
    for a in annonser:
        for falt, varde in (per_id.get(a["id"]) or {}).items():
            if falt in FALT and falt not in ("id", "kalla"):
                a[falt] = varde


def fyll_position(annonser: list[dict], geokod: dict) -> None:
    """Lägger in kartposition från geokodningen där källan inte har någon (se vaxjo/geokod.py)."""
    """'lage' blir 'hus' (källans egen position eller exakt husnummer), 'gata' (bara gatan känd) eller null."""
    for a in annonser:
        if a.get("lat") is not None:
            a["lage"] = "hus"
            continue
        pos = geokod.get(nyckel_for_plats(a.get("adress"), a.get("ort"))) or {}
        if pos.get("lat") is not None:
            a["lat"], a["lon"] = pos["lat"], pos["lon"]
            a["lage"] = pos.get("precision") or "hus"
        else:
            a["lage"] = None


def rakna_utgangna(st: dict, annonser: list[dict], idag: str) -> None:
    """Döljs många annonser som källan fortfarande visar är det oftast vårt datum som är fel (larm.py)."""
    antal = sum(bool(a.get("sista_ansokan")) and a["sista_ansokan"] < idag for a in annonser)
    st["utgangna"] = antal
    st["utgangna_i_rad"] = st.get("utgangna_i_rad", 0) + 1 if antal >= max(3, len(annonser) * 0.15) else 0


MINNE_DAGAR = 60


def minns_forst_sedd(minne: dict, annonser: list[dict], idag: str) -> dict:
    """{id: [först sedd, senast sedd, klockslag om det är känt]}. Gör att en annons som försvinner en stund (källan strular,
    ansökningstiden förlängs) behåller sitt datum och inte märks "Ny" igen."""
    grans = (date.fromisoformat(idag) - timedelta(days=MINNE_DAGAR)).isoformat()
    nytt = {i: v for i, v in minne.items() if v[1] >= grans}
    for a in annonser:
        nytt[a["id"]] = [a["forst_sedd"], idag] + ([a["forst_sedd_tid"]] if a.get("forst_sedd_tid") else [])
    return dict(sorted(nytt.items()))


def sla_ihop(cfg: dict, kalldata: dict[str, list[dict]], forra: dict, idag: str,
             minne: dict | None = None, tid: str | None = None) -> list[dict]:
    """tid = körningens tidpunkt (ISO, UTC). Sparas som `forst_sedd_tid` på annonser som är nya i den här körningen."""
    forra_per_id = {a["id"]: a for a in forra.get("annonser", [])}
    ordning = [k["id"] for k in cfg["kallor"]]
    namn = {k["id"]: k["namn"] for k in cfg["kallor"]}
    mot = {k["id"]: k["dubblett_mot"] for k in cfg["kallor"] if k.get("dubblett_mot")}
    parade: set[str] = set()   # en annons kan bara vara dubblett till en annan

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
            huvud = per_nyckel.get(nyckel) if nyckel else None
            if huvud and huvud["kalla"] == kid:
                huvud = None
            if not huvud and kid in mot and lagenhetsnyckel(a):
                # Den andra annonsen måste ha hyra. Vid minsta tvekan visas båda.
                huvud = next((b for b in ut if b["kalla"] == mot[kid] and b["id"] not in parade
                              and b.get("hyra") is not None and lagenhetsnyckel(b) == lagenhetsnyckel(a)), None)
                if huvud:
                    parade.add(huvud["id"])
            if huvud:
                huvud["kallor"].append(lank)
                huvud["andra_id"].append(a["id"])
                for falt in FALT:  # fyll bara i det som saknas
                    if huvud.get(falt) is None and a.get(falt) is not None:
                        huvud[falt] = a[falt]
                if huvud.get("lage") != "hus" and a.get("lage") == "hus":  # exakt läge går före gatan
                    huvud["lat"], huvud["lon"], huvud["lage"] = a["lat"], a["lon"], "hus"
                elif huvud.get("lage") is None and a.get("lage"):
                    huvud["lage"] = a["lage"]
                continue
            post = dict(a)
            post["kallor"] = [lank]
            post["andra_id"] = []
            tidigare = forra_per_id.get(a["id"])
            if tidigare and tidigare.get("forst_sedd"):
                post["forst_sedd"], post["forst_sedd_tid"] = tidigare["forst_sedd"], tidigare.get("forst_sedd_tid")
            else:
                minns = (minne or {}).get(a["id"]) or [idag, idag, tid]
                post["forst_sedd"], post["forst_sedd_tid"] = minns[0], minns[2] if len(minns) > 2 else None
            post["tatort"] = (a.get("ort") or "").casefold() == cfg["tatort"].casefold()
            if nyckel:
                per_nyckel[nyckel] = post
            ut.append(post)
    ut.sort(key=lambda a: (a["forst_sedd"], a["forst_sedd_tid"] or "", a["id"]), reverse=True)
    return ut


def main() -> int:
    cfg = las_config()
    status = las_json(DATA / "status.json", {})
    rattelser = yaml.safe_load((ROT / "config" / "rattelser.yaml").read_text(encoding="utf-8"))
    geokod = las_json(DATA / "cache" / "geokod.json", {})
    kalldata = {}
    for k in cfg["kallor"]:
        if not k.get("aktiv", True):
            continue
        fil = las_json(DATA / "kallor" / f"{k['id']}.json", None)
        if fil is None:
            continue
        annonser = fil["annonser"]
        tillampa_rattelser(annonser, rattelser)
        fyll_position(annonser, geokod)
        kalldata[k["id"]] = annonser

    forra = las_json(DATA / "annonser.json", {})
    dag, tid = dagens_datum(), nu()
    for kid, lista in kalldata.items():
        rakna_utgangna(status.setdefault(kid, {}), lista, dag)
    skriv_json(DATA / "status.json", status)
    minne = las_json(DATA / "cache" / "forst_sedd.json", {})
    annonser = sla_ihop(cfg, kalldata, forra, dag, minne, tid)
    skriv_json(DATA / "cache" / "forst_sedd.json", minns_forst_sedd(minne, annonser, dag))
    kallor = []
    for k in cfg["kallor"]:
        st = status.get(k["id"], {})
        kallor.append({
            "id": k["id"], "namn": k["namn"], "aktiv": k.get("aktiv", True),
            "senast_lyckad": st.get("senast_lyckad"), "antal": st.get("antal"),
            "fel": bool(st.get("fel")),
        })
    skriv_json(DATA / "annonser.json", {"uppdaterad": tid, "kallor": kallor, "annonser": annonser})
    med_pos = sum(a.get("lat") is not None for a in annonser)
    print(f"{len(annonser)} annonser efter ihopslagning, {med_pos} med kartposition")
    return 0


if __name__ == "__main__":
    sys.exit(main())
