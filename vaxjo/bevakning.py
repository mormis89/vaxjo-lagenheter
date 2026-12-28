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


MANADER = "jan. feb. mars apr. maj juni juli aug. sep. okt. nov. dec.".split()
TYPNAMN = {"student": "Student", "ungdom": "Ungdom", "senior": "Senior", "poangfritt": "Poängfritt", "trygghet": "Trygghetsboende"}
SERIF = "Georgia,'Times New Roman',serif"


def uppgifter(a: dict) -> dict:
    """Det mejlet visar om en annons. Saknade uppgifter står som "saknas", som på sajten."""
    def tal(v, enhet: str) -> str:
        return "saknas" if v is None else f"{v:,g}".replace(",", " ").replace(".", ",") + enhet

    def dag(iso: str | None) -> str:
        if not iso:
            return "saknas"
        d = datetime.fromisoformat(iso)
        return f"{d.day} {MANADER[d.month - 1]} {d.year}"

    fakta = [tal(a.get("rum"), " rum"), tal(a.get("yta"), " m²")]
    if a.get("lat") is not None:
        d = avstand(a)
        langd = f"{max(1, round(d * 10)) * 100} m" if d < 1 else f"{d:.1f} km".replace(".", ",")
        fakta.append(("ca " if a.get("lage") == "gata" else "") + langd + " till centrum")
    fakta += [namn for falt, namn in (("balkong", "Balkong"), ("uteplats", "Uteplats")) if a.get(falt)]
    url = a.get("url") or a["kallor"][0].get("url") or SAJT
    return {
        "adress": a.get("adress") or "Adress saknas",
        "plats": " · ".join(d for d in (", ".join(d for d in (a.get("omrade"), a.get("ort")) if d),
                                         "Privat uthyrare" if a.get("privat") else a.get("hyresvard") or "hyresvärd saknas") if d),
        "hyra": tal(a.get("hyra"), " kr"),
        "fakta": " · ".join(fakta),
        "datum": f"Inflytt {dag(a.get('inflytt'))} · Sista ansökan {dag(a.get('sista_ansokan'))}",
        "marken": [m for m in (TYPNAMN.get(a.get("typ")), "Delad lägenhet" if a.get("delad") else None) if m],
        "url": url if url.startswith(("https://", "http://")) else SAJT,
    }


def kort(u: dict) -> str:
    """Ett annonskort. Tabeller och stil på varje element, annars tappar Gmail och Outlook utseendet."""
    e = {k: escape(v) for k, v in u.items() if isinstance(v, str)}
    marken = "".join(f'<span style="display:inline-block;margin:8px 6px 0 0;padding:2px 8px;background:#f3dcd6;color:#86241b;'
                     f'font-size:12px;font-weight:bold">{escape(m)}</span>' for m in u["marken"])
    return (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#fffdf8;border:1px solid #e0dacd;'
        'border-radius:8px;margin:0 0 12px"><tr><td style="padding:16px">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
        f'<td style="font:bold 18px {SERIF};color:#1d1c19">{e["adress"]}</td>'
        f'<td align="right" style="font:bold 18px {SERIF};color:#1d1c19;white-space:nowrap;padding-left:8px;vertical-align:top">{e["hyra"]}</td>'
        "</tr></table>"
        f'<div style="color:#6a655b;font-size:14px;padding-top:2px">{e["plats"]}</div>'
        f'<div style="padding-top:10px">{e["fakta"]}</div>'
        f'<div style="padding-top:4px;color:#6a655b;font-size:14px">{e["datum"]}</div>'
        f"{marken}"
        f'<div style="padding-top:14px"><a href="{e["url"]}" style="display:inline-block;background:#2e5a4c;color:#ffffff;'
        'text-decoration:none;font-weight:bold;font-size:14px;padding:9px 16px;border-radius:6px">Visa annonsen</a></div>'
        "</td></tr></table>")


def brev(nya: list[dict]) -> dict:
    visade = [uppgifter(a) for a in nya[:MAX_I_MEJL]]
    fler = f"… och {len(nya) - MAX_I_MEJL} till på sajten." if len(nya) > MAX_I_MEJL else ""
    rubrik = "1 ny lägenhet i Växjö" if len(nya) == 1 else f"{len(nya)} nya lägenheter i Växjö"
    text = "\n\n".join("\n".join([f"{u['adress']} – {u['hyra']}", u["plats"], u["fakta"], u["datum"], *u["marken"], u["url"]])
                       for u in visade)
    return {
        "subject": rubrik,
        "text": f"{text}\n\n{fler}\nAlla annonser: {SAJT}\n",
        "html": '<div style="background:#f4f1ea;padding:16px 10px;font-family:Arial,sans-serif;font-size:15px;color:#1d1c19">'
                '<div style="max-width:560px;margin:0 auto">'
                f'<div style="font:bold 22px {SERIF};padding:0 0 14px">{rubrik}</div>'
                + "".join(map(kort, visade))
                + (f"<p>{fler}</p>" if fler else "")
                + f'<p style="text-align:center;font-size:14px"><a href="{SAJT}" style="color:#2e5a4c;font-weight:bold">Alla annonser på sajten</a></p>'
                "</div></div>",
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
