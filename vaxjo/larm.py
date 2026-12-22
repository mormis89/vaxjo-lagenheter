"""Skriver en larmtext (markdown) för källor som fallerat. Tom utskrift = inget larm."""
from __future__ import annotations

import sys

from .hamta import DATA, las_config, las_json


def larmtext(cfg: dict, status: dict) -> str:
    rader = []
    for k in cfg["kallor"]:
        st = status.get(k["id"], {})
        if k.get("aktiv", True) and st.get("fel"):
            rader.append(
                f"| {k['namn']} | {st.get('fel_i_rad', 1)} | {st.get('senast_lyckad') or 'aldrig'} | "
                f"`{st['fel'].replace('|', '/')[:200]}` |"
            )
    if not rader:
        return ""
    return (
        "Följande källor fallerade vid senaste hämtningen. Förra resultatet ligger kvar på sajten.\n\n"
        "| Källa | Fel i rad | Senast lyckad | Fel |\n|---|---|---|---|\n" + "\n".join(rader) + "\n"
    )


if __name__ == "__main__":
    sys.stdout.write(larmtext(las_config(), las_json(DATA / "status.json", {})))
