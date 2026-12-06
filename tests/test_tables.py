"""Every table and column header the register has used is classified (tests/fixtures/structure.json).

The fixture is written by `python -I -X utf8 scripts/fields.py --structure` from the downloaded
declarations; it holds form text only. When the register adds a table or a column, the corpus
test reports it, the fixture is regenerated, and this test fails until a rule covers it.
"""

import json
import unittest

from tests import ROOT
from build import TOTAL_ROW_RE, table_kind
from fields import column_type, unmask_table

RAW = json.loads((ROOT / "tests" / "fixtures" / "structure.json").read_text(encoding="utf-8"))["tables"]
# Masked form text (letters replaced by "_") recovered as the parser does; the masked exports seen so far
# were filed before 2026.
STRUCTURE: dict[str, set[str]] = {}
for _d, _hs in RAW.items():
    _d, _hs = unmask_table(_d, _hs, 2025, table_kind)
    STRUCTURE.setdefault(_d, set()).update(_hs)


class Tables(unittest.TestCase):
    def test_every_table_has_a_kind(self):
        missing = [d for d in STRUCTURE if table_kind(d) == "other"]
        self.assertEqual(missing, [], "tables with no kind")

    def test_every_column_has_a_type(self):
        missing = [(table_kind(d), h) for d, heads in STRUCTURE.items() for h in heads if column_type(h) is None]
        self.assertEqual(missing, [], "columns with no type")

    def test_kinds(self):
        cases = [
            ("Право на собственост върху недвижими имоти в страната и в чужбина", "real_estate"),
            ("Право на собственост върху земеделски земи", "land"),
            ("Договори с лица, които извършват дейност в сферата на ...", "int_contracts"),
            ("Ползване на чуждо недвижимо имущество", "re_used"),
            ("Банкови сметки", "bank"),
            ("Налични парични средства", "cash"),
            ("Задължения и кредити над 10 000 лева", "liabilities"),
            ("Предсрочно погасяване на задължения и кредити", "early_repay"),
            ("Доходи от ...", "income"),
            # forms before 2018 call a disposal "Отчуждаване"
            ("Отчуждаване на притежавани имоти през предходната година", "re_sold"),
            ("Отчуждаване на дялове в дружества с ограничена отговорност и командитни дружества", "shares_sold"),
            ("Отчуждаване на притежаваните моторни сухопътни, водни и въздухоплавателни превозни средства през "
             "предходната година", "veh_sold"),
            ("Дялове в дружества с ограничена отговорност и командитни дружества", "shares"),
            ("Водни и въздухоплавателни превозни средства", "boats"),
        ]
        for desc, kind in cases:
            with self.subTest(desc=desc):
                self.assertEqual(table_kind(desc), kind)

    def test_total_rows(self):
        """A hand-added "Общо" row repeats the rows above it and is left out of the sums."""
        for v in ("общо", "общо:", "всичко", " общо сума "):
            self.assertTrue(TOTAL_ROW_RE.fullmatch(v), v)
        for v in ("общински", "общо задължение към банка", "кредит"):
            self.assertFalse(TOTAL_ROW_RE.fullmatch(v), v)

    def test_column_types(self):
        cases = [
            ("Собственик: Идеална част", "share"),
            ("Вид на валутата", "currency"),
            ("Размер на средствата", "amount"),
            ("Равностойност в лв.", "amount"),
            ("Равностойност в евро.", "amount"),
            ("Правно основание за задължението, вкл. договорен лихвен процент", "debt_basis"),
            ("Вид на имота /правото/", "property_type"),
            ("Година на придобиване", "year"),
            ("Титуляр на влога: ЕГН", "private"),
        ]
        for header, ftype in cases:
            with self.subTest(header=header):
                self.assertEqual(column_type(header), ftype)


if __name__ == "__main__":
    unittest.main()
