"""Jämför våra annonser med Kvalsters lista. Körs bara vid behov och ändrar inga filer.

Ett felsökningsverktyg, inte en källa: inget från Kvalster sparas eller visas på sajten. Kvalster kan ha
kvar annonser som är borttagna, så kontrollera alltid hos hyresvärden innan en tolkare ändras.
Kör: python -m vaxjo.jamfor [antal sidor]   (30 annonser per sida, nyast först; 4 sidor är ungefär en vecka)
"""
from __future__ import annotations

import re
import sys
from collections import Counter, defaultdict
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from .hamta import DATA, las_config, las_json
from .larm import problem
from .modell import heltal, rensa, tal
from .natverk import Klient

LISTA = "https://m.kvalster.se/Vaxjo"
KAPAD = 20   # Kvalster visar högst så många tecken av adressen ("Hjalmar Petris väg 14 B" blir "Hjalmar Petris väg 1")
QASA_AVGIFT = 1.0595   # Kvalster visar Qasas hyra med serviceavgiften, vi visar den utan


def tolka(html_text: str) -> list[dict]:
    ut = []
    for a in BeautifulSoup(html_text, "html.parser").select('main a[href*="/Uthyres/"]'):
        rubrik = a.find("i")
        vard = rubrik.find("i") if rubrik else None
        if not vard:
            continue
        kalla = rensa(vard.extract().get_text())
        falt = {t: rensa(a.find(t).get_text(" ")) if a.find(t) else None for t in ("b", "u", "s", "em")}
        ut.append({
            "url": "https:" + a["href"] if a["href"].startswith("//") else a["href"],
            "kalla": kalla.split("/")[0], "adress": rensa(rubrik.get_text(" ")),
            "rum": tal(falt["b"]), "hyra": heltal(falt["u"]), "yta": tal(falt["s"]), "alder": falt["em"],
        })
    return ut


def dela_adress(adress: str | None) -> tuple[str, str, str]:
    """'Axel Ohlssons gata 2 D' och 'Axel Ohlsson Gata 2D' -> ('axelohlssongata', '2', 'd')."""
    s = rensa(adress).casefold().replace("é", "e").replace("g:a ", "gamla ").replace("s:t ", "sankt ").split(",")[0]
    m = re.match(r"(.*?)\s*(\d+)\s*([a-zåäö]?)\b", s)
    gata, nr, bokstav = m.groups() if m else (s, "", "")
    ord_ = [re.sub(r"s$", "", o) for o in re.findall(r"\w+", re.sub(r"(?<=\w)[gv]\.", lambda t: {"g.": "gatan", "v.": "vägen"}[t[0]], gata))]
    return "".join(ord_), nr, bokstav


def kapad_lika(kort: str, hel: str | None) -> bool:
    """Är `kort` början på adressen `hel`? Gäller bara adresser som Kvalster kan ha kapat."""
    def tat(s):
        return re.sub(r"[\W_]", "", rensa(s).casefold().replace("é", "e"))

    hel, hel_utan_s = tat(hel), tat(re.sub(r"s\b", "", hel or ""))
    kort, kort_utan_s = tat(kort), tat(re.sub(r"s\b", "", kort))
    return hel.startswith(kort) or hel_utan_s.startswith(kort_utan_s)


def hyra_lika(k: dict, a: dict) -> bool:
    if k["hyra"] is None or a.get("hyra") is None:
        return True
    vantat = a["hyra"] * (QASA_AVGIFT if k["kalla"] == "qasa.se" else 1)
    return abs(k["hyra"] - vantat) <= max(5, vantat * 0.005)


def betyg(k: dict, a: dict) -> int:
    """3 = samma lägenhet, 2 = samma men annan hyra, 1 = samma gata och storlek men annat nummer, 0 = nej."""
    (gata, nr, bokstav), (gata2, nr2, bokstav2) = dela_adress(k["adress"]), dela_adress(a.get("adress"))
    kapad = len(k["adress"]) >= KAPAD and kapad_lika(k["adress"], a.get("adress"))
    if not gata or (gata != gata2 and not kapad):
        return 0
    if None not in (k["rum"], a.get("rum")) and int(k["rum"]) != int(a["rum"]):   # Kvalster visar 2,5 rum som 2
        return 0
    if None not in (k["yta"], a.get("yta")) and abs(k["yta"] - a["yta"]) > 1:   # Kvalster kapar decimaler
        return 0
    if kapad and hyra_lika(k, a):
        return 3
    if nr == nr2 and (bokstav == bokstav2 or not bokstav or not bokstav2):
        return 3 if hyra_lika(k, a) else 2
    return 1 if hyra_lika(k, a) else 0


def para_ihop(kvalster: list[dict], vara: list[dict]) -> list[tuple[dict, int, dict | None]]:
    """Bästa paren först. En annons hos oss kan svara mot flera hos Kvalster (de lägger upp samma igen)."""
    ut = []
    for k in kvalster:
        poang, bast = max(((betyg(k, a), i) for i, a in enumerate(vara)), default=(0, 0), key=lambda x: (x[0], -x[1]))
        ut.append((k, poang, vara[bast] if poang else None))
    return ut


def _domain(url: str | None) -> str:
    return urlparse(url or "").netloc.removeprefix("www.").removeprefix("minasidor.")


def rapport(par: list[tuple[dict, int, dict | None]], cfg: dict, status: dict) -> str:
    def rad(k, extra=""):
        return f"| [{k['adress']}]({k['url']}) | {k['kalla']} | {k['rum'] or '–'} | {k['yta'] or '–'} | {k['hyra'] or '–'} | {k['alder']} |{extra}"

    huvud = "| Adress | Källa | Rum | m² | Kvalsters hyra | Listad |"
    linje = "|---|---|---|---|---|---|"
    namn = {3: "finns", 2: "annan hyra", 1: "osäker", 0: "saknas"}
    antal = Counter(p for _, p, _ in par)
    ut = [f"# Jämförelse med Kvalster\n\n{len(par)} annonser: " + ", ".join(f"{antal[p]} {namn[p]}" for p in (3, 2, 1, 0)) + "."]
    if saknas := [k for k, p, _ in par if p == 0]:
        ut.append("## Saknas hos oss\n\nKan vara borttagna hos värden, eller delade rum på Qasa som vi hoppar över.\n\n"
                  + "\n".join([huvud, linje, *map(rad, saknas)]))
    for p, rubrik in ((1, "Osäkra: samma gata, storlek och hyra, annat nummer"), (2, "Annan hyra")):
        if osakra := [rad(k, f" {a['adress']}, {a['hyra']} kr |") for k, q, a in par if q == p]:
            ut.append(f"## {rubrik}\n\n" + "\n".join([huvud + " Hos oss |", linje + "---|", *osakra]))

    per_vard: dict[str, Counter] = defaultdict(Counter)
    for k, p, _ in par:
        per_vard[k["kalla"]][p] += 1
    ut.append("## Täckning per källa\n\n| Källa | Hos Kvalster | Finns hos oss | Osäkra | Täckning |\n|---|---|---|---|---|\n" + "\n".join(
        f"| {v} | {c.total()} | {c[3] + c[2]} | {c[1]} | {round(100 * (c[3] + c[2]) / c.total())} % |"
        for v, c in sorted(per_vard.items(), key=lambda x: -x[1].total())))

    strul = []
    for k in cfg["kallor"]:
        if not k.get("aktiv", True):
            continue
        st = status.get(k["id"], {})
        hos_kvalster = per_vard.get(_domain(k.get("webbplats")), Counter()).total()
        if not st.get("antal") and hos_kvalster:
            strul.append(f"- **{k['namn']}: 0 annonser hos oss men {hos_kvalster} hos Kvalster.** Troligen ett tyst hämtfel.")
        strul += [f"- {k['namn']}: {vad} ({i_rad} körningar i rad)" for vad, i_rad, _ in problem(k, st)]
    ut.append("## Misstänkta källor\n\n" + ("\n".join(strul) or "Inga."))
    return "\n\n".join(ut) + "\n"


def main(sidor: int = 4) -> int:
    klient = Klient(paus=2.0)
    kvalster: dict[str, dict] = {}
    for sida in range(sidor):
        html_text = klient.text(LISTA + (f"?p={sida}" if sida else ""))
        nya = tolka(html_text)
        if not any(k["url"] not in kvalster for k in nya):
            break
        kvalster.update((k["url"], k) for k in nya)
    if not kvalster:
        text = rensa(BeautifulSoup(html_text, "html.parser").get_text(" "))
        raise RuntimeError(f"Inga annonser gick att läsa hos Kvalster: sidan har gjorts om eller spärrar oss. Sidan säger: {text[:300]!r}")
    vara = las_json(DATA / "annonser.json", {}).get("annonser", [])
    sys.stdout.write(rapport(para_ihop(list(kvalster.values()), vara), las_config(), las_json(DATA / "status.json", {})))
    return 0


if __name__ == "__main__":
    sys.exit(main(int(sys.argv[1]) if len(sys.argv) > 1 else 4))
