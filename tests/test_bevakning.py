import json
import shutil
import subprocess
from pathlib import Path

import pytest

from vaxjo import bevakning

ROT = Path(__file__).parent.parent


def annons(namn, tid, **falt):
    return {"adress": namn, "omrade": None, "ort": "Växjö", "hyresvard": "X", "rum": 2, "yta": 50.5, "hyra": 6000,
            "lat": None, "lon": None, "tatort": True, "typ": "bostad", "url": "https://x.example/a",
            "kallor": [{"namn": "X"}], "forst_sedd_tid": tid, **falt}


T1, T2 = "2026-12-28T06:00:00+00:00", "2026-12-28T09:00:00+00:00"
DATA = {"uppdaterad": T2, "annonser": [annons("Ny 1", T2), annons("Förra 2", T1), annons("Utan 3", None),
                                       annons("Dyr 4", T2, hyra=9000)]}


def test_bara_nya_som_passar():
    namn = lambda senast: [a["adress"] for a in bevakning.nya_traffar(DATA, {"hyra": 7000}, senast)]
    assert namn(None) == ["Ny 1"]   # första gången: bara den här hämtningens
    assert namn("2026-12-28T03:00:00+00:00") == ["Ny 1", "Förra 2"]   # efter ett missat utskick
    assert namn(T2) == []


@pytest.fixture
def miljo(tmp_path, monkeypatch):
    monkeypatch.setattr(bevakning, "DATA", tmp_path)
    (tmp_path / "cache").mkdir()
    (tmp_path / "annonser.json").write_text(json.dumps(DATA), encoding="utf-8")
    monkeypatch.setenv("RESEND_API_KEY", "nyckel")
    monkeypatch.setenv("MAIL_TILL", "a@example.com")
    monkeypatch.setenv("BEVAKNING_FILTER", '{"hyra": 7000}')
    return tmp_path / "cache" / "bevakning.json"


def test_skickar_och_minns(miljo, monkeypatch, capsys):
    brev = []
    monkeypatch.setattr(bevakning, "skicka", lambda nyckel, till, innehall: brev.append(innehall))
    bevakning.main([])
    bevakning.main([])
    assert [b["subject"] for b in brev] == ["1 ny lägenhet i Växjö"]
    assert "Ny 1" in brev[0]["text"] and "50,5 m²" in brev[0]["html"]
    assert json.loads(miljo.read_text())["senast"] == T2
    assert capsys.readouterr().out == ""   # ingen felrapport


def test_fel_rapporteras_utan_adress_och_forsoks_igen(miljo, monkeypatch, capsys):
    class Svar:
        status_code, text = 403, "only to a@example.com"

    monkeypatch.setattr(bevakning.requests, "post", lambda *a, **k: Svar())
    assert bevakning.main([]) == 0
    ut = capsys.readouterr().out
    assert "403" in ut and "@" not in ut
    assert not miljo.exists()


def test_utan_installning_skickas_inget(miljo, monkeypatch, capsys):
    monkeypatch.setenv("BEVAKNING_FILTER", "")
    monkeypatch.setattr(bevakning, "skicka", lambda *a: pytest.fail("skickade"))
    assert bevakning.main([]) == 0 and not miljo.exists() and capsys.readouterr().out == ""


FILTER = [{}, {"var": "tatort", "rum_min": "2", "rum_max": "3", "hyra": 8000}, {"var": "ovriga"},
          {"typ": "student", "utemiljo": "on"}, {"avstand": 1.5, "yta_min": 40, "yta_max": 70},
          {"sok": "kungsvägen växjö"}, {"sok": "2 b"}, {"sok": "privat"}]


@pytest.mark.skipif(not shutil.which("node"), reason="node saknas")
def test_samma_traffar_som_sajtens_filter():
    skript = """
const fs = require("fs");
const s = fs.readFileSync("site/app.js", "utf8");
const bit = (fran, till) => s.slice(s.indexOf(fran), s.indexOf(till));
eval(bit("const CENTRUM", "const km =") + bit("function passar", "function filtrera")
  + "const harPos = (a) => a.lat !== null && a.lat !== undefined;"
  + "var a = JSON.parse(fs.readFileSync('data/annonser.json', 'utf8')).annonser;"
  + "console.log(JSON.stringify(JSON.parse(process.argv[1]).map((f) => a.filter((x) => passar(x, f)).map((x) => x.id))))");
"""
    r = subprocess.run(["node", "-e", skript, json.dumps(FILTER)], cwd=ROT, capture_output=True, text=True, check=True)
    annonser = json.loads((ROT / "data" / "annonser.json").read_text(encoding="utf-8"))["annonser"]
    assert json.loads(r.stdout) == [[a["id"] for a in annonser if bevakning.passar(a, f)] for f in FILTER]
