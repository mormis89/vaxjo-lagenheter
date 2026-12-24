"""Skriver en larmtext (markdown) för källor som strular. Tom utskrift = inget larm.

Ett enstaka fel (timeout, tillfällig spärr) går oftast över till nästa körning tre timmar senare, så
larmet kommer först när det händer två gånger i rad. Bevakade sidor larmar direkt.
Första raden är en dold märkning med vilka källor det gäller; arbetsflödet kommenterar bara när den ändras.
"""
from __future__ import annotations

import sys

from .hamta import DATA, las_config, las_json

I_RAD = 2


def problem(kalla: dict, st: dict) -> list[tuple[str, int, str]]:
    ut = []
    if st.get("fel") and (st.get("fel_i_rad", 1) >= I_RAD or kalla.get("plattform") == "bevakning"):
        ut.append(("Hämtningen misslyckas, förra resultatet visas", st.get("fel_i_rad", 1), st["fel"]))
    if st.get("varning") and st.get("varning_i_rad", 0) >= I_RAD:
        ut.append(("Annonserna kan vara ofullständiga", st["varning_i_rad"], st["varning"]))
    if st.get("utgangna_i_rad", 0) >= I_RAD:
        ut.append(("Många annonser döljs", st["utgangna_i_rad"],
                   f"{st.get('utgangna')} annonser ligger kvar hos värden men har passerad sista ansökan hos oss"))
    return ut


def larmtext(cfg: dict, status: dict) -> str:
    rader, ids = [], []
    for k in cfg["kallor"]:
        if not k.get("aktiv", True):
            continue
        st = status.get(k["id"], {})
        for vad, i_rad, text in problem(k, st):
            ids.append(k["id"])
            rader.append(f"| {k['namn']} | {vad} | {i_rad} | {st.get('senast_lyckad') or 'aldrig'} | "
                         f"`{text.replace('|', '/')[:200]}` |")
    if not rader:
        return ""
    return (
        f"<!-- kallor: {' '.join(sorted(set(ids)))} -->\n"
        "Följande källor behöver ses över.\n\n"
        "| Källa | Problem | Körningar i rad | Senast lyckad | Detaljer |\n|---|---|---|---|---|\n"
        + "\n".join(rader) + "\n"
    )


if __name__ == "__main__":
    sys.stdout.write(larmtext(las_config(), las_json(DATA / "status.json", {})))
