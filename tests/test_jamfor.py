"""Tester för jämförelsen mot Kvalster (inga nätanrop)."""
from vaxjo import jamfor

KORT = ('<main><a href="//m.kvalster.se/Vaxjo/Uthyres/Lagenheter/X_1"><div><i>Axel Ohlssons gata 2D<br/><i>brinova.se</i></i>'
        '<b>3 rum</b><u>11124 kr/mån</u><s>72 m²</s><em>4<br/>dagar</em></div></a></main>')


def k(adress, kalla="vidingehem.se", rum=1, yta=20, hyra=4000):
    return {"url": "https://x", "kalla": kalla, "adress": adress, "rum": rum, "yta": yta, "hyra": hyra, "alder": "1 dagar"}


def test_tolka():
    assert jamfor.tolka(KORT) == [{
        "url": "https://m.kvalster.se/Vaxjo/Uthyres/Lagenheter/X_1", "kalla": "brinova.se",
        "adress": "Axel Ohlssons gata 2D", "rum": 3, "hyra": 11124, "yta": 72, "alder": "4 dagar"}]


def test_adresser_skrivs_olika():
    assert jamfor.dela_adress("Axel Ohlssons gata 2D") == jamfor.dela_adress("Axel Ohlsson Gata 2 D")
    assert jamfor.dela_adress("G:a Växjöv. 39 A") == jamfor.dela_adress("Gamla Växjövägen 39A")


def test_betyg():
    a = {"adress": "Storgatan 2 B", "rum": 1, "yta": 20.6, "hyra": 4000}
    assert jamfor.betyg(k("Storgatan 2B"), a) == 3
    assert jamfor.betyg(k("Storgatan 2"), a) == 3              # Kvalster saknar ibland bokstaven
    assert jamfor.betyg(k("Storgatan 2B", hyra=4200), a) == 2
    assert jamfor.betyg(k("Storgatan 2C"), a) == 1             # annan port: aldrig säker träff
    assert jamfor.betyg(k("Storgatan 2B", rum=2), a) == 0
    assert jamfor.betyg(k("Lillgatan 2B"), a) == 0
    qasa = {"adress": "Storgatan", "rum": 1, "yta": 20, "hyra": 3100}
    assert jamfor.betyg(k("Storgatan", "qasa.se", hyra=3284), qasa) == 3   # med Qasas avgift


def test_kvalster_kapar_adresser_och_halva_rum():
    a = {"adress": "Hjalmar Petris väg 14 B", "rum": 2.5, "yta": 63.4, "hyra": 7984}
    assert jamfor.betyg(k("Hjalmar Petris väg 1", rum=2, yta=63, hyra=7984), a) == 3
    assert jamfor.betyg(k("Hjalmar Petris väg 2", rum=2, yta=63, hyra=7984), a) == 1
    c = {"adress": "Gamla Växjövägen 39 A", "rum": 3, "yta": 69.8, "hyra": 8813}
    assert jamfor.betyg(k("Gamla Växjövägen 39C", rum=3, yta=69, hyra=8813), c) == 1   # 20 tecken men annan port


def test_rapport_varnar_for_tom_kalla():
    cfg = {"kallor": [{"id": "n", "namn": "Nivika", "webbplats": "https://nivika.se", "plattform": "ledigt"}]}
    par = jamfor.para_ihop([k("Hejaregatan 5F", "nivika.se")], [])
    text = jamfor.rapport(par, cfg, {"n": {"antal": 0, "fel": None}})
    assert "1 saknas" in text and "Nivika: 0 annonser hos oss men 1 hos Kvalster" in text
