"""Steg 3: bygg den statiska sajten i _site/ (sajtfiler + genererad datafil)."""
from __future__ import annotations

import shutil
import sys

from .hamta import DATA, ROT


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
    print(f"Byggde {ut}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
