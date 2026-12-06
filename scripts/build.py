"""Parse the downloaded declarations and write the website's data files.

Reads  data/raw/{folders,manifest}.json, data/raw/decl/**.gz, data/fx.json
Writes site/data/meta.json          years, groups, table schemas, build info
       site/data/people.json        search index: one row per person
       site/data/rank/<year>.json   one row per (person, declaration type) for that year
       site/data/p/<xx>/<id>.json   every declaration of one person, with all tables

All money is converted to euro (integers). Before 2026 the declarations are in
leva (converted at the fixed 1.95583); other currencies use the ECB year-end
rate of the declaration year (data/fx.json).

Usage: python scripts/build.py [--limit N] [--workers N]
"""

from __future__ import annotations

import argparse
import collections
import gzip
import hashlib
import json
import math
import os
import re
import shutil
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
from geo import GEO, PROVINCE_EN, Geo, role_of  # noqa: E402
from fields import Checker, UnknownReport, column_type, unmask_table  # noqa: E402
from values import (CURRENCY_WORDS, Money, date_year, fix_mojibake, header_currency, mask_egn, norm_currency,  # noqa: E402,F401
                    parse_amount, parse_amount_alts)

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "site" / "data"
BGN_PER_EUR = 1.95583
REGISTER = "https://register.cacbg.bg"

# ----------------------------------------------------------------------------- groups

POLITICAL = ["president", "mp", "mep", "government", "regional", "local", "party"]

GENERIC_CATEGORIES = ("Ежегодни декларации", "Встъпителни", "Други подадени декларации", "Списъци на лица", "Други")


def group_of(category: str, position: str) -> str:
    c, p = category, position.lower()
    if not c.startswith(GENERIC_CATEGORIES):
        if c.startswith("Президент"):
            return "president"
        if c.startswith("Народни представители и членове на ЕП"):
            return "mep" if "европарламент" in p or "ЕП" in position else "mp"
        if c.startswith("Народни представители"):
            return "mp"
        if c.startswith(("Членове на ЕП", "Членовете на ЕП")):
            return "mep"
        if c.startswith(("Министър-председател", "Всички министерства")) or "политическите кабинети" in c:
            return "government"
        if c.startswith("Областни управители"):
            return "regional"
        if c.startswith("Кметове"):
            return "local"
        if "политическите партии" in c or c.startswith("Политически партии"):
            return "party"
        if re.search(r"Съдии|Прокурори|Следователи|съд|ВКП|ВАП|следствена|ВСС|Висш съдебен|Инспекторат.*ВСС", c):
            return "judiciary"
        if re.search(r"дружества|предприятия|НЕК|БЕХ|ЕСО|Енергиен|Електрическа|лечебните заведения|тотализатор|банка за развитие|Фонд затворно", c):
            return "companies"
        return "officials"
    # Generic category (lists of declarations that failed a check): use the position.
    if "народен представител" in p or "народен представил" in p:
        return "mp"
    if "европарламент" in p or "европейския парламент" in p:
        return "mep"
    if "общински съвет" in p or "кмет" in p or "съветник" in p:
        return "local"
    if "областен управител" in p:
        return "regional"
    if "министър" in p:
        return "government"
    if "президент" in p:
        return "president"
    return "officials"


# ----------------------------------------------------------------------------- tables

# (kind, test on the lower-cased table description); first match wins.
# Forms before 2018 title the disposals "Отчуждаване на ..." where later ones say "Прехвърляне на ...".
_sold = lambda d: d.startswith(("прехвърляне", "отчуждаване"))  # noqa: E731
TABLE_KINDS = [
    ("re_used", lambda d: "чуждо недвижимо" in d),
    ("re_sold", lambda d: _sold(d) and "имоти" in d),
    ("veh_sold", lambda d: _sold(d) and "превозни" in d),
    ("shares_sold", lambda d: _sold(d) and "дялове" in d),
    ("int_contracts", lambda d: "договори с лица" in d),
    ("land", lambda d: "земеделски земи" in d),
    ("real_estate", lambda d: "право на собственост" in d),
    ("veh_used", lambda d: d.startswith("чужди") and "превозни" in d),
    ("machinery", lambda d: "техника" in d),
    ("boats", lambda d: "водни и въздухоплавателни" in d),
    ("veh_other", lambda d: "други превозни средства" in d),
    ("vehicles", lambda d: "моторни сухопътни" in d),
    ("cash", lambda d: "налични парични" in d),
    ("bank", lambda d: "банкови" in d),
    ("receivables", lambda d: "вземания" in d),
    ("early_repay", lambda d: "предсрочно погасяв" in d),
    ("liabilities", lambda d: "задължения" in d),
    ("funds", lambda d: "вложения в инвестиционни" in d),
    ("securities", lambda d: "ценни книги" in d),
    ("shares", lambda d: "дялове в дружества" in d or "дялово участие" in d),
    ("income", lambda d: "доходи" in d),
    ("guarantees", lambda d: "обезпечения" in d),
    ("expenses", lambda d: "направени разходи" in d),
    ("int_companies", lambda d: "участие в следните търговски" in d or "имам участие" in d),
    ("int_boards", lambda d: "управител или член" in d),
    ("int_sole", lambda d: "едноличен търговец" in d),
    ("int_related", lambda d: "свързани лица" in d),
]


def table_kind(desc: str) -> str:
    d = desc.lower()
    for kind, test in TABLE_KINDS:
        if test(d):
            return kind
    return "other"


def col(cols: list[str], *keys: str, exclude: tuple[str, ...] = ()) -> int | None:
    for i, c in enumerate(cols):
        lc = c.lower()
        if all(k in lc for k in keys) and not any(e in lc for e in exclude):
            return i
    return None


# A single row above this (EUR) is treated as a typo, kept in the table but left out of totals.
MAX_ROW_EUR = 250_000_000
# A row whose type is "Общо" (total) repeats the rows above it; counting it would double the sum.
TOTAL_ROW_RE = re.compile(r"\s*(общо|всичко|общо сума|сума общо|total)\s*[:.]?\s*")

PRICE_KINDS = ("real_estate", "land", "vehicles", "machinery", "boats", "veh_other", "securities", "shares")


def money_cells(kind: str, cols: list[str], rows: list[list[str]], money: Money, form_cur: str) -> list:
    """The value in euro of every money cell, worked out as the totals work it out.

    Returns [[column, [euro or None for each row]], ...]. Where a table has a currency column, the row's value
    (the amount in its currency, checked against the declarant's equivalent) goes in the equivalent column and the
    amount column is left as typed, since its currency is named beside it. Other money columns are in the
    currency their header names, else the form's currency (leva before 2026).
    """
    types = [column_type(c) for c in cols]
    out = []
    if "currency" in types:
        ia, ic, ie = col(cols, "размер"), col(cols, "валут"), col(cols, "равностойност")
        target = ie if ie is not None else ia
        if target is None:
            return out
        eq_cur = header_currency(cols[ie], form_cur) if ie is not None else form_cur
        vals = [money.eur(r[ia] if ia is not None else "", r[ic] if ic is not None else "",
                          r[ie] if ie is not None else "", eq_cur, form_cur)[0] for r in rows]
        out.append([target, [None if v is None else round(v, 2) for v in vals]])
        return out
    iy = col(cols, "година") if kind in PRICE_KINDS else None
    for ci, ftype in enumerate(types):
        if ftype not in ("amount", "income", "price"):
            continue
        rate = 1.0 if header_currency(cols[ci], form_cur) == "EUR" else 1 / BGN_PER_EUR
        vals = []
        for r in rows:
            v = parse_amount(r[ci])
            if v is not None and iy is not None:
                acq = parse_amount(r[iy])
                if acq and 1900 < acq <= 1999 and v >= 1_000_000:
                    v /= 1000  # price in pre-1999 leva (1000 old BGL = 1 BGN)
            vals.append(None if v is None else round(v * rate, 2))
        if any(v is not None for v in vals):
            out.append([ci, vals])
    return out


# ----------------------------------------------------------------------------- parse one declaration

TYPES = {"Annualy": "annual", "Annually": "annual", "Entry": "entry", "Exit": "exit", "Leave": "exit", "Vacate": "exit",
         "Final": "exit", "SecondFinal": "exit2", "Change": "change", "Changes": "change"}


def txt(el) -> str:
    """Cell text: whitespace collapsed, cp1251 mojibake repaired, personal numbers (ЕГН) masked."""
    return mask_egn(fix_mojibake(" ".join(el.text.split()))) if el is not None and el.text else ""


def parse_decl(path: str, fx: dict, folder_year: int | None = None) -> dict:
    raw = gzip.decompress(Path(path).read_bytes())
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        root = ET.fromstring(raw.decode("utf-8-sig", errors="replace").encode("utf-8"))
    pers = root.find("Personal")
    dd = root.find("DeclarationData")
    g = lambda el, tag: txt(el.find(tag)) if el is not None else ""
    year_s = g(dd, "Year")
    ym = re.search(r"(19|20)\d\d", year_s)
    year = int(ym.group(0)) if ym else None
    entry_date = g(dd, "EntryDate")
    decl_date = g(dd, "DeclarationDate")
    # The filing year: from the dates as typed (what the field checks use), else from the register folder, whose
    # year also settles a year typed with a digit too many ("20019"). Dates in the future or before the register
    # began are typos ("29.11.2029", "10.01.2010").
    filed_typed = date_year(entry_date) or date_year(decl_date)
    filed = date_year(entry_date, folder_year) or date_year(decl_date, folder_year) or folder_year
    dtype_early = TYPES.get(g(dd, "DeclarationType"), "")
    if year is None or (filed and year > filed):  # interests-only declarations have no Year; typos like 2027
        year = filed
    elif filed and dtype_early == "annual" and year < filed - 3:  # typos like 2005 for 2025
        year = filed - 1
    elif filed and dtype_early in ("entry", "exit", "exit2") and year < filed - 2:
        year = filed
    dtype_raw = g(dd, "DeclarationType")
    checker = Checker()
    checker.check_root(root, table_kind, {"filed": filed_typed})
    version = txt(root.find("ExportVersion")) or "old"

    tables_el = []  # (element, title, column headers), masked form text recovered
    for t in root.findall(".//Tables/Table"):
        rows_el = t.findall("Row")
        heads = []
        for c in (rows_el[0].findall("Cell") if rows_el else ()):
            d = re.sub(r"\s+", " ", (c.get("Description") or "")).strip()
            p = re.sub(r"\s+", " ", (c.get("Parent") or "")).strip()
            heads.append(f"{p}: {d}" if p else d)
        tables_el.append((t, *unmask_table(t.get("Description") or "", heads, filed, table_kind)))
    form_cur = "EUR" if any("евро" in d for _, d, _ in tables_el) else "BGN"
    money = Money(fx, year)

    tables = []
    new_schemas = {}  # schemas this worker process has not reported yet
    m = collections.defaultdict(float)
    problems = []
    for t, desc, cols_all in tables_el:
        kind = table_kind(desc)
        rows_el = t.findall("Row")
        if not rows_el:
            continue
        keep = [i for i, c in enumerate(cols_all) if i > 0 and "ЕГН" not in c]
        cols = [cols_all[i] for i in keep]
        rows = []
        for r in rows_el:
            cells = [txt(c) for c in r.findall("Cell")]
            cells += [""] * (len(cols_all) - len(cells))
            vals = [cells[i] for i in keep]
            data = vals[1:] if kind == "income" else vals  # income rows have a pre-filled label
            if any(v for v in data):
                rows.append(vals)
        if not rows:
            continue
        schema = (desc, tuple(cols), kind)
        skey = _SCHEMA_KEYS.get(schema)
        if skey is None:
            skey = hashlib.sha1("".join((desc, kind) + schema[1]).encode("utf-8")).hexdigest()[:12]
            _SCHEMA_KEYS[schema] = skey
            new_schemas[skey] = schema
        tables.append((skey, rows, money_cells(kind, cols, rows, money, form_cur)))

        # ---- metrics
        if kind in ("cash", "bank", "funds", "receivables", "liabilities"):
            ia, ic, ie = col(cols, "размер"), col(cols, "валут"), col(cols, "равностойност")
            it = col(cols, "вид", exclude=("валут",))
            eq_cur = header_currency(cols[ie], form_cur) if ie is not None else form_cur
            for r in rows:
                if it is not None and TOTAL_ROW_RE.fullmatch(r[it].lower()):  # a hand-added sum of the rows above
                    problems.append(f"{kind}:total row:{r[ia] if ia is not None else ''}")
                    continue
                v, prob = money.eur(r[ia] if ia is not None else "", r[ic] if ic is not None else "",
                                    r[ie] if ie is not None else "", eq_cur, form_cur)
                if prob:
                    problems.append(f"{kind}:{prob}:{r[ia] if ia is not None else ''}|{r[ie] if ie is not None else ''}"[:90])
                if v is not None:
                    if v > MAX_ROW_EUR:
                        problems.append(f"{kind}:huge:{int(v)}")
                        continue
                    m[kind] += v
        elif kind == "income":
            i_self, i_sp = col(cols, "декларатор"), col(cols, "съпруг")
            for ci, key in ((i_self, "inc_self"), (i_sp, "inc_spouse")):
                if ci is None:
                    continue
                cur = header_currency(cols[ci], form_cur)
                for r in rows:
                    v = parse_amount(r[ci])
                    if v is None:
                        continue
                    v = v * (1.0 if cur == "EUR" else 1 / BGN_PER_EUR)
                    if v > MAX_ROW_EUR:
                        problems.append(f"income:huge:{int(v)}")
                        continue
                    m[key] += v
                    if key == "inc_self" and "трудов" in r[0].lower():
                        m["sal"] += v  # declarant's employment income ("salary")
        elif kind in PRICE_KINDS:
            ip = col(cols, "стойност") if kind == "shares" else col(cols, "цена")
            cur = header_currency(cols[ip], form_cur) if ip is not None else form_cur
            mk = {"real_estate": "re", "land": "land", "securities": "sec", "shares": "shares"}.get(kind, "veh")
            m[mk + "_n"] += len(rows)
            if kind == "land":
                ia = col(cols, "площ", exclude=("разгъната",))
                for r in rows:
                    a = parse_amount(r[ia]) if ia is not None else None
                    if a is not None and a < 1_000_000:
                        m["land_dka"] += a
            iy = col(cols, "година")
            if ip is not None:
                for r in rows:
                    v = parse_amount(r[ip])
                    if v is None:
                        continue
                    acq = parse_amount(r[iy]) if iy is not None else None
                    if acq and 1900 < acq <= 1999 and v >= 1_000_000:
                        v /= 1000  # price in pre-1999 leva (1000 old BGL = 1 BGN)
                    v = v * (1.0 if cur == "EUR" else 1 / BGN_PER_EUR)
                    if v > MAX_ROW_EUR:
                        problems.append(f"{kind}:huge:{int(v)}")
                        continue
                    m[mk + "_v"] += v

    # Income rows are summed. Row 1 ("employment income") and row 2 ("employment outside
    # the position") look overlapping, but in practice declarants use row 1 for the salary
    # of the position and row 2 for other jobs (row 2 exceeds row 1 in ~60% of cases).
    has_assets = version != "A1"  # A1 = declaration of interests only
    out_m = {}
    if has_assets:
        sav = m["cash"] + m["bank"] + m["funds"]
        fin = sav + m["receivables"] + m["sec_v"] + m["shares_v"] - m["liabilities"]
        out_m = {
            "inc": m["inc_self"] + m["inc_spouse"], "inc_s": m["inc_self"], "inc_p": m["inc_spouse"], "sal": m["sal"],
            "bank": m["bank"], "cash": m["cash"], "funds": m["funds"], "sav": sav,
            "recv": m["receivables"], "debt": m["liabilities"], "sec": m["sec_v"], "shr": m["shares_v"],
            "fin": fin,
            "re_n": m["re_n"], "land_n": m["land_n"], "re_v": m["re_v"] + m["land_v"], "land": m["land_dka"],
            "veh_n": m["veh_n"], "veh_v": m["veh_v"],
            "shr_n": m["shares_n"] + m["sec_n"],
        }
        out_m["net"] = fin + out_m["re_v"] + out_m["veh_v"]
        out_m = {k: round(v) for k, v in out_m.items()}
    return {
        "name": g(pers, "Name"), "work": g(pers, "Work"), "position": g(pers, "Position"),
        "version": version, "year": year, "type_raw": dtype_raw, "type": TYPES.get(dtype_raw, dtype_raw.lower() or ("interests" if not has_assets else "")),
        "entry_no": g(dd, "EntryNumber"), "entry_date": entry_date, "decl_date": decl_date,
        "correction": g(dd, "ReversalDeclaration") == "True",
        # the register's form checks itself; "Неуспешна Валидация" means that check failed when it was filed
        "form_failed": "неуспешна валидация" in g(dd, "ControlHash").lower(),
        "form_cur": form_cur, "assets": has_assets, "m": out_m, "problems": problems,
        "tables": tables, "schemas": new_schemas,
        "fstats": checker.stats, "unknown": checker.unknown,
    }


_FX: dict = {}
_SCHEMA_KEYS: dict = {}  # per process: schema tuple -> key


def _init(fx: dict) -> None:
    _FX.update(fx)


def _worker(args):
    file, path, folder_year = args
    try:
        return file, parse_decl(path, _FX, folder_year), None
    except Exception as e:  # keep going; report at the end
        return file, None, repr(e)


# ----------------------------------------------------------------------------- people

LAT2CYR = str.maketrans("aceopxyABCEHKMOPTXy", "асеорхуАВСЕНКМОРТХу")


def clean_name(s: str) -> str:
    s = re.sub(r"\s+", " ", s.replace(" ", " ")).strip(" ,.;")
    s = re.sub(r"\s*-\s*", "-", s)
    s = s.replace('"', "").replace("„", "").replace("“", "")
    if re.search("[а-яА-Я]", s):
        s = s.translate(LAT2CYR)
    if s.isupper() or s.islower():
        s = "-".join(" ".join(w.capitalize() for w in part.split(" ")) for part in s.split("-"))
    return s


def person_key(name: str) -> str:
    return clean_name(name).lower().replace("ѝ", "и")


def pid_of(key: str) -> str:
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:10]


# ----------------------------------------------------------------------------- outliers

NATIONAL_ROLES = {"mp", "mep", "minister", "deputy_minister", "pm", "deputy_pm"}
PEER_METRICS = {"sal": 40_000, "inc": 50_000, "sav": 150_000, "net": 250_000}  # metric -> minimum value to flag


def _median(xs: list[float]) -> float:
    xs = sorted(xs)
    n = len(xs)
    return (xs[n // 2] + xs[(n - 1) // 2]) / 2 if n else 0.0


def find_outliers(rank_rows: dict, series: dict, RC: dict) -> list[list]:
    """Flag declarations that stand out. Kinds:
    peer      value far above people in the same role and province (robust z-score on log values)
    wealth    savings worth many years of the household's declared income (only when some income is declared)
    growth    savings (or declared net worth) grew more than all income declared in between (likewise)
    spike     a one-year jump of 20x or more that reverts the next year: probably a typing error
    """
    out = []

    def row_out(r, y, kind, metric, value, ref, ratio, from_year=None, n=None):
        out.append([r[RC["pid"]], r[RC["name"]], y, kind, metric, round(value), round(ref), round(ratio, 2),
                    r[RC["role"]], r[RC["loc"]], r[RC["group"]], r[RC["file"]], r[RC["folder"]], from_year, n])

    # -- peers: same year, same role, same province (or nationwide for national roles)
    for y, rows in rank_rows.items():
        groups = collections.defaultdict(list)
        for r in rows:
            if r[RC["type"]] != 0 or r[RC["role"]] in ("other", ""):
                continue
            loc = r[RC["loc"]]
            prov = (loc[2:] if loc.startswith("P:") else loc[:3]) if loc else None
            if r[RC["role"]] in NATIONAL_ROLES:
                prov = "BG"
            if prov:
                groups[(r[RC["role"]], prov)].append(r)
        for (role, prov), rs in groups.items():
            if len(rs) < 8:
                continue
            for metric, floor in PEER_METRICS.items():
                vals = [r[RC[metric]] for r in rs]
                logs = [math.log1p(max(0, v)) for v in vals]
                med = _median(logs)
                mad = _median([abs(x - med) for x in logs])
                if mad <= 0:
                    continue
                med_v = _median(vals)
                for r, v, lv in zip(rs, vals, logs):
                    z = 0.6745 * (lv - med) / mad
                    if z >= 3.5 and v >= floor and v >= 3 * max(med_v, 1):
                        row_out(r, y, "peer", metric, v, med_v, v / max(med_v, 1), n=len(rs))

    # -- per person over time
    for pid, by_year in series.items():
        ys = sorted(by_year)
        spikes = set()
        for metric in ("sav", "inc", "debt", "net"):
            for a, b, c in zip(ys, ys[1:], ys[2:]):
                va, vb, vc = (by_year[x][RC[metric]] for x in (a, b, c))
                if vb >= 100_000 and vb >= 20 * max(va, vc, 1):
                    spikes.add(b)
                    row_out(by_year[b], b, "spike", metric, vb, max(va, vc), vb / max(va, vc, 1), from_year=a)
        for y in ys:
            r = by_year[y]
            sav, inc = r[RC["sav"]], r[RC["inc"]]
            if y not in spikes and inc > 0 and sav >= 250_000 and sav >= 15 * inc:
                row_out(r, y, "wealth", "sav", sav, inc, sav / max(inc, 1))
        for a, b in zip(ys, ys[1:]):
            if b - a > 4 or a in spikes or b in spikes:
                continue
            ra, rb = by_year[a], by_year[b]
            income = sum(by_year[x][RC["inc"]] if x in by_year else rb[RC["inc"]] for x in range(a + 1, b + 1))
            if income <= 0:  # nothing declared to compare with: an empty income table, not a measure of wealth
                continue
            for metric, floor, factor in (("sav", 100_000, 1.0), ("net", 200_000, 1.5)):
                delta = rb[RC[metric]] - ra[RC[metric]]
                if delta >= floor and delta > factor * income:
                    row_out(rb, b, "growth", metric, delta, income, delta / max(income, 1), from_year=a)
    out.sort(key=lambda o: (-o[2], o[3], -o[7]))
    return out


def write_geo(geo: Geo) -> None:
    """Copy province and municipality outlines for the map, with coordinates rounded to ~100 m."""
    def rnd(c):
        return [rnd(x) for x in c] if isinstance(c[0], list) else [round(c[0], 3), round(c[1], 3)]
    for src, key, dst in (("provinces.geojson", "nuts3", "provinces.json"),
                          ("municipalities.geojson", "nuts4", "municipalities.json")):
        gj = json.loads((GEO / src).read_text(encoding="utf-8"))
        feats = []
        for f in gj["features"]:
            g = f["geometry"]
            feats.append({"id": f["properties"][key], "type": g["type"], "coordinates": rnd(g["coordinates"])})
        (OUT / "geo" / dst).write_text(json.dumps(feats, separators=(",", ":")), encoding="utf-8")


# ----------------------------------------------------------------------------- unknowns report

def write_unknowns(parsed: dict, errors: list) -> int:
    """Per-field report of values no rule understood (data/unknowns.json and .md)."""
    agg = UnknownReport()
    for f, d in parsed.items():
        agg.add(d.pop("fstats"), d.pop("unknown"), f)
    for f, err in errors:
        agg.add({("(parse error)", "structure", "unknown"): 1}, [("(parse error)", "structure", err)], f)
    total = agg.write(ROOT / "data" / "unknowns", len(parsed) + len(errors))
    return total


# ----------------------------------------------------------------------------- main

def date_key(s: str) -> str:
    m = re.match(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", s or "")
    return f"{m.group(3)}{int(m.group(2)):02d}{int(m.group(1)):02d}" if m else "00000000"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="parse only the first N files (testing)")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--strict", action="store_true", help="exit with status 1 if any value is unknown")
    a = ap.parse_args()
    t0 = time.time()
    fx = json.loads((ROOT / "data" / "fx.json").read_text(encoding="utf-8"))["year_end_bgn_per_unit"]
    folders = json.loads((RAW / "folders.json").read_text(encoding="utf-8"))
    folder_order = {f["folder"]: i for i, f in enumerate(folders)}
    if (RAW / "manifest.json").exists():
        manifest = json.loads((RAW / "manifest.json").read_text(encoding="utf-8"))
    else:  # not in the repository (too large); it is a flat copy of the list files
        from fetch import build_manifest
        manifest = build_manifest()

    listings: dict[str, list[dict]] = collections.defaultdict(list)
    for r in manifest:
        if r["file"].lower().endswith(".xml"):
            listings[r["file"]].append(r)
    present = {e.name[:-3] for d in os.scandir(RAW / "decl") if d.is_dir() for e in os.scandir(d.path)
               if e.name.endswith(".gz")}
    files = [f for f in listings if f in present]
    print(f"index loaded in {time.time() - t0:.0f}s", flush=True)
    files.sort()
    if a.limit:
        files = files[: a.limit]
    print(f"{len(listings):,} declarations listed, {len(files):,} downloaded; parsing with {a.workers} workers", flush=True)

    parsed: dict[str, dict] = {}
    errors = []
    # the year of the earliest register folder listing each file ("2019f2" -> 2019)
    folder_year = {f: min(int(r["folder"][:4]) for r in listings[f]) for f in files}
    jobs = [(f, str(RAW / "decl" / f[:2].upper() / (f + ".gz")), folder_year[f]) for f in files]
    with ProcessPoolExecutor(a.workers, initializer=_init, initargs=(fx,)) as pool:
        for i, (f, d, err) in enumerate(pool.map(_worker, jobs, chunksize=64)):
            if err:
                errors.append((f, err))
            else:
                parsed[f] = d
            if (i + 1) % 20000 == 0:
                print(f"  parsed {i + 1:,}", flush=True)
    print(f"parsed {len(parsed):,} in {time.time() - t0:.0f}s, {len(errors)} errors", flush=True)
    n_unknown = write_unknowns(parsed, errors)

    # ---- schemas (table description + columns), shared by all person files
    all_schemas = {}
    for d in parsed.values():
        all_schemas.update(d.pop("schemas"))
    schema_ids = {k: i for i, k in enumerate(sorted(all_schemas))}
    schema_list = [{"desc": all_schemas[k][0], "cols": list(all_schemas[k][1]), "kind": all_schemas[k][2]}
                   for k in sorted(all_schemas)]

    # ---- assemble declarations per person
    geo = Geo()
    national = {"mp", "mep", "government", "president", "party"}
    people: dict[str, dict] = {}
    type_counts = collections.Counter()
    problem_counts = collections.Counter()
    loc_counts = collections.Counter()
    for f, d in parsed.items():
        ls = sorted(listings[f], key=lambda r: folder_order.get(r["folder"], 99))
        name = clean_name(ls[0]["person"] or d["name"])
        key = person_key(name)
        pid = pid_of(key)
        positions = []
        for r in ls:
            grp = group_of(r["category"], r["position"])
            role = role_of(r["position"], r["institution"], r["category"], d["work"])
            loc = None if grp in national else geo.locate(r["institution"], d["work"], r["position"])
            loc_counts[(grp, bool(loc))] += 1
            pos = [grp, r["category"], r["institution"], r["position"], role, loc or ""]
            if pos not in positions:
                positions.append(pos)
        folders_of = sorted({r["folder"] for r in ls}, key=lambda x: folder_order.get(x, 99))
        check = any(re.search(r"f\d|y3|y4", x) for x in folders_of)
        type_counts[(d["version"], d["type"])] += 1
        for pr in d["problems"]:
            problem_counts[pr.split(":")[0] + ":" + pr.split(":")[1]] += 1
        rec = {
            "id": f[:-4], "f": folders_of, "y": d["year"], "t": d["type"], "tr": d["type_raw"],
            "v": d["version"], "no": d["entry_no"], "ed": d["entry_date"], "dd": d["decl_date"],
            "corr": d["correction"], "chk": check, "cur": d["form_cur"],
            "work": d["work"], "pos": positions, "m": d["m"], "warn": sorted(set(d["problems"]))[:20],
            # each table: schema, rows as typed, and the euro value of its money cells
            "tb": [[schema_ids[k], rows, eur] for k, rows, eur in d["tables"]],
        }
        if d["form_failed"]:
            rec["bad"] = 1
        p = people.setdefault(pid, {"id": pid, "names": collections.Counter(), "decls": []})
        p["names"][name] += 1
        p["decls"].append(rec)

    # ---- write output
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "p").mkdir(parents=True)
    (OUT / "rank").mkdir()
    (OUT / "geo").mkdir()

    group_rank = {g: i for i, g in enumerate(POLITICAL + ["judiciary", "officials", "companies"])}
    rank_rows: dict[int, list] = collections.defaultdict(list)
    people_index = []
    inst_dict: dict[str, int] = {}

    def intern(s: str) -> int:
        if s not in inst_dict:
            inst_dict[s] = len(inst_dict)
        return inst_dict[s]

    metric_keys = ["inc", "inc_s", "inc_p", "sal", "bank", "cash", "funds", "sav", "recv", "debt", "sec", "shr",
                   "fin", "re_n", "land_n", "re_v", "land", "veh_n", "veh_v", "shr_n", "net"]
    type_order = {"annual": 0, "exit": 1, "exit2": 2, "entry": 3, "change": 4}
    annual_series: dict[str, dict[int, dict]] = {}  # pid -> year -> ranking record (annual only)
    for pid, p in people.items():
        name = p["names"].most_common(1)[0][0]
        decls = sorted(p["decls"], key=lambda r: (r["y"] or 0, date_key(r["ed"])), reverse=True)
        latest = decls[0]
        # the person's "main" group: the most political one they ever held
        groups = {pos[0] for r in decls for pos in r["pos"]}
        main_group = min(groups, key=lambda g: group_rank.get(g, 99))
        lp = latest["pos"][0]
        years = sorted({r["y"] for r in decls if r["y"]})
        people_index.append([pid, name, main_group, intern(lp[2] or lp[1]), intern(lp[3]), years[-1] if years else None,
                             len(decls)])
        doc = {"id": pid, "name": name, "aliases": [n for n in p["names"] if n != name], "group": main_group,
               "decls": decls}
        d = OUT / "p" / pid[:2]
        d.mkdir(exist_ok=True)
        (d / f"{pid}.json").write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

        # one ranking row per (year, type): the latest filed, preferring the regular register over checks
        best: dict[tuple, dict] = {}
        for r in decls:
            if not r["m"] or not r["y"]:
                continue
            k = (r["y"], r["t"])
            cur = best.get(k)
            if cur is None or (cur["chk"] and not r["chk"]) or (cur["chk"] == r["chk"] and date_key(r["ed"]) > date_key(cur["ed"])):
                best[k] = r
        for (y, t), r in best.items():
            g0 = min(r["pos"], key=lambda pos: group_rank.get(pos[0], 99))
            row = [pid, name, g0[0], intern(g0[2] or g0[1]), intern(g0[3]), type_order.get(t, 9),
                   r["id"], r["f"][0], 1 if r["chk"] else 0, g0[4], g0[5]] + [r["m"].get(k, 0) for k in metric_keys]
            rank_rows[y].append(row)
            if t == "annual":
                annual_series.setdefault(pid, {})[y] = row

    rank_cols = ["pid", "name", "group", "inst", "pos", "type", "file", "folder", "chk", "role", "loc"] + metric_keys
    RC = {c: i for i, c in enumerate(rank_cols)}
    years_info = []
    for y, rows in sorted(rank_rows.items()):
        rows.sort(key=lambda r: -r[RC["inc"]])
        (OUT / "rank" / f"{y}.json").write_text(json.dumps({"cols": rank_cols, "rows": rows}, ensure_ascii=False,
                                                           separators=(",", ":")), encoding="utf-8")
        years_info.append({"year": y, "rows": len(rows), "annual": sum(1 for r in rows if r[RC["type"]] == 0)})

    # ---- outliers
    outliers = find_outliers(rank_rows, annual_series, RC)
    out_cols = ["pid", "name", "year", "kind", "metric", "value", "ref", "ratio", "role", "loc", "group",
                "file", "folder", "from_year", "n"]
    (OUT / "outliers.json").write_text(json.dumps({"cols": out_cols, "rows": outliers}, ensure_ascii=False,
                                                  separators=(",", ":")), encoding="utf-8")

    # ---- geography for the map and labels
    write_geo(geo)

    people_index.sort(key=lambda r: r[1])
    strings = [None] * len(inst_dict)
    for s, i in inst_dict.items():
        strings[i] = s
    (OUT / "people.json").write_text(json.dumps({"cols": ["pid", "name", "group", "inst", "pos", "last", "n"],
                                                 "rows": people_index},
                                                ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    role_counts = collections.Counter(r[RC["role"]] for rows in rank_rows.values() for r in rows)
    meta = {
        "built": time.strftime("%Y-%m-%d %H:%M"), "register": REGISTER,
        "declarations": len(parsed), "listed": len(listings), "people": len(people),
        "years": years_info, "folders": folders, "political": POLITICAL,
        "type_order": sorted(type_order, key=type_order.get), "schemas": schema_list,
        "bgn_per_eur": BGN_PER_EUR, "metrics": metric_keys,
        "provinces": {c: [geo.prov_name[c], PROVINCE_EN.get(c, c)] for c in sorted(geo.prov_name)},
        "municipalities": {c: [n, c[:3]] for c, n in sorted(geo.muni_name.items())},
        "roles": dict(role_counts.most_common()),
        "outlier_counts": dict(collections.Counter(o[3] for o in outliers)),
    }
    (OUT / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (OUT / "strings.json").write_text(json.dumps(strings, ensure_ascii=False), encoding="utf-8")
    print("located:", {f"{g}{'+' if ok else '-'}": n for (g, ok), n in sorted(loc_counts.items())})
    print("outliers:", meta["outlier_counts"])
    print("declaration formats/types:", dict(type_counts.most_common()))
    print("problems:", dict(problem_counts.most_common(25)))
    if errors:
        print("parse errors (first 10):", errors[:10])
    size = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file())
    print(f"people {len(people):,}; years {[y['year'] for y in years_info]}; output {size / 1e6:.0f} MB; {time.time() - t0:.0f}s")
    print(f"unknown values: {n_unknown:,} (data/unknowns.md)")
    if a.strict and n_unknown:
        sys.exit(1)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
