from vaxjo.modell import annons
from vaxjo.sla_ihop import sla_ihop, tillampa_rattelser

CFG = {
    "tatort": "Växjö",
    "kallor": [{"id": "a", "namn": "Källa A"}, {"id": "b", "namn": "Källa B"}],
}


def an(kalla, nr, **kw):
    return annons(id=f"{kalla}:{nr}", kalla=kalla, typ="bostad", url=f"https://{kalla}/{nr}", **kw)


def test_samma_adress_och_lgh_slas_ihop():
    data = {
        "a": [an("a", 1, adress="Storgatan 1 A", lgh_nr="1001", hyra=8000, ort="Växjö")],
        "b": [an("b", 9, adress="Storgatan 1A", lgh_nr="1001", yta=50, ort="Växjö")],
    }
    ut = sla_ihop(CFG, data, {}, "2026-12-22")
    assert len(ut) == 1
    a = ut[0]
    assert a["kalla"] == "a" and [k["kalla"] for k in a["kallor"]] == ["a", "b"]
    assert a["hyra"] == 8000 and a["yta"] == 50  # saknade fält fylls från den andra källan
    assert a["tatort"] is True


def test_gissar_inte_utan_lagenhetsnummer():
    data = {
        "a": [an("a", 1, adress="Storgatan 1", ort="Växjö")],
        "b": [an("b", 2, adress="Storgatan 1", ort="Växjö")],
    }
    assert len(sla_ihop(CFG, data, {}, "2026-12-22")) == 2


def test_olika_lagenhetsnummer_halls_isar():
    data = {
        "a": [an("a", 1, adress="Storgatan 1", lgh_nr="1001")],
        "b": [an("b", 2, adress="Storgatan 1", lgh_nr="1002")],
    }
    assert len(sla_ihop(CFG, data, {}, "2026-12-22")) == 2


def test_utgangen_ansokan_rensas_och_forst_sedd_bevaras():
    data = {"a": [an("a", 1, sista_ansokan="2026-12-21"), an("a", 2, sista_ansokan="2026-12-22"), an("a", 3)]}
    forra = {"annonser": [{"id": "a:3", "forst_sedd": "2026-12-01"}]}
    ut = {a["id"]: a for a in sla_ihop(CFG, data, forra, "2026-12-22")}
    assert set(ut) == {"a:2", "a:3"}
    assert ut["a:3"]["forst_sedd"] == "2026-12-01"
    assert ut["a:2"]["forst_sedd"] == "2026-12-22"


def test_rattelser():
    a = [an("a", 1, ort=None)]
    tillampa_rattelser(a, {"annonser": {"a:1": {"ort": "Braås", "id": "fel"}}})
    assert a[0]["ort"] == "Braås" and a[0]["id"] == "a:1"
