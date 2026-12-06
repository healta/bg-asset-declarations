"""Check how well the free-text amounts in the declarations were read.

The declarations are XML, so tables, rows and cells are unambiguous; what can go wrong
is reading the hand-typed values inside the cells. For every money cell this script
records whether the amount and currency were understood, cross-checks foreign-currency
amounts against the declarant's own "equivalent in leva/euro" column, and lists
the patterns the number reader had to guess at. Output: data/validation.md

Usage: python scripts/validate.py [--limit N]
"""

from __future__ import annotations

import argparse
import collections
import gzip
import json
import os
import random
import re
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build import (BGN_PER_EUR, RAW, ROOT, Money, col, header_currency, norm_currency,  # noqa: E402
                   parse_amount, table_kind)

MONEY_KINDS = ("cash", "bank", "funds", "receivables", "liabilities")
PRICE_KINDS = ("real_estate", "land", "vehicles", "machinery", "boats", "veh_other", "securities", "shares")
_FX: dict = {}
NONE_WORDS = re.compile(r"[-–.,;х x/]*|не|няма|нямам|нямам информация|няма информация|пенсионер|майчинство|н/а|n/a|0,00|-{2,}")
NO_PRICE_WORDS = re.compile(r"наслед|дарен|завещ|делба|реституц|безвъзмезд|собственик|замяна|приватиз|давност|строител|построен|не е известна|няма|не")


def _init(fx):
    _FX.update(fx)


def number_shape(s: str) -> str:
    """Classify how a number was written, e.g. '9 999', '9.999', '9,99', '9'."""
    m = re.search(r"\d[\d\s.,'’]*", s)
    if not m:
        return "no digits"
    t = m.group(0).strip(" .,")
    t = re.sub(r"\d", "9", t)
    t = re.sub(r"9+", "9", t)
    rest = s[m.end():].strip()
    extra = " +text" if re.search(r"[A-Za-zА-Яа-я]{2,}", rest) and not re.fullmatch(r"(лв|лева|лв\.|bgn|eur|евро|€)\.?", rest.lower()) else ""
    more = " +more numbers" if re.search(r"\d", rest) else ""
    return t + extra + more


def check_file(path: str) -> dict:
    raw = gzip.decompress(Path(path).read_bytes())
    root = ET.fromstring(raw)
    dd = root.find("DeclarationData")
    ym = re.search(r"(19|20)\d\d", (dd.findtext("Year") or "") if dd is not None else "")
    year = int(ym.group(0)) if ym else 2025
    tables = root.findall(".//Tables/Table")
    form_cur = "EUR" if any("евро" in (t.get("Description") or "") for t in tables) else "BGN"
    money = Money(_FX, year)
    st = collections.Counter()
    ex = collections.defaultdict(list)
    name = os.path.basename(path)[:-7]
    for t in tables:
        kind = table_kind(t.get("Description") or "")
        rows = t.findall("Row")
        if not rows:
            continue
        cols = [((c.get("Parent") + ": ") if c.get("Parent") else "") + (c.get("Description") or "") for c in rows[0].findall("Cell")]
        cells = [[(c.text or "").strip() for c in r.findall("Cell")] for r in rows]
        if kind in MONEY_KINDS:
            ia, ic, ie = col(cols, "размер"), col(cols, "валут"), col(cols, "равностойност")
            eq_cur = header_currency(cols[ie], form_cur) if ie is not None else form_cur
            for r in cells:
                r += [""] * (len(cols) - len(r))
                a = r[ia] if ia is not None else ""
                c = r[ic] if ic is not None else ""
                e = r[ie] if ie is not None else ""
                if not (a or e):
                    continue
                st["money cells"] += 1
                shape = number_shape(a) if a else "(empty amount, equivalent only)"
                st["shape:" + shape] += 1
                if len(ex["shape:" + shape]) < 6:
                    ex["shape:" + shape].append(f"{a!r} → {parse_amount(a)}  [{name}]")
                cur = norm_currency(c)
                st["currency:" + (cur or f"(blank → {form_cur})")] += 1
                if cur and (cur.startswith("?") or cur == "CRYPTO") and len(ex["currency:" + cur]) < 6:
                    ex["currency:" + cur].append(f"{c!r} amount {a!r} equivalent {e!r}  [{name}]")
                v, prob = money.eur(a, c, e, eq_cur, form_cur)
                if prob and not prob.startswith(("currency:", "amount:")):
                    st["note:" + prob] += 1
                    if len(ex["note:" + prob]) < 12:
                        ex["note:" + prob].append(f"amount {a!r} {c!r}, equivalent {e!r} → used {v:,.0f} EUR  [{name}]")
                if v is None:
                    st["money unread"] += 1
                    if len(ex["unread"]) < 40:
                        ex["unread"].append(f"{kind}: amount {a!r} currency {c!r} equivalent {e!r} ({prob})  [{name}]")
                    continue
                st["money read"] += 1
                # cross-check a foreign-currency amount with the declarant's own conversion
                amt, eqv = parse_amount(a), parse_amount(e)
                if cur and cur not in ("BGN", "EUR") and not cur.startswith("?") and cur != "CRYPTO" and amt and eqv:
                    ours = amt * (money.rate(cur) or 0) / (BGN_PER_EUR if eq_cur == "EUR" else 1)
                    st["fx cross-checks"] += 1
                    ratio = eqv / ours if ours else 0
                    if not 0.75 <= ratio <= 1.33:
                        st["fx disagreements"] += 1
                        if len(ex["fx disagree"]) < 25:
                            ex["fx disagree"].append(f"{amt:g} {cur} → ours {ours:,.0f} {eq_cur}, declarant's {eqv:,.0f} {eq_cur}  [{name}]")
                if cur == ("BGN" if eq_cur == "BGN" else "EUR") and amt and eqv and abs(amt - eqv) > 1 and abs(amt - eqv) / amt > 0.01:
                    st["same-currency equivalent differs"] += 1
                    if len(ex["same-currency differs"]) < 15:
                        ex["same-currency differs"].append(f"amount {a!r} {c!r}, equivalent {e!r}  [{name}]")
        elif kind == "income":
            for i, h in enumerate(cols):
                if "декларатор" not in h.lower() and "съпруг" not in h.lower():
                    continue
                for r in cells:
                    v = r[i] if i < len(r) else ""
                    if not v:
                        continue
                    st["income cells"] += 1
                    pv = parse_amount(v)
                    if pv is None and NONE_WORDS.fullmatch(v.strip().lower()):
                        st["income explicit none"] += 1
                    elif pv is None:
                        st["income unread"] += 1
                        if len(ex["income unread"]) < 25:
                            ex["income unread"].append(f"{v!r}  [{name}]")
                    else:
                        shape = number_shape(v)
                        st["income shape:" + shape] += 1
                        if len(ex["income shape:" + shape]) < 6:
                            ex["income shape:" + shape].append(f"{v!r} → {pv}  [{name}]")
        elif kind in PRICE_KINDS:
            ip = col(cols, "стойност") if kind == "shares" else col(cols, "цена")
            if ip is None:
                continue
            for r in cells[0:]:
                v = r[ip] if ip < len(r) else ""
                if not v:
                    continue
                st["price cells"] += 1
                if parse_amount(v) is None and NO_PRICE_WORDS.search(v.lower()):
                    st["price none (inherited, gift…)"] += 1
                elif parse_amount(v) is None:
                    st["price unread"] += 1
                    if len(ex["price unread"]) < 25:
                        ex["price unread"].append(f"{kind}: {v!r}  [{name}]")
    return {"st": st, "ex": ex}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    fx = json.loads((ROOT / "data" / "fx.json").read_text(encoding="utf-8"))["year_end_bgn_per_unit"]
    files = sorted(str(Path(d.path) / e.name) for d in os.scandir(RAW / "decl") if d.is_dir()
                   for e in os.scandir(d.path) if e.name.endswith(".gz"))
    if a.limit:
        random.seed(0)
        files = random.sample(files, min(a.limit, len(files)))
    t0 = time.time()
    st = collections.Counter()
    ex = collections.defaultdict(list)
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) - 1), initializer=_init, initargs=(fx,)) as pool:
        for res in pool.map(check_file, files, chunksize=64):
            st.update(res["st"])
            for k, v in res["ex"].items():
                if len(ex[k]) < 40:
                    ex[k].extend(v[: 40 - len(ex[k])])

    def pct(a, b):
        return f"{100 * a / b:.3f}%" if b else "–"

    lines = [f"# Parsing validation\n", f"{len(files):,} declarations checked ({time.strftime('%Y-%m-%d %H:%M')}, {time.time() - t0:.0f}s).\n",
             "## Summary\n",
             "| | cells | not read | share not read |", "|---|---:|---:|---:|",
             f"| Money (cash, bank, funds, receivables, debts) | {st['money cells']:,} | {st['money unread']:,} | {pct(st['money unread'], st['money cells'])} |",
             f"| Income | {st['income cells']:,} | {st['income unread']:,} | {pct(st['income unread'], st['income cells'])} |",
             f"| Prices of property, vehicles, shares | {st['price cells']:,} | {st['price unread']:,} | {pct(st['price unread'], st['price cells'])} |",
             "",
             f"Cells that say there is nothing to declare (\"не\", \"няма\", \"-\"): income {st['income explicit none']:,}. "
             f"Prices given as a word (inherited, gift, restitution…): {st['price none (inherited, gift…)']:,}. Neither is counted as unread.",
             "",
             "Judgement calls on money rows (the lower of amount and equivalent is used): "
             + ", ".join(f"{k[5:]}: {v:,}" for k, v in sorted(st.items()) if k.startswith("note:")) + ".",
             "",
             f"Foreign-currency amounts cross-checked against the declarant's own equivalent: {st['fx cross-checks']:,}; "
             f"disagreements beyond ±25–33%: {st['fx disagreements']:,} ({pct(st['fx disagreements'], st['fx cross-checks'])}).",
             f"Same-currency rows where the declared equivalent differs from the amount: {st['same-currency equivalent differs']:,}.\n",
             "## Currencies\n", "| currency | cells |", "|---|---:|"]
    for k, v in sorted(((k, v) for k, v in st.items() if k.startswith("currency:")), key=lambda x: -x[1]):
        lines.append(f"| {k[9:]} | {v:,} |")
    for title, prefix in (("How money amounts were written", "shape:"), ("How income amounts were written", "income shape:")):
        lines += ["", f"## {title}\n", "Digits shown as 9. Examples are the raw cell and the value read.\n",
                  "| pattern | cells | examples |", "|---|---:|---|"]
        for k, v in sorted(((k, v) for k, v in st.items() if k.startswith(prefix)), key=lambda x: -x[1])[:40]:
            exs = "<br>".join(x.replace("|", "\\|") for x in ex.get(k, [])[:3])
            lines.append(f"| `{k[len(prefix):]}` | {v:,} | {exs} |")
    for k in ["unread", "income unread", "price unread", "fx disagree", "same-currency differs"] + sorted(x for x in ex if x.startswith("note:")):
        if ex.get(k):
            lines += ["", f"## Examples: {k}\n"] + [f"- {x}" for x in ex[k]]
    unknown = [k for k in ex if k.startswith("currency:")]
    if unknown:
        lines += ["", "## Unrecognised currencies\n"] + [f"- {x}" for k in unknown for x in ex[k]]
    out = ROOT / "data" / "validation.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:16]))
    print(f"\nfull report: {out}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
