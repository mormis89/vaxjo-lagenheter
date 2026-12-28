"""Mejlbevakningen: mejlar ägaren nya lägenheter som matchar de sparade filtren, via Resend.

Körs i hämtningen efter ihopslagningen. Inställningar (GitHub Secrets, aldrig i repot):
RESEND_API_KEY, MAIL_TILL och BEVAKNING_FILTER (kopieras från sajten, öppnad med ?bevaka).
Saknas någon skickas inget. Skriver en felrapport till stdout om utskicket misslyckas; den blir en
publik GitHub-issue, så den får aldrig innehålla adresser, filter eller Resends svarstext.

`--test` skickar de tre nyaste träffarna utan att röra läget i data/cache/bevakning.json.
"""
from __future__ import annotations

import json
import math
import os
import re
import sys
from datetime import datetime
from html import escape

import requests

from .hamta import DATA, las_json, skriv_json

SAJT = "https://mormis89.github.io/vaxjo-lagenheter/"
AVSANDARE = "Lediga lägenheter <onboarding@resend.dev>"   # Resends testadress: når bara kontots egen adress
MAX_I_MEJL = 40   # Gmail klipper stora mejl
CENTRUM = (56.87895, 14.8046)   # samma som i site/app.js


def avstand(a: dict) -> float:
    rad = math.pi / 180
    x = (a["lon"] - CENTRUM[1]) * rad * math.cos(CENTRUM[0] * rad)
    y = (a["lat"] - CENTRUM[0]) * rad
    return math.hypot(x, y) * 6371


def matchar(a: dict, sok: str) -> bool:
    def ihop(s: str) -> str:
        s = re.sub(r"([0-9]) +(?=[a-zåäö]( |$))", r"\1", s.lower())
        return re.sub(r"\s+", " ", s).strip()

    delar = [a.get("adress"), a.get("omrade"), a.get("ort"), a.get("hyresvard"),
             "Privat uthyrare" if a.get("privat") else "", "Delad lägenhet" if a.get("delad") else "",
             *[k["namn"] for k in a["kallor"]]]
    text = ihop(" · ".join(d for d in delar if d))
    return all(ord_ in text for ord_ in ihop(sok).split(" "))


def passar(a: dict, f: dict) -> bool:
    """Samma regler som `passar` i site/app.js (tests/test_bevakning.py jämför dem)."""
    if f.get("utemiljo") and not (a.get("balkong") or a.get("uteplats")):
        return False
    if f.get("var") == "tatort" and not a.get("tatort"):
        return False
    if f.get("var") == "ovriga" and a.get("tatort"):
        return False
    if f.get("typ") and a.get("typ") != f["typ"]:
        return False
    rum = a.get("rum")
    if f.get("rum_min") and (rum is None or rum < float(f["rum_min"])):
        return False
    if f.get("rum_max") and (rum is None or rum > float(f["rum_max"])):
        return False
    if f.get("avstand") and (a.get("lat") is None or avstand(a) > f["avstand"]):
        return False
    if f.get("hyra") and (a.get("hyra") is None or a["hyra"] > f["hyra"]):
        return False
    yta = a.get("yta")
    if f.get("yta_min") and (yta is None or yta < f["yta_min"]):
        return False
    if f.get("yta_max") and (yta is None or yta > f["yta_max"]):
        return False
    return matchar(a, f.get("sok") or "")


def nya_traffar(data: dict, filtret: dict, senast: str | None) -> list[dict]:
    """Först sedda efter förra utskicket. Första gången: bara den här hämtningens."""
    tid = datetime.fromisoformat
    grans = tid(senast or data["uppdaterad"])
    return [a for a in data["annonser"]
            if a.get("forst_sedd_tid")
            and (tid(a["forst_sedd_tid"]) > grans or (not senast and tid(a["forst_sedd_tid"]) == grans))
            and passar(a, filtret)]


def rader(a: dict) -> tuple[str, str, str]:
    def eller(v, enhet: str) -> str:
        return "saknas" if v is None else f"{v:g}".replace(".", ",") + enhet

    adress = ", ".join(d for d in (a.get("adress") or "Adress saknas", a.get("omrade")) if d)
    vard = "Privat uthyrare" if a.get("privat") else a.get("hyresvard") or "hyresvärd saknas"
    info = " · ".join([eller(a.get("rum"), " rum"), eller(a.get("yta"), " m²"), "hyra " + eller(a.get("hyra"), " kr"), vard]
                      + (["Delad lägenhet"] if a.get("delad") else []))
    url = a.get("url") or a["kallor"][0].get("url") or SAJT
    return adress, info, url if url.startswith(("https://", "http://")) else SAJT


def brev(nya: list[dict]) -> dict:
    visade = [rader(a) for a in nya[:MAX_I_MEJL]]
    fler = f"… och {len(nya) - MAX_I_MEJL} till." if len(nya) > MAX_I_MEJL else ""
    text = "\n\n".join("\n".join(r) for r in visade)
    html = "".join(
        f'<p style="margin:0 0 18px"><a href="{escape(url)}" style="color:#2e5a4c;font-weight:bold">{escape(adress)}</a>'
        f"<br>{escape(info)}</p>" for adress, info, url in visade)
    return {
        "subject": "1 ny lägenhet i Växjö" if len(nya) == 1 else f"{len(nya)} nya lägenheter i Växjö",
        "text": f"{text}\n\n{fler}\nAlla annonser: {SAJT}\n",
        "html": f'<div style="font-family:Arial,sans-serif;font-size:15px;color:#1d1c19">{html}<p>{fler}</p>'
                f'<p><a href="{SAJT}">Alla annonser</a></p></div>',
    }


def skicka(nyckel: str, till: str, innehall: dict) -> None:
    svar = requests.post("https://api.resend.com/emails", timeout=30,
                         headers={"Authorization": f"Bearer {nyckel}"},
                         json={"from": AVSANDARE, "to": [till], **innehall})
    if svar.status_code != 200:
        raise RuntimeError(f"Resend svarade {svar.status_code}")


def main(argv: list[str]) -> int:
    nyckel, till, filtertext = (os.environ.get(n, "").strip() for n in ("RESEND_API_KEY", "MAIL_TILL", "BEVAKNING_FILTER"))
    test = "--test" in argv
    if not (nyckel and till and filtertext):
        print("Mejlbevakningen är inte inställd.", file=sys.stderr)
        return 1 if test else 0
    lage_fil = DATA / "cache" / "bevakning.json"
    data = las_json(DATA / "annonser.json", {})
    try:
        filtret = json.loads(filtertext)
        if test:
            nya = [a for a in data["annonser"] if passar(a, filtret)][:3]
        else:
            nya = nya_traffar(data, filtret, las_json(lage_fil, {}).get("senast"))
        if nya:
            skicka(nyckel, till, brev(nya))
    except Exception as fel:   # utskicket får aldrig stoppa hämtningen
        orsak = str(fel) if isinstance(fel, RuntimeError) else type(fel).__name__
        print(f"Mejlet om nya lägenheter gick inte att skicka: {orsak}. Nästa hämtning försöker igen.")
        return 1 if test else 0
    print(f"{len(nya)} träffar skickade." if nya else "Inga nya träffar.", file=sys.stderr)
    if not test:
        skriv_json(lage_fil, {"senast": data["uppdaterad"]})
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
