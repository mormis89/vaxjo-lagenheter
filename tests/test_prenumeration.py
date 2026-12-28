import shutil
import subprocess
from pathlib import Path

import pytest

ROT = Path(__file__).parent.parent


def filterlogik(fil: str) -> str:
    text = (ROT / fil).read_text(encoding="utf-8")
    return text[text.index("// --- filterlogik"):text.index("// --- slut filterlogik ---")]


def test_samma_filter_som_sajten():
    """Mejlen ska innehålla samma annonser som filtret på sajten visar."""
    assert filterlogik("prenumeration/Kod.gs") == filterlogik("site/app.js")


@pytest.mark.skipif(not shutil.which("node"), reason="node saknas")
def test_anmalan_utskick_och_avslut():
    r = subprocess.run(["node", str(ROT / "tests" / "prenumeration.js")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
