"""Väljer och kör tester efter ändrade filer.

Kör: python scripts/snabbtest.py [jämförelse-ref]   (standard: HEAD~1)
Skriver "rok=true/false" till $GITHUB_OUTPUT så att CI vet om röktestet behövs.
"""
from __future__ import annotations

import os
import subprocess
import sys

ALLA = "ALLA"
REGLER = [
    # (prefix, tester)
    ("vaxjo/kallor/", ["tests/test_tolkare.py"]),
    ("tests/fixtures/", ["tests/test_tolkare.py"]),
    ("vaxjo/sla_ihop.py", ["tests/test_sla_ihop.py"]),
    ("vaxjo/scb.py", ["tests/test_scb.py"]),
    ("prenumeration/", ["tests/test_prenumeration.py"]),
    ("site/app.js", ["tests/test_prenumeration.py"]),
    ("tests/prenumeration.js", ["tests/test_prenumeration.py"]),
    ("vaxjo/modell.py", [ALLA]),
    ("vaxjo/hamta.py", [ALLA]),
    ("vaxjo/natverk.py", [ALLA]),
    ("config/", [ALLA]),
    ("requirements", [ALLA]),
    (".github/", [ALLA]),
    ("pytest.ini", [ALLA]),
]
ROK = ("site/", "vaxjo/bygg.py", "tests/roktest.mjs", "package", "data/annonser.json", ".github/")


def andrade(ref: str) -> list[str]:
    try:
        ut = subprocess.run(["git", "diff", "--name-only", ref, "HEAD"], check=True, capture_output=True, text=True)
        return [r for r in ut.stdout.splitlines() if r]
    except subprocess.CalledProcessError:
        return [".github/"]  # okänd historik: kör allt


def valj(filer: list[str]) -> tuple[list[str], bool]:
    valda: set[str] = set()
    for f in filer:
        if f.startswith("tests/test_") and f.endswith(".py"):
            valda.add(f)
        for prefix, tester in REGLER:
            if f.startswith(prefix):
                valda.update(tester)
    rok = any(f.startswith(ROK) for f in filer)
    return (["tests"] if ALLA in valda else sorted(valda)), rok


def main() -> int:
    filer = andrade(sys.argv[1] if len(sys.argv) > 1 else "HEAD~1")
    tester, rok = valj(filer)
    print(f"Ändrade filer: {len(filer)}. Tester: {tester or 'inga'}. Röktest: {'ja' if rok else 'nej'}.")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"rok={'true' if rok else 'false'}\n")
    if not tester:
        return 0
    return subprocess.run([sys.executable, "-m", "pytest", *tester]).returncode


if __name__ == "__main__":
    sys.exit(main())
