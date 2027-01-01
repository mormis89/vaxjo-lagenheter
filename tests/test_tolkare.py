"""Offline-tester av varje tolkare mot små, sparade svar i tests/fixtures."""
import json
from pathlib import Path

import pytest

from vaxjo.kallor import heimstaden, homeq, ledigt, momentum, smasidor
from vaxjo.modell import FALT

FIX = Path(__file__).parent / "fixtures"


def las(namn):
    text = (FIX / namn).read_text(encoding="utf-8")
    return json.loads(text) if namn.endswith(".json") else text


def kalla(**kw):
    return {"id": "test", "hyresvard": "Testvärd", **kw}


def ar_annons(a):
    assert list(a) == list(FALT)
    assert a["id"].startswith("test:")


def test_momentum_lista_och_detalj():
    poster = momentum.tolka_lista(las("mom_list.json"), "residential")
    assert len(poster) == 3
    p = poster[0]
    assert p["adress"] == "Furutåvägen 43 C"
    assert (p["ort"], p["omrade"]) == ("Växjö", "Teleborg")
    assert p["hyra"] == 9714 and p["yta"] == 63.8 and p["rum"] == 2
    assert p["inflytt"] == "2026-10-01"

    det = momentum.tolka_detalj(las("mom_det.json"))
    assert det.pop("balkong") in (True, None) and det.pop("uteplats") in (True, None)
    assert det == {"adress": "Furutåvägen 43 C", "ort": "Växjö", "lgh_nr": "1003", "sista_ansokan": "2026-12-26"}


def test_ledigt_lista():
    poster = ledigt.tolka_lista(las("ledigt_lista.html"))
    assert len(poster) == 2
    vx = next(p for p in poster if p["ort"] == "Växjö")
    assert vx["objekt_id"] == "43702-15211"
    assert vx["adress"] == "Bokelundsvägen 6 K"
    assert vx["omrade"] == "Araby"
    assert vx["hyra"] == 9271 and vx["yta"] == 79 and vx["rum"] == 4
    assert vx["inflytt"] == "2027-04-07"
    assert any(p["ort"] != "Växjö" for p in poster)


def test_ledigt_detalj():
    assert ledigt.tolka_detalj(las("ledigt_detalj.html"))["sista_ansokan"] == "2027-01-07"
    assert ledigt.tolka_detalj("<p>Inget datum här</p>") == {"sista_ansokan": None, "balkong": None, "uteplats": None}


def test_heimstaden():
    ut = heimstaden.tolka(las("heim.json"), kalla())
    assert len(ut) == 2
    a = ut[0]
    ar_annons(a)
    assert a["adress"] == "Plogvägen 103" and a["ort"] == "Växjö" and a["omrade"] == "Teleborg"
    assert a["hyra"] == 10386 and a["yta"] == 69 and a["rum"] == 2 and a["lgh_nr"] == "1004"
    assert a["inflytt"] == "2027-01-01" and a["typ"] == "bostad"
    assert a["url"].startswith("https://heimstaden.com/")
    assert heimstaden.tolka(las("heim.json"), kalla(), "student")[0]["typ"] == "student"


def test_homeq():
    d = las("homeq.json")
    namn = {"1516": "MJ Bostad"}
    ut = homeq.tolka(d["results"], kalla(), namn, "Växjö")
    assert all(a["typ"] in ("bostad", "student", "senior", "ungdom") for a in ut)
    assert len(ut) == len([r for r in d["results"] if r["type"] == "individual"])  # projekt hoppas över
    a = next(a for a in ut if a["id"] == "test:301001")
    ar_annons(a)
    assert a["hyresvard"] == "MJ Bostad" and a["adress"] == "Viktor Rydbergsgatan 23"
    assert a["hyra"] == 5010 and a["rum"] == 1 and a["yta"] == 30 and a["inflytt"] is None
    assert a["url"].startswith("https://www.homeq.se/lagenhet/301001")
    okand = homeq.tolka(d["results"], kalla(), {}, "Växjö")
    assert all(x["hyresvard"] is None for x in okand)  # okänt bolag -> saknas, gissas inte


def test_homeq_vardnamn():
    karta = {"companies": {
        "1516": {"name": "MJ Bostad", "logo_key": None, "tier": "base"},
        "2": {"name": "Exempel Fastighets AB", "logo_key": None, "tier": "base"},
        "3": {"name": "Anna Andersson", "logo_key": None, "tier": "base"},  # privatperson sparas inte
        "4": {"name": "Sveaviken PM", "logo_key": None, "tier": "base"},
    }}
    assert homeq.vardnamn(karta) == {"1516": "MJ Bostad", "2": "Exempel Fastighets AB", "4": "Sveaviken PM"}
    karta["companies"]["5"] = {"name": "Lansa", "logo_key": None, "tier": "base"}
    assert homeq.vardnamn(karta, {"Lansa"})["5"] == "Lansa"


def test_sbs():
    ut = smasidor.tolka_sbs(las("sbs.html"), kalla())
    vx = next(a for a in ut if a["ort"] == "Växjö")
    ar_annons(vx)
    assert vx["adress"] == "Gamla Teleborgsvägen 11A" and vx["lgh_nr"] == "1001"
    assert vx["hyra"] == 5322 and vx["yta"] == 29 and vx["rum"] == 1
    assert vx["typ"] == "student" and vx["inflytt"] is None  # "Enligt överenskommelse"


def test_famera():
    ut = smasidor.tolka_famera(las("famera.html"), kalla(bas="https://famera.se"))
    assert len(ut) == 2
    a, b = ut
    ar_annons(a)
    assert (a["adress"], a["ort"], a["omrade"]) == ("Kungsvägen 65 A", "Växjö", None)
    assert (b["adress"], b["ort"], b["omrade"]) == ("Seminarievägen 34", "Växjö", "Hov")
    assert a["hyra"] == 8849 and a["yta"] == 74 and a["rum"] == 2
    assert b["yta"] == 76.6
    assert a["url"] == "https://famera.se/ledig-hyresratt/2-rok-kungsvagen-65-a"


def test_rappe_sparar_inga_kontaktuppgifter():
    ut = smasidor.tolka_rappe(las("rappe.json"), kalla())
    a, b = ut
    assert (a["adress"], a["ort"], a["rum"], a["yta"], a["hyra"]) == ("Hordavägen 1", "Växjö", 1, 22, 3595)
    assert b["ort"] is None and b["hyra"] is None and b["rum"] is None  # saknas -> None, gissas inte
    assert "@" not in json.dumps(ut)


def test_ledigt_hittar_ortfilter():
    html_text = (
        '<span><input data-argtype="recursiveareas" id="a1" data-href="/ledigt/lagenhet?recursiveparentareas=x&amp;filter=1" />'
        '<label for="a1">V&#xE4;xj&#xF6;</label></span>'
        '<span><input data-argtype="recursiveareas" id="a2" data-href="/fel" /><label for="a2">Växjö - Norr</label></span>'
    )
    assert ledigt.hitta_ortfilter(html_text, "Växjö") == "/ledigt/lagenhet?recursiveparentareas=x&filter=1"
    assert ledigt.hitta_ortfilter(html_text, "Kalmar") is None


def test_nordiccare():
    ut = smasidor.tolka_nordiccare(las("nordiccare.html"), kalla(bas="https://www.nordiccare.se"))
    assert len(ut) == 2  # lokalen hoppas över
    a = ut[0]
    assert a["adress"] == "Raskens väg 209 I" and a["ort"] == "Växjö"
    assert a["rum"] == 1 and a["yta"] == 34 and a["hyra"] == 5450 and a["inflytt"] == "2027-03-01"
    assert a["url"] == "https://www.nordiccare.se/lediga-lagenheter/raskens-1rok-4e6145"
    b = ut[1]
    assert b["yta"] == 55.5 and b["inflytt"] is None and b["ort"] == "Kalmar"


def test_batten():
    ut = smasidor.tolka_batten(las("batten.html"), kalla(lista="https://battenfastigheter.se/l/",
                                                          ojaby_gator=["Toragårdsvägen"]))
    assert len(ut) == 4
    for a in ut:
        ar_annons(a)
    a = ut[0]
    assert a["adress"] == "Norrgatan 9F" and a["ort"] == "Växjö"
    assert a["rum"] == 2 and a["yta"] == 28 and a["hyra"] == 7203 and a["inflytt"] == "2027-02-01"
    b = ut[1]
    assert b["adress"] == "Toragårdsvägen 14" and b["ort"] == "Öjaby" and b["hyra"] == 8369
    assert ut[2]["yta"] == 45 and ut[2]["rum"] is None and ut[2]["lgh_nr"] == "1401" and ut[3]["adress"] == "Risingevägen 18" and ut[3]["yta"] == 39.1


def test_varendshem():
    ut = smasidor.tolka_varendshem(las("varendshem.html"), kalla())
    assert len(ut) == 3
    for a in ut:
        ar_annons(a)
    a = ut[0]
    assert a["ort"] == "Växjö" and a["omrade"] == "Bredvik" and a["lgh_nr"] == "5:1303"
    assert a["rum"] == 2 and a["yta"] == 53.5 and a["hyra"] == 8304 and a["inflytt"] == "2027-04-01"
    assert a["adress"] is None  # hämtas från detaljsidan
    assert smasidor.varendshem_adress("<title>Högövägen 5 - 1303 - Värendshem</title>") == "Högövägen 5"


def test_homeq_projekt():
    projekt = {"id": 987, "type": "project", "municipality": "Växjö", "city": "Växjö", "active_ads": 1}
    svar = {"results": [{"id": 1, "type": "individual", "description": "Mörners väg 64E, 35237 - LGH 1407, 15501-E-1407",
                         "references": {"company": 1260}, "rent": 8728, "area": 62.0, "rooms": 3.0,
                         "location": {"lat": 56.89, "lon": 14.79}, "uri": "/lagenhet/1"},
                        {"id": 2, "type": "individual", "description": "Ingen adress här", "references": {}}]}
    ut = homeq.tolka(homeq.projektannonser(projekt, svar), kalla(), {"1260": "P&E Fastighetspartner AB"}, "Växjö")
    assert len(ut) == 2
    assert ut[0]["adress"] == "Mörners väg 64E" and ut[0]["ort"] == "Växjö" and ut[0]["hyra"] == 8728
    assert ut[0]["hyresvard"] == "P&E Fastighetspartner AB" and ut[1]["adress"] is None


def test_qasa():
    import json
    from pathlib import Path
    from vaxjo.kallor import qasa
    hem = json.loads((Path(__file__).parent / "fixtures" / "qasa.json").read_text())["data"]["homeSearch"]["filterHomesOffset"]["nodes"]
    ut = {a["id"]: a for a in qasa.tolka(hem, {"id": "qasa"})}
    assert set(ut) == {"qasa:1488762", "qasa:1496240"}   # bolagens förstahand finns via HomeQ; delade rum tas inte med
    priv = ut["qasa:1488762"]
    assert priv["privat"] is True and priv["hyresvard"] is None    # inget namn för privatkonton
    assert (priv["adress"], priv["ort"], priv["hyra"], priv["rum"], priv["yta"]) == ("Nygatan", "Växjö", 10191, 3.0, 64.0)
    assert priv["inflytt"] == "2027-02-01" and priv["url"] == "https://qasa.com/se/sv/home/1488762"
    assert priv["lat"] is None                                     # Qasas avrundade koordinater används inte
    assert ut["qasa:1496240"]["privat"] is False and ut["qasa:1496240"]["hyresvard"] == "JD Fast AB"


def test_balkong_och_uteplats():
    """Bara källornas egna egenskaper räknas, aldrig fritext."""
    det = momentum.tolka_detalj({"included": [{"displayName": "Inglasad balkong/uterum"}, {"displayName": "Uteplats"}]})
    assert det["balkong"] is True and det["uteplats"] is True
    det = ledigt.tolka_detalj('<p>Två uteplatser</p><div data-cy="object-property-balkong"></div>')
    assert det["balkong"] is True and det["uteplats"] is None
    assert ledigt.tolka_detalj('<div data-cy="object-property-balkong-nej"></div>')["balkong"] is None
    det = homeq.tolka_detalj({"object_ad": {"has_balcony": False, "has_patio": True}, "annat": {"has_balcony": True}})
    assert det["balkong"] is None and det["uteplats"] is True


def test_hogia():
    from vaxjo.kallor import hogia
    poster = las("hogia.json")
    i_kommunen = lambda ort: ort == "Växjö"
    ut = hogia.tolka(poster, kalla(bas="https://bostad.example.se", ort="Växjö"), i_kommunen)
    ar_annons(ut[0])
    a = ut[0]
    assert (a["adress"], a["lgh_nr"], a["typ"], a["hyra"], a["yta"]) == ("Stallvägen 32", "S3203", "student", 3443, 15)
    assert a["inflytt"] == "2027-04-01" and a["url"].startswith("https://bostad.example.se/bostad/p/")
    # Värd i flera städer: bara annonser märkta med en ort i kommunen.
    assert hogia.tolka(poster, kalla(bas="x", ort_i_taggar=True), i_kommunen) == []
    det = hogia.tolka_detalj({"featureTranslations": [[{"languageCode": "sv", "text": "Balkong"}]]})
    assert det == {"balkong": True, "uteplats": None}


def test_cartagena():
    ut = smasidor.tolka_cartagena(las("cartagena.html"), kalla(lista="https://cartagenahem.se/l/"))
    assert len(ut) == 5 and len({a["id"] for a in ut}) == 5
    a = ut[0]
    ar_annons(a)
    assert (a["adress"], a["rum"], a["yta"], a["hyra"], a["inflytt"]) == (
        "Södra Järnvägsgatan 26F", 2, 66.2, 9972, "2027-03-01")


def test_sundberg():
    ut = smasidor.tolka_sundberg(las("sundberg.html"), kalla(lista="https://www.jesab.se/lediga-objekt"))
    assert len(ut) == 1   # kontorslokalen hoppas över
    a = ut[0]
    ar_annons(a)
    assert (a["adress"], a["lgh_nr"], a["rum"], a["yta"], a["hyra"], a["inflytt"]) == (
        "Kungsgatan 15A", "1101", 1, 18, 4790, "2026-12-01")


def test_hyreshuset():
    ut = smasidor.tolka_hyreshuset(las("hyreshuset.html"), kalla(lista="https://www.hyreshuset.net/"))
    vaxjo = [a for a in ut if a["ort"] == "Växjö"]
    assert [(a["adress"], a["rum"], a["yta"]) for a in vaxjo] == [
        ("Londonvägen 1", 4, 89), ("Londonvägen 1", 3, 80), ("Londonvägen 1", 3, 74), ("Londonvägen 1", 2, 62)]
    ar_annons(vaxjo[0])
    assert vaxjo[0]["omrade"] == "Teleborg" and vaxjo[0]["hyra"] is None and vaxjo[0]["balkong"] is None
    assert {a["ort"] for a in ut} == {"Växjö", "Karlskrona"}
    with pytest.raises(RuntimeError):
        smasidor.tolka_hyreshuset("<h4>Något annat</h4>", kalla(lista="x"))


def test_hsb():
    k = kalla(lista="https://www.hsb.se/sok-bostad/sok-hyresratter/kronoberg/vaxjo/")
    ut = smasidor.tolka_hsb(las("hsb.html"), k)   # kort från Borås: inget var ledigt i Växjö
    a = ut[0]
    ar_annons(a)
    assert len(ut) == 2 and a["url"].startswith("https://www.hsb.se/sok-bostad/")
    assert (a["adress"], a["ort"], a["rum"], a["yta"], a["hyra"]) == ("Döbelnsgatan 105", "Borås", 2, 58, 10107)
    assert (a["inflytt"], a["sista_ansokan"], a["balkong"]) == ("2027-03-01", "2026-12-27", True)
    assert smasidor.tolka_hsb('<div id="show-rentals"></div>', k) == []
    with pytest.raises(RuntimeError):
        smasidor.tolka_hsb("<p>ny sida</p>", k)


def test_evedalum():
    ut = smasidor.tolka_evedalum(las("evedalum.json"), kalla(webbplats="https://www.evedalum.se"))
    a = ut[0]
    ar_annons(a)
    assert (a["adress"], a["lgh_nr"], a["ort"], a["hyra"], a["balkong"]) == (
        "Storgatan 10B", "1201", "Alvesta", 5100, True)


def test_axcell():
    ut = smasidor.tolka_axcell(las("axcell.html"), kalla(lista="https://axcell.se/l"))
    a = ut[0]
    ar_annons(a)
    assert (a["adress"], a["lgh_nr"], a["ort"], a["rum"], a["yta"], a["hyra"]) == (
        "Köpmansgatan 7", "1104", "Värnamo", 4, None, 11085)


def test_haglinds():
    ut = smasidor.tolka_haglinds(las("haglinds.html"), kalla(lista="https://haglinds.se/sok-ledigt/"))
    ar_annons(ut[0])
    assert ut[0]["adress"] == "Bäckgatan/storgatan" and ut[0]["yta"] == 175
    assert smasidor.tolka_haglinds('<section id="bostad"><p>Inga</p></section>', kalla(lista="x")) == []


def test_bevakning():
    class K:
        def __init__(self, t): self.t = t
        def text(self, url): return self.t
    k = {"namn": "Edberg", "lista": "x", "tomt_nar": "inga lediga"}
    assert smasidor.hamta_bevakning(K("<p>Just nu har vi inga lediga</p>"), k, {}, None) == []
    with pytest.raises(RuntimeError):
        smasidor.hamta_bevakning(K("<p>Ledig tvåa</p>"), k, {}, None)


def test_gbj():
    ut = smasidor.tolka_gbj(las("gbj.html"))
    assert len(ut) == 11
    a = next(p for p in ut if "Rydberg" in p["adress"])
    assert (a["adress"], a["lgh_nr"], a["ort"], a["inflytt"]) == ("Viktor Rydbergsgatan 11", "0902", "Växjö", "2026-07-01")
    d = smasidor.gbj_detalj(las("gbj_detalj.html"))
    assert d == {"homeq": "264206", "rum": 1, "yta": 27.5, "hyra": 3856}
    with pytest.raises(RuntimeError):
        smasidor.tolka_gbj("<html>verifierar att du är en människa</html>")


def test_qasa_blandad_ordning_tappar_inga_annonser():
    from vaxjo.kallor import qasa

    class Klient:
        sidor = [["1", "2"], ["2"], ["3", "1"]]   # andra sidan upprepar en annons; på nästa varv kommer den tredje

        def json(self, *a, **kw):
            hem = [{"id": i, "landlord": {}} for i in self.sidor.pop(0)]
            return {"data": {"homeSearch": {"filterHomesOffset": {"totalCount": 3, "nodes": hem}}}}

    assert [a["id"] for a in qasa.hamta(Klient(), {"id": "qasa", "omrade": []}, {}, None)] == ["qasa:1", "qasa:2", "qasa:3"]


def test_momentum_forlanger_ansokan_och_tal_borttagen_annons(monkeypatch):
    from vaxjo.natverk import HamtFel
    monkeypatch.setattr(momentum, "idag", lambda: "2026-12-24")

    class Klient:
        def json(self, url, **kw):
            if url.endswith("app-settings.json"):
                return {"apiBaseUrl": "https://api", "xApiKey": "x"}
            if "?type=" in url:
                return {"count": 2, "items": [{"id": "a"}, {"id": "b"}]}
            if url.endswith("/b"):
                raise HamtFel("borta", 404)
            return {"location": {"address": {"city": "VÄXJÖ"}}, "application": {"openTo": "/Date(1798412340000)/"}}

    cache = {"a": {"ort": "Växjö", "sista_ansokan": "2026-12-23", "hamtad": "2026-12-20"}}
    kalla = {"id": "v", "hyresvard": "V", "minasidor": "https://m", "typer": {"residential": "bostad"}}
    ut = momentum.hamta(Klient(), kalla, cache, lambda ort: ort == "Växjö")
    assert [(a["id"], a["sista_ansokan"]) for a in ut] == [("v:a", "2026-12-27")]




def test_homeq_vard_och_adress_fran_detaljen():
    svar = {"object_ad": {"landlord_company": "MJ Bostad", "street": "Vintervägen", "street_number": "2 B"}}
    det = homeq.tolka_detalj(svar)
    assert (det["hyresvard"], det["adress"]) == ("MJ Bostad", "Vintervägen 2 B")
    svar["object_ad"]["landlord_company"] = "Anna Andersson"
    assert homeq.tolka_detalj(svar)["hyresvard"] is None       # privatperson sparas inte
    svar["object_ad"]["landlord_company"] = "SBB"
    assert homeq.tolka_detalj(svar, {"SBB"})["hyresvard"] == "SBB"


def test_rappe_uppgifter_i_lopande_text():
    def post(titel, text):
        return {"id": 1, "link": "https://r", "title": {"rendered": titel}, "content": {"rendered": text}}
    a, b = smasidor.tolka_rappe([
        post("Ljus 5:a mitt i city", "<p>Hyr en 5:a på attraktiva Sandgärdsgatan 12 – mitt i city. 140 m². Hyran är 15 007 kr/månad.</p>"),
        post("Fästampen, ca 80 m2", "<p>Den består av 3 rum och kök. Hyran är 6350 kr/månad. Inflyttning 270101.</p>")], kalla())
    assert (a["adress"], a["rum"], a["hyra"], a["yta"]) == ("Sandgärdsgatan 12", 5, 15007, 140)
    assert (b["adress"], b["rum"], b["hyra"], b["inflytt"]) == ("Fästampen, ca 80 m2", 3, 6350, "2027-01-01")


class Sida:
    """Klient som alltid svarar med samma sida."""
    def __init__(self, html_text):
        self.html_text, self.varningar = html_text, []

    def text(self, url):
        return self.html_text

    def varna(self, text):
        self.varningar.append(text)


def test_ombyggd_sida_tolkas_inte_som_inget_ledigt():
    k = kalla(lista="https://x", sidtext="Lediga lägenheter", radtext="Hyra:")
    assert smasidor.las_lista(Sida("<h1>Lediga  lägenheter</h1>"), k, lambda h, k: []) == []
    with pytest.raises(RuntimeError):
        smasidor.las_lista(Sida("<h1>Välkommen</h1>"), k, lambda h, k: [])
    full = Sida("<h1>Lediga lägenheter</h1> Hyra: 1 Hyra: 2")
    with pytest.raises(RuntimeError):
        smasidor.las_lista(full, k, lambda h, k: [])
    assert smasidor.las_lista(full, k, lambda h, k: ["en"]) == ["en"] and full.varningar


def test_ledigt_jamfor_med_sidans_antal():
    k = kalla(bas="https://x")
    with pytest.raises(RuntimeError):
        ledigt.hamta(Sida("<title>Lediga lägenheter</title> 23 Träffar"), k, {}, lambda ort: True)
    tom = Sida("<title>Lediga lägenheter</title> 0 Träff")
    assert ledigt.hamta(tom, k, {}, lambda ort: True) == [] and not tom.varningar
    with pytest.raises(RuntimeError):   # ingen räknare och inga annonser: listan ritas av JavaScript
        ledigt.hamta(Sida("<title>Lediga lägenheter</title>"), k, {}, lambda ort: True)
    assert ledigt.tolka_detalj("<p>Sista anmälningsdag 2027-01-13</p>")["sista_ansokan"] == "2027-01-13"


def test_ledigt_json_lista():
    k = kalla(bas="https://minasidor.example.se")
    i_kommunen = lambda ort: ort == "Växjö"
    svar = las("nivika.json")
    [a] = ledigt.tolka_json({**svar, "data": json.dumps(svar["data"])}, k, i_kommunen)   # källan skickar en sträng
    ar_annons(a)
    assert (a["id"], a["adress"], a["ort"], a["lgh_nr"]) == ("test:30801-01-01-2309", "Hejaregatan 5F", "Växjö", "2309")
    assert (a["rum"], a["yta"], a["hyra"]) == (1, 29, 5445)
    assert (a["inflytt"], a["sista_ansokan"]) == ("2027-04-01", "2027-01-07")
    assert a["url"] == "https://minasidor.example.se/ledigt/detalj/id/30801-01-01-2309" and a["lat"] and a["lon"]
    with pytest.raises(RuntimeError):
        ledigt.tolka_json({"status": "error", "data": "[]"}, k, i_kommunen)


def test_hofspark():
    assert smasidor.hofspark_hus_med_ledigt(las("hofspark_projekt.json")) == [7, 8, 9]
    a = smasidor.tolka_hofspark(las("hofspark_hus.json"), kalla(lista="https://hofspark.se/x"))
    for x in a:
        ar_annons(x)
    assert len(a) == 2                      # uthyrda och dubbletter (två vyer) är borta
    x = next(x for x in a if x["lgh_nr"] == "E1705")
    assert (x["rum"], x["yta"], x["hyra"], x["inflytt"]) == (4, 107, 14700, "2027-02-01")
    assert x["typ"] == "senior" and x["adress"] == "Bergövägen"


