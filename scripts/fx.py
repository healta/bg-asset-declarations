"""Build data/fx.json: year-end exchange rates (BGN per 1 unit of currency).

Source: the ECB euro foreign exchange reference rates history
(https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.zip). The lev is
pegged to the euro at 1.95583, so BGN per X = 1.95583 / (X per EUR).
For each year the last published rate of the year is used (holdings in the
declarations are stated as of 31 December).
"""

from __future__ import annotations

import csv
import io
import json
import subprocess
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.zip"
BGN_PER_EUR = 1.95583


def main() -> None:
    req = urllib.request.Request(URL, headers={"User-Agent": "bg-asset-declarations/1.0"})
    try:
        blob = urllib.request.urlopen(req, timeout=60).read()
    except urllib.error.URLError:
        # Python's OpenSSL does not fetch missing intermediate certificates;
        # curl on Windows (Schannel) does.
        blob = subprocess.run(["curl", "-sSLf", URL], check=True, capture_output=True).stdout
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        text = z.read(z.namelist()[0]).decode("utf-8")
    rows = list(csv.DictReader(io.StringIO(text)))
    rows.sort(key=lambda r: r["Date"])
    year_end: dict[str, dict[str, float]] = {}
    for r in rows:
        year = r["Date"][:4]
        if year < "2005":
            continue
        rates = year_end.setdefault(year, {})
        for cur, v in r.items():
            cur = cur.strip()
            if cur in ("Date", "") or not v or v.strip() in ("N/A", ""):
                continue
            rates[cur] = round(BGN_PER_EUR / float(v), 6)  # later dates overwrite earlier ones
    for rates in year_end.values():
        rates["EUR"] = BGN_PER_EUR
        rates["BGN"] = 1.0
    out = ROOT / "data" / "fx.json"
    out.write_text(json.dumps({"source": URL, "bgn_per_eur": BGN_PER_EUR, "year_end_bgn_per_unit": year_end},
                              indent=1, sort_keys=True), encoding="utf-8")
    print(f"wrote {out} with {len(year_end)} years")


if __name__ == "__main__":
    main()
