import pytest

from vaxjo.modell import annons, delad, detalj_inaktuell, iso_datum, ort_och_omrade, rum, stor_bokstav, tal


def test_tal():
    assert tal("12 711 kr") == 12711
    assert tal("76,6 m²") == 76.6
    assert tal("12\u00a0711 kr") == 12711
    assert tal("saknas") is None and tal(None) is None


def test_rum():
    assert rum("2 rum och kök") == 2
    assert rum("3 RK") == 3
    assert rum("1,5 rok") == 1.5
    assert rum("Bergsnäs, 1 rok, 22 m2") == 1
    assert rum("Kontor") is None


def test_datum():
    assert iso_datum("/Date(1790805600000)/") == "2026-10-01"
    assert iso_datum("Tillgänglig fr.o.m 2027-04-07") == "2027-04-07"
    assert iso_datum("1 januari, 2027") == "2027-01-01"
    assert iso_datum("Enligt överenskommelse") is None
    assert iso_datum("snarast") is None


def test_ort_och_omrade():
    assert ort_och_omrade("Växjö - Araby") == ("Växjö", "Araby")
    assert ort_och_omrade("Teleborg, Växjö") == ("Växjö", "Teleborg")
    assert ort_och_omrade("Lammhult") == ("Lammhult", None)
    assert ort_och_omrade(None) == (None, None)
    assert stor_bokstav("VÄRENDS NÖBBELE") == "Värends Nöbbele"


def test_annons_validerar():
    a = annons(id="x:1", kalla="x", typ="bostad", adress="  Gata  1 ")
    assert a["adress"] == "Gata 1" and a["hyra"] is None
    with pytest.raises(ValueError):
        annons(id="x:1", kalla="x", typ="villa")
    with pytest.raises(ValueError):
        annons(id="x:1", kalla="x", typ="bostad", telefon="070")


def test_datum_sista_minuten_ar_samma_dag():
    assert iso_datum("/Date(1798412340000)/") == "2026-12-27"   # 23:59 svensk vintertid
    assert iso_datum("/Date(1782943140000)/") == "2026-07-01"   # 23:59 svensk sommartid


def test_detalj_hamtas_igen_nar_ansokan_forlangts():
    post = {"sista_ansokan": "2026-12-24", "hamtad": "2026-12-20"}
    assert not detalj_inaktuell(post, "2026-12-24")
    assert detalj_inaktuell(post, "2026-12-25")          # värden kan ha förlängt tiden
    assert detalj_inaktuell({"sista_ansokan": None, "hamtad": "2026-12-20"}, "2026-12-27")
    assert detalj_inaktuell(None, "2026-12-24") and detalj_inaktuell({"sista_ansokan": None}, "2026-12-24")


def test_delad_bara_nar_kallan_sager_det():
    for text in ("Del i triplett lägenhet", "Del i dubblettlägenhet", "Co-Living", "11 m² Korridor"):
        assert delad(text) is True
    for text in ("1 rum och kokvrå", "2 rum och kök", None):
        assert delad(text) is None
