"""Veckovis länkkoll: når vi varje aktiv källa, och fungerar ett urval annonslänkar?

Skriver en larmtext (markdown) till stdout; tom utskrift = allt fungerar.
"""
from __future__ import annotations

import random
import sys

from .hamta import DATA, las_config, las_json
from .kallor import momentum
from .natverk import Klient


def startsida(k: dict) -> str | None:
    return k.get("minasidor") or k.get("bas") or k.get("lista") or {
        "heimstaden": "https://heimstaden.com/se/",
        "homeq": "https://www.homeq.se/",
    }.get(k["plattform"])


def main() -> int:
    cfg = las_config()
    klient = Klient(paus=1.5, forsok=2)
    fel = []
    for k in cfg["kallor"]:
        url = startsida(k)
        if k.get("aktiv", True) and url:
            try:
                klient.hamta("GET", url)
            except Exception as e:  # noqa: BLE001
                fel.append(f"| Källa {k['namn']} | {url} | {e} |")
    for k in cfg["kallor"]:
        if k.get("aktiv", True) and k["plattform"] == "momentum":
            try:
                for typ, antal in momentum.okanda_typer(klient, k).items():
                    fel.append(f"| {k['namn']}: ny annonstyp som inte hämtas | {k['minasidor']} | {typ}, {antal} annonser |")
            except Exception as e:  # noqa: BLE001
                fel.append(f"| {k['namn']}: annonstyper | {k['minasidor']} | {e} |")
    annonser = las_json(DATA / "annonser.json", {}).get("annonser", [])
    for a in random.Random(len(annonser)).sample(annonser, min(20, len(annonser))):
        if a.get("url"):
            try:
                klient.hamta("GET", a["url"])
            except Exception as e:  # noqa: BLE001
                fel.append(f"| Annons {a['id']} | {a['url']} | {e} |")
    if fel:
        sys.stdout.write("Veckokollen hittade fel:\n\n| Vad | Länk | Fel |\n|---|---|---|\n" + "\n".join(fel) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
