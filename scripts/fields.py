"""Every field of a declaration, its type, and a reader that says whether the value was understood.

Each value gets one of five statuses:
  ok       the reader understood it (a number, a currency, a category, a known place...)
  empty    the cell is blank
  none     the declarant wrote that there is nothing ("не", "няма", "-", "наследство" as a price)
  invalid  recognised as wrong for the column, with the reason: an area typed in the
           ownership-share column, a year 2925, a spreadsheet "###", a bank name where the
           amount should be. Reported, not guessed at.
  unknown  no rule covers it. Listed in data/unknowns.md by build.py; the corpus test
           (tests/test_corpus.py) fails until every one is handled.

Typed fields (amounts, years, dates, shares) end as ok, none or invalid. Descriptive fields
(property type, source of funds, legal basis...) are matched against vocabularies, with
typos, Latin/Cyrillic look-alike letters, named banks and people, legal references and
values that belong to a related column all understood; what is left is unknown.

Fields are identified by where they come from: "Personal/Name", "DeclarationData/Year",
or "<table kind> / <column header>" for table columns. A column header that no rule
recognises, a table that no rule classifies, and an XML element nobody expects are
unknowns too.
"""

from __future__ import annotations

import collections
import difflib
import functools
import gzip
import re
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
from values import (BDS_KEYS, IBAN_RE, NUMBER_WORDS, PHONETIC_KEYS, date_year, fix_mojibake, mask_egn,  # noqa: E402
                    norm_currency, parse_amount, parse_amount_alts, words_to_number)

OK, EMPTY, NONE, INVALID, UNKNOWN = "ok", "empty", "none", "invalid", "unknown"
STATUSES = (OK, EMPTY, NONE, INVALID, UNKNOWN)


def low(s: str) -> str:
    s = (s or "").lower().replace("ё", "е").replace("ѝ", "и")
    s = re.sub(r"[\"'“”„«»`]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


LETTER = re.compile(r"[a-zа-я]")
# Latin and Cyrillic letters that look the same ("ATB" typed for "АТВ", "мoтopнa" with Latin o and p)
TO_CYR = str.maketrans("aeopcxykmtbh", "аеорсхукмтвн")
TO_LAT = str.maketrans("аеорсхукмтвн", "aeopcxykmtbh")
# Bulgarian typed with the Latin layout still on: "ofhflf, pd .rprkh" = "договор за лизинг"
FROM_BDS = {v: k for k, v in BDS_KEYS.items()}
FROM_PHONETIC = {v: k for k, v in PHONETIC_KEYS.items()}
PREPOSITIONS = {"в", "на", "по", "за", "от", "с", "и", "до", "към", "със", "във", "чрез", "при", "а"}

# A cell that says "nothing here" in any of the ways people type it.
NONE_RE = re.compile(
    r"(?:[-–—_.,;:/\\*+=~()…\[\] ]*|[хx]+(?: [хx]+)*|не|няма|нямам|нямя|нямa|нeма|n/?a|н/?а|н/п|н\.?п\.?|нп|не е приложимо|"
    r"неприложимо|непроложимо|неотносимо|не се отнася|не се прилага|не притежава[мт]?|липсва|липсват|без|нищо|нула|"
    r"n|н|0+|0[.,]0+|-+ ?няма ?-+|не декларирам|нямам такива|няма такива|нямам нищо за деклариране|"
    r"няма какво да декларирам|не съм|не развивам|нямам участие|няма участие|няма имущество|нямам информация|"
    r"няма информация|не съм запознат[а]?|неизвестен|неизвестна|неизвестно|не знам|не го знам|не е известно|"
    r"нямам? [а-я ]{2,40}|нямам? нищо за деклариране.*|не съм [а-я ]{2,40}|без (?:имущества?|дейност|доход[и]?|плащания)|"
    r"закрит[аио]?(?: на|,| -).*|закрит[аио]?|предстои закриване|празен|праа?зн[оаи]?|кв\.? ?м\.?|не ми е известн[оа]?)[.!]?")
SPREADSHEET_RE = re.compile(r"#+|#n/a|#ref!?|#value!?|#name\??|#div/0!?|=.*|"
                            r"[-+=]?.{0,40}![a-z$]+\d+(?::[a-z$]*\d*)?|"  # "-'Стр. 5'!O47:P", a cell reference
                            r"[-+=][a-z]{1,3}\d{1,5}(?:[-:+][a-z]{1,3}\d{1,5})*[а-я]?")  # "-E4", "-I44-Q44п": a formula


def is_none(v: str) -> bool:
    return bool(NONE_RE.fullmatch(low(v)))


def lev(a: str, b: str, cap: int = 3) -> int:
    """Edit distance, a swap of two neighbouring letters counting as one edit; gives up at `cap`."""
    if abs(len(a) - len(b)) >= cap:
        return cap
    prev2: list[int] = []
    prev = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            c = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] != b[j - 1]))
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                c = min(c, prev2[j - 2] + 1)
            cur[j] = c
        if min(cur) >= cap:
            return cap
        prev2, prev = prev, cur
    return min(prev[-1], cap)


PERSON_RE = re.compile(r"[А-Я][а-я]+(?:-[А-Я][а-я]+)?\s+[А-Я][а-я]+(?:-[А-Я][а-я]+)?(?:\s+[А-Я][а-я]+(?:-[А-Я][а-я]+)?)?")
INITIAL_NAME_RE = re.compile(r"[А-Я]\.\s?[А-Я][а-я]+")
COMPANY_RE = re.compile(r"(?<![а-яa-z])(оод|еоод|ад|еад|ет|кд|кда|сд|ltd|llc|gmbh|inc|plc|sa|ag|холдинг|груп|"
                        r"корпорация|кооперация|сдружение|фондация|банка|bank|асет мениджмънт|инвест)(?![а-яa-z])")
# Short codes only as whole words: "вск" is inside "Куковски", "ing" inside "consulting".
BANKS_RE = re.compile(r"(?<![а-яa-z])(?:дск|обб|пиб|цкб|бакб|иаб|кбц|ing|wise|n26|ccb|tbi|асв|еос|вск|вску|всув|kbc|bnp|"
                      r"бнп|ббр|dsk|ubb|ктб|иаб)(?![а-яa-z])|корпоративна търговска|bank(?![a-z])|leasing|"
                      r"уникредит|уни кредит|булбанк|пощенска|юробл?анк|първа инвестиционна|fibank|файбанк|"
                      r"централна кооперативна|райфайзен|експресбанк|сосиете|токуда|инвестбанк|търговска банка|тексим|"
                      r"общинска банка|интернешънъл асет|ибанк|revolut|револют|алианц|д банк|д-банк|"
                      r"българо-американска|прокредит|сибанк|креди агрикол|кредит агрикол|банка за развитие|"
                      r"eurobank|unicredit|postbank|paysera|изи кредит|easy credit|биг банк|"
                      r"кредисимо|вива кредит|лизинг|финанс|кредит(?![а-я])|фератум|ферратум|мъни плюс|матрикс|"
                      r"агенция за събиране|събиране на вземания|транс карт|провидент|смартфин|аксес финанс|аксес файненс|access finance|изи асет|"
                      r"взаимоспомагателн|взаимо.?спомагателн|вс ?каса|каса(?![а-я])|credissimo|"
                      r"transcard|icard|ай кард|mastercard|visa|кинти|бресингтън|kbc")


def named_counterparty(v: str) -> str | None:
    """A bank, company or person named instead of a type ('ДСК', 'Ей Кей Дивелъпмънт ООД', 'Иван Петров Иванов')."""
    t = low(v)
    if BANKS_RE.search(t):
        return "bank"
    if COMPANY_RE.search(t):
        return "company"
    s = re.sub(r"^[^A-Za-zА-Яа-я]+|[^A-Za-zА-Яа-я.]+$", "", v)  # '0Добри ...', '"П. Волов"'
    if PERSON_RE.fullmatch(s) or INITIAL_NAME_RE.fullmatch(s) or re.fullmatch(r"[А-Я]{2,}(?:-[А-Я]{2,})?(?: [А-Я]{2,}(?:-[А-Я]{2,})?){2}", s) or \
            re.fullmatch(r"[а-я]+ [а-я]+ов[а]?|[а-я]+ [а-я]+ [а-я]+(ов|ова|ев|ева|ски|ска|ин|ина)", t):
        return "person"
    return None


LEGAL_REF_RE = re.compile(r"[чц]л\.? ?\d+|ал\.? ?\d+|т\.? ?\d+ от|§ ?\d+|по чл|по силата на|съгласно (чл|закон)|"
                          r"(?<![а-я])[ит]\.? ?д\.? ?-? ?\d+|"  # "И.Д.1237/2014", "ИД-1817/2011": an enforcement case
                          r"(?<![а-я])(зздфл|зодфл|ззд|тз|кт|ск|зсплз|зспзз|здфл|гпк|зкпо|зс|зн|зус|зоз|здвпо)(?![а-я])|"
                          r"гр\.? ?д\.? ?\d+|гр\.? ?дел|ч\.? ?гр\.? ?д|(?<![а-я])[гит]д ?\d+|изп\.? ?д|по гд|"
                          r"\d{5,} ?/ ?[\d.]+|\d{12,}|по [иг]д(?![а-я])")
LAW_ACRONYM_RE = re.compile(r"(?<![А-Яа-я])З[А-Я]{2,9}(?![А-Яа-я])")  # "ЗУЖВГМЖСВ": Закон за ...
CONTRACT_REF_RE = re.compile(r"рег\.? ?№? ?\d+ ?/ ?\d{2,4}|(д-р|дог|договор|ф-ра|фактура|нот\.? ?акт|н\.а\.|ппнп|дппнп|анекс|протокол|споразумение)"
                             r"[^а-я]{0,4}(№|n|no|\d)|№ ?\d+|\d+/\d{1,2}[.-]\d{1,2}[.-]\d{2,4}|\d{5,}|[a-z]{1,4}\d{5,}")
PLATE_RE = re.compile(r"[авекмнорстухabekmhopctyx]{1,2} ?\d{4} ?[авекмнорстухabekmhopctyx]{2}")


# ----------------------------------------------------------------------------- readers
# Each reader takes the cell text (whitespace collapsed, never empty) and a context, and
# returns (status, value); for INVALID the value is the reason.

def _amount(v, ctx, none_extra=None):
    alts = parse_amount_alts(v)
    if alts:
        return OK, alts[0]
    t = low(v)
    if is_none(v) or (none_extra is not None and none_extra.search(t)):
        return NONE, None
    if SPREADSHEET_RE.fullmatch(t):
        return INVALID, "spreadsheet artefact"
    if re.fullmatch(r"(лв|лева|bgn|евро|eur|€|ст|з+|о|o|п|с|пе|г)\.?", t) or norm_currency(v) in ("BGN", "EUR") and len(t) < 8:
        return INVALID, "currency or a letter instead of an amount"
    if IBAN_RE.search(v):
        return INVALID, "an account number (IBAN), not an amount"
    if named_counterparty(v) or LETTER.search(t):
        return INVALID, "text instead of an amount"
    return UNKNOWN, None


def read_amount(v, ctx):
    return _amount(v, ctx)


NO_PRICE_RE = re.compile(
    r"наслед|надледство|дарен|дар(?![а-я])|завещ|делба|реституц|безвъз|безвъзм|възстанов|приватиз|давност|строител|строеж|"
    r"построен|изграден|не е известна|неизвестна|не помня|не си спомням|няма данни|сио|съпружеска|подарък|апорт|лизинг|"
    r"замяна|размяна|бартер|не е посочена|не е оценен|без цена|по данъчна оценка|данъчна оценка|оценка|включен|вкл\.|"
    r"в т\.? ?ч|в цената|заедно с|обща с|общ на|кна|жск|право на|собственик|ипотечен|кредит|съдебн|решение|обезщет|"
    r"преназначение|прехвърляне|покупк|продажб|аренда|наем|непарична вноска|бонус|учредяване|самоосигуряващо|"
    r"от родителите|бракуван|неприложимо|^о$|^o$|насл|обещет|закупен[а]? от|платена с|с апартамента|обща цена|"
    r"^обща$|смяна на предназначение|стопански начин")


def read_price(v, ctx):
    return _amount(v, ctx, NO_PRICE_RE)


NO_INCOME_RE = re.compile(r"пенсионер|безработ|майчинство|няма доход|нямам доход|без доход|не е получаван|не е получил|"
                          r"не получава|не работ|учащ|студент|ученик|почина|не съм запозната|нямам информация")


def read_income(v, ctx):
    st, val = _amount(v, ctx, NO_INCOME_RE)
    if st == INVALID and re.fullmatch(r"[а-яa-z]{1,2}\.?", low(v)):
        return INVALID, "stray letters"
    return st, val


def read_currency(v, ctx):
    if is_none(v):
        return NONE, None
    c = norm_currency(v)
    if not c.startswith("?"):
        return OK, c
    if re.search(r"\d", v) or words_to_number(v) is not None:
        return INVALID, "a number in the currency column"
    return UNKNOWN, None


YEAR_RE = re.compile(r"(?<!\d)(1[89]\d\d|20\d\d)(?!\d)")


def read_year(v, ctx):
    t = low(v)
    m = YEAR_RE.search(t)
    if m:
        y = int(m.group(1))
        if 1850 <= y <= (ctx.get("filed") or 2026) + 1:
            return OK, y
        return INVALID, "year in the future"
    if is_none(v) or re.fullmatch(r"0+([.,]0+)*", t) or NO_PRICE_RE.search(t):
        return NONE, None
    if re.search(r"\d", t):
        return INVALID, "not a valid year"
    return INVALID, "text instead of a year"


def read_number(v, ctx):
    x = parse_amount(v)
    if x is not None:
        return OK, x
    t = low(v)
    if is_none(v) or re.search(r"неясно|не е посочен|няма данни", t):
        return NONE, None
    return INVALID, "not a number"


def read_seq(v, ctx):
    t = low(v)
    if re.fullmatch(r"[\d.,/ -]*\d[\d.,/ -]*[а-яa-z]?\.?", t):
        return OK, v
    if SPREADSHEET_RE.fullmatch(t):
        return INVALID, "spreadsheet artefact"
    return UNKNOWN, None


# ----------------------------------------------------------------------------- shares

UNICODE_FRACTIONS = {"½": "1/2", "⅓": "1/3", "⅔": "2/3", "¼": "1/4", "¾": "3/4", "⅕": "1/5", "⅙": "1/6", "⅛": "1/8"}
ORDINAL_STEMS = {"втор": "две", "половин": "две", "трет": "три", "четвърт": "четири", "пет": "пет", "шест": "шест",
                 "седм": "седем", "осм": "осем", "девет": "девет", "десет": "десет", "четв": "четири"}
JOINT_RE = re.compile(r"сио|сеи|съпружеска|общност|съсобств|съвместн|общ(?![а-я])|обш|по равно|при равни|равни квоти|"
                      r"равни части|равни права|заедно и поотделно|заедно или поотделно|идеална|идеални|ид\. ?ч|ид ч|"
                      r"наслед|семейна|обща(?![а-я])|общо(?![а-я])|"
                      r"^со$|^с\.о\.$")
WHOLE_RE = re.compile(r"изцяло|цял|цяла|цяло|цялата|целия|целият|пълна|напълно|лично|лична|собствен|собственост|"
                      r"собственик|притежав|да|д|едноличн")
WHOLE_START_RE = re.compile(r"(?:изцяло|цял[аоия]?|цялата|целия|целият|цалата|едноличе?н[а-я]*|единствен[а-я]*|"
                            r"всичк[а-я]*|вцялост|в цялост|личн[а-я]*|собствен[аоия]?|собственост|моя собственост)"
                            r"(?![а-я])")
USE_RE = re.compile(r"право на ползване|ползвател|аренда|лизинг|фирмен|служебен|пълномощ|наем")
PART_RE = re.compile(r"част|различн")


def _cardinal(word: str) -> str | None:
    """The number word inside an ordinal: 'шести' -> 'шест', 'осемдесети' -> 'осемдесет', 'чтвърт' -> 'четири'."""
    for end in ("ина", "и", "а", "о", ""):
        if end and not word.endswith(end):
            continue
        base = word[:len(word) - len(end)] if end else word
        if base in ORDINAL_STEMS:
            return ORDINAL_STEMS[base]
        if NUMBER_WORDS.get(base, 0) >= 2:
            return base
    hit = difflib.get_close_matches(word, list(ORDINAL_STEMS), 1, 0.8)
    return ORDINAL_STEMS[hit[0]] if hit else None


def word_fraction(t: str) -> float | None:
    """'една втора' -> 0.5, 'пет шести' -> 5/6, 'четири сто и осемдесети' -> 4/180."""
    words = re.findall(r"[а-я]+", t)
    if len(words) < 2 or len(words) > 6:
        return None
    card = _cardinal(words[-1])
    if card is None:
        return None
    for k in range(1, len(words)):
        num = words_to_number(" ".join(words[:k]))
        den = words_to_number(" ".join(words[k:-1] + [card]))
        if num and den and 0 < num / den <= 1:
            return num / den
    return None


def read_share(v, ctx):
    """An owned fraction: '1/2', '1\\2', '!/2', '¼', 'една втора', 'пет-шести', '100%', '0,5', 'СИО', 'цялата'."""
    if is_none(v):
        return NONE, None
    t = low(v)
    if re.fullmatch(r"[a-z .]+", t):
        t = t.translate(TO_CYR)                       # "CO" typed in Latin
    for k, f in UNICODE_FRACTIONS.items():
        t = t.replace(k, f)
    t = re.sub(r"!(?=[/\d])|(?<=/)!", "1", t)         # "!/2", "1/!" typed without Shift
    t = re.sub(r"(?<=\d)[|іi](?=\d)", "/", t)          # "1|1", "1І2"
    t = re.sub(r"(?<=/)[_.]+(?=\d)", "", t)            # "1/_1", "1/.2"
    t = re.sub(r"\\|//+|:/|\./|\(|\)(?=\d)", "/", t)   # 1\2, 1//2, 1:/2, 1./2, 1(2, 1)2
    t = re.sub(r"\.\.+", ".", t)
    t = re.sub(r"^(\d{1,2})\s*-\s*(\d{1,3})$", r"\1/\2", t)  # "1-2"
    t = re.sub(r"\s+", " ", re.sub(r"(?<=[а-я])\s*[–—/-]\s*(?=[а-я])|(?<=[а-я])\.", " ", t)).strip()  # "пет–шести", "една/четв."
    m = re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*(?:кв\.? ?м\.?)?\s*от\s*(\d+(?:[.,]\d+)?)\s*(?:кв\.? ?м\.?)?", t)
    if m:  # "18кв.м.от1038кв.м."
        a, b = (float(x.replace(",", ".")) for x in m.groups())
        return (OK, a / b) if b and a <= b else (INVALID, "not a fraction")
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*[/:]\s*(\d+(?:[.,]\d+)?)", t)
    if m and m.group(1) == "0" and re.fullmatch(r"\d{2}", m.group(2)):
        return OK, float("0." + m.group(2))  # "0/25": 0,25 typed with a slash
    if m:
        a, b = (float(x.replace(",", ".")) for x in m.groups())
        if b and 0 < a / b <= 1:
            return OK, a / b
        return INVALID, "not a fraction"
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(%|процента|процент)", t)
    if m:
        p = float(m.group(1).replace(",", "."))
        return (OK, p / 100) if 0 < p <= 100 else (INVALID, "percentage over 100")
    m = re.fullmatch(r"(\d+(?:[.,]\d+)?)\.?(?:\s*-?\s*[а-я ]+)?", t)  # "1", "0,5 тъст", "1-наследство", "50 - лизинг"
    if m:
        x = float(m.group(1).replace(",", "."))
        if x == 0:
            return NONE, None
        if 0 < x <= 1:
            return OK, x
        if 1 < x <= 100:
            return OK, x / 100  # "50" = 50 %
        return INVALID, "looks like an area or amount, not a share"
    wf = word_fraction(t)
    if wf:
        return OK, wf
    if t in ("една", "едно", "един"):
        return OK, 1.0
    if t.startswith("половин"):
        return OK, 0.5
    if JOINT_RE.search(t):
        return OK, "joint"
    if WHOLE_RE.fullmatch(t) or WHOLE_START_RE.match(t):
        return OK, 1.0
    if USE_RE.search(t):
        return OK, "use"
    if PART_RE.search(t):
        return OK, "part"  # "ид. част", "различни": a part of unstated size
    if re.search(r"кв\.? ?м|\d", t):
        return INVALID, "looks like an area or amount, not a share"
    if named_counterparty(v) == "person":
        return INVALID, "a name, not a share"
    if match_category("acq_basis", t):
        return INVALID, "how it was acquired, not a share"
    if exact_place(t):
        return INVALID, "a place, not a share"
    return INVALID, "not a share"


def read_stake(v, ctx):
    """A holding in a company: a share ('50%', '1/2'), a nominal value ('5000 лв') or a number of shares ('два дяла')."""
    if is_none(v):
        return NONE, None
    t = re.sub(r"^з(?=\s*дял)", "3", low(v))  # "З дяла": a 3 typed as Cyrillic З
    m = re.search(r"(\d+(?:[.,]\d+)?|[а-я]+)\s*(дял|дяла|дяловe|дялове|глас|гласа|гласове|акци[яи]|бр)(?![а-я])", t)
    if m:
        n = parse_amount(m.group(1)) if m.group(1)[0].isdigit() else words_to_number(m.group(1))
        if n:
            return OK, ("count", n)
    if re.search(r"\d", t) and re.search(r"лв|лева|bgn|евро|eur|€", t):
        return OK, ("nominal", parse_amount(t))
    st, val = read_share(v, ctx)
    if st == INVALID and parse_amount(t) is not None:
        return OK, ("nominal", parse_amount(t))  # "5000": the nominal value of the stake
    if st == INVALID and re.search(r"член|управител|съдружник|учредител|председател|собственик", t):
        return OK, "role"
    return st, val


# ----------------------------------------------------------------------------- other typed fields

def read_person(v, ctx):
    """A name (of a person, or a company that owns or uses the asset)."""
    if is_none(v):
        return NONE, None
    if LETTER.search(low(v)):
        return OK, v
    return INVALID, "not a name"


def read_text(v, ctx):
    """Free text (company names, makes, descriptions): only needs some content."""
    if is_none(v):
        return NONE, None
    return (OK, v) if re.search(r"[a-zа-я0-9]", low(v)) else (NONE, None)


def read_private(v, ctx):
    """Personal ID numbers, passports, addresses and phones must be blank in the public register."""
    return (UNKNOWN, None) if re.search(r"\d|[a-zа-я]", low(v)) else (EMPTY, None)


YES_RE = re.compile(r"да|д|yes|y|х|x|v|✓|✔|\+|1|в страната|в чужбина|българия|бг|bg|от местни лица|местни лица|"
                    r"от чуждестранни лица|чуждестранни лица|към банки|банка|за сметка на декларатора|от декларатора|"
                    r"в полза на декларатора|декларатора|на декларатора|лично|лична|лични")
NO_RE = re.compile(r"не|no|n|0|0[.,]0+|няма|-+|нe|неприложимо|не е приложимо|липсва")


def read_flag(v, ctx):
    """A yes/no column ('В страната', 'Към банки') where people also write the bank, country, person, the amount
    again, or an interest rate."""
    t = low(v).strip(" .,;")
    if SPREADSHEET_RE.fullmatch(t):
        return INVALID, "spreadsheet artefact"
    if YES_RE.fullmatch(t):
        return OK, True
    if NO_RE.fullmatch(t) or is_none(v):
        return OK, False
    if LETTER.search(t):
        return OK, v  # yes, with a detail: "ОББ", "Германия", "Иван Петров"
    x = parse_amount(t)
    if x is not None:
        return OK, x  # the amount (or count, or rate) repeated in this column
    return UNKNOWN, None


MONTHS = {"януари": 1, "яну": 1, "февруари": 2, "фев": 2, "март": 3, "мар": 3, "април": 4, "апр": 4, "май": 5,
          "юни": 6, "юли": 7, "август": 8, "авг": 8, "септември": 9, "сеп": 9, "окт": 10, "октомври": 10,
          "ноември": 11, "ное": 11, "декември": 12, "дек": 12}
MONTH_RE = re.compile(r"(?<![а-я])(" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")[а-я]*\.?")


def _months_to_numbers(t: str) -> str:
    return MONTH_RE.sub(lambda m: f".{MONTHS[m.group(1)]:02d}.", t)


ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8, "ix": 9, "x": 10, "xi": 11, "xii": 12}


def read_date(v, ctx):
    t = _months_to_numbers(low(v))
    t = re.sub(r"(?<=[.\s/-])([ivx]{1,4})(?=[.\s/-])", lambda m: str(ROMAN.get(m.group(1), m.group(1))),
               t.translate(TO_LAT))                       # "23.IV.2025"
    t = re.sub(r"(?<=[./\- ])0((?:19|20)\d\d)(?!\d)", r"\1", t)  # "13.05.02025"
    m = re.fullmatch(r"(\d{1,2})[./](20\d\d)\s*(г\.?)?", t)
    if m and 1 <= int(m.group(1)) <= 12:
        return OK, f"{m.group(2)}-{int(m.group(1)):02d}"  # "04.2024": month and year
    m = re.search(r"(?<!\d)(\d{1,2})\D{0,3}?(\d{1,2})\D{0,3}((?:19|20)\d\d)(?!\d)", t) or \
        re.search(r"(?<!\d)(\d{1,2})[./,\- ]+(\d{1,2})[./,\- ]+(\d\d)(?!\d)", t)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        y = y + 2000 if y < 100 else y
        if "/" in t and d <= 12 < mo <= 31:
            d, mo = mo, d                                 # "5/14/2025": month first
        if 1 <= d <= 31 and 1 <= mo <= 12 and 1990 <= y <= 2030:
            return OK, f"{y:04d}-{mo:02d}-{d:02d}"
        return INVALID, "not a valid date"
    if is_none(v):
        return NONE, None
    return INVALID, "not a date"


def read_act_date(v, ctx):
    """The date of the act of appointment or release, often without a year: '30.10.', '13 май', 'октомври'."""
    st, val = read_date(v, ctx)
    if st == OK:
        return st, val
    t = _months_to_numbers(low(v))
    m = re.fullmatch(r"\.?(\d{1,2})\s*[./,\- ]+\s*(\d{1,2})\s*[./,\-]?\s*(г\.?)?", t)
    if m and 1 <= int(m.group(1)) <= 31 and 1 <= int(m.group(2)) <= 12:
        return OK, f"--{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    if re.fullmatch(r"\.\d\d\.", t):
        return OK, f"--{t[1:3]}"  # month only
    if is_none(v) or re.search(r"мандат|избори|ми(?![а-я])|предсрочно|оставка|освобожд", t):
        return NONE, None  # no act: the mandate ended
    return INVALID, "incomplete date"


def enum_reader(*allowed):
    def read(v, ctx):
        return (OK, v) if v in allowed else (UNKNOWN, None)
    return read


def read_hash(v, ctx):
    if re.fullmatch(r"[0-9A-Fa-f]{4,64}", v):
        return OK, v
    if "неуспешна валидация" in low(fix_mojibake(v)):
        return INVALID, "the form failed validation"
    return UNKNOWN, None


def read_int(v, ctx):
    return (OK, int(v)) if re.fullmatch(r"\d{1,9}", v) else (UNKNOWN, None)


def read_year_header(v, ctx):
    return (OK, int(v)) if re.fullmatch(r"(19|20)\d\d", v) else (INVALID, "not a year")


NAO_PLACEHOLDER = "доклад за съответствие/несъответствие"


def read_nao(v, ctx):
    """Meant for the audit office's conclusion; in practice the form's placeholder or stray keystrokes."""
    t = low(v)
    if NAO_PLACEHOLDER in t or is_none(v):
        return NONE, None
    return INVALID, "stray text, not an audit conclusion"


def read_name(v, ctx):
    if LETTER.search(low(v)):
        return OK, v
    return INVALID, "not a name"


# ----------------------------------------------------------------------------- categories
# (category, regex searched in the lower-cased value); the first match wins.

CATEGORIES: dict[str, list[tuple[str, str]]] = {
    "property_type": [
        ("rights", r"право на строеж|право на ползване|право на надстрояване|суперфиц|вещно право|право на собственост|"
                   r"право на пристрояване|право на прокарване|право на преминаване|право на застрояване|сервитут|"
                   r"предоставено право|предостъпено|плозване"),
        ("land", r"нива|ниви|ливад|лидавад|парк(?![а-я])|пасищ|мера|лозе|лозя|лозов|градин|овощ|гора|гори|горск|трайни|насажд|земеделск|земя|"
                 r"земи|полска|полски|изоставен|изостав|храсти|залесен|торище|угар|ориз|блат|посевна|сечище|"
                 r"нелесопригодн|землище|етерично|етерична|етерчно|маслена култура|маслодайн|разсадник|ягодов|малинов|"
                 r"орехов|черешов|ябълков|сливов|лавандул|пустееща|дървопроизводителна|широколистн|иглолистн|голина|"
                 r"пътища|тревн|аренд|параграф|§ ?4|нев[аи](?![а-я])|зал\.? ?терит|селскост|сел\.? ?ст\.? ?т|дърв\.? ?пл|насъжд|(?<![а-я])луп(?![а-я])|лесоустрой|"
                 r"(?<![а-я])нави(?![а-я])"),
        ("garage", r"гараж|паркомяст|паркинг|място за паркиране|паркоместа|навес за кола|паркомясно|парко ?мест|"
                   r"пм(?![а-я])|клетка|гргаж|парко(?![а-я])"),
        ("apartment", r"апартамент|ап\.|апа\.|апарт|жилище|общежити|мезонет|студио|гарсониер|боксониер|боксионер|стая|стаи|"
                      r"жилищен имот|самостоятелен обект|сое|самостоятелно обособен|мансард|ателие|етаж от|етаж|"
                      r"тераса|пентхаус|партер|арапратемн|аралтнамент"),
        ("house", r"къща|къша|вила|бунгало|сграда|постройк|масивн|паянтов|жилищна|лятна.кухня|еднофамилн|двуетажн|"
                  r"едноетажн|триетажн|баня|барака|фургон|караван|пристройк|надстройк|жилищна сграда|мжс(?![а-я])|хижа|ловен дом"),
        ("farm_building", r"мазе|маза|изба|телчар|телет|сайвант|казан|таван|склад|килер|хамбар|плевня|сеновал|обор|кошара|навес|стопанск|овчарник|"
                          r"краварник|свинарник|птицеферма|кочина|кокошар|пчелин|конюшня|животновъдн|оранжери|парник|"
                          r"силоз|силаж|хангар|подпокрив|подпрокрив|пространство|второстепенн|сушилн|люпилн|дърварник|битовк"),
        ("commercial", r"офис|магазин|търговск|заведени|ресторант|кафе|бар|бистро|хотел|кабинет|аптек|салон|обект|"
                       r"помещени|цех|производствен|промишлен|хале|хала|работилниц|ферма|бензиностанц|сервиз|автомивк|"
                       r"предприятие|завод|мелниц|фурна|пекарн|административн|бизнес|търговия|клиника|медицинск|"
                       r"фитнес|кантора|студио|база|почивна станция|къща за гости|ателие|зала|спортен|дюкян|"
                       r"фотоволт|централа|пункт|лаборатор|сладкарниц|боксове|диагност|павилион|дентал|център|механа|амбулатор|стомат|манипулацион|чакалн|бутик|фотов|съор|kw(?![a-z])|квт|клуб|пицари|обществено хранене|газостанц|рафинери|резачн|компресорн|бетонов|"
                       r"гсм(?![а-я])|закусвал"),
        ("plot", r"парцел|пар;ел|упи|урегулиран|поземлен|пи(?![а-я])|п\.и\.|дворно място|дворно|двор|място|терен|имот|"
                 r"кадастр|идентификатор|площ|урбанизиран|територия|застрояване|\d{5}\.\d{1,4}\.\d{1,4}|парц;ел|(?<![а-я])пии(?![а-я])|селищна тер"),
        ("other", r"други|друго|друг(?![а-я])|кладенец|гробно|басейн|игрище|язовир|езеро|водоем|рибарник|мина|кариера|"
                  r"улица|стълбище|коридор|общи части|асансьор|път(?![а-я])|кабел|подстанция|трафопост|идеалн|"
                  r"ид\.? ?ч|прилежащ|портиерн|покрив|котел|лифт|въжена|планировка|разрешение за строеж|смр(?![а-я])|"
                  r"недвижим|детски|кът(?![а-я])|санитарен|санитарни|тоалетн|параклис|църква|резервоар|лагер|трафо|септичн"),
    ],
    "vehicle_type": [
        ("trailer", r"ремарке|ремарки|ремърке|ремерке|полуремарке|прицеп|каравана|кемпер|кемпинг|фургон|платформа|"
                    r"respo|респо|количк"),
        ("motorcycle", r"мотоциклет|мотор(?!на лодка)|мопед|мотопед|скутер|атв|atv|четириколк|четириколесно|"
                       r"триколесно|бъги|квад|триколк|moto|утв|utv|мз(?![а-я])|ява(?![а-я])|jawa|ямаха|yamaha|"
                       r"кавазаки|kawasaki|харли|дукати|ducati|ktm|пиаджо|piaggio|веспа|vespa|априлия|симсон|"
                       r"педалетк|т ?макс"),
        ("bus", r"автобус|микробус"),
        ("truck", r"товарен|камион|тов\.|влекач|самосвал|бус|ван(?![а-я])|пикап|n1|n2|n3|специален|специализиран|"
                  r"автокран|автовишка|цистерна|линейка|катафалка|шаси|товарно|зил(?![а-я])|газ(?![а-я])|автовоз|"
                  r"пътна помощ|евакуатор|транзит|конект|теглич|ивеко|iveco"),
        ("boat", r"лодка|яхта|джет|кану|катер|водн|плавателн|гумена|надуваема|ветроход|кораб|баржа|понтон|rancraft|"
                 r"катамаран"),
        ("aircraft", r"самолет|хеликоптер|делтапланер|парапланер|дрон|балон|въздухоплават|планер|жироплан"),
        ("machinery", r"трактор|комбайн|мотокар|багер|товарач|техника|машина|машини|верижен|самоходн|косачк|мотофреза|"
                      r"мотокултиватор|сеялка|сеялки|култиватор|плуг|торачка|валяк|пръскачка|брана|фреза|сеносъбирач|щаер|щайер|steyr"),
        ("car", r"лек|лека|автомобил|автом|авт\.|авт(?![а-я])|кола|джип|мпс|пътнически|комби|седан|хечбек|кабрио|"
                r"кросоувър|suv|суб|сув|суф|m1|електромобил|л\.? ?а(?![а-я])|л/а|ауди|audi|бмв|bmw|мерцедес|mercedes|"
                r"тойота|toyota|фолксваген|volkswagen|vw|опел|opel|форд|ford|пежо|peugeot|рено|renault|шкода|skoda|"
                r"хонда|honda|хюндай|hyundai|киа|kia|мазда|mazda|нисан|nissan|сузуки|suzuki|фиат|fiat|ситроен|"
                r"citroen|волво|volvo|дачия|dacia|субару|subaru|мицубиши|mitsubishi|лексус|lexus|порше|porsche|"
                r"ланд ровър|land rover|рейндж|range rover|jeep|тесла|tesla|сеат|seat|алфа|alfa|лада|lada|ваз(?![а-я])|лимузин|фият|акура|acura|(?<![а-я])нива(?![а-я])|"
                r"шевролет|chevrolet|кадилак|додж|dodge|мини|mini|смарт|smart|инфинити|ягуар|jaguar|мазерати|бентли|"
                r"ферари|ламборгини|ровър|исузу|isuzu|ssangyong|санг йонг|дайхатсу|lincoln|линкълн|cupra|купра|byd|"
                r"mg(?![а-я])|geely|chery|haval|polestar|пс(?![а-я])|п\.с\.|деу|daewoo|ланчия|lancia|заз(?![а-я])|"
                r"москвич|волга|вартбург|трабант|карок|кодиак|октавия|фабия|суперб|голф|пасат|поло(?![а-я])|тигуан|"
                r"туарег|кади(?![а-я])|шаран|ибиза|леон|клио|меган|логан|дъстър|сандеро|корса|астра|вектра|фиеста|"
                r"фокус|мондео|куга|ярис|корола|авенсис|рав ?4|крузър|приус|матиз|fiorino|фиорино|avtomobil|"
                r"awtomobil|auto|car(?![a-z])|(?<![а-яa-z0-9])[хx][1-7](?![0-9])|(?<!\d)\d{3} ?[di](?![a-z])|"
                r"грейт уол|great wall|swv|t-?roc|wv(?![a-z])"),
        ("other", r"други|друго|велосипед|тротинетк|електрическ|кари|снегоход|джетски|пмс|сухопътн|превозно"),
    ],
    "machinery_type": [
        ("tractor", r"трактор|трактoр|мотокултиватор|мотофреза|верижен|колесен|колесар|юмз|мтз|т-?25|т-?16|т-?150|"
                    r"тк-?80|john deere|джон диър|кубота|kubota|беларус|claas|клаас|case|кейс|new holland|ню холанд|"
                    r"fendt|фент|zetor|зетор|massey|мaсей|lamborghini|ламборджини|same|deutz|дойц|valtra|landini|"
                    r"ландини|carraro|щаер|щайер|steyr"),
        ("harvester", r"комбайн|хедер|хеде(?![а-я])|жътв|берачк|ваденк|сеносъбирач|сенокосач|балопреса|силажир|"
                      r"вадачк|картоф|тиквар|подбирач|събилач|камбайн|(?<![а-я])нива(?![а-я])"),
        ("trailer", r"ремарке|полуремарке|прицеп|платформа|цистерна|водоноск|тороразпръсквач|каруца|количк"),
        ("implement", r"брана|плуг|разрохв|разрохк|култиватор|сеялк|пръскачк|косачк|фреза|ротовейтор|балир|преса|мулчер|дискова|дискови|"
                      r"гребло|сенообръщач|разпръсквач|торачк|окопвач|подравнител|лющач|валяк|рало|инвентар|прикачн|"
                      r"навесн|триор|сортир|рязач|храсторез|резачк|трион|косач|тример|шредер|дробилк|смесител|"
                      r"турбодробилк|чизел|дълбокорохк|дълбоч|гапер|сечка|раздробител|листоотстранител|вършачка|"
                      r"машина за|инсталация|напоителн|приспособлени|адаптер|ямокоп|ямкокоп|ямкокуп|свредел|слам|"
                      r"аератор|ножиц|апликатор|миксер|фураж|присоб|торовнасян|връзвател|разбухвач|четка|сеалк|лехообразувател"),
        ("loader", r"багер|товарач|мотокар|кар(?![а-я])|телескопичен|кран|булдозер|грейдер|челен|jcb|бобкат|самоходн|"
                   r"машина|техника|атв|atv|бъги|квад|утв|utv|въжена линия|лебедка|фадром|фандром|хендлер"),
        ("vehicle", r"автомобил|кола|камион|камьон|бус|пикап|джип|шаси|товарен|превозно средство|мпс|четириколесно|"
                    r"високопроходим|лодка|плавателен"),
        ("other", r"други|друго|генератор|помпа|агрегат|компресор|дизел|двигател|мелачка|миялна|сушилн|инкубатор|доилн|"
                  r"резервоар|хладилн|система|оборудване|съоръжение|пчел|кошер|земеделска техтика|земеделска техника|"
                  r"навигац|волан|транспорт[ьеъ]?о?р|конвейер|влагомер|табло|шлайф|децимал|кантар|везна|струг|"
                  r"абрихт|банциг|банцинг|ножовк|точило|макара|транспортна лента|охладител|танк|шнек"),
    ],
    "acq_basis": [
        ("inheritance", r"наслед|насл(?![а-я])|наледство|надледство|завещ"),
        ("gift", r"дарени|дарен|дар(?![а-я])|подарък|безвъзмез|безвъзм|дарствен"),
        ("division", r"делба|делб"),
        ("construction", r"строеж|строител|построен|построяване|изграж|изграден|отстъпено право|суперфиц|новострой|"
                         r"въвеждане в експлоатация|акт 16|разрешение за строеж|надстрояване|пристрояване|"
                         r"преустройство|реконструкц|жск|кна"),
        ("restitution", r"реституц|възстанов|обезщетен|обещетен|зсплз|оспзг|осзг|поземлена комисия|оземляване|"
                        r"малоимотни|решение на (общинска|поземлена) (служба|комисия)|пк(?![а-я])|по регулация|регулация|"
                        r"пуп(?![а-я])|обединяване"),
        ("privatisation", r"приватиз|бонова|бонове|масова|работнически|рмд"),
        ("company", r"апорт|учредяв|учредил|учредител|учреден|увеличение на капитала|увеличаване на капитала|вписване|"
                    r"регистрац|регистриране|основаване|основател|създаване|създаден|записване|придобиване на дялове|"
                    r"непарична вноска|вноска|капитал|преобразуван|конвертиран|конвентиран|сливане|вливане|разделяне|отделяне|акционер|ipo|първично|"
                    r"новосъздаден|разкриване|откриване|нова фирма|дружество по тз|фирма|наличен актив|нова(?![а-я])|"
                    r"д-р за управление|дялов|дял(?![а-я])|участие в дружество|тр(?![а-я])|довнас"),
        ("court", r"съд|давност|присъд|изпълнителн|публична продан|частен съдебен|чси|охранителен|обстоятелствена|"
                  r"постановление за възлагане|възлагане|вещи лица|обст\.|давн\.|владеене"),
        ("marriage", r"сио|брак|съпружеск|имуществена общност|чл\. ?50 от ск|съпр\.? ?общност"),
        ("exchange", r"замяна|размяна|бартер|обезщетение срещу|срещу отстъпено|срещу гледане|договор за гледане|гледане|"
                     r"вместо плащане"),
        ("purchase", r"покупк|продажб|купу|купен|закуп|покупа|покупка|договор|фактур|ф-ра|нотариал|нот\.|н\.а\.|търг|"
                     r"тръжна|аукцион|лизинг|придобит|възмезд|сделк|борс|брокер|инвест|пазар|покупо|покупко|"
                     r"разпоредителн|прехвърл|споразумен|продав|акт(?![а-я])|протокол|документ|сертификат|кредит|"
                     r"ипотечен|заем|заплата|лихво точки|лична употреба|лично ползване|лична упатреба|kauf|д-р|предв"),
        ("rights", r"право на ползване|право на пожизнено|пожизнено|вещно право|ползване|наем|аренда|запазено|обитаване"),
        ("other", r"други|друго|друг(?![а-я])|закон|решение|заповед|наредба|служебн|общин|държав|пенсион|застрах|премия|"
                  r"съсобеств|"
                  r"бонус|програма|опция|служител|работодател|награда|печалба|лотария|собственик|собствено|лични|"
                  r"ппнп|дппнп|промяна|ипотек"),
    ],
    "disposal_basis": [
        ("sale", r"продаж|продож|продаден|продадено|възмездн|възмезно|покупко|покупк|договор|сделк|нотариал|нот\.|търг|"
                 r"изкупуван|обратно изкуп|за бъдеща инвестиция|пр\.? на имот"),
        ("gift", r"дарени|дар(?![а-я])|безвъзмез|безвъзм|подар|запазва си правото|запазено право|златна линия"),
        ("exchange", r"замяна|размяна|бартер|срещу гледане|срешу гледане|гледане и издръжка|издръжка|срещу строителство"),
        ("scrap", r"бракув|бразкув|брак(?![а-я])|скрап|дерегистр|унищож|кражба|краден|открадн|предаден за|разкомплект|"
                  r"катастроф|тотал|прекратяване на регистрацията|прекратена регистрация|старо желязо|утилизац|"
                  r"свален[и]? от|автокаско|каско|обезщетение|събор|отписан|спрян|спиране от движение"),
        ("division", r"делба|делб"),
        ("company", r"апорт|ликвидац|заличав|прекратяван|преобразуван|сливане|вливане|намаляване на капитала|излизане|"
                    r"напускане|изключване|обезсилване|закрито|закриване|чл\. ?129 от тз"),
        ("court", r"съд|публична продан|отчуждаване|принудител|отнемане|конфискац|чси"),
        ("other", r"прехвърл|отчужд|други|друго|друг(?![а-я])|наслед|отказ|лизинг|върнат|връщане|анекс|споразумен|"
                  r"решение|заповед|закон|суперфиция|свободно разпореждане|прекратяване|пуп(?![а-я])|регулац"),
    ],
    "use_basis": [
        ("lease", r"лизинг"),
        ("rent", r"наем|аренд|рента|под наем|договор|дог\.|споразумен|(?<!без)възмездн|продажба на изплащане|анекс"),
        ("free", r"безвъзмез|безвъзм|заем за послужване|послужване|ползван|разрешение|пълномощ|пълном\.|служебен|служебн|"
                 r"предоставен|предоставя|семеен|семейн|роднин|родител|майка|баща|съпруг|съпружеск|син|дъщер|брат|"
                 r"сестра|тъст|свекър|приятел|настойник|попечител|съжителство|граждански брак|брак|трудово|живеене|"
                 r"устн|ведомствен|съгласие|съгласия|кредитоискател|заем|деца|децата|родств"),
        ("own", r"покупко|покупка|продажба|собствен|собственик|съсобственик|съсобствен|делба|лично|наслед|дарен|сио|"
                r"100%|ползвател|съдружник|управител|притежав|въвеждане в експлоатация|закупуване"),
        ("other", r"права|право|вещно|узуфрукт|залог|други|друго|друг(?![а-я])|нотариал|акт|решение|заповед|закон|общин|фирм|"
                  r"дружеств|работодател|оод|еоод|ад(?![а-я])|ет(?![а-я])|ипотек|пчел|н\.а\.|замяна|дни|таймшер|"
                  r"timeshare"),
    ],
    "source": [
        ("form_ref", r"по таблица|табл\.|таблица|таблиза|по т\.|т\. ?\d|графа|горн|включено в цената|посочен|посоч\."),
        ("previously_declared", r"предходн|предх\.|предишн|минал|стари суми|встъпителн|встъп|всъп|декларирани|"
                                r"декларирано|деклариран|деклрирани|придобит[иo]? предходни|от предни|натрупани|"
                                r"мин\.? ?год|от \d{4}|по декларация|сио ост|внесен[иао]? (?:през |в )?(?:19|20)\d\d"),
        ("salary", r"заплат|запата|запалта|зяплят|запл\.|трудов|труд\.|възнагражд|възнагр|възнгр|доход|пенси|хонорар|работа|"
                   r"работн|граждански договор|служебн|заработ|бонус|премия|осигур|майчинство|болнични|детски|стипенди|"
                   r"степенди|командиров|командир|к ?омандир|команировъчни|работодател|обезщетение за неизползван|"
                   r"тр\. ?правоотн|правоотношени|рз(?![а-я])|р\.з\.|мандат|мвр|изборна длъжност|чужбина|мисии|мисия|"
                   r"стаж(?![а-я])|управител"),
        ("pension_fund", r"дзпо|здпо|дпо(?![а-я])|упф|дпф|ппф|дфп|пенсионен фонд|пенсионно|пои(?![а-я])|пок(?![а-я])|"
                         r"пенсионноосигур|доверие|provident fun"),
        ("benefits", r"нои|телк|социал|помощ|надбавк|издръжка|рзи|дсп|асп(?![а-я])|интеграционн|рдсп"),
        ("savings", r"спестяв|срестяв|спест|лични|собствени|собстени|собствен|натрупан|наличн|нал\.|с-ка|с-ва|семейн|"
                    r"личен|влог|депозит|разпл\.? ?с/?ка|разплащателна|сметка|дебитн|карта|кеш|в брой|паричен|spest|"
                    r"захранване|с/ка|изтеглен"),
        ("loan", r"заем|кредит|ипотек|лизинг|овърдрафт|дълг|заемни|рефинанс|рефиннас|банков|вск|взаимоспомагателн|"
                 r"изплащане|наплащане"),
        ("inheritance", r"наслед|насл(?![а-я])|завещ"),
        ("gift", r"дарени|дарен|дар(?![а-я])|подарък|подаръ|безвъзмез|безвъздмез|безвъзм|помощ от|от родител|родители|"
                 r"родител|от семейство|от роднин|сватб|от мъж|от съпруг|от баща|от майка|дъщеря|баба|дядо|юбилей|"
                 r"рожден ден|имен ден|превод от|превод на|деца|децата|сестра|брат(?![а-я])|братя|(?<![а-я])(?:син|баща|майка)(?![а-я])"),
        ("sale", r"продажб|продаден|продадено|продадох|продаде|прлодажба|прехвърляне на имущество|бартер|замяна|"
                 r"размяна|покупка на права|сделка|отчужд|капаро|пп(?![а-я])"),
        ("business", r"дивидент|девидент|мярка ?\d|търговск|стопанск|земеделск|земеделие|зп(?![а-я])|продукция|производство|"
                     r"производител|прозводител|зем\.|зърно|зеленчу|наем|рента|ренти|аренд|лихв|печалб|дейност|бизнес|"
                     r"фирм|дружеств|търговия|ет(?![а-я])|оод|еоод|ад(?![а-я])|юл(?![а-я])|свободна професия|адвокат|"
                     r"лекар|стоматолог|консулт|субсиди|супсиди|фонд|инвестиц|капитал|акции|борс|крипто|валута|"
                     r"облигации|ликвидац|авторски|ценни книжа|централизиран търг|непарична вноска|дф ?.?земеделие|"
                     r"дфз|прср|проект|мву|самоосигур|хотел|ресторант|оборот|дялов|дялво|канал|youtube|you tube|"
                     r"paypal|pay pal|данъчна декларация|рзок|нзок|тютюн|добив|имунопрофилактика|медицин|лекарск|"
                     r"настаняване|туристическ|постъплени|агро|указ ?№? ?56"),
        ("insurance", r"застрах|обезщет|обещетен|компенсац|репарац|щета|каско"),
        ("court", r"съдебн|съдебно|съд(?![а-я])|изпълнителен лист|изпълнително дело|развод|решение|чсн|чси|дело|запор"),
        ("repaid", r"възстановяване|възстановени|изплащания на вземания|върнат|погасен заем|вземане|фгвб|гарантиране на влог"),
        ("other", r"други|друго|друг(?![а-я])|прихващ|приватиз|реституц|апорт|учредяв|делба|строеж|не се изискв|"
                  r"не е необходим|не е приложимо|неприложимо|без средства|не са изразходвани|не са вложени|"
                  r"не са използвани|бонове|масова|лотария|награда|печалба|хазарт|тото|тотализатор|игри|"
                  r"договор за гледане|гледане|чл\.? ?\d+|давност|вещно право|не е погасен|рз и дтв|споразумение|"
                  r"превод|временно съхранение|нксзм|смр(?![а-я])|старо задължение|смяна на статут|"
                  r"прекратяване на договор|отказ от право|мита|мито|ведомствен|непогасен"),
    ],
    "debt_type": [
        ("mortgage", r"ипотек|ипотеч|жилищен кредит|жилищен|ик(?![а-я])|покупна цена на имот"),
        ("card", r"кредитна карта|кр\. карта|карта|револвир|кредитен лимит|кк(?![а-я])|к\.к\.?|лимит"),
        ("overdraft", r"овър ?д|оувърд|овердр|обърдр|overdraft|ктп(?![а-я])|кредит за текущи плащания|овер ?драфт"),
        ("lease", r"лизинг|leasing"),
        ("purchase", r"лек автомобил|автомобил|трактор|покупка|закупуване|договорна цена|цена по договор|доплащане|"
                     r"предварителен дог|строителство|вноска по|мпс"),
        ("consumer", r"потребител|пк(?![а-я])|стоков|кредит|кредитн|заем|паричен|парично|парична сума|парични средства|"
                     r"банков|рефинанс|дълг|задължение|инвестиционен|бизнес|търговск|земеделск|гаранц|поръчител|"
                     r"солидарен|съдлъжник|длъжник|дфз|фонд|земеделие|селскостопан|оборотен|оборотни|изплащане|"
                     r"разсрочено|вноски|аванс|остатък|главница|лихва|финансова институция|финансиране|"
                     r"временна финансова помощ|възмездна помощ|помощ|разплащателна сметка|юридически лица|"
                     r"юридическо лице|физическо лице|погасителен|титуляр|срочн"),
        ("court", r"изпълнителен лист|изпълнително дело|чси|съдебн|неустойка|обезщетение|запор|глоб|по гд|"
                  r"(?<![а-я])гд(?![а-я])|дело"),
        ("other", r"други|друго|друг(?![а-я])|данъч|осигур|издръжка|наем|задължения|застраховк|застрахователен|"
                  r"възнаграждение|юридичко лице|юл(?![а-я])|вск(?![а-я])|лихв|фактур|услуга|съхранение|програма|"
                  r"covid|ковид|клиент|върн|връщ|връзщ|нап(?![а-я])|публичн|енерги|ефективност|дов\.? ?управл|доверително управл|такси|такса"),
    ],
    "claim_type": [
        ("loan", r"заем|заеми|кредит|паричен|парично|пари|паречно|финансиране|финасиране|кредитиране|аванс|депозит|"
                 r"депозиран|временна финансова помощ|временна финасова помощ|тфп|парична вноска|допълнителна парична|"
                 r"дпв|заета|заети|предоставен зае|подпомагане|вноска|капитал|превод|отключване"),
        ("insurance", r"застрахов|застраховка|полица"),
        ("sale", r"продажб|цена|прод\.|остатък|разсроч|вноски|купувач|строителство и покупка|продадена|продукция|мляко"),
        ("other", r"вземан|дълг|задължение|обезщетен|неустойк|дивидент|наем|рента|съдебн|гражданско дело|"
                  r"изпълнителен лист|запис на заповед|записи на заповед|чек|приносител|облигации|облигационно|"
                  r"гаранц|капаро|задатък|търг|други|друго|друг(?![а-я])|договор|цесия|прехвърл|лихв|възнагражд|хонорар|"
                  r"фактур|услуги|стоки|доставк|ддс|ипотека|финансови инструменти|доходи|трудови|"
                  r"свободн[ао] професия|дарени|заплат|взискател|печалба|тото|спестов|злато|пенсионен фонд|издръжк|"
                  r"субсиди|строеж|право на|анекс|офис|търговска|пенси|р2р|p2p|платформ|приход|залог"),
    ],
    "debt_basis": [
        ("contract", r"договор|договвор|leasing|д[оа]г[оа]в[оа]р|дог\.|кредит|заем|ипотек|лизинг|споразумен|спогодба|анекс|запис на заповед|"
                     r"карта|овърдрафт|обърдрафт|банк|потребител|револвир|рефинанс|поръчител|гаранц|лихв|%|процент|"
                     r"фиксиран|плаващ|euribor|юрибор|sofibor|собор|базов|ддс|bgn|eur|лв|евро|ктп|кк(?![а-я])|збки|"
                     r"изпълнително дело|ипотечен|залог|главница|превод на заплата|разплащане|разплащателна|оферта|"
                     r"остатък|аванс|дук(?![а-я])|солидарен|длъжник|стоков|стоки на изплащане|членски внос|"
                     r"възмездна помощ|погасен|задължени|потреб(?!лен)|дог(?![а-я])|разпл|кр\.|карт|титуляр|предсрочно|"
                     r"педсрочно|погасяване|д-р|пк(?![а-я])|заявлени|дпгпвпр|кредитоиск|кретитоиск|дом за теб"),
        ("purpose", r"текущи нужди|битови нужди|лични нужди|ремонт|закупуване|закпуване|зак\.|покупка|жилище|автомобил|"
                    r"обучение|лечение|сватба|оборотни средства|потребление|текущи разходи|обзавеждане|техника|инвестиц|"
                    r"материали|услуги|битов|нужди|нужда|телефон|компют|курс|образование"),
        ("other", r"други|друго|друг(?![а-я])|решение|заповед|закон|съд|издръжка|наем|данъ|осигур|разписка|протокол|"
                  r"фактур|вноски|обезщетение|неустойка|сделка|продажба|мдт|регламентиран доход|роднин|"
                  r"физическо лице|прехвърляне|исково|изпълнителен лист|правит|ковид|covid|застраховка|сестра|"
                  r"брат|родител|майка|баща|подпомагане|дело|ревизи|акт(?![а-я])|сио|дължим|дтп|катастроф|щета|наказателн|постановлени"),
    ],
    "claim_basis": [
        ("contract", r"договор|заем|кредит|споразумен|анекс|запис на заповед|разписка|квитанц|фактур|протокол|цесия|"
                     r"предварителен|нотариал|покупко|продажба|продажна цена|сделка|лихв|%|депозит|облигац|чек|"
                     r"приносител|капаро|аванс|ипотека|полица|застрахов|финансиране|временна финансова помощ|"
                     r"врем\.? ?фин|парична вноска|паричва вноска|захранване на сметка|дпв|тпо|дук(?![а-я])|"
                     r"поръчител|гаранц|гарянц|потребителски|вноска|всноска|послужване"),
        ("work", r"свободн[ао] професия|хонорар|възнагражд|трудов|заплат|пенси|изборна длъжност|доход|"
                  r"(?<![а-я])(?:сик|рик|оик|цик)(?![а-я])|избирателна комисия"),
        ("other", r"решение|съд|дело|изпълнителен|закон|заповед|наслед|дивидент|други|друго|друг(?![а-я])|устно|устен|"
                  r"доверие|приятел|роднин|семеен|фирм|дружеств|наем|рента|обезщетение|неустойка|дарени|разчети|"
                  r"собственик|печалба|влог|ддс|субсиди|прехвърляне|превод|обогатяване|търг|лични средства|дялове|"
                  r"разпределение|вземания|акции|жилище|зпп|без основание|инвестиц|учредяване|учрудяване|несъстоятелност|надвнес|възбрана"),
    ],
    "income_label": [
        ("employment_outside", r"извън тези за заеманата длъжност|извън заеманата|извън длъжността"),
        ("employment", r"трудови доходи|трудови правоотношения|трудов|от трудови|от заеманата длъжност|заплат|"
                       r"\d+\s*-?\s*(?:то\s*)?нс(?![а-я])|народно събрание|"
                       r"възнаграждения|служебни правоотношения|чл\. ?24|по чл\. 24"),
        ("sole_trader", r"едноличен търговец|ет(?![а-я])|едноличния търговец"),
        ("business", r"стопанска дейност|друга стопанска|свободна професия|упражняване на|занаят|чл\. ?29|чл\. ?26|"
                     r"самоосигур|договор за управление"),
        ("rent", r"наем|лизинг|рента|ренти|аренд|възмездно предоставяне"),
        ("sale", r"прехвърляне на права|продажба|прехвърляне на имущество|замяна|чл\. ?32|чл\. ?33|прехвърляне"),
        ("farm", r"непреработена|селскостопанска|земеделск|растителна|животинска|горски|субсиди"),
        ("benefits", r"майчинство|нои|болничн|обезщетен|обещетение|детски|надбавк|социал|помощ|телк|пенси|песия|"
                     r"безработ|данъчни облекчения|данъчно облекчение|облекчение|ваучер|командиров|дневни|пододнс|поднс|"
                     r"подоходен|издръжк|интеграционн|добавк|асп(?![а-я])|рдсп|компенсация|неработоспособност|"
                     r"финансова подкрепа"),
        ("gift", r"дарени|дарение|наслед|подарък"),
        ("other", r"други източници|чл\. ?35|дивидент|девидент|диведент|ликвидационни|лихв|застрах|стипенди|авторски|"
                  r"лицензионни|граждански договор|хонорар|чл\. ?3[5-9]|други|друго|годишна данъчна основа|"
                  r"данъчна основа|облагаем|необлагаем|освободен|чл\. ?13|по чл|доход|доходи|награда|премия|бонус|"
                  r"печалба|печалби|възстановен|хазарт|фонд|др\.?$"),
    ],
    "security_type": [
        ("shares", r"акци|акция|акции|акцци|akci|stock|share|equity|дялов|дял|холдинг|(?<![а-я])ад(?![а-я])|еад|"
                   r"адсиц|ао(?![а-я])|"
                   r"(?<![a-z])[a-z]{2}[a-z0-9]{9}\d(?![a-z0-9])|временно удостоверение"),  # an ISIN ("AAPL US0378331005")
        ("bonds", r"облигац|бонд|bond|дцк|държавни ценни|съкровищни|трежъри|фиксиран доход"),
        ("funds", r"фонд|етф|etf|ucits|пай|пая|дялове на|колективн|кол\.? ?инвест|договорен фонд|index|индекс|"
                  r"кис(?![а-я])|борсови продукти|еднократна инвестиция|fund|насдак|nasdaq|s&p|sp ?500|"
                  r"(?<![a-z])af cash|mmf|амунди|amundi"),
        ("derivatives", r"дериват|опци|фючърс|cfd|варант|суап|swap|forex|форекс|договори за разлика|диагонал|вертикал|"
                        r"спред|spread|пут(?![а-я])|путове|put(?![a-z])|кол(?![а-я])|call(?![a-z])|стрейдъл|кондор|"
                        r"пеперуда"),
        ("crypto", r"крипто|crypto|bitcoin|биткойн|btc|eth|usdt|токен|token|nft|етер"),
        ("cash", r"пари|парични|лева|долари|евро|депозит|репо|eur|usd|кеш|cash|валута|(?<![а-я])лев(?![а-я])"),
        ("other", r"финансови инструменти|фин\. инстр|финансов инструмент|ценни книжа|ценни книги|сертификат|"
                  r"компенсаторн|комренсаторн|бонове|бонова книжка|боново|инвестиционни бонове|жилищни компенсаторни|"
                  r"пкб(?![а-я])|масова приватизация|приватизац|поименни|безналични|депозитарни|други|друго|"
                  r"друг(?![а-я])|застрахов|полица|злато|кюлче|монет|благородни|gold|сребро|xag|xau|precious|"
                  r"доверително|квоти|емисии|права|дълг|akci"),
    ],
    "guarantee_type": [
        ("mortgage", r"ипотек"),
        ("pledge", r"залог|особен залог|блокиран|депозит"),
        ("surety", r"поръчител|гаранц|гарац|запис на заповед|авал|солидар|съдлъжник"),
        ("other", r"дарени|издръжка|апартамент|имот|къща|кола|автомобил|пари|заем|кредит|договор|обезпечение|"
                  r"други|друго|друг(?![а-я])|задатък|капаро|наем|разход|пътуване|обучение|лечение|данъчн|пенси|"
                  r"заплата|застрахов|добавка|дете|деца|екскурзи|почивка|чл\.? ?\d+|върнат|вноска|ремонт|майчинство|"
                  r"стипенди|дсп(?![а-я])|наслед|дивидент|подарък|довършителни|запор|безработица|зддфл|здфл|развод|"
                  r"помощ|погас|задължение|печалби|обезщетение|такса|учебн|дук(?![а-я])|обект|сграда|етаж|отпуск|"
                  r"инвитро|ин витро|(?<![а-я])пи(?![а-я])|дв\.? ?място|дворно място"),
    ],
    "share_kind": [
        ("cash_contribution", r"паричн|парчни|пари|вноска|средства|в каса|лева|валута|дивидент|левове|(?<![а-я])лев(?![а-я])"),
        ("in_kind", r"недвижим|движим|имущество|автомобил|волво|земя|земи|сграда|сгради|оборудване|машини|дма|апорт|"
                    r"непарична|стока|инвентар|техника|язовир|къща|компют"),
        ("shares", r"дял|дялове|далове|дал(?![а-я])|дружеств|дружетсво|двужество|оод|еоод|кд|кда|ад(?![а-я])|ead|ltd|gmbh|llc|"
                   r"участие|капитал|капилал|каитал|акци|акце|shares|share|ordinary|съдружни|съдружие|собственост|"
                   r"учредител|търговско|собственик|съсобственик|управител|юридическо лице|едноличен търговец|"
                   r"ограничена отговорност|организация|частно|ликвидац"),
        ("fund", r"фонд|etf|етф"),
        ("business", r"клиника|център|магазин|лаборатория|аптека|ресторант|хотел|кабинет|ферма|цех|сервиз|офис|"
                     r"дестилерия|бензиностанц|пункт|дейност|търговия|архитектура|вец(?![а-я])|фец(?![а-я])|фотоволт|"
                     r"амбулатория|практика|сладкарниц"),
        ("other", r"други|друго|друг(?![а-я])|ет(?![а-я])|сдружение|кооперац|фирм|предприят"),
    ],
}
_CAT_RE = {k: [(c, re.compile(rx)) for c, rx in v] for k, v in CATEGORIES.items()}

# Whole words for 4-letter typos the stem matching below cannot reach ("къша" -> house).
FUZZY: dict[str, dict[str, str]] = {
    "property_type": {"къща": "house", "нива": "land", "земя": "land", "гора": "land", "вила": "house",
                      "мазе": "farm_building", "лозя": "land"},
    "vehicle_type": {"кола": "car", "джип": "car", "пикап": "truck", "лодка": "boat", "мотор": "motorcycle"},
    "machinery_type": {"плуг": "implement"},
    "use_basis": {"наем": "rent"},
    "debt_type": {"заем": "consumer"},
    "claim_type": {"заем": "loan"},
}
# Values seen in the register that cannot be read as anything; listed so that they are
# reported as invalid and new unreadable values still show up as unknown.
GARBLED = {
    "кяма": "unreadable", "нява": "unreadable", "ноеми": "unreadable", "тори": "unreadable", "осис": "unreadable",
    "еска": "unreadable", "фолклорн": "unreadable", "езна": "unreadable", "sun": "unreadable", "дпг": "unreadable",
    "фортинг": "unreadable", "фортинг т5 ево хев": "unreadable", "лични вещи": "not a vehicle",
    "движима": "not a share", "не изтрива ред": "a form hint, not a value", "вен ьушдпдфсв": "unreadable", "всички имоти": "not a legal basis",
    "за животни": "what it is used for, not a legal basis", "нереализирано": "a status, not a legal basis", "рефитаткипате": "unreadable",
    "месечни такси": "not a source of funds", "за мебели": "what it was for, not a legal basis",
    "член на ус": "a board seat, not a legal basis", "стол": "furniture, not a property",
    "основание": "a word of the column header, not a value",
    "хавра": "unreadable", "ннниа": "unreadable", "ьрф?.тъу67тбб11121234567890": "unreadable",
    "леу длйф;ф/р.": "unreadable", "здшиефсшевянс ниеасш": "unreadable",
    "дора": "a first name, not a property type", "айроди": "a locality, not a property type",
    "връшка чука": "a place, not a property type", "д ск": "an unexplained abbreviation",
    "общо": "a total row, not a type", "общо:": "a total row, not a type", "всичко": "a total row, not a type", "лично": "a kind of ownership, not a type",
}


def _stems(ftype: str) -> dict[str, str]:
    """Words of the type's vocabulary (from its regexes), for matching typos."""
    out: dict[str, str] = {}
    for single in (True, False):  # a word on its own decides before a word inside a phrase
        for cat, rx in CATEGORIES[ftype]:
            for alt in rx.split("|"):
                alt = alt.strip("^$")
                if re.fullmatch(r"[а-яa-z .]+", alt) and (" " not in alt.strip()) == single:
                    for w in alt.replace(".", " ").split():
                        if len(w) >= 5:
                            out.setdefault(w, cat)
    for w, cat in FUZZY.get(ftype, {}).items():
        out.setdefault(w, cat)
    return out


STEMS = {k: _stems(k) for k in CATEGORIES}


@functools.lru_cache(maxsize=None)
def match_category(ftype: str, t: str) -> str | None:
    """Category of a lower-cased value by the type's regexes, trying Latin/Cyrillic look-alikes too."""
    for variant in spellings(t):
        for cat, rx in _CAT_RE[ftype]:
            if rx.search(variant):
                return cat
    return None


@functools.lru_cache(maxsize=None)
def typo_stem(ftype: str, w: str) -> str | None:
    """Category of a word that is one or two typing slips away from a vocabulary word ('договр', 'фолцваген')."""
    best = None
    for s, cat in STEMS[ftype].items():
        n = len(s)
        if n == 4:
            if 4 <= len(w) <= 5 and w[0] == s[0] and lev(w, s, 2) <= 1:
                return cat
            continue
        if len(w) < n - (2 if n >= 7 else 1) or not (w[0] == s[0] or w[1] == s[1] or w[0] == s[1] or w[1] == s[0]):
            continue
        allowed = 1 if n < 7 else 2
        d = min(lev(w[:n + k], s, allowed + 1) for k in ((0, 1) if n == 5 else (-1, 0, 1) if n < 7 else (-1, 0, 1, 2)))
        if d <= allowed and (best is None or d < best[0]):
            best = (d, cat)
    return best[1] if best else None


def typo_category(ftype: str, t: str) -> str | None:
    for variant in spellings(t):
        for w in re.findall(r"[а-яa-z]{4,}", variant):
            cat = typo_stem(ftype, w)
            if cat:
                return cat
    return None


@functools.lru_cache(maxsize=None)
def spellings(t: str) -> tuple[str, ...]:
    """The value and its likely intended spellings: look-alike Latin/Cyrillic letters, digits typed for letters
    ('3аплата', '00Д', 'Догов2ор'), a word broken by a space ('сп естяване'), the wrong keyboard layout."""
    out = [t, t.translate(TO_CYR), t.translate(TO_LAT)]
    d = re.sub(r"(?<=[а-я])[\d()\[\]{}](?=[а-я])", "", t)  # "Догов2ор", "лич(ни"
    d = re.sub(r"3(?=[а-я]{2})|(?<=[а-я])3", "з", d)
    for _ in range(2):  # "00Д" -> "оод"
        d = re.sub(r"0(?=[а-я0]{2})|(?<=[а-я])0", "о", d)
    out.append(d)
    words = d.split()
    joined = []
    for w in words:
        if joined and len(joined[-1]) <= 2 and joined[-1] not in PREPOSITIONS and re.fullmatch(r"[а-я]+", joined[-1]):
            joined[-1] += w
        else:
            joined.append(w)
    out.append(" ".join(joined))
    if re.fullmatch(r"[a-z\[\];',./ ]+", t) and len(re.findall(r"[a-z]", t)) >= 4:
        out += [t.translate(FROM_BDS), t.translate(FROM_PHONETIC)]
    return tuple(dict.fromkeys(out))


RATE_WORDS = {"плп", "гпр", "глп", "слп", "апр", "лп", "гл", "олп", "рлп", "ролп", "лихва", "лихвен", "процент",
              "годишно", "годишен", "месечно", "месечен", "и", "фиксиран", "фиксирана", "променлив", "променлива",
              "променящ", "се", "плаващ", "плаваща", "постоянна", "постоянен", "надбавка", "euribor", "юрибор",
              "sofibor", "собор", "базов", "основен", "ефективен", "%"}
RATE_KEYS = {"плп", "гпр", "глп", "слп", "апр", "лп", "олп", "рлп", "ролп"}


def is_rate(t: str) -> bool:
    """'4,5', '3% годишно', 'СЛП и надбавка 18,8', '2.25 ПЛП/ 16.03 ГПР', 'променящ се': an interest rate alone."""
    t = t.replace(">", "").replace("№", "")
    toks = re.findall(r"\d+(?:[.,]\d+)?|[а-яa-z]+|%", t)
    nums = [float(x.replace(",", ".")) for x in toks if x[0].isdigit()]
    if nums and RATE_KEYS & set(toks) and all(x <= 50 for x in nums):
        return True  # "ДОА ОЛП+10", "РЛП(0.08)+1.97"
    if not toks or re.sub(r"[\d\sа-яa-z%.,/;:+()-]", "", t):
        return False
    if any(x > 50 for x in nums) or not all(x[0].isdigit() or x in RATE_WORDS for x in toks):
        return False
    return bool(nums) or any(x in ("променлив", "променлива", "променящ", "плаващ", "плаваща", "фиксиран", "основен")
                             for x in toks)


def wrong_content(v: str, t: str) -> str | None:
    """Why a value cannot be a description at all, or None."""
    if SPREADSHEET_RE.fullmatch(t):
        return "spreadsheet artefact"
    if re.fullmatch(r"(?:година\s*-?\s*)?(19|20)\d\d ?(г\.?|година)?", t):
        return "a year, not a description"
    if re.fullmatch(r"[\d\s.,/%-]+", t) or (re.search(r"\d", t) and not re.sub(
            r"\d+|година|год\.?|г\.?|за|от|до|и|в|на|бр\.?|[\s.,/%()№-]", "", t)):
        return "a number, not a description"  # "5000", "2/3 за 2022г."
    if re.fullmatch(r"[\d\s.,]+\s*(лв|лева|евро|eur|bgn|€)\.?", t):
        return "an amount, not a description"
    if t in ("да", "yes", "не", "no"):
        return "a yes/no answer, not a description"
    if re.fullmatch(r"[а-яa-z]{1,2}[.,]?|([а-яa-z])\1{2,}", t):  # "пппп"
        return "stray letters"
    if PLATE_RE.fullmatch(t):
        return "a registration number, not a description"
    return None


# "Same as above", pointing at the row before ("същото", "за горното", "същото като в ред 1").
SAME_AS_ABOVE_RE = re.compile(r"(?:пак )?(?:също|същото|същата|същия|същият|същите)(?: като (?:в |на |по )?"
                              r"(?:ред|т\.?|№|позиция) ?\d+[.,]?)?|(?:за |както )?(?:горното|по-горе|горе)")
HEADER_COPY_RE = re.compile(r"(вид на|правно основание|произход на|размер на|за задължението)(?![а-я])")


def category_reader(ftype: str, strict=False, counterparty=False, legal_ref=False, rate=False, also=(), fallback=None,
                    issuer=False, wrong=()):
    """Reader for a descriptive column: the type's regexes, then 'nothing', then content that cannot be a
    description, then typos, then (as allowed) an interest rate, a named bank/company/person, a legal or
    contract reference, or a value that belongs to a related column (`also`). `strict` types (shown on the
    site) report a name or an acquisition basis as invalid. `issuer` accepts a company's name (capitalised) or
    ticker. `fallback` accepts any other text."""
    what = ftype.replace("_", " ")

    def read(v, ctx):
        t = low(v)
        if HEADER_COPY_RE.match(t) and len(t) < 40:
            return INVALID, "the column header, copied"
        cat = match_category(ftype, t)
        if cat:
            return OK, cat
        if SAME_AS_ABOVE_RE.fullmatch(t):
            return OK, "same_as_above"
        if is_none(v):
            return NONE, None
        if rate and is_rate(t):
            return OK, "interest_rate"
        if legal_ref and (LEGAL_REF_RE.search(t) or LAW_ACRONYM_RE.search(v)):
            return OK, "reference"  # "ТЗ", "ИД 293/2025", "гр. д. 1940/25", "6362139/23.08.2024"
        bad = wrong_content(v, t)
        if bad:
            return INVALID, bad
        cat = typo_category(ftype, t)
        if cat:
            return OK, cat
        if ftype == "vehicle_type" and ctx.get("table") == "boats":
            return OK, "boat"  # a make or model in the boats table
        if counterparty:
            who = named_counterparty(v)
            if who:
                return OK, "named:" + who
        if legal_ref and (LEGAL_REF_RE.search(t) or CONTRACT_REF_RE.search(t)):
            return OK, "reference"
        person = strict and named_counterparty(v) == "person"  # a surname can be a slip away from a word
        for other in also:
            cat = match_category(other, t) or (None if person else typo_category(other, t))
            if cat:
                return OK, f"{other}:{cat}"
        for other in wrong:
            if match_category(other, t):
                return INVALID, f"a {other.replace('_', ' ')}, not a {what}"  # "земя" as a kind of security
        if strict:
            if named_counterparty(v) == "person":
                return INVALID, "a name, not a " + what
            if match_category("acq_basis", t):
                return INVALID, "how it was acquired, not a " + what
        if not fallback and (exact_place(t) or BG_RE.fullmatch(t)):
            return INVALID, "a place, not a " + what
        if t in GARBLED:
            return INVALID, GARBLED[t]
        if issuer and re.match(r"[\d\s.,-]*[\"'„“«]?[A-ZА-Я]", v.strip()) and re.search(r"[a-zа-я]{3}", t):
            return OK, "issuer"  # the company's name instead of the kind of holding ("Apple", "Спиди")
        if fallback and re.search(r"[а-яa-z]{3}", t):
            return OK, fallback
        if re.fullmatch(r"[А-ЯA-Z]{2,6}(?:[-.][А-ЯA-Z]{1,6})*\.?", v.strip()):
            if issuer and re.fullmatch(r"[A-Z]{1,5}", v.strip()):
                return OK, "ticker"  # "TSLA", "VUSA"
            return INVALID, "an unexplained abbreviation"
        if re.fullmatch(r"[\wа-я]{1,3}[.,]?", t):
            return INVALID, "stray characters"
        return UNKNOWN, None
    return read


CATEGORY_OPTIONS = {
    "property_type": dict(strict=True, wrong=("vehicle_type",)),  # "лек автомобил" among the properties sold
    "vehicle_type": dict(strict=True, also=("machinery_type",)),
    "machinery_type": dict(strict=True, also=("vehicle_type",)),
    "security_type": dict(counterparty=True, issuer=True, wrong=("property_type",)),
    "acq_basis": dict(counterparty=True, legal_ref=True, also=("source", "share_kind", "property_type", "vehicle_type")),
    "disposal_basis": dict(counterparty=True, legal_ref=True, also=("acq_basis", "source")),
    "use_basis": dict(counterparty=True, legal_ref=True, also=("acq_basis", "property_type", "vehicle_type", "source")),
    "source": dict(counterparty=True, legal_ref=True,
                   also=("acq_basis", "income_label", "claim_type", "property_type", "vehicle_type")),
    "debt_type": dict(counterparty=True, legal_ref=True, rate=True,
                      also=("property_type", "vehicle_type", "machinery_type", "debt_basis", "claim_type", "source")),
    "debt_basis": dict(counterparty=True, legal_ref=True, rate=True,
                       also=("debt_type", "property_type", "vehicle_type", "machinery_type", "source", "claim_basis")),
    "claim_type": dict(counterparty=True, legal_ref=True,
                       also=("claim_basis", "source", "income_label", "acq_basis", "property_type", "debt_type")),
    "claim_basis": dict(counterparty=True, legal_ref=True, rate=True,
                        also=("claim_type", "source", "income_label", "acq_basis", "property_type", "debt_basis")),
    "guarantee_type": dict(counterparty=True, legal_ref=True,
                           also=("source", "income_label", "debt_type", "claim_type", "machinery_type", "vehicle_type")),
    "share_kind": dict(counterparty=True, issuer=True,
                       also=("property_type", "vehicle_type", "machinery_type", "security_type", "acq_basis")),
    # The label of an income row only decides whether it counts as salary; any other text is other income.
    "income_label": dict(also=("source", "claim_type"), fallback="other"),
}


# ----------------------------------------------------------------------------- places

ABROAD_RE = re.compile(
    r"чужбина|гърция|турция|испания|германия|великобритания|англия|обединеното кралство|сащ|америка|франция|италия|"
    r"австрия|швейцария|румъния|сърбия|македония|черна гора|хърватия|словения|унгария|чехия|словакия|полша|холандия|"
    r"нидерландия|белгия|люксембург|дания|швеция|норвегия|финландия|ирландия|португалия|кипър|малта|русия|украйна|"
    r"молдова|беларус|грузия|армения|азербайджан|израел|оаэ|дубай|канада|австралия|китай|япония|египет|тайланд|"
    r"мексико|бразилия|аржентина|монако|лихтенщайн|естония|латвия|литва|исландия|албания|босна|косово|сейшели|"
    r"лондон|виена|будапеща|солт лейк|солтлейк|тирана|берлин|мюнхен|франкфурт|париж|рим|милано|мадрид|барселона|атина|солун|истанбул|одрин|текирдаг|"
    r"букурещ|белград|скопие|кавадарци|охрид|струмица|варшава|амстердам|брюксел|ню йорк|чикаго|торонто|кавала|ксанти|"
    r"халкидики|тасос|корфу|крит|аликанте|валенсия|марбея|дубровник|офринио|василико|кердилия|амфиполи|паралия|"
    r"неа |сериф|ситония|касандра|кос(?![а-я])|родос|санторини|лефкада|закинтос|кефалония|превеза|аспровалта|"
    r"ставрос|ханиоти|пефкохори|поларис|кушадасъ|бодрум|анталия|мармарис|чешме|айвалък|лас вегас|вегас")
BG_RE = re.compile(r"българия|бг|рб|република българия|страната|в страната")
# Resorts, villa zones and city quarters that are not settlements in their own right.
LOCALITIES = set(
    "слънчев бряг|сл бряг|златни пясъци|пампорово|боровец|св св константин и елена|константин и елена|албена|"
    "дюни|русалка|елените|обзор|ахтопол|кранево|кабакум|чайка|ривиера|ален мак|драгалевци|бояна|симеоново|княжево|"
    "горна баня|овча купел|манастирски ливади|младост|люлин|надежда|дружба|изгрев|изток|лозенец|гео милев|редута|"
    "подуяне|хаджи димитър|сухата река|левски|обеля|враждебна|кремиковци|банишора|зона б|лагера|стрелбище|хиподрума|"
    "белите брези|павлово|бъкстон|витоша|малинова долина|студентски град|кръстова вада|стефан стамболов|оборище|"
    "сердика|възраждане|триадица|красна поляна|красно село|слатина|илинден|нови искър|искър|панчарево|банкя|"
    "връбница|средец|центъра|център|цигов чарк|попови ливади|каваците|прибой|бряновщица|чаира|тракия|смирненски|"
    "кършияка|гагарин|кючук париж|западен|южен|северен|централен|аспарухово|владислав варненчик|бриз|приморски|"
    "меден рудник|славейков|зорница|братя миладинови|лазур|сарафово|долно езерово".split("|"))
ADDRESS_RE = re.compile(r"(?<![а-я])(ул|бул|ж\.? ?к|кв|м-т|м-ст|мест|местност|м|в\.? ?з|с\.? ?о|к\.? ?к|упи|пи|бл|вх|ет|ап|"
                        r"имот|парцел|масив|землище|квартал|курорт|вилна зона|селищно образувание)(?![а-я])|№|"
                        r"\d+[а-я]?(?:\s|$)")
PLACE_PREFIX_RE = re.compile(r"^(?:(?:землище(?: на)?|гр|град|с|село|к\.?к|курорт|кв|ж\.?к|м|м-т|м-ст|мест|местност|"
                             r"в\.?з|вилна зона|с\.?о|обл|област|общ|община|ул|бул|район|р-н|п\.?к)(?:[.\-]\s*|\s+))+")
SETTLEMENT_RE = re.compile(r"(?<![а-я])(?:гр|град|с|село)(?:\.\s*|\s+)[а-я]{3,}")
_GEO = None
_NAMES: list[str] = []
_ABBR: dict[str, str] = {}


def geo():
    global _GEO, _NAMES
    if _GEO is None:
        from geo import Geo
        _GEO = Geo()
        _NAMES = sorted({*_GEO.town, *_GEO.village, *_GEO.muni_by_name, *_GEO.muni_dups, *LOCALITIES})
        for n in _NAMES:  # "в.търново", "ген.тошево", "г.оряховица"
            ws = n.split()
            if len(ws) >= 2:
                for k in range(1, min(4, len(ws[0])) + 1):
                    _ABBR.setdefault(ws[0][:k] + "." + " ".join(ws[1:]), n)
    return _GEO


@functools.lru_cache(maxsize=None)
def exact_place(t: str) -> str | None:
    """The settlement or municipality a text names exactly ('София', 'гр. Каспичан'), without guessing at typos."""
    g = geo()
    p = re.sub(r"\.\s+", ".", PLACE_PREFIX_RE.sub("", t.strip()).strip(" .-"))
    if p in g.town or p in g.village or p in g.muni_by_name or p in g.muni_dups or p in _ABBR:
        return _ABBR.get(p, p)
    return None


@functools.lru_cache(maxsize=None)
def known_place(t: str) -> str | None:
    """The settlement, municipality or locality a piece of text names (typos and abbreviations allowed), or None."""
    g = geo()
    p = PLACE_PREFIX_RE.sub("", t.strip()).strip(" .-")
    p = re.sub(r"\.\s+", ".", p)
    if not p:
        return None
    toks = p.split()
    for k in (3, 2, 1):
        cand = " ".join(toks[:k])
        if cand in g.town or cand in g.village or cand in g.muni_by_name or cand in g.muni_dups \
                or cand in LOCALITIES or cand in _ABBR:
            return _ABBR.get(cand, cand)
    for i in range(1, min(len(toks), 4)):  # the name after a stray word
        for k in (2, 1):
            cand = " ".join(toks[i:i + k])
            if len(cand) >= 4 and (cand in g.town or cand in g.village):
                return cand
    for k in (2, 1):
        cand = " ".join(toks[:k])
        if len(cand) >= 5:
            pools = [(list(_ABBR), 0.85), (_NAMES, 0.8)] if "." in cand else [(_NAMES, 0.8)]
            hit = next((h for pool, cut in pools for h in difflib.get_close_matches(cand, pool, 1, cut)), None)
            if hit:
                return _ABBR.get(hit, hit)
    return None


def read_place(v, ctx):
    """A settlement or address: 'гр. София, ж.к. Младост', 'с.Лесово', 'ЯНКОВИЯ ГЕРАН/ЕЛЕНА', 'Солун, Гърция'."""
    t = low(fix_mojibake(v))
    if ABROAD_RE.search(t):
        return OK, "abroad"
    if re.fullmatch(r"(село|град|гр|с)\.?", t) or is_none(v):
        return NONE, None
    if BG_RE.fullmatch(t):
        return OK, "bg"
    g = geo()
    loc = g.locate(v)
    if loc:
        return OK, loc
    for part in re.split(r"[,;/()|]| - ", t):
        hit = known_place(part)
        if hit:
            return OK, hit
    if re.fullmatch(r"[a-z .,'-]+", t):
        return OK, "abroad"  # Latin-only names ("London", "Victoria, Seychelles") are foreign
    if SETTLEMENT_RE.search(t):
        return OK, "settlement"  # "с. Мосомище": a settlement the gazetteer does not list
    if ctx.get("row_place"):
        # the row's municipality column says where it is; this names a street, quarter or locality within it
        return OK, "locality"
    if ADDRESS_RE.search(t):
        return INVALID, "an address with no settlement"
    if re.fullmatch(r"[А-ЯA-Z]{2,5}\.?", v.strip()):
        return INVALID, "an unexplained abbreviation"  # "БВТ" for the seat of an ООД
    return UNKNOWN, None


def read_municipality(v, ctx):
    t = low(fix_mojibake(v))
    if ABROAD_RE.search(t):
        return OK, "abroad"
    if is_none(v):
        return NONE, None
    g = geo()
    loc = g.locate("община " + v) or g.locate(v)
    if loc:
        return OK, loc
    hit = known_place(t)
    if hit:
        return OK, hit
    if re.fullmatch(r"[a-z .,'-]+", t):
        return OK, "abroad"
    return UNKNOWN, None


# ----------------------------------------------------------------------------- columns

# (field type, regex on the lower-cased full column header "parent: description"); the first match wins.
COLUMN_TYPES: list[tuple[str, str]] = [
    ("seq", r"^ном\. по ред"),
    ("private", r"егн"),
    ("person", r"име: собствено, бащино, фамилно|трите имена"),
    ("share", r"идеална част"),
    ("source", r"произход на средствата"),
    ("currency", r"^вид на валутата"),
    ("amount", r"^равностойност|^размер на (средствата|вложенията|задължението|вземането|разхода|обезпечението)"),
    ("income", r"^размер на дохода"),
    ("income_label", r"^видове доход"),
    ("price", r"^цена|^стойност на дяловото"),
    ("year", r"година на (придобиване|сключване)"),
    ("area", r"^площ|разгъната застроена площ"),
    ("property_type", r"^вид на имота"),
    ("municipality", r"^община"),
    ("place", r"^местонахождение|^седалище"),
    ("vehicle_type", r"^вид на превозното средство"),
    ("machinery_type", r"^вид на земеделската или горската техника"),
    ("text", r"^марка"),
    ("acq_basis", r"^правно основание за придобиване"),
    ("disposal_basis", r"^правно основание за отчуждаване"),
    ("use_basis", r"^правно основание за ползване"),
    ("debt_basis", r"^правно основание за задължението"),
    ("claim_basis", r"^правно основание за вземането"),
    ("debt_type", r"^вид на задължението"),
    ("claim_type", r"^вид на вземането"),
    ("flag", r"^(в страната|в чужбина|от местни лица|от чуждестранни лица|към банки|към физически)|^поверени на инвест"
             r"|^разходите са направени|^характер на обезпечението"),
    ("text", r"^емитент|^наименование на дружеството|^дружество$|^наименование на ет"),
    ("security_type", r"^вид на ценните книги"),
    ("number", r"^брой на ценните"),
    ("share_kind", r"^вид на имуществото"),
    ("stake", r"^размер на дяловото участие"),
    ("text", r"^вид на разхода"),
    ("guarantee_type", r"^вид на обезпечението"),
    ("text", r"^участие$|^предмет на дейност|^област на дейност|^предмет на договора"),
]
_COL_RE = [(t, re.compile(rx)) for t, rx in COLUMN_TYPES]

READERS = {
    "seq": read_seq, "private": read_private, "person": read_person, "share": read_share, "stake": read_stake,
    "currency": read_currency, "amount": read_amount, "income": read_income, "price": read_price, "year": read_year,
    "area": read_number, "number": read_number, "municipality": read_municipality, "place": read_place,
    "text": read_text, "flag": read_flag,
    **{k: category_reader(k, **CATEGORY_OPTIONS.get(k, {})) for k in CATEGORIES},
}


def column_type(header: str) -> str | None:
    """Field type of a column, from its full header ("Parent: Description")."""
    h = low(header)
    for t, rx in _COL_RE:
        if rx.search(h):
            return t
    return None


# ----------------------------------------------------------------------------- header fields

HEADER_FIELDS = {
    "Personal": {
        "Name": read_name, "Work": read_text, "Position": read_text, "WorkCode": read_int,
        "EGN": read_private, "PassportNumber": read_private, "PassportData": read_private,
        "Address": read_private, "Phone": read_private,
    },
    "DeclarationData": {
        "EntryNumber": read_text, "EntryDate": read_date, "ReversalDeclaration": enum_reader("True", "False"),
        "DeclarationDate": read_date, "AgreementDate": read_date, "ControlHash": read_hash,
        "DeclarationType": enum_reader("Annualy", "Annually", "Entry", "Exit", "Leave", "Vacate", "Final", "SecondFinal",
                                       "Change", "Changes"),
        "Year": read_year_header, "NAOConclusion": read_nao, "ActNumber": read_text, "ActData": read_act_date,
    },
    "RegionalSettings": {"DecimalSeparator": enum_reader(".", ","), "DateFormat": enum_reader("dd.MM.yyyy", "d.M.yyyy")},
}
# A few forms of 2015-2016 also name the spouse and the children (Children holds one Row per child). They are
# checked like every other field, but family members are not public figures: build.py never reads or publishes them.
FAMILY_FIELDS = {
    "Spouse": {"Name": read_name, "EGN": read_private, "Citizenship": read_text,
               "Divorced": enum_reader("True", "False"), "Parted": enum_reader("True", "False")},
    "Children": {"No": read_seq, "Name": read_name, "EGN": read_private},
}
HEADER_READ = {f"{sec}/{name}": fn for sec, fields in {**HEADER_FIELDS, **FAMILY_FIELDS}.items()
               for name, fn in fields.items()}
ROOT_ELEMENTS = {"Personal", "DeclarationData", "Tables", "Children", "Spouse", "ExportVersion", "RegionalSettings"}
# C1 (assets) and A1 (interests) since 2018, B2 on a few forms of early 2018, and none at all ("") on the
# forms filed from 2015 to 2018.
EXPORT_VERSIONS = {"C1", "A1", "B2", ""}


# ----------------------------------------------------------------------------- masked form text

# A few exports have every letter of the form text (table titles, column headers) replaced by "_", while the
# values are intact. The text is recovered by its shape (letters as "_") from the form text seen in all the
# other declarations, tests/fixtures/structure.json. Text that matches nothing, or more than one thing, is
# left masked and so is reported as unknown.
FORM_TEXT_FILE = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "structure.json"
_ANY_LETTER = re.compile(r"[A-Za-zЀ-ӿ]")  # Latin and every Cyrillic letter


def is_masked(s: str) -> bool:
    return "_" in s and not _ANY_LETTER.search(s)


def text_shape(s: str) -> str:
    return _ANY_LETTER.sub("_", " ".join(s.split()))


@functools.lru_cache(maxsize=1)
def known_form_text() -> dict[str, tuple[str, ...]]:
    """Unmasked table titles of the register, each with its unmasked column headers."""
    import json
    try:
        tables = json.loads(FORM_TEXT_FILE.read_text(encoding="utf-8"))["tables"]
    except (OSError, ValueError, KeyError):
        return {}
    return {d: tuple(h for h in hs if not is_masked(h)) for d, hs in tables.items() if not is_masked(d)}


def _one_of(found: set[str], filed: int | None) -> str | None:
    if len(found) > 1 and filed and filed < 2026:  # "лева" and "евро" have the same shape; forms before 2026 use лева
        found = {f for f in found if "евро" not in f}
    return next(iter(found)) if len(found) == 1 else None


def unmask_table(desc: str, headers: list[str], filed: int | None, table_kind) -> tuple[str, list[str]]:
    """The table title and column headers, with masked text recovered where its shape allows only one reading."""
    desc = " ".join(desc.split())
    if not is_masked(desc) and not any(is_masked(h) for h in headers):
        return desc, headers
    known = known_form_text()
    if is_masked(desc):
        titles = sorted(d for d in known if text_shape(d) == desc)
        if len({table_kind(d) for d in titles}) != 1:  # no title, or titles of different tables
            return desc, headers
        desc = titles[0]
    else:
        titles = [desc] if desc in known else []
    kind = table_kind(desc)
    own = {h for d in titles for h in known[d]}
    alike = {h for d, hs in known.items() if table_kind(d) == kind for h in hs}  # other titles of the same table
    out = []
    for h in headers:
        if is_masked(h):
            h = (_one_of({k for k in own if text_shape(k) == h}, filed)
                 or _one_of({k for k in alike if text_shape(k) == h}, filed) or h)
        out.append(h)
    return desc, out


def txt(el) -> str:
    return mask_egn(fix_mojibake(" ".join(el.text.split()))) if el is not None and el.text else ""


class Checker:
    """Collects, for one declaration, the status of every value of every field."""

    def __init__(self):
        self.stats: collections.Counter = collections.Counter()   # (field, type, status) -> count
        self.unknown: list[tuple[str, str, str]] = []              # (field, type, value) for unknown and invalid
        self._cache: dict = {}

    def value(self, field: str, ftype: str, v: str, ctx: dict):
        if not v:
            self.stats[(field, ftype, EMPTY)] += 1
            return EMPTY, None
        key = (ftype, v, ctx.get("filed"), ctx.get("row_place"), ctx.get("table"))
        res = self._cache.get(key)
        if res is None and v == "#" * 10:
            res = (INVALID, "a personal number (ЕГН), hidden")
        if res is None:
            reader = READERS[ftype] if ftype in READERS else HEADER_READ[ftype]
            try:
                res = reader(v, ctx)
            except Exception as e:  # a reader bug is an unknown too, never a crash
                self.stats[(field, ftype, UNKNOWN)] += 1
                self.unknown.append((field, ftype, f"{v[:80]}  [{type(e).__name__}: {e}]"))
                return UNKNOWN, None
            self._cache[key] = res
        self.stats[(field, ftype, res[0])] += 1
        if res[0] == UNKNOWN:
            self.unknown.append((field, ftype, v[:120]))
        elif res[0] == INVALID:
            self.unknown.append((field, ftype, f"{v[:100]}  ⟨{res[1]}⟩"))
        return res

    def structural(self, field: str, what: str):
        """Something the parser has no rule for at all: an element, a table, a column."""
        self.stats[(field, "structure", UNKNOWN)] += 1
        self.unknown.append((field, "structure", what[:160]))

    def check_root(self, root, table_kind, ctx: dict) -> None:
        for el in root:
            if el.tag not in ROOT_ELEMENTS:
                self.structural("XML/" + el.tag, "unexpected element")
        ver = txt(root.find("ExportVersion"))
        self.stats[("ExportVersion", "enum", OK if ver in EXPORT_VERSIONS else UNKNOWN)] += 1
        if ver not in EXPORT_VERSIONS:
            self.unknown.append(("ExportVersion", "enum", ver or "(missing)"))
        for sec, fields in HEADER_FIELDS.items():
            el = root.find(sec)
            if el is None:
                continue
            for child in el:
                name = f"{sec}/{child.tag}"
                if child.tag not in fields:
                    self.structural(name, "unexpected element")
                    continue
                self.value(name, name, txt(child), ctx)
        for sec, fields in FAMILY_FIELDS.items():
            el = root.find(sec)
            if el is None:
                continue
            if (el.text or "").strip():
                self.structural(sec, "text outside the fields")
            items = [el] if sec == "Spouse" else []
            for child in (el if sec == "Children" else ()):
                if child.tag == "Row":
                    items.append(child)
                else:
                    self.structural(f"{sec}/{child.tag}", "unexpected element")
            for item in items:
                for f in item:
                    name = f"{sec}/{f.tag}"
                    if f.tag not in fields:
                        self.structural(name, "unexpected element")
                    else:
                        self.value(name, name, txt(f), ctx)
        for t in root.findall(".//Tables/Table"):
            rows = t.findall("Row")
            headers = []
            for c in (rows[0].findall("Cell") if rows else ()):
                d = " ".join((c.get("Description") or "").split())
                p = " ".join((c.get("Parent") or "").split())
                headers.append(f"{p}: {d}" if p else d)
            desc, headers = unmask_table(t.get("Description") or "", headers, ctx.get("filed"), table_kind)
            kind = table_kind(desc)
            if kind == "other":
                self.structural("Table", desc)
                continue
            if not rows:
                continue
            types = [column_type(hd) for hd in headers]
            for hd, ty in zip(headers, types):
                if ty is None:
                    self.structural(f"{kind} / {hd}", "column with no rule")
            order = sorted(range(len(types)), key=lambda i: types[i] == "place")  # places last: they use the row
            for r in rows:
                cells = r.findall("Cell")
                if len(cells) > len(headers):
                    self.structural(f"{kind} / (extra cells)", f"{len(cells)} cells, {len(headers)} headers")
                vals = [txt(c) for c in cells[:len(headers)]]
                row_ctx = dict(ctx, table=kind, row_place=False)
                for i in order:
                    if i >= len(vals) or types[i] is None:
                        continue
                    st, val = self.value(f"{kind} / {headers[i]}", types[i], vals[i], row_ctx)
                    if types[i] == "municipality" and st == OK:
                        row_ctx["row_place"] = True


def check_file(path: str) -> tuple[collections.Counter, list]:
    """Check one downloaded declaration (gzip XML) on its own, as the corpus test does."""
    from build import table_kind
    raw = gzip.decompress(Path(path).read_bytes())
    ck = Checker()
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as e:
        ck.structural("XML", f"not well-formed: {e}")
        return ck.stats, [(f, t, v, Path(path).name[:-7]) for f, t, v in ck.unknown]
    dd = root.find("DeclarationData")
    # as build.py does: the EntryDate, else the DeclarationDate
    filed = (date_year(dd.findtext("EntryDate") or "") or date_year(dd.findtext("DeclarationDate") or "")) if dd is not None else None
    ck.check_root(root, table_kind, {"filed": filed})
    return ck.stats, [(f, t, v, Path(path).name[:-7]) for f, t, v in ck.unknown]


# ----------------------------------------------------------------------------- report

class UnknownReport:
    """Adds up the checks of many declarations and writes <base>.json and <base>.md."""

    def __init__(self):
        self.stats = collections.Counter()
        self.types: dict[str, str] = {}
        self.values = collections.defaultdict(collections.Counter)
        self.example: dict = {}

    def add(self, stats, unknown, decl_id: str) -> None:
        for (field, ty, st), n in stats.items():
            self.stats[(field, st)] += n
            self.types[field] = ty
        for field, ty, v in unknown:
            self.values[field][v] += 1
            self.example.setdefault((field, v), decl_id)

    def count(self, status: str) -> int:
        return sum(n for (f, st), n in self.stats.items() if st == status)

    @property
    def total(self) -> int:
        return self.count(UNKNOWN)

    def rows(self) -> list[dict]:
        fields = sorted({k for k, _ in self.stats}, key=lambda k: (-self.stats[(k, UNKNOWN)], -self.stats[(k, INVALID)], k))
        out = []
        for k in fields:
            vals = self.values[k].most_common()
            out.append({"field": k, "type": self.types.get(k, ""), **{st: self.stats[(k, st)] for st in STATUSES},
                        "unknown_values": [[v, n, self.example[(k, v)]] for v, n in vals if "⟨" not in v][:300],
                        "invalid_values": [[v, n, self.example[(k, v)]] for v, n in vals if "⟨" in v][:100]})
        return out

    def write(self, base: Path, n_decl: int) -> int:
        import json
        import time
        rows, total, invalid = self.rows(), self.total, self.count(INVALID)
        when = time.strftime("%Y-%m-%d %H:%M")
        base.with_suffix(".json").write_text(json.dumps({"built": when, "declarations": n_decl, "unknown": total,
                                                         "invalid": invalid, "fields": rows},
                                                        ensure_ascii=False, indent=1), encoding="utf-8")
        md = ["# Unknown and invalid values", "",
              f"{n_decl:,} declarations, {len(rows)} fields: **{total:,} unknown**, {invalid:,} invalid ({when}).", "",
              "Every value of every field is read by a rule in scripts/fields.py. *ok* = understood; *none* = says there "
              "is nothing (\"не\", \"няма\", a gift instead of a price); *invalid* = recognised as wrong for the column "
              "(the reason is shown); *unknown* = no rule covers it. tests/test_corpus.py fails while any unknown "
              "remains.", "",
              "| field | type | ok | empty | none | invalid | unknown |", "|---|---|---:|---:|---:|---:|---:|"]
        for r in rows:
            u = f"**{r[UNKNOWN]:,}**" if r[UNKNOWN] else "0"
            md.append(f"| {r['field']} | {r['type']} | {r[OK]:,} | {r[EMPTY]:,} | {r[NONE]:,} | {r[INVALID]:,} | {u} |")
        for r in rows:
            if r["unknown_values"]:
                md += ["", f"## Unknown: {r['field']} ({r['type']}), {r[UNKNOWN]:,}", ""]
                md += [f"- `{v}` × {n} (e.g. {ex})" for v, n, ex in r["unknown_values"][:80]]
        for r in rows:
            if r["invalid_values"]:
                md += ["", f"## Invalid: {r['field']} ({r['type']}), {r[INVALID]:,}", ""]
                md += [f"- `{v}` × {n} (e.g. {ex})" for v, n, ex in r["invalid_values"][:25]]
        base.with_suffix(".md").write_text("\n".join(md) + "\n", encoding="utf-8")
        worst = [(r["field"], r[UNKNOWN]) for r in rows if r[UNKNOWN]][:10]
        print(f"unknown values: {total:,} in {sum(1 for r in rows if r[UNKNOWN])} of {len(rows)} fields; "
              f"invalid: {invalid:,}; worst: {worst}", flush=True)
        return total


def check_corpus(files: list[str], workers: int | None = None) -> UnknownReport:
    """Run the field checks over many downloaded declarations in parallel."""
    import os
    from concurrent.futures import ProcessPoolExecutor
    rep = UnknownReport()
    with ProcessPoolExecutor(workers or max(1, (os.cpu_count() or 2) - 1)) as pool:
        for path, (stats, unknown) in zip(files, pool.map(check_file, files, chunksize=64)):
            rep.add(stats, [(f, t, v) for f, t, v, _ in unknown], Path(path).name[:-7])
    return rep


def corpus_files(raw_dir: Path) -> list[str]:
    import os
    if not raw_dir.exists():
        return []
    return sorted(str(Path(d.path) / e.name) for d in os.scandir(raw_dir) if d.is_dir()
                  for e in os.scandir(d.path) if e.name.endswith(".gz"))


def file_structure(path: str) -> dict[str, set[str]]:
    """Table descriptions of one declaration, each with its column headers ("Parent: Description")."""
    out: dict[str, set[str]] = {}
    try:
        root = ET.fromstring(gzip.decompress(Path(path).read_bytes()))
    except ET.ParseError:
        return out
    for t in root.findall(".//Tables/Table"):
        desc = " ".join((t.get("Description") or "").split())
        heads = out.setdefault(desc, set())
        row = t.find("Row")
        for c in (row.findall("Cell") if row is not None else []):
            d = " ".join((c.get("Description") or "").split())
            p = " ".join((c.get("Parent") or "").split())
            heads.add(f"{p}: {d}" if p else d)
    return out


def corpus_structure(files: list[str]) -> dict[str, list[str]]:
    """Every table description in the corpus with every column header it has had; form text only, no values."""
    import os
    from concurrent.futures import ProcessPoolExecutor
    out: dict[str, set[str]] = {}
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) - 1)) as pool:
        for st in pool.map(file_structure, files, chunksize=128):
            for desc, heads in st.items():
                out.setdefault(desc, set()).update(heads)
    return {d: sorted(h) for d, h in sorted(out.items())}


if __name__ == "__main__":
    # python scripts/fields.py [N]: check the downloaded declarations (or a sample of N); writes data/unknowns-check.*
    # python scripts/fields.py --structure: write tests/fixtures/structure.json (every table and column header seen)
    import json
    import random
    sys.stdout.reconfigure(encoding="utf-8")
    root = Path(__file__).resolve().parent.parent
    files = corpus_files(root / "data" / "raw" / "decl")
    if sys.argv[1:] == ["--structure"]:
        st = corpus_structure(files)
        out = root / "tests" / "fixtures" / "structure.json"
        out.write_text(json.dumps({"declarations": len(files), "tables": st}, ensure_ascii=False, indent=1) + "\n",
                       encoding="utf-8")
        print(f"{len(st)} table descriptions, {sum(map(len, st.values()))} headers -> {out}")
        sys.exit(0)
    if len(sys.argv) > 1:
        random.seed(0)
        files = random.sample(files, min(int(sys.argv[1]), len(files)))
    rep = check_corpus(files)
    rep.write(root / "data" / "unknowns-check", len(files))
