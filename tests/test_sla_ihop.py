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


def test_position_fran_geokodning():
    from vaxjo.geokod import godkand, husnummer, nyckel
    from vaxjo.sla_ihop import fyll_position
    omrade = {"min_lat": 56.5, "max_lat": 57.3, "min_lng": 14.2, "max_lng": 15.4}
    assert husnummer("Vikaholmsallen 2 B") == ("2", "b") and husnummer("Storgatan") is None
    svar = {"lat": "56.83", "lon": "14.79", "address": {"house_number": "2B"}}
    assert godkand(svar, "Vikaholmsallen 2 B", omrade)
    assert godkand({**svar, "address": {"house_number": "2"}}, "Vikaholmsallen 2 B", omrade)   # samma hus
    assert not godkand({**svar, "address": {"house_number": "2C"}}, "Vikaholmsallen 2 B", omrade)  # annan uppgång
    assert not godkand({**svar, "address": {}}, "Vikaholmsallen 2 B", omrade)   # bara gatan: ingen gissning
    assert not godkand({**svar, "lat": "59.3"}, "Vikaholmsallen 2 B", omrade)   # utanför kommunen
    a = [{"adress": "Vikaholmsallen 2 B", "ort": "Växjö", "lat": None, "lon": None},
         {"adress": "Okänd väg 1", "ort": "Växjö", "lat": None, "lon": None}]
    fyll_position(a, {nyckel("Vikaholmsallen  2 B", "VÄXJÖ"): {"lat": 56.83, "lon": 14.79}})
    assert (a[0]["lat"], a[0]["lon"]) == (56.83, 14.79) and a[1]["lat"] is None


def test_gatulage():
    from datetime import date
    from vaxjo.geokod import CACHE_VERSION, behover_uppslag, gatunamn, godkand_gata, nyckel
    from vaxjo.sla_ihop import fyll_position
    omrade = {"min_lat": 56.5, "max_lat": 57.3, "min_lng": 14.2, "max_lng": 15.4}
    assert gatunamn("Nydalavägen 24 B") == "Nydalavägen" and gatunamn("Sven Baelters Väg 3") == "Sven Baelters Väg"
    assert gatunamn("Lyan 61") == "Lyan" and gatunamn("Storgatan") == "Storgatan"   # bara gata (Qasa): gatuläge
    assert gatunamn("Mörkaskog, hus på landet") is None and gatunamn("") is None
    svar = {"lat": "56.88", "lon": "14.80", "address": {"road": "Nydalavägen"}}
    assert godkand_gata(svar, "nydalavägen", omrade)
    assert not godkand_gata({**svar, "address": {"road": "Nydalagatan"}}, "Nydalavägen", omrade)
    assert not godkand_gata({**svar, "lat": "59.3"}, "Nydalavägen", omrade)
    idag = date(2027, 1, 10)
    assert not behover_uppslag({"lat": 1, "precision": "hus", "datum": "2026-01-01"}, idag)
    assert not behover_uppslag({"lat": 1, "datum": "2026-01-01"}, idag)                     # gammal exakt post
    assert behover_uppslag({"lat": None, "datum": "2027-01-09"}, idag)                     # före gatuläget
    assert not behover_uppslag({"lat": 1, "precision": "gata", "datum": "2027-01-01", "v": CACHE_VERSION}, idag)
    assert behover_uppslag({"lat": 1, "precision": "gata", "datum": "2026-12-01", "v": CACHE_VERSION}, idag)   # försök exakt igen
    assert behover_uppslag({"lat": 1, "precision": "gata", "datum": "2027-01-09"}, idag)   # kommunen ej provad
    a = [{"adress": "Nydalavägen 24 B", "ort": "Växjö", "lat": None, "lon": None},
         {"adress": "X 1", "ort": "Växjö", "lat": 56.9, "lon": 14.8},
         {"adress": "Okänd 1", "ort": "Växjö", "lat": None, "lon": None}]
    fyll_position(a, {nyckel("Nydalavägen 24 B", "Växjö"): {"lat": 56.88, "lon": 14.8, "precision": "gata"}})
    assert [x["lage"] for x in a] == ["gata", "hus", None] and a[0]["lat"] == 56.88


def test_kommunens_adresspunkter():
    from vaxjo.geokod import valj_kommunpunkt
    hus = [{"bokstav": "A", "ort": "Växjö", "lat": 56.89845, "lon": 14.79023},
           {"bokstav": "B", "ort": "Växjö", "lat": 56.89845, "lon": 14.79049}]
    assert valj_kommunpunkt(hus, "Nydalavägen 24 B", "Växjö")["lon"] == 14.79049        # rätt uppgång
    assert valj_kommunpunkt(hus, "Nydalavägen 24B", "Öjaby")["lon"] == 14.79049         # en ort: ortnamnet spelar ingen roll
    assert valj_kommunpunkt(hus, "Nydalavägen 24 C", "Växjö") is None                    # uppgång finns inte
    mitt = valj_kommunpunkt(hus, "Nydalavägen 24", "Växjö")                              # inget A/B: husets mitt
    assert mitt["lon"] == 14.79036 and mitt["precision"] == "hus" and mitt["kalla"] == "Växjö kommun"
    utan = [{"bokstav": None, "ort": "Rottne", "lat": 57.02, "lon": 14.89}]
    assert valj_kommunpunkt(utan, "Kopparvägen 4 B", "Rottne")["lat"] == 57.02           # huset utan bokstav
    tva = [{"bokstav": None, "ort": "Braås", "lat": 57.06, "lon": 15.05}, {"bokstav": None, "ort": "Växjö", "lat": 56.9, "lon": 14.8}]
    assert valj_kommunpunkt(tva, "Storgatan 1", "Braås")["lat"] == 57.06                 # samma gata på två orter
    assert valj_kommunpunkt(tva, "Storgatan 1", "Gemla") is None
    isar = [{"bokstav": None, "ort": "Växjö", "lat": 56.90, "lon": 14.80}, {"bokstav": None, "ort": "Växjö", "lat": 56.95, "lon": 14.80}]
    assert valj_kommunpunkt(isar, "Långgatan 1", "Växjö") is None                       # för långt isär


def test_min_timmar():
    from datetime import datetime, timezone
    from vaxjo.hamta import nyligen_hamtad
    nu = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)
    k = {"min_timmar": 24}
    assert nyligen_hamtad(k, {"senast_lyckad": "2026-12-23T06:00:00+00:00"}, nu)
    assert not nyligen_hamtad(k, {"senast_lyckad": "2026-12-22T12:10:00+00:00"}, nu)   # ~24 h: kör
    assert not nyligen_hamtad(k, {"senast_lyckad": "2026-12-23T06:00:00+00:00", "fel": "x"}, nu)  # fel: försök igen
    assert not nyligen_hamtad({}, {"senast_lyckad": "2026-12-23T11:00:00+00:00"}, nu)


def test_tackning():
    from collections import Counter
    from vaxjo.tackning import rapport
    text, kanda = rapport(Counter({"NeoBo": 6, "Beckers AB": 2, "Lansa": 1}), {"NeoBo"}, {"lansa"})
    assert "Beckers AB | 2" in text and "NeoBo" not in text and "Lansa |" not in text
    assert kanda == {"NeoBo", "Beckers AB", "Lansa"}
    assert rapport(Counter({"NeoBo": 1}), kanda, set())[0] == ""


def test_dubblett_mot_annan_kalla():
    cfg = {"tatort": "Växjö", "kallor": [{"id": "a", "namn": "A"}, {"id": "b", "namn": "B", "dubblett_mot": "a"}]}
    g = dict(ort="Växjö", rum=4, yta=89)
    data = {
        "a": [an("a", 1, adress="Londonvägen 1F", hyra=10000, **g)],
        "b": [an("b", 1, adress="Londonvägen 1", **g), an("b", 2, adress="Londonvägen 1", **g),
              an("b", 3, adress="Londonvägen 1", ort="Växjö", rum=2, yta=62)],
    }
    ut = sla_ihop(cfg, data, {}, "2026-12-23")
    assert sorted(a["id"] for a in ut) == ["a:1", "b:2", "b:3"]   # en mot en, övriga visas
    data["a"][0]["hyra"] = None
    assert len(sla_ihop(cfg, data, {}, "2026-12-23")) == 4   # utan hyra: visa båda


def test_minne_annons_som_kommer_tillbaka_ar_inte_ny():
    from vaxjo.sla_ihop import minns_forst_sedd
    minne = {"a:1": ["2026-12-01", "2026-12-20"], "a:9": ["2026-09-01", "2026-09-02"]}
    ut = sla_ihop(CFG, {"a": [an("a", 1), an("a", 2)]}, {}, "2026-12-24", minne)
    assert {a["id"]: a["forst_sedd"] for a in ut} == {"a:1": "2026-12-01", "a:2": "2026-12-24"}
    assert minns_forst_sedd(minne, ut, "2026-12-24") == {   # a:9 är för gammal och glöms
        "a:1": ["2026-12-01", "2026-12-24"], "a:2": ["2026-12-24", "2026-12-24"]}


def test_klockslag_sparas_for_nya_och_bevaras():
    from vaxjo.sla_ihop import minns_forst_sedd
    kl10, kl13 = "2026-12-27T09:00:00+00:00", "2026-12-27T12:00:00+00:00"
    data = {"a": [an("a", 1), an("a", 2), an("a", 3)]}
    forra = {"annonser": [{"id": "a:1", "forst_sedd": "2026-12-27", "forst_sedd_tid": kl10},
                          {"id": "a:3", "forst_sedd": "2026-12-22"}]}   # från tiden före klockslagen
    ut = sla_ihop(CFG, data, forra, "2026-12-27", {}, kl13)
    assert [(a["id"], a["forst_sedd_tid"]) for a in ut] == [("a:2", kl13), ("a:1", kl10), ("a:3", None)]
    minne = minns_forst_sedd({}, ut, "2026-12-27")
    assert minne["a:2"] == ["2026-12-27", "2026-12-27", kl13] and len(minne["a:3"]) == 2
    igen = sla_ihop(CFG, data, {}, "2026-12-27", minne, "2026-12-27T15:00:00+00:00")   # borta en körning
    assert {a["id"]: a["forst_sedd_tid"] for a in igen} == {"a:1": kl10, "a:2": kl13, "a:3": None}


def test_kommunpunkt_gatunamn_pa_flera_orter():
    """"Movägen | Braås" i registret: annonsens ort måste stämma, annars gissar vi inte."""
    from vaxjo.geokod import sla_upp_kommun

    class Klient:
        def json(self, url, params):
            assert "'Movägen | %'" in params["where"]
            return {"features": [{"attributes": {"STREETNAME": "Movägen | Braås", "CITY": "Braås"},
                                  "geometry": {"x": 15.05, "y": 57.06}}]}

    assert sla_upp_kommun(Klient(), "Movägen 42", "Braås")["precision"] == "hus"
    assert sla_upp_kommun(Klient(), "Movägen 42", "Växjö") is None


def test_larm_forst_efter_tva_korningar():
    from vaxjo.larm import larmtext
    cfg = {"kallor": [{"id": "a", "namn": "A", "plattform": "x"}, {"id": "e", "namn": "E", "plattform": "bevakning"}]}
    fel = {"fel": "HTTP 500", "fel_i_rad": 1}
    assert larmtext(cfg, {"a": fel}) == ""                     # går oftast över till nästa körning
    assert larmtext(cfg, {"e": fel}).startswith("<!-- kallor: e -->\n")
    text = larmtext(cfg, {"a": {"fel": "HTTP 500", "fel_i_rad": 2}, "e": {"varning": "Läste 3 av 9", "varning_i_rad": 2}})
    assert text.startswith("<!-- kallor: a e -->\n") and "Läste 3 av 9" in text


def test_manga_utgangna_annonser_larmar():
    from vaxjo.larm import problem
    from vaxjo.sla_ihop import rakna_utgangna
    lista = [an("a", i, sista_ansokan="2026-12-23" if i < 4 else "2026-12-30") for i in range(20)]
    st = {}
    rakna_utgangna(st, lista, "2026-12-24")
    assert problem({}, st) == []
    rakna_utgangna(st, lista, "2026-12-24")
    assert st["utgangna"] == 4 and len(problem({}, st)) == 1
    rakna_utgangna(st, lista[4:], "2026-12-24")
    assert problem({}, st) == []
