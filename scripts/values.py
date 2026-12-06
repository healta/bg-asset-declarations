"""Reading the hand-typed values in declarations: amounts, currencies and money rows.

Kept apart from build.py so that the field checks (fields.py), the validation report and
the tests use exactly the same readers as the site build.
"""

from __future__ import annotations

import datetime
import difflib
import functools
import math
import re

BGN_PER_EUR = 1.95583


# ----------------------------------------------------------------------------- numbers & money

NUM_RE = re.compile(r"\d{1,3}(?:[   '’]\d{3})+(?:[.,]\d{1,2})?(?!\d)|\d[\d.,]*")
# An account number (IBAN) typed into an amount cell: its check digits are not an amount ("BG77UBBS..." is not 77).
IBAN_RE = re.compile(r"(?<![A-Za-z])[A-Za-z]{2}\d{2} ?[A-Za-z]{4}(?: ?[A-Za-z0-9]){10,26}(?![A-Za-z0-9])")
YEAR_PREFIX_RE = re.compile(r"^\s*(19|20)\d\d\s*(г\.?|година)?\s*[-–:]\s*(?=\d)")


def _read_token(tok: str) -> list[float]:
    """Readings of one numeric token, most likely first."""
    if tok.isdigit():
        return [float(tok)]
    # mixed separators between groups of three: "2.007,776" is 2,007,776 typed with two
    # different separators, or 2007.776 with three decimals
    m = re.fullmatch(r"(\d{1,3})([.,])(\d{3})(?!\2)([.,])(\d{3})", tok)
    if m:
        a, b, c = m.group(1), m.group(3), m.group(5)
        return [float(a + b + c), float(a + b + "." + c)]
    # grouped thousands, optional decimals: 1.234 / 1,234,567 / 1.234,56 / 1,234.56
    m = re.fullmatch(r"(\d{1,3}(?:([.,])\d{3})(?:\2\d{3})*)(?:([.,])(\d{1,2}))?", tok)
    if m and (m.group(3) is None or m.group(3) != m.group(2)):
        sep = m.group(2)
        whole = float(m.group(1).replace(sep, ""))
        if m.group(3) is None and m.group(1).count(sep) == 1:
            # "46.598" / "1,500": a thousands separator, or three decimals
            dec = float(m.group(1).replace(sep, "."))
            return [dec] if m.group(1).startswith("0") else [whole, dec]
        return [whole + (float("0." + m.group(4)) if m.group(4) else 0.0)]
    m = re.fullmatch(r"(\d+)[.,](\d+)", tok)  # 1234.5 / 1234,56
    if m:
        return [float(m.group(1) + "." + m.group(2))]
    m = re.match(r"\d+(?:[.,]\d{1,2}(?!\d))?", tok)  # "98680,1,8%" -> 98680.1
    return [float(m.group(0).replace(",", "."))] if m else []


NUMBER_WORDS = {
    "нула": 0, "един": 1, "една": 1, "едно": 1, "два": 2, "две": 2, "три": 3, "четири": 4, "пет": 5, "шест": 6,
    "седем": 7, "осем": 8, "девет": 9, "десет": 10, "единадесет": 11, "единайсет": 11, "дванадесет": 12, "дванайсет": 12,
    "тринадесет": 13, "тринайсет": 13, "четиринадесет": 14, "четиринайсет": 14, "петнадесет": 15, "петнайсет": 15,
    "шестнадесет": 16, "шестнайсет": 16, "седемнадесет": 17, "седемнайсет": 17, "осемнадесет": 18, "осемнайсет": 18,
    "деветнадесет": 19, "деветнайсет": 19, "двадесет": 20, "двайсет": 20, "тридесет": 30, "трийсет": 30,
    "четиридесет": 40, "четирийсет": 40, "петдесет": 50, "шестдесет": 60, "седемдесет": 70, "осемдесет": 80,
    "деветдесет": 90, "сто": 100, "двеста": 200, "триста": 300, "четиристотин": 400, "петстотин": 500,
    "шестстотин": 600, "седемстотин": 700, "осемстотин": 800, "деветстотин": 900,
}
SCALE_WORDS = {"хиляда": 1000, "хиляди": 1000, "милион": 1_000_000, "милиона": 1_000_000, "милиард": 1e9, "милиарда": 1e9}
FILLER_WORDS = {"и", "лв", "лева", "лев", "евро", "eur", "bgn", "български", "щатски", "долара"}


@functools.lru_cache(maxsize=4096)
def words_to_number(s: str) -> float | None:
    """'Четирдесет хиляди' -> 40000, 'шист хиляди шестотин осемдесет и два лв.' -> 6682 (typos are matched
    to the nearest number word), 'нула три' -> 0.3. None unless every word is a number word."""
    toks = re.findall(r"[а-яa-z]+", s.lower().replace("ѝ", "и"))
    vocab = list(NUMBER_WORDS) + list(SCALE_WORDS)
    vals = []
    for t in toks:
        if t in FILLER_WORDS:
            continue
        w = t if t in NUMBER_WORDS or t in SCALE_WORDS else next(iter(difflib.get_close_matches(t, vocab, 1, 0.75)), None)
        if w is None:
            return None
        vals.append(w)
    if not vals:
        return None
    if len(vals) == 2 and vals[0] == "нула" and NUMBER_WORDS.get(vals[1], 99) < 10:
        return NUMBER_WORDS[vals[1]] / 10  # "нула три" = 0.3
    total, cur = 0.0, 0.0
    for w in vals:
        if w in SCALE_WORDS:
            total += max(cur, 1) * SCALE_WORDS[w]
            cur = 0
        else:
            cur += NUMBER_WORDS[w]
    return total + cur


def fix_mojibake(s: str) -> str:
    """Cyrillic text stored as cp1251 bytes but read as Latin-1: 'Íåóñïåøíà' -> 'Неуспешна'."""
    if s and re.search(r"[À-ÿ]{3,}", s):
        for enc in ("cp1252", "latin-1"):
            try:
                fixed = s.encode(enc).decode("cp1251")
            except (UnicodeEncodeError, UnicodeDecodeError):
                continue
            if re.search(r"[А-Яа-я]{3,}", fixed):
                return fixed
    return s


EGN_RE = re.compile(r"(?<!\d)\d{10}(?!\d)")
EGN_WEIGHTS = (2, 4, 8, 5, 10, 9, 7, 3, 6)


def is_egn(s: str) -> bool:
    """A valid Bulgarian personal number: a birth date (month +20 or +40 for other centuries) and a check digit."""
    d = [int(c) for c in s]
    mm, dd = int(s[2:4]) % 20, int(s[4:6])
    if not (1 <= mm <= 12 and 1 <= dd <= 31 and int(s[2:4]) < 53):
        return False
    c = sum(w * x for w, x in zip(EGN_WEIGHTS, d)) % 11
    return (0 if c == 10 else c) == d[9]


def mask_egn(s: str) -> str:
    """Hide personal numbers (ЕГН) typed into free-text cells: '7411190548' -> '##########'."""
    if not s or not re.search(r"\d{10}", s):
        return s
    return EGN_RE.sub(lambda m: "#" * 10 if is_egn(m.group(0)) else m.group(0), s)


def parse_amount_alts(s: str) -> list[float]:
    """All plausible readings of a free-text amount ('435000', '10 000', '1.234,56', '50 хил.', 'пет хиляди')."""
    if not s:
        return []
    s = YEAR_PREFIX_RE.sub("", IBAN_RE.sub(" ", s))  # "2025 - 21.227 евро"
    m = NUM_RE.search(s)
    if not m:
        w = words_to_number(s) if re.search(r"[а-яА-Я]{3,}", s) else None
        return [w] if w is not None else []
    tok = re.sub(r"[   '’]", "", m.group(0))
    tok = re.sub(r"([.,])\1+", r"\1", tok).strip(".,")  # "320..30", "2014,,17"
    if not tok:
        return []
    vals = _read_token(tok)
    rest = s[m.end():m.end() + 12].lower()
    mult = 1_000_000 if "млн" in rest else 1000 if "хил" in rest else 1
    return [v * mult for v in vals]


# The register's first lists are of 2015; one declaration was filed late in 2014.
FIRST_FILED = 2014


def date_year(s: str, near: int | None = None) -> int | None:
    """The year of a hand-typed filing date, or None when it is not a plausible one (before FIRST_FILED or in the
    future): '27.12.2019', '2019-12-27', '12.12.19', '26.03.219', '20082025' (no separators). With `near`, the
    year of the register folder, a year typed with a digit too many ('27.12.20019', '06.11.20205') is read as
    its only reading from the year before `near` on."""
    last = datetime.date.today().year
    groups = re.findall(r"\d+", s or "")
    for g in groups:
        if len(g) == 4 and FIRST_FILED <= int(g) <= last:
            return int(g)
    if not groups:
        return None
    g = groups[-1]
    if len(groups) == 1 and len(g) == 8:  # "20082025": day, month and year run together
        g = g[4:]
    if len(g) == 2:
        found, lo = {2000 + int(g)}, FIRST_FILED
    elif len(g) == 3 and g[0] == "2":  # "219" for 2019
        found, lo = {2000 + int(g[1:])}, FIRST_FILED
    elif len(g) == 4:
        found, lo = {int(g)}, FIRST_FILED
    elif len(g) == 5 and near:
        found, lo = {int(g[:i] + g[i + 1:]) for i in range(5)}, near - 1
    else:
        return None
    found = {y for y in found if lo <= y <= last}
    return found.pop() if len(found) == 1 else None


def parse_amount(s: str) -> float | None:
    alts = parse_amount_alts(s)
    return alts[0] if alts else None


CURRENCY_WORDS = re.compile(r"лв\.?|лева|лев|bgn|eur|евро|usd|долар[аи]?|щ\.?\s?д\.?|gbp|chf|€|\$|£")
# Cyrillic letters that look like Latin ones, upper case included ("ВGN": В for B, after lower-casing в)
LOOKALIKE = str.maketrans("аесорхувкмнтАЕСОРХУВКМНТ", "aecopxybkmhtAECOPXYBKMHT")
CURRENCY_CODES = ("bgn", "eur", "usd", "gbp", "chf", "rub", "ron", "pln", "jpy", "cny", "try", "cad", "aud", "sek", "nok",
                  "dkk", "czk", "huf")
# The Latin key under each Cyrillic letter, for codes typed with a Bulgarian layout still on.
BDS_KEYS = str.maketrans("уеишщксдзцьяаожгтнвмчюйъэфхпрлб", "wertyuiop[asdfghjkl;'zxcvbnm,./")
PHONETIC_KEYS = str.maketrans("явертъуиопасдфгхйклзьцжбнм", "qwertyuiopasdfghjklzxcvbnm")


def norm_currency(s: str) -> str | None:
    t = re.sub(r"[\s.]", "", (s or "").lower())
    if not t:
        return None
    if t.startswith(("лв", "лев")) or t in ("lev", "leva", "lv", "bgl"):
        return "BGN"
    if "евр" in t or t.startswith("€"):
        return "EUR"
    if "дол" in t or "щд" in t or "щатск" in t or "$" in t or t in ("усд", "us"):
        return "USD"
    if ("тур" in t and "лир" in t) or "try" in t:
        return "TRY"
    if "паунд" in t or "лир" in t or "£" in t or "стерлинг" in t:
        return "GBP"
    if "франк" in t or "швфр" in t or "шфр" in t:
        return "CHF"
    if "руб" in t:
        return "RUB"
    if "лей" in t or "леи" in t:
        return "RON"
    if "злот" in t:
        return "PLN"
    if "йен" in t:
        return "JPY"
    if "юан" in t:
        return "CNY"
    if re.search(r"злат|gold|xau|сребр|silver", t):
        return "GOLD"
    if re.search(r"btc|биткойн|bitcoin|етер|ether|eth|usdt|крипто|crypto|solana|hyperliquid|icx|xrp|ripple|cardano|dogecoin", t):
        return "CRYPTO"
    lat = t.translate(LOOKALIKE)  # "ЕUR" typed with a Cyrillic Е
    for code in CURRENCY_CODES:
        if code in lat:
            return code.upper()
    for layout in (BDS_KEYS, PHONETIC_KEYS):  # "ФЖХ" = BGN typed with the Bulgarian keyboard layout on
        keyed = t.translate(layout)
        if keyed in CURRENCY_CODES:
            return keyed.upper()
    up = lat.upper()
    if len(up) == 3 and up.isascii() and up.isalpha():
        return up
    return "?" + t[:20]


class Money:
    def __init__(self, fx: dict, year: int | None):
        self.fx = fx
        self.year = year or 2025

    def rate(self, cur: str) -> float | None:
        """BGN per unit of `cur` at the end of the declaration year (nearest year if missing)."""
        if cur == "BGN":
            return 1.0
        if cur == "EUR":
            return BGN_PER_EUR
        for dy in [0, -1, 1, -2, 2, -3, -4, -5, -6, -7, -8]:
            r = self.fx.get(str(self.year + dy), {}).get(cur)
            if r:
                return r
        return None

    def eur(self, amount_txt: str, cur_txt: str, eq_txt: str, eq_cur: str, local_cur: str) -> tuple[float | None, str | None]:
        """Value in EUR of one money row, and a note when the row needed a judgement call.

        The amount is converted from its own currency. The declarant's "equivalent" column
        settles ambiguous number formats; when it contradicts the amount (a typo in one of
        the two, or leva/euro swapped around the 2026 changeover) the lower value is used,
        so that typos cannot push anyone up the rankings.
        """
        alts = parse_amount_alts(amount_txt)
        eq = parse_amount(eq_txt)
        eq_eur = None if eq is None else eq * (1.0 if eq_cur == "EUR" else 1 / BGN_PER_EUR)
        cur = norm_currency(cur_txt) or local_cur
        r = None if cur.startswith("?") or cur in ("CRYPTO", "GOLD") else self.rate(cur)
        descriptive = bool(re.search(r"[a-zа-я]{3,}", CURRENCY_WORDS.sub("", amount_txt.lower())))
        if alts and r is not None and not (descriptive and eq_eur is not None):
            cands = [a * r / BGN_PER_EUR for a in alts]
            v = cands[0]
            if eq_eur is None or eq_eur <= 0 or v <= 0:
                return v, ("descriptive amount" if descriptive else None)
            if len(cands) > 1:
                v = min(cands, key=lambda c: abs(math.log((c + 1) / (eq_eur + 1))))
            ratio = v / eq_eur
            if any(abs(ratio / f - 1) < 0.012 for f in (BGN_PER_EUR, 1 / BGN_PER_EUR, BGN_PER_EUR ** 2, BGN_PER_EUR ** -2)):
                return min(v, eq_eur), "leva/euro mixed up"
            if not 0.6 <= ratio <= 1.67:
                return min(v, eq_eur), "amount and equivalent disagree"
            return v, None
        if eq_eur is not None:
            return eq_eur, None
        if alts:
            return None, f"currency:{cur}"
        return None, ("amount:" + amount_txt[:30]) if amount_txt.strip() else None


def header_currency(header: str, default: str) -> str:
    h = header.lower()
    if "евро" in h:
        return "EUR"
    if "лв" in h or "лева" in h:
        return "BGN"
    return default
