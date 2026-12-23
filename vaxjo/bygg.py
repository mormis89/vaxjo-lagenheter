"""Steg 3: bygg den statiska sajten i _site/ (sajtfiler + genererade datafiler)."""
from __future__ import annotations

import json
import re
import shutil
import sys

import yaml

from .hamta import DATA, ROT, las_config, las_json
from .scb import tillampa_handrattning

BOLAGSORD = re.compile(r"\b(ab|aktiebolag|aktiebolaget|\(publ\)|publ)\b", re.IGNORECASE)


def namnnyckel(namn: str) -> str:
    """'JOT Fastigheter AB' och 'JOT Fastigheter' ska räknas som samma värd."""
    return " ".join(BOLAGSORD.sub(" ", namn or "").casefold().split())


def nabara_vardar(cfg: dict, annonser: list[dict], scb: dict, handrattat: dict) -> list[dict]:
    """Hyresvärdar man kan nå: de som har annonser hos oss och granskade SCB-bolag med webbplats.

    Organisationsnummer och adresser publiceras inte. Uppgifter från SCB märks med källan.
    """
    kallor = {k["id"]: k for k in cfg["kallor"]}
    ut: dict[str, dict] = {}

    def post(namn: str) -> dict:
        return ut.setdefault(namnnyckel(namn), {
            "namn": namn, "webbplats": None, "annonser": 0, "kallor": [], "anteckning": None,
            "reklamsparr": None, "fran_scb": False,
        })

    for a in annonser:
        if not a.get("hyresvard"):
            continue
        v = post(a["hyresvard"])
        v["annonser"] += 1
        k = kallor.get(a["kalla"], {})
        if k.get("namn") and k["namn"] not in v["kallor"]:
            v["kallor"].append(k["namn"])
        if not v["webbplats"] and k.get("hyresvard") == a["hyresvard"]:
            v["webbplats"] = k.get("webbplats")

    # Kända bolag på portaler (t.ex. HomeQ) har webbplats i källregeln.
    for k in cfg["kallor"]:
        kanda = k.get("kanda_bolag")
        if isinstance(kanda, dict):
            for namn, webb in kanda.items():
                if namnnyckel(namn) in ut:
                    ut[namnnyckel(namn)]["webbplats"] = ut[namnnyckel(namn)]["webbplats"] or webb

    # Källor med egen hyresvärd syns även när de inte har något ledigt just nu.
    for k in cfg["kallor"]:
        if k.get("aktiv", True) and k.get("hyresvard"):
            v = post(k["hyresvard"])
            v["webbplats"] = v["webbplats"] or k.get("webbplats")
            if k["namn"] not in v["kallor"]:
                v["kallor"].append(k["namn"])

    # Värdar som inte finns i SCB-listan läggs in för hand (nyckel "egen:…" med namn).
    egna = [{"orgnr": nyckel, "namn": v["namn"]} for nyckel, v in handrattat.items() if nyckel.startswith("egen:")]

    for s in scb.get("vardar", []) + egna:
        s = tillampa_handrattning(dict(s), handrattat)
        k = kallor.get(s.get("annonskalla") or "", {})
        # Bolag kopplat till en källa med egen värd (Vidingehem AB → Vidingehem) slås ihop med den.
        namn = k.get("hyresvard") or s["namn"]
        nyckel = namnnyckel(namn)
        if nyckel not in ut and not s.get("webbplats"):
            continue  # inte nåbar: ingen webbplats och inga annonser
        v = post(namn)
        v["fran_scb"] = v["fran_scb"] or not s["orgnr"].startswith("egen:")
        v["webbplats"] = v["webbplats"] or s.get("webbplats")
        v["anteckning"] = v["anteckning"] or s.get("anteckning")
        v["reklamsparr"] = v["reklamsparr"] or s.get("reklamsparr")
    return sorted(ut.values(), key=lambda v: (-v["annonser"], v["namn"].casefold()))


def main() -> int:
    ut = ROT / "_site"
    if ut.exists():
        shutil.rmtree(ut)
    shutil.copytree(ROT / "site", ut)
    (ut / "data").mkdir(exist_ok=True)
    tom = {"uppdaterad": None, "kallor": [], "annonser": []}
    annonser = las_json(DATA / "annonser.json", tom)
    (ut / "data" / "annonser.json").write_text(json.dumps(annonser, ensure_ascii=False), encoding="utf-8")

    scb = las_json(DATA / "vardar.json", {"uppdaterad": None, "kalla": None, "vardar": []})
    handrattat = yaml.safe_load((ROT / "config" / "vardar.yaml").read_text(encoding="utf-8")) or {}
    vardar = {
        "uppdaterad": scb.get("uppdaterad"),
        "kalla": scb.get("kalla"),
        "vardar": nabara_vardar(las_config(), annonser.get("annonser", []), scb, handrattat),
    }
    (ut / "data" / "vardar.json").write_text(json.dumps(vardar, ensure_ascii=False), encoding="utf-8")
    print(f"Byggde {ut} ({len(annonser.get('annonser', []))} annonser, {len(vardar['vardar'])} nåbara hyresvärdar)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
