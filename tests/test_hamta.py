"""Tester för hämtningens körordning (inga nätanrop)."""
import json
import threading
import time

from vaxjo import hamta
from vaxjo.kallor import momentum


def kor(monkeypatch, tmp_path, kallor, plattformar):
    monkeypatch.setattr(hamta, "DATA", tmp_path)
    monkeypatch.setattr(hamta, "PLATTFORMAR", plattformar)
    monkeypatch.setattr(hamta, "las_config", lambda: {
        "kommun_orter": ["Växjö"],
        "standard": {"paus_sekunder": 0, "tomma_svar_godtas_efter": 3},
        "kallor": kallor,
    })
    assert hamta.main([]) == 0
    return json.loads((tmp_path / "status.json").read_text(encoding="utf-8"))


def test_plattformar_samtidigt_men_samma_plattform_i_tur_och_ordning(monkeypatch, tmp_path):
    mote = threading.Barrier(2, timeout=5)  # släpper bara om a och b verkligen kör samtidigt
    aktiva, ordning = [], []

    def a(klient, kalla, cache, i_kommunen):
        assert not aktiva, "två källor på samma plattform kördes samtidigt"
        aktiva.append(kalla["id"])
        if kalla["id"] == "a1":
            mote.wait()
        time.sleep(0.02)
        ordning.append(kalla["id"])
        aktiva.remove(kalla["id"])
        return [{"id": kalla["id"]}]

    def b(klient, kalla, cache, i_kommunen):
        mote.wait()
        return [{"id": "b1"}]

    status = kor(monkeypatch, tmp_path, [
        {"id": "a1", "plattform": "a"}, {"id": "b1", "plattform": "b"}, {"id": "a2", "plattform": "a"},
    ], {"a": a, "b": b})
    assert ordning == ["a1", "a2"]
    assert {k: (v["antal"], v["fel"]) for k, v in status.items()} == {
        "a1": (1, None), "a2": (1, None), "b1": (1, None)}


def test_fel_i_en_kalla_stoppar_inte_andra_och_ingen_status_tappas(monkeypatch, tmp_path):
    def bra(klient, kalla, cache, i_kommunen):
        return [{"id": kalla["id"]}]

    def trasig(klient, kalla, cache, i_kommunen):
        raise RuntimeError("trasig")

    kallor = [{"id": f"k{i}", "plattform": f"p{i}"} for i in range(20)] + [{"id": "efter", "plattform": "p0"}]
    status = kor(monkeypatch, tmp_path, kallor, {f"p{i}": bra if i else trasig for i in range(20)})
    assert len(status) == 21
    assert "trasig" in status["k0"]["fel"] and "trasig" in status["efter"]["fel"]
    assert all(status[f"k{i}"]["antal"] == 1 for i in range(1, 20))


def test_momentum_hamtar_inte_om_kanda_objekt_utanfor_kommunen():
    class Klient:
        detaljer = []

        def json(self, url, **kw):
            if url.endswith("app-settings.json"):
                return {"apiBaseUrl": "https://api.test/", "xApiKey": "x"}
            if "?type=" in url:
                return {"count": 2, "items": [{"id": "gavle", "displayName": "A 1"}, {"id": "vaxjo", "displayName": "B 1"}]}
            self.detaljer.append(url.rsplit("/", 1)[1])
            return {"location": {"address": {"address": "B 1", "city": "Växjö"}}}

    klient = Klient()
    # Äldre cache utan balkonguppgift: bara objektet i kommunen ska kompletteras.
    cache = hamta.SparadCache({"gavle": {"ort": "Gävle"}, "vaxjo": {"ort": "Växjö"}})
    kalla = {"id": "k2a", "hyresvard": "K2A", "minasidor": "https://ms.test", "typer": {"residential": "bostad"}}
    ut = momentum.hamta(klient, kalla, cache, lambda ort: ort == "Växjö")
    assert klient.detaljer == ["vaxjo"]
    assert [a["id"] for a in ut] == ["k2a:vaxjo"]
    assert "gavle" in cache.rensad()  # minns att det ligger utanför, så att det inte slås upp nästa gång


def test_uppgift_som_forsvinner_ger_varning_tills_den_ar_tillbaka():
    st = {}
    med = [{"adress": "A 1", "hyra": 5000}] * 4
    utan = [{"adress": "A 1", "hyra": None}] * 4
    assert hamta.tappade_falt(st, med) == []
    assert hamta.tappade_falt(st, utan) == ["hyra"] and hamta.tappade_falt(st, utan) == ["hyra"]
    assert hamta.tappade_falt(st, med) == []


def test_sparrsida_och_teckenkodning(monkeypatch):
    import pytest
    from vaxjo.natverk import HamtFel, Klient

    class Svar:
        status_code, encoding, headers = 200, "ISO-8859-1", {"Content-Type": "text/html"}
        innehall = "Lägenheter".encode()

        @property
        def text(self):
            return self.innehall.decode(self.encoding)

    klient = Klient(paus=0)
    monkeypatch.setattr(klient, "hamta", lambda metod, url, **kw: Svar())
    assert klient.text("https://x") == "Lägenheter"
    Svar.innehall = b"<title>One moment, please...</title>"
    with pytest.raises(HamtFel):
        klient.text("https://x")


def test_orten_gommer_inget_hos_vard_med_bara_bostader_i_kommunen():
    cfg = {"kommun_orter": ["Växjö"]}
    vanlig, bara = hamta.kommunfilter(cfg, {}), hamta.kommunfilter(cfg, {"endast_kommun": True})
    assert vanlig("växjö ") and not vanlig("Tjureda") and not vanlig(None)
    assert bara("Tjureda") and bara(None)
