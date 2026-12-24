"""Gemensamt annonsformat och hjälpfunktioner för tolkarna.

Saknas en uppgift sätts den till None. Vi uppskattar aldrig.
"""
from __future__ import annotations

import html
import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

FALT = (
    "id", "kalla", "hyresvard", "typ", "adress", "omrade", "ort", "lgh_nr",
    "rum", "yta", "hyra", "inflytt", "sista_ansokan", "url", "lat", "lon",
    "privat",   # True = uthyraren är inte registrerad som bolag i portalen (Qasa); annars None
    "delad",   # True = källan säger att man hyr ett rum och delar kök eller badrum; annars None
    "balkong", "uteplats",   # True = källan anger det i sina egenskaper; annars None (fritext tolkas inte)
)
TYPER = ("bostad", "student", "ungdom", "senior", "poangfritt", "trygghet")


SVENSK_TID = ZoneInfo("Europe/Stockholm")
DETALJ_DAGAR = 7


def idag() -> str:
    """Dagens datum i Sverige. GitHub Actions kör i UTC."""
    return datetime.now(SVENSK_TID).date().isoformat()


def detalj_inaktuell(post: dict | None, dag: str) -> bool:
    """Ska detaljsidan hämtas (igen)? Värdar förlänger sista ansökan på annonser som ligger kvar
    (Vidingehem var femte dag), så ett passerat datum i cachen betyder inte att annonsen är stängd."""
    if not post or not post.get("hamtad"):
        return True
    if post.get("sista_ansokan") and post["sista_ansokan"] < dag:
        return True
    return (date.fromisoformat(dag) - date.fromisoformat(post["hamtad"])).days >= DETALJ_DAGAR


def annons(**falt) -> dict:
    okanda = set(falt) - set(FALT)
    if okanda:
        raise ValueError(f"Okända fält: {sorted(okanda)}")
    a = {f: falt.get(f) for f in FALT}
    if a["typ"] not in TYPER:
        raise ValueError(f"Okänd typ: {a['typ']}")
    for f in ("adress", "omrade", "ort", "lgh_nr"):
        if isinstance(a[f], str):
            a[f] = rensa(a[f]) or None
    return a


def rensa(text: str | None) -> str:
    if text is None:
        return ""
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def tal(text) -> float | None:
    """'12 711 kr' -> 12711, '76,6 m²' -> 76.6. Ger None om inget tal finns."""
    if text is None:
        return None
    if isinstance(text, (int, float)):
        return float(text)
    s = rensa(str(text)).replace("\u00a0", " ")
    m = re.search(r"\d[\d ]*(?:[.,]\d+)?", s)
    if not m:
        return None
    return float(m.group(0).replace(" ", "").replace(",", "."))


def heltal(text) -> int | None:
    v = tal(text)
    return None if v is None else int(round(v))


def rum(text) -> float | None:
    """'2 rum och kök' -> 2, '3 RK' -> 3, '1,5 rok' -> 1.5."""
    if text is None:
        return None
    m = re.search(r"(\d+(?:[.,]5)?)\s*(?:rum|rok|rk|r\.?o\.?k|:a)", rensa(str(text)), re.I)
    return float(m.group(1).replace(",", ".")) if m else None


def delad(rumstext) -> bool | None:
    """Källans egen rumsbeteckning: 'Del i triplett lägenhet' (Vidingehem), 'Co-Living' (Heimstaden), 'Korridor' (SBS)."""
    return bool(re.search(r"\bdel i\b|co-?living|korridor", rensa(str(rumstext or "")), re.I)) or None


def iso_datum(varde) -> str | None:
    """Gör om olika datumformat till ÅÅÅÅ-MM-DD. Okänt format ger None."""
    if varde in (None, ""):
        return None
    s = rensa(str(varde))
    m = re.fullmatch(r"/Date\((-?\d+)\)/", s)
    if m:
        # Momentum anger svensk tid: inflytt vid midnatt, sista ansökan 23:59.
        return datetime.fromtimestamp(int(m.group(1)) / 1000, tz=SVENSK_TID).date().isoformat()
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return date(int(m[1]), int(m[2]), int(m[3])).isoformat()
    m = re.search(r"(\d{1,2})\s+([a-zåäö]+),?\s+(\d{4})", s, re.I)
    if m and m.group(2).lower()[:3] in MANADER:
        return date(int(m[3]), MANADER[m.group(2).lower()[:3]], int(m[1])).isoformat()
    return None


MANADER = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "maj": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "okt": 10, "nov": 11, "dec": 12,
}


def ort_och_omrade(text: str | None) -> tuple[str | None, str | None]:
    """'Växjö - Araby' / 'Teleborg, Växjö' / 'Lammhult' -> (ort, område)."""
    s = rensa(text)
    if not s:
        return None, None
    if " - " in s:
        ort, omr = s.split(" - ", 1)
        return ort.strip() or None, omr.strip() or None
    if "," in s:
        omr, ort = s.rsplit(",", 1)
        return ort.strip() or None, omr.strip() or None
    return s, None


def stor_bokstav(ort: str | None) -> str | None:
    """'VÄRENDS NÖBBELE' -> 'Värends Nöbbele'. Lämnar blandade versaler orörda."""
    if not ort:
        return None
    ort = rensa(ort)
    return ort.title() if ort.isupper() else ort
