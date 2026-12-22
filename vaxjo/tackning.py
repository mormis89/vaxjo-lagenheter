"""Veckovis täckningskoll: vilka bolag annonserar i Växjö kommun via portalerna (HomeQ, Qasa)?

Bolag som syns för första gången rapporteras (markdown på stdout → GitHub-issue). Deras
annonser visas redan på sajten via portalen; rapporten är till för att se om bolaget också
har en egen annonslista som borde bli en egen källa. Inga nätanrop: läser den senaste
hämtningen i data/kallor/. Kända bolag sparas i data/tackning.json.
"""
from __future__ import annotations

import sys
from collections import Counter
from datetime import date

from .hamta import DATA, las_config, las_json, skriv_json

PORTALER = ("homeq", "qasa")


def portalbolag() -> Counter:
    antal: Counter = Counter()
    for kid in PORTALER:
        for a in las_json(DATA / "kallor" / f"{kid}.json", {}).get("annonser", []):
            if a.get("hyresvard"):
                antal[a["hyresvard"]] += 1
    return antal


def egna_kallor(cfg: dict) -> set[str]:
    return {k["hyresvard"].casefold() for k in cfg["kallor"] if k.get("hyresvard")}


def rapport(antal: Counter, kanda: set[str], egna: set[str]) -> tuple[str, set[str]]:
    nya = sorted(n for n in antal if n not in kanda and n.casefold() not in egna)
    if not nya:
        return "", set(antal) | kanda
    rader = "\n".join(f"| {n} | {antal[n]} |" for n in nya)
    text = (
        "Nya hyresvärdar med lediga lägenheter i Växjö kommun via HomeQ/Qasa. "
        "Annonserna visas redan på sajten. Kolla om bolaget också har en egen lista med lediga "
        "lägenheter som borde bli en egen källa i `config/kallor.yaml`.\n\n"
        f"| Hyresvärd | Annonser nu |\n|---|---|\n{rader}\n"
    )
    return text, set(antal) | kanda


def main() -> int:
    sokvag = DATA / "tackning.json"
    tidigare = las_json(sokvag, None)
    antal = portalbolag()
    if tidigare is None:  # första körningen: allt som finns nu räknas som känt
        skriv_json(sokvag, {"uppdaterad": date.today().isoformat(), "kanda": sorted(antal)})
        return 0
    text, kanda = rapport(antal, set(tidigare.get("kanda", [])), egna_kallor(las_config()))
    skriv_json(sokvag, {"uppdaterad": date.today().isoformat(), "kanda": sorted(kanda)})
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
