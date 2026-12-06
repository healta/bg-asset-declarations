"""Place a declaration on the map, and normalise its free-text position into a role.

Location comes from the institution / workplace text, e.g. "Пловдив" (a municipality),
"Област - Варна", "ОС - ГР. ВРАЦА", "МБАЛ \"Пулс\" АД, гр. Благоевград",
"Район \"Младост\" - Варна". Reference data: data/geo/*.csv from
github.com/yurukov/Bulgaria-geocoding (EKATTE codes from the National Statistical Institute).

locate() returns a municipality code such as "PDV22", a province-only code such as
"P:VAR", or None (national institutions, unknown).
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GEO = ROOT / "data" / "geo"

PROVINCE_EN = {
    "BGS": "Burgas", "BLG": "Blagoevgrad", "DOB": "Dobrich", "GAB": "Gabrovo", "HKV": "Haskovo", "JAM": "Yambol",
    "KNL": "Kyustendil", "KRZ": "Kardzhali", "LOV": "Lovech", "MON": "Montana", "PAZ": "Pazardzhik", "PDV": "Plovdiv",
    "PER": "Pernik", "PVN": "Pleven", "RAZ": "Razgrad", "RSE": "Ruse", "SFO": "Sofia Province", "SHU": "Shumen",
    "SLS": "Silistra", "SLV": "Sliven", "SML": "Smolyan", "SOF": "Sofia (capital)", "SZR": "Stara Zagora",
    "TGV": "Targovishte", "VAR": "Varna", "VID": "Vidin", "VRC": "Vratsa", "VTR": "Veliko Tarnovo",
}

# Towns whose names are also common words or personal names: never matched without "гр."
AMBIGUOUS = {"елена", "левски", "раковски", "кубрат", "бяла", "баня", "искър", "средец", "тервел", "омуртаг",
             "стамболийски", "съединение", "суворово", "каблешково", "шипка", "септември", "лъки", "чипровци"}

SOFIA_DISTRICTS = ["банкя", "витоша", "връбница", "възраждане", "изгрев", "илинден", "искър", "красна поляна",
                   "красно село", "кремиковци", "лозенец", "люлин", "младост", "надежда", "нови искър", "оборище",
                   "овча купел", "панчарево", "подуяне", "сердика", "слатина", "средец", "студентски", "триадица"]
PLOVDIV_DISTRICTS = ["централен", "източен", "западен", "северен", "южен", "тракия"]
VARNA_DISTRICTS = ["одесос", "приморски", "аспарухово", "владислав варненчик", "вл.варненчик", "вл. варненчик"]


def _n(s: str) -> str:
    s = s.lower().replace("ё", "е").replace("ѝ", "и")
    s = re.sub(r"[\"'“”„«»`]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


class Geo:
    def __init__(self) -> None:
        self.prov_name: dict[str, str] = {}      # code -> Bulgarian name
        self.muni_name: dict[str, str] = {}      # code -> Bulgarian name
        self.muni_by_name: dict[str, str] = {}   # normalised name -> code
        self.town: dict[str, str] = {}           # normalised town name -> municipality code
        self.village: dict[str, list[str]] = {}  # normalised village name -> municipality codes
        dup = set()
        with open(GEO / "municipalities.csv", encoding="utf-8") as f:
            munis = list(csv.DictReader(f))
        for r in munis:
            self.muni_name[r["code"]] = r["name"]
            if _n(r["name"]) in self.muni_by_name:
                dup.add(_n(r["name"]))
            self.muni_by_name[_n(r["name"])] = r["code"]
        self.muni_dups = {d: [c for c, n in self.muni_name.items() if _n(n) == d] for d in dup}
        for d in dup:  # e.g. Бяла (Русе) and Бяла (Варна): resolved by a province name in the text
            del self.muni_by_name[d]
        self.muni_by_name["добричка"] = self.muni_by_name["добрич-селска"]
        self.muni_by_name["лесичево"] = self.muni_by_name["лесичово"]
        self.muni_compact = {k.replace(" ", "").replace("-", ""): v for k, v in self.muni_by_name.items()}
        with open(GEO / "settlements_loc.csv", encoding="utf-8") as f:
            settlements = list(csv.DictReader(f))
        for r in settlements:
            code = r["municipality code"]
            if not code:
                continue
            self.prov_name.setdefault(code[:3], r["province"])
            name = _n(r["name"])
            if r["village"] == "0":
                if name in self.town and name != "бяла":
                    continue
                self.town[name] = code
            else:
                self.village.setdefault(name, []).append(code)
        self.town["бяла"] = None  # Бяла (Русе) and Бяла (Варна): needs more context
        self.muni_by_name["столична"] = "SOF46"
        self.sofia = "SOF46"
        self.plovdiv = self.town["пловдив"]
        self.varna = self.town["варна"]
        self.prov_by_name = {_n(v): k for k, v in self.prov_name.items()}
        self.prov_by_name["софия град"] = "SOF"
        self.prov_by_name["софия-град"] = "SOF"
        self.prov_by_name["софия (столица)"] = "SOF"
        self.prov_by_name["софийска"] = "SFO"
        self.prov_by_name["софия област"] = "SFO"
        # longest names first so "стара загора" wins over "загора"-like partials
        self.town_names = sorted((t for t in self.town if t not in AMBIGUOUS and len(t) >= 4), key=len, reverse=True)
        self.town_re = re.compile(r"(?<![а-я])(" + "|".join(re.escape(t) for t in self.town_names) + r")(?![а-я])")
        self._cache: dict[str, str | None] = {}

    # ------------------------------------------------------------------ locate
    def province_of(self, loc: str | None) -> str | None:
        if not loc:
            return None
        return loc[2:] if loc.startswith("P:") else loc[:3]

    def locate(self, *texts: str) -> str | None:
        for t in texts:
            if not t:
                continue
            if t not in self._cache:
                self._cache[t] = self._locate(t)
            if self._cache[t]:
                return self._cache[t]
        return None

    def _town(self, name: str) -> str | None:
        """Longest town name at the start of `name` (handles 'гр. Стара Загора, ул. ...')."""
        words = name.replace(",", " ").replace(".", " ").split()
        for k in (3, 2, 1):
            cand = " ".join(words[:k])
            if cand in self.town and self.town[cand]:
                return self.town[cand]
        return None

    def _locate(self, text: str) -> str | None:
        s = _n(text)
        if not s:
            return None
        # Sofia city
        if re.search(r"столич(н|ен)|(?<![а-я])(сгс|сгп|срс|срп)(?![а-я])", s) or re.search(r"софия[- ]?град|гр\.? ?софия|град софия|софийск(и|ия) град", s):
            return self.sofia
        # regional administrations: "Област - Варна", "Област - област София", "Областна администрация Пловдив"
        m = re.match(r"^област(?:на администрация)?\s*[-–:]?\s*(област\s+)?(.+)$", s)
        if m:
            name = m.group(2).strip(" -")
            if m.group(1) and name.startswith("софия"):
                return "P:SFO"
            if name in self.prov_by_name:
                return "P:" + self.prov_by_name[name]
            if name.startswith("софия"):
                return "P:SOF" if "град" in name else "P:SFO"
        # district of a big city
        if "район" in s:
            if "варна" in s or any(d in s for d in VARNA_DISTRICTS):
                return self.varna
            if "пловдив" in s or any(re.search(rf"(?<![а-я]){d}(?![а-я])", s) for d in PLOVDIV_DISTRICTS):
                return self.plovdiv
            if any(re.search(rf"(?<![а-я]){d}(?![а-я])", s) for d in SOFIA_DISTRICTS):
                return self.sofia
        # explicit town: "гр. Враца", "гр.Сливен", "град Русе"
        for m in re.finditer(r"(?:(?<![а-я])гр\.?|град)\s*([а-я][а-я .-]{2,40})", s):
            code = self._town(m.group(1))
            if code:
                return code
        # explicit village with municipality: "с. Вонеща вода, общ. Велико Търново"
        m = re.search(r"общ(?:ина|\.)\s*([а-я][а-я -]{2,30})", s)
        if m:
            for k in (3, 2, 1):
                cand = " ".join(m.group(1).split()[:k])
                if cand in self.muni_by_name:
                    return self.muni_by_name[cand]
        # the whole text is a municipality / town name: "Пловдив", "Долни Чифлик", "Община Тутракан"
        bare = re.sub(r"^(общинска администрация|община|общински съвет|обс)\s*[-–:]?\s*", "", s).strip(" -.,")
        bare = re.sub(r"^(гр|с)(\.\s*|\s+)", "", bare)
        if bare in self.muni_by_name:
            return self.muni_by_name[bare]
        if bare.replace(" ", "").replace("-", "") in self.muni_compact:
            return self.muni_compact[bare.replace(" ", "").replace("-", "")]
        for name, codes in self.muni_dups.items():
            if bare.startswith(name):
                for c in codes:
                    if _n(self.prov_name[c[:3]]) in s:
                        return c
        if bare in self.town and self.town[bare]:
            return self.town[bare]
        m = re.search(r"(?<![а-я])с\.\s*([а-я][а-я -]{2,30})", s)
        if m:
            for k in (3, 2, 1):
                cand = " ".join(m.group(1).split()[:k])
                if len(self.village.get(cand, [])) == 1:
                    return self.village[cand][0]
        # any unambiguous town name inside the text: "ОД МВР Видин", "РЗИ - Пловдив"
        m = self.town_re.search(s)
        if m:
            return self.town[m.group(1)]
        return None


# ------------------------------------------------------------------ roles

ROLE_RULES: list[tuple[str, str]] = [
    # (role, regex on the lower-cased position text); first match wins
    ("deputy_mayor", r"(зам\.?|заместник)[- ]*кмет"),
    ("village_mayor", r"кмет на кметство|кметски наместник"),
    ("district_mayor", r"кмет на район|кмет на р-н|кмет на столичен район"),
    ("mayor", r"(?<![а-я])кмет"),
    ("council_chair", r"председател на (общинск|обс)|председател на о\.с|председател,? общински съвет|председател на ос(?![а-я])"),
    ("councillor", r"общински съвет|съветник"),
    ("chief_architect", r"главен архитект"),
    ("deputy_governor", r"(зам\.?|заместник)[- ]*областен"),
    ("governor", r"областен управител"),
    ("mp", r"народен представ"),
    ("mep", r"европейски парламент|европарламент|член на еп"),
    ("deputy_pm", r"(зам\.?|заместник)[- ]*министър[- ]председател"),
    ("pm", r"министър[- ]председател"),
    ("deputy_minister", r"(зам\.?|заместник)[- ]*министър"),
    ("minister", r"министър"),
    ("judge", r"съдия|председател на (районен|окръжен|административен|апелативен|военен) съд"),
    ("prosecutor", r"прокурор"),
    ("investigator", r"следовател"),
    ("rector", r"(?<![а-я])(про)?ректор"),
    ("exec_director", r"изпълнителен директор|изп\. директор"),
    ("board_member", r"член на (ус|нс|сд|управителния|надзорния|съвета на директорите|контролния)|член на съвет"),
    ("director", r"директор"),
    ("manager", r"управител"),
    ("secretary", r"секретар"),
    ("chair", r"председател"),
    ("head", r"началник|ръководител"),
]
_ROLE_RE = [(k, re.compile(p)) for k, p in ROLE_RULES]


def role_of(position: str, institution: str = "", category: str = "", work: str = "") -> str:
    p = _n(position)
    role = next((k for k, rx in _ROLE_RE if rx.search(p)), "other")
    if role == "mayor":
        # a bare "Кмет" takes its level from the institution: "Район Младост", "Кметство Бистрица"
        for inst in (_n(institution), _n(work)):
            if re.match(r"(столичен )?район(?![а-я])|р-н(?![а-я])", inst):
                return "district_mayor"
            if re.match(r"кметство(?![а-я])|с\.\s|село(?![а-я])", inst):
                return "village_mayor"
    if role in ("director", "manager", "exec_director", "head", "other"):
        inst = _n(institution) + " " + _n(category)
        if "училищ" in inst:
            return "school_head"
        if "детски градин" in inst or "ясли" in inst:
            return "kindergarten_head"
        if re.search(r"лечебн|болнич|мбал|сбал|умбал|болница", inst):
            return "hospital_head"
    return role


if __name__ == "__main__":
    import collections
    import json
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    g = Geo()
    print(len(g.muni_name), "municipalities,", len(g.prov_name), "provinces,", len(g.town), "towns")
    rows = json.loads((ROOT / "data" / "raw" / "manifest.json").read_text(encoding="utf-8"))
    sys.path.insert(0, str(Path(__file__).parent))
    from build import group_of
    hit = collections.Counter()
    miss = collections.Counter()
    roles = collections.Counter()
    for r in rows:
        if not r["file"]:
            continue
        grp = group_of(r["category"], r["position"])
        roles[(grp, role_of(r["position"], r["institution"], r["category"]))] += 1
        if grp in ("mp", "mep", "government", "president", "party"):
            continue
        loc = g.locate(r["institution"], r["position"])
        (hit if loc else miss)[grp] += 1
        if not loc:
            miss[(grp, r["institution"][:60])] += 1
    print("located", dict(hit), "missed", {k: v for k, v in miss.items() if isinstance(k, str)})
    print("top missed institutions:")
    for k, v in sorted(((k, v) for k, v in miss.items() if isinstance(k, tuple)), key=lambda x: -x[1])[:40]:
        print("  ", v, k)
    print("roles:", roles.most_common(60))
