"""Download the public register of asset declarations from register.cacbg.bg.

The register of the Anti-Corruption Commission (КПК) publishes one folder per
publication batch (e.g. ``2025``, ``2025y``, ``2024f1``). Each folder holds a
``list.xml`` index (Category > Institution > Person > Position > Declaration)
and one XML file per declaration.

Usage:
    python scripts/fetch.py index          # folder list + every list.xml
    python scripts/fetch.py decls          # every declaration XML (resumable)
    python scripts/fetch.py all            # both

Declarations are stored gzipped under data/raw/decl/<2 chars>/<file>.gz,
keyed by the file name (a GUID, shared when the same declaration appears in
several folders), so each one is downloaded once.
"""

from __future__ import annotations

import argparse
import gzip
import http.client
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from xml.etree import ElementTree as ET

HOST = "register.cacbg.bg"
ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
LISTS = RAW / "lists"
DECL = RAW / "decl"
USER_AGENT = "bg-asset-declarations/1.0 (public-register archiver)"

_local = threading.local()


class RateLimiter:
    """Space request starts evenly; the server answers bursts with HTTP 403."""

    def __init__(self, per_second: float):
        self.interval = 1.0 / per_second
        self.lock = threading.Lock()
        self.next = time.monotonic()

    def wait(self) -> None:
        with self.lock:
            now = time.monotonic()
            t = max(now, self.next)
            self.next = t + self.interval
        if t > now:
            time.sleep(t - now)


LIMIT = RateLimiter(13)


def _conn() -> http.client.HTTPSConnection:
    c = getattr(_local, "conn", None)
    if c is None:
        c = http.client.HTTPSConnection(HOST, timeout=60)
        _local.conn = c
    return c


def get(path: str, retries: int = 8) -> bytes:
    """GET https://HOST/path over a per-thread keep-alive connection."""
    last: Exception | None = None
    for attempt in range(retries):
        LIMIT.wait()
        try:
            c = _conn()
            c.request("GET", path, headers={"User-Agent": USER_AGENT, "Connection": "keep-alive"})
            r = c.getresponse()
            body = r.read()
            if r.status == 200:
                return body
            if r.status == 404:
                raise FileNotFoundError(path)
            last = RuntimeError(f"HTTP {r.status} for {path}")
        except FileNotFoundError:
            raise
        except Exception as e:  # network error: drop the connection and retry
            last = e
            try:
                _local.conn.close()
            except Exception:
                pass
            _local.conn = None
        time.sleep(min(60, 3 * 2 ** attempt))
    raise RuntimeError(f"giving up on {path}: {last}")


def write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_bytes(data)
    os.replace(tmp, path)


# --------------------------------------------------------------------------- index

def fetch_index() -> list[dict]:
    html = get("/").decode("utf-8-sig")
    folders = []
    section = "annual"
    # The page lists the "per year" folders first, then a block titled
    # "Публикуване в края на годината" (published at the end of the year).
    for m in re.finditer(r'(Публикуване в края на годината)|<a href="([^"/]+)/index\.html">(.*?)</a>', html, re.S):
        if m.group(1):
            section = "year_end"
            continue
        label = re.sub(r"\s+", " ", re.sub(r"&raquo;|&nbsp;", " ", m.group(3))).strip()
        folders.append({"folder": m.group(2), "label": label, "section": section})
    LISTS.mkdir(parents=True, exist_ok=True)
    for f in folders:
        data = get(f"/{f['folder']}/list.xml")
        write_atomic(LISTS / f"{f['folder']}.xml", data)
        print(f"list {f['folder']:10s} {len(data):>9,d} bytes  {f['label']}", flush=True)
    (RAW / "folders.json").write_text(json.dumps(folders, ensure_ascii=False, indent=1), encoding="utf-8")
    return folders


def build_manifest() -> list[dict]:
    """Flatten every list.xml into one row per (folder, declaration file, person, position)."""
    folders = json.loads((RAW / "folders.json").read_text(encoding="utf-8"))
    rows = []
    for f in folders:
        root = ET.parse(LISTS / f"{f['folder']}.xml").getroot()
        for cat in root.iter("Category"):
            for inst in cat.iter("Institution"):
                for person in inst.iter("Person"):
                    pname = (person.findtext("Name") or "").strip()
                    for pos in person.iter("Position"):
                        posname = (pos.findtext("Name") or "").strip()
                        for d in pos.iter("Declaration"):
                            file = (d.findtext("xmlFile") or "").strip()
                            rows.append({
                                "folder": f["folder"],
                                "category": (cat.get("Name") or "").strip(),
                                "institution": (inst.get("Name") or "").strip(),
                                "person": pname,
                                "position": posname,
                                "sent": (d.findtext("Sent") or "").strip() == "True",
                                "title": (d.findtext("Title") or "").strip(),
                                "file": file if len(file) > 2 else "",
                            })
    (RAW / "manifest.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    return rows


# --------------------------------------------------------------------------- declarations

def decl_path(file: str) -> Path:
    return DECL / file[:2].upper() / (file + ".gz")


def fetch_decls(workers: int) -> None:
    rows = build_manifest()
    todo: dict[str, list[str]] = {}  # file -> folders that list it (tried in order)
    for r in rows:
        if r["file"].lower().endswith(".xml"):
            folders = todo.setdefault(r["file"], [])
            if r["folder"] not in folders:
                folders.append(r["folder"])
    missing = [(f, folders) for f, folders in todo.items() if not decl_path(f).exists()]
    print(f"manifest rows {len(rows):,}; unique declaration files {len(todo):,}; to download {len(missing):,}", flush=True)
    failed_log = RAW / "failed.txt"
    done = 0
    failed = 0
    t0 = time.time()

    def one(item):
        file, folders = item
        for i, folder in enumerate(folders):
            try:
                data = get(f"/{folder}/{file}")
                break
            except FileNotFoundError:
                if i == len(folders) - 1:
                    raise
        write_atomic(decl_path(file), gzip.compress(data, 6))
        return len(data)

    with ThreadPoolExecutor(workers) as pool, failed_log.open("a", encoding="utf-8") as flog:
        futs = {pool.submit(one, it): it for it in missing}
        for fut in as_completed(futs):
            try:
                fut.result()
                done += 1
            except Exception as e:
                failed += 1
                flog.write(f"{','.join(futs[fut][1])}/{futs[fut][0]}\t{e!r}\n")
                flog.flush()
            n = done + failed
            if n % 500 == 0 or n == len(missing):
                rate = n / max(1e-9, time.time() - t0)
                eta = (len(missing) - n) / max(rate, 1e-9)
                print(f"{n:>7,}/{len(missing):,}  ok {done:,} failed {failed:,}  {rate:5.1f}/s  eta {eta/60:5.1f} min", flush=True)
    print(f"done: {done:,} downloaded, {failed:,} failed (see {failed_log})", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=["index", "decls", "all"])
    ap.add_argument("--workers", type=int, default=8, help="parallel connections (default 8)")
    ap.add_argument("--rate", type=float, default=13, help="max requests per second (default 13)")
    a = ap.parse_args()
    LIMIT.interval = 1.0 / a.rate
    if a.step in ("index", "all"):
        fetch_index()
    if a.step in ("decls", "all"):
        fetch_decls(a.workers)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
