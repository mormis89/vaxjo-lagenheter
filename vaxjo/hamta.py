"""Steg 1: hämta annonser från varje aktiv källa.

Ett fel i en källa stoppar inte de andra och raderar inte förra resultatet.
Plattformarna hämtas samtidigt. Källor på samma plattform tas en i taget, eftersom de
ofta delar server (t.ex. Vidingehem och K2A hos Momentum).
Kör: python -m vaxjo.hamta [källa ...]
"""
from __future__ import annotations

import json
import sys
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import yaml

from .kallor import heimstaden, hogia, homeq, qasa, ledigt, momentum, smasidor
from .natverk import Klient

ROT = Path(__file__).resolve().parent.parent
DATA = ROT / "data"

PLATTFORMAR = {
    "momentum": momentum.hamta,
    "ledigt": ledigt.hamta,
    "heimstaden": heimstaden.hamta,
    "homeq": homeq.hamta,
    "qasa": qasa.hamta,
    "sbs": smasidor.hamta_sbs,
    "famera": smasidor.hamta_famera,
    "rappe": smasidor.hamta_rappe,
    "nordiccare": smasidor.hamta_nordiccare,
    "batten": smasidor.hamta_batten,
    "varendshem": smasidor.hamta_varendshem,
    "cartagena": smasidor.hamta_cartagena,
    "sundberg": smasidor.hamta_sundberg,
    "hogia": hogia.hamta,
    "gbj": smasidor.hamta_gbj,
    "hsb": smasidor.hamta_hsb,
    "evedalum": smasidor.hamta_evedalum,
    "axcell": smasidor.hamta_axcell,
    "haglinds": smasidor.hamta_haglinds,
    "hofspark": smasidor.hamta_hofspark,
    "bevakning": smasidor.hamta_bevakning,
    "hyreshuset": smasidor.hamta_hyreshuset,
}


def nu() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def las_json(sokvag: Path, standard):
    try:
        return json.loads(sokvag.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return standard


def skriv_json(sokvag: Path, data) -> None:
    sokvag.parent.mkdir(parents=True, exist_ok=True)
    tmp = sokvag.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=False) + "\n", encoding="utf-8")
    tmp.replace(sokvag)


def las_config() -> dict:
    return yaml.safe_load((ROT / "config" / "kallor.yaml").read_text(encoding="utf-8"))


class SparadCache(dict):
    """Minns vilka nycklar som användes, så att inaktuella poster kan rensas."""

    def __init__(self, *a):
        super().__init__(*a)
        self.anvanda: set = set()

    def __contains__(self, k):
        self.anvanda.add(k)
        return super().__contains__(k)

    def __getitem__(self, k):
        self.anvanda.add(k)
        return super().__getitem__(k)

    def __setitem__(self, k, v):
        self.anvanda.add(k)
        super().__setitem__(k, v)

    def rensad(self) -> dict:
        return {k: v for k, v in self.items() if k in self.anvanda}


def kommunfilter(cfg: dict, kalla: dict):
    orter = {o.casefold() for o in cfg["kommun_orter"]}

    def i_kommunen(ort: str | None) -> bool:
        if kalla.get("endast_kommun"):
            return True
        if not ort:
            return False
        return ort.strip().casefold() in orter

    return i_kommunen


def nyligen_hamtad(kalla: dict, st: dict, nu_tid: datetime | None = None) -> bool:
    """Källor med `min_timmar` (tunga att hämta) körs mer sällan än schemat. Förra resultatet ligger kvar."""
    timmar = kalla.get("min_timmar")
    if not timmar or not st.get("senast_lyckad") or st.get("fel"):
        return False
    senast = datetime.fromisoformat(st["senast_lyckad"])
    return ((nu_tid or datetime.now(timezone.utc)) - senast).total_seconds() < timmar * 3600 - 1800


def tappade_falt(st: dict, annonser: list[dict]) -> list[str]:
    """Uppgifter som källan brukar ha men som nu saknas i nästan alla annonser: sidan har nog gjorts om.
    Det normala läget sparas i st["andel"] och ändras inte så länge varningen gäller."""
    if len(annonser) < 3:
        return []
    normal, tappade = st.setdefault("andel", {}), []
    for f in ("adress", "hyra", "yta", "rum", "sista_ansokan"):
        andel = round(sum(a.get(f) is not None for a in annonser) / len(annonser), 2)
        if normal.get(f, 0) >= 0.7 and andel <= 0.2:
            tappade.append(f)
        else:
            normal[f] = andel
    return tappade


def kor_kalla(cfg: dict, kalla: dict, status: dict) -> None:
    kid = kalla["id"]
    st = status.setdefault(kid, {})
    st["senast_forsok"] = nu()
    cache = SparadCache(las_json(DATA / "cache" / f"{kid}.json", {}))
    klient = Klient(paus=kalla.get("paus_sekunder", cfg["standard"]["paus_sekunder"]))
    start = time.monotonic()
    try:
        annonser = PLATTFORMAR[kalla["plattform"]](klient, kalla, cache, kommunfilter(cfg, kalla))
        forra = las_json(DATA / "kallor" / f"{kid}.json", {}).get("annonser", [])
        if not annonser and forra and not kalla.get("tom_ok"):
            st["tomma_i_rad"] = st.get("tomma_i_rad", 0) + 1
            if st["tomma_i_rad"] < cfg["standard"]["tomma_svar_godtas_efter"]:
                raise RuntimeError(
                    f"Tomt svar men förra körningen gav {len(forra)} annonser "
                    f"({st['tomma_i_rad']} tomma i rad). Behåller förra resultatet."
                )
        else:
            st["tomma_i_rad"] = 0
        if tappade := tappade_falt(st, annonser):
            klient.varna(f"Nästan alla annonser saknar nu {', '.join(tappade)}")
        varning = "; ".join(klient.varningar)[:500] or None
        st.update(varning=varning, varning_i_rad=st.get("varning_i_rad", 0) + 1 if varning else 0)
        skriv_json(DATA / "kallor" / f"{kid}.json", {"hamtad": nu(), "annonser": annonser})
        skriv_json(DATA / "cache" / f"{kid}.json", cache.rensad())
        st.update(senast_lyckad=nu(), antal=len(annonser), fel=None, fel_i_rad=0)
    except Exception as fel:  # noqa: BLE001 – en källa får aldrig stoppa de andra
        skriv_json(DATA / "cache" / f"{kid}.json", dict(cache))  # spara ändå det vi hann hämta
        st.update(fel=f"{type(fel).__name__}: {fel}"[:500], fel_i_rad=st.get("fel_i_rad", 0) + 1)
        traceback.print_exc()
    finally:
        st.update(tid_s=round(time.monotonic() - start, 1), anrop=klient.anrop, forsok=klient.forsok)
    print(f"{kid}: {'FEL ' + st['fel'] if st.get('fel') else str(st['antal']) + ' annonser'} "
          f"({st['tid_s']} s, {st['forsok']} försök)", flush=True)


STATUSLAS = threading.Lock()


def kor_grupp(cfg: dict, grupp: list[dict], status: dict) -> None:
    """Kör källorna på en plattform i tur och ordning och sparar status efter var och en."""
    for kalla in grupp:
        kor_kalla(cfg, kalla, status)
        # Läs om filen och uppdatera bara den här källan, så att parallella körningar inte skriver över varandra.
        with STATUSLAS:
            aktuell = las_json(DATA / "status.json", {})
            aktuell[kalla["id"]] = status[kalla["id"]]
            skriv_json(DATA / "status.json", aktuell)


def main(valda: list[str]) -> int:
    cfg = las_config()
    status = las_json(DATA / "status.json", {})
    grupper: dict[str, list[dict]] = {}
    for kalla in cfg["kallor"]:
        if valda and kalla["id"] not in valda:
            continue
        if not kalla.get("aktiv", True):
            print(f"{kalla['id']}: avstängd")
            continue
        if not valda and nyligen_hamtad(kalla, status.get(kalla["id"], {})):
            print(f"{kalla['id']}: hämtad för mindre än {kalla['min_timmar']} h sedan, hoppar över (snällt mot källan)")
            continue
        grupper.setdefault(kalla["plattform"], []).append(kalla)
    if grupper:
        with ThreadPoolExecutor(max_workers=len(grupper)) as pool:
            jobb = [pool.submit(kor_grupp, cfg, grupp, status) for grupp in grupper.values()]
        for j in jobb:
            j.result()  # oväntade fel utanför kor_kalla ska synas, men först när alla är klara
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
