"""SCB-urvalet testas mot påhittade svar i API:ts format (inga riktiga uppgifter)."""
from vaxjo.scb import ar_personnummer, bygg_vardar, valj_arbetsstallen


def ae(nr, gren="68201", stat="1", gata="Storgatan 1", ort="VÄXJÖ", sparr=2):
    return {
        "peOrgNr": nr, "primarNaringsgren": {"naringsgren": gren}, "aeStat": stat,
        "belagenhetsadress": {"bGatuAdress": gata, "bPostOrt": ort}, "reklamSparrTyp": sparr,
    }


def test_personnummer_kanns_igen():
    assert ar_personnummer("198001011234")
    assert ar_personnummer("8001011234")
    assert not ar_personnummer("165560000001")
    assert not ar_personnummer("5560000001")
    assert not ar_personnummer("7696000000")


def test_urval_och_bolag():
    lista = [
        ae("165560000001"),
        ae("165560000001", gata="Lillgatan 2", sparr=1),
        ae("165560000002", gren="47110"),            # fel bransch
        ae("165560000003", stat="2"),                # ej verksam
        ae("198001011234"),                          # personnummer
        ae("165560000004"),                          # enskild näringsidkare
    ]
    valda = valj_arbetsstallen(lista, {"68201"}, {"1"})
    assert {a["peOrgNr"] for a in valda} == {"165560000001", "165560000004"}

    je = {
        "165560000001": {"orgNr": "5560000001", "namn": "Exempel Bostäder AB", "jurform": "49", "reklamSparrTyp": 2},
        "165560000004": {"orgNr": "5560000004", "namn": "Någon Persons Firma", "jurform": "10", "reklamSparrTyp": 2},
    }
    vardar = bygg_vardar(valda, je, {"49": "Övriga aktiebolag", "10": "Enskild näringsidkare"},
                         {"1": "Har frånsagt sig reklam", "2": "Tar emot reklam"}, {"10"}, {"556000-0001": {"webbplats": "https://example.se"}})
    assert len(vardar) == 1
    v = vardar[0]
    assert v["orgnr"] == "556000-0001" and v["namn"] == "Exempel Bostäder AB"
    assert v["adresser"] == ["Lillgatan 2, VÄXJÖ", "Storgatan 1, VÄXJÖ"]
    assert v["reklamsparr"] == "Har frånsagt sig reklam"
    assert v["webbplats"] == "https://example.se" and v["granskad"] is True
    assert "tel" not in v and "epost" not in v
    assert v["anstallda"] is None and v["benamningar"] == []


def test_anstallda_och_benamning():
    je = {"165560000001": {"orgNr": "5560000001", "namn": "X AB", "jurform": "49", "reklamSparrTyp": 2, "anstKl": "1"}}
    a = {**ae("165560000001"), "ben": "Xhem  Uthyrning"}
    v = bygg_vardar([a, ae("165560000001")], je, {"49": "Övriga aktiebolag"}, {"2": "Tar emot reklam"}, set(), {},
                    {"1": "1-4 anställda"})[0]
    assert v["anstallda"] == "1-4 anställda" and v["benamningar"] == ["Xhem Uthyrning"]


def test_tar_emot_reklam_ar_ingen_sparr():
    je = {"165560000001": {"orgNr": "5560000001", "namn": "X AB", "jurform": "49", "reklamSparrTyp": 2}}
    v = bygg_vardar([ae("165560000001")], je, {"49": "Övriga aktiebolag"},
                    {"1": "Har frånsagt sig reklam", "2": "Tar emot reklam"}, set(), {})
    assert v[0]["reklamsparr"] is None
