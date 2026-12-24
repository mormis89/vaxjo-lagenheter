"""HTTP-klient som är snäll mot källorna: paus per värd, Retry-After och omförsök."""
from __future__ import annotations

import time
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse

import requests

ANVANDARAGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/130.0 Safari/537.36 vaxjo-lagenheter (privat bruk)"
)


class HamtFel(Exception):
    """Ett anrop misslyckades även efter omförsök. `status` är HTTP-koden, om det kom något svar."""

    def __init__(self, text: str, status: int | None = None):
        super().__init__(text)
        self.status = status

    @property
    def borttagen(self) -> bool:
        return self.status in (404, 410)


class Klient:
    def __init__(self, paus: float = 1.0, forsok: int = 3, timeout: float = 25.0):
        self.paus = paus
        self.max_forsok = forsok
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers["User-Agent"] = ANVANDARAGENT
        self._senast: dict[str, float] = {}
        self.anrop = 0
        self.forsok = 0

    def _vanta(self, host: str) -> None:
        sedan = time.monotonic() - self._senast.get(host, 0.0)
        if sedan < self.paus:
            time.sleep(self.paus - sedan)

    @staticmethod
    def _retry_after(svar: requests.Response) -> float | None:
        varde = svar.headers.get("Retry-After")
        if not varde:
            return None
        try:
            return max(0.0, float(varde))
        except ValueError:
            try:
                return max(0.0, parsedate_to_datetime(varde).timestamp() - time.time())
            except (TypeError, ValueError):
                return None

    def hamta(self, metod: str, url: str, **kw) -> requests.Response:
        host = urlparse(url).netloc
        kw.setdefault("timeout", self.timeout)
        senaste_fel, status = "", None
        for forsok in range(1, self.max_forsok + 1):
            self._vanta(host)
            self.anrop += 1
            self.forsok += 1
            try:
                svar = self.session.request(metod, url, **kw)
            except requests.RequestException as fel:
                senaste_fel = f"{type(fel).__name__}: {fel}"
                svar, status = None, None
            finally:
                self._senast[host] = time.monotonic()
            if svar is not None:
                if svar.status_code < 400:
                    return svar
                status = svar.status_code
                senaste_fel = f"HTTP {status}"
                if svar.status_code not in (429, 500, 502, 503, 504):
                    break
                vanta = self._retry_after(svar)
                if vanta is not None:
                    if vanta > 120:
                        break
                    time.sleep(vanta)
                    continue
            if forsok < self.max_forsok:
                time.sleep(2 ** forsok)
        raise HamtFel(f"{metod} {url}: {senaste_fel}", status)

    def text(self, url: str, **kw) -> str:
        svar = self.hamta("GET", url, **kw)
        svar.encoding = svar.encoding or "utf-8"
        return svar.text

    def json(self, url: str, metod: str = "GET", **kw):
        return self.hamta(metod, url, **kw).json()
