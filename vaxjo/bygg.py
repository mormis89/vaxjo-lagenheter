"""Steg 3: bygg den statiska sajten i _site/ (sajtfiler + genererad datafil)."""
from __future__ import annotations

import json
import shutil
import sys

import yaml

from .hamta import DATA, ROT
from .scb import tillampa_handrattning


def main() -> int:
    ut = ROT / "_site"
    if ut.exists():
        shutil.rmtree(ut)
    shutil.copytree(ROT / "site", ut)
    (ut / "data").mkdir(exist_ok=True)
    tomma = {
        "annonser.json": '{"uppdaterad": null, "kallor": [], "annonser": []}\n',
        "vardar.json": '{"uppdaterad": null, "kalla": null, "vardar": []}\n',
    }
    for namn, tom in tomma.items():
        if (DATA / namn).exists():
            shutil.copy2(DATA / namn, ut / "data" / namn)
        else:
            (ut / "data" / namn).write_text(tom, encoding="utf-8")
    # Handrättningar i config/vardar.yaml syns direkt, utan att vänta på nästa SCB-körning.
    vardar = json.loads((ut / "data" / "vardar.json").read_text(encoding="utf-8"))
    handrattat = yaml.safe_load((ROT / "config" / "vardar.yaml").read_text(encoding="utf-8")) or {}
    for v in vardar.get("vardar", []):
        tillampa_handrattning(v, handrattat)
    (ut / "data" / "vardar.json").write_text(json.dumps(vardar, ensure_ascii=False), encoding="utf-8")
    print(f"Byggde {ut}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
