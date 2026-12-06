"""Amounts, currencies, number words, mojibake and personal-number masking (scripts/values.py)."""

import unittest

from tests import ROOT  # noqa: F401  (puts scripts/ on the path)
from values import (BGN_PER_EUR, Money, date_year, fix_mojibake, is_egn, mask_egn, norm_currency, parse_amount,
                    parse_amount_alts, words_to_number)


class Amounts(unittest.TestCase):
    CASES = [
        ("435000", 435000), ("10 000", 10000), ("10 000,50", 10000.5), ("1.234,56", 1234.56), ("1,234.56", 1234.56),
        ("1 234 567", 1234567), ("1234.5", 1234.5), ("1234,56", 1234.56), ("50 хил.", 50000), ("1,5 млн", 1500000),
        ("320..30", 320.3), ("2014,,17", 2014.17), ("2025 - 21.227 евро", 21227), ("98680,1,8%", 98680.1),
        ("0.500", 0.5), ("пет хиляди", 5000), ("Четирдесет хиляди", 40000),
        ("шист хиляди шестотин осемдесет и два лв.", 6682), ("2.007,776", 2007776),
    ]

    def test_first_reading(self):
        for text, want in self.CASES:
            with self.subTest(text=text):
                self.assertAlmostEqual(parse_amount(text), want)

    def test_ambiguous_thousands_keep_both_readings(self):
        self.assertEqual(parse_amount_alts("46.598"), [46598.0, 46.598])
        self.assertEqual(parse_amount_alts("2.007,776"), [2007776.0, 2007.776])

    def test_account_number_is_not_an_amount(self):
        self.assertIsNone(parse_amount("BG80BNBG96611020345678"))
        self.assertIsNone(parse_amount("BG80 BNBG 9661 1020 3456 78"))
        self.assertEqual(parse_amount("5000 лв. в BG80BNBG96611020345678"), 5000)

    def test_no_amount(self):
        for text in ("", "няма", "разплащателна сметка", "ДСК"):
            with self.subTest(text=text):
                self.assertEqual(parse_amount_alts(text), [])


class NumberWords(unittest.TestCase):
    def test_words(self):
        self.assertEqual(words_to_number("двадесет и пет"), 25)
        self.assertEqual(words_to_number("сто и осемдесет"), 180)
        self.assertEqual(words_to_number("нула три"), 0.3)
        self.assertIsNone(words_to_number("разплащателна сметка"))


class Currencies(unittest.TestCase):
    CASES = [
        ("лв.", "BGN"), ("лева", "BGN"), ("BGN", "BGN"), ("евро", "EUR"), ("€", "EUR"), ("ЕUR", "EUR"),
        ("щ.д.", "USD"), ("долари", "USD"), ("паунд", "GBP"), ("британски лири", "GBP"), ("турски лири", "TRY"),
        ("швейцарски франка", "CHF"), ("рубли", "RUB"), ("леи", "RON"), ("злато", "GOLD"), ("биткойн", "CRYPTO"),
        ("ФЖХ", "BGN"),  # BGN typed with the Bulgarian layout on
        ("SEK", "SEK"),
    ]

    def test_currencies(self):
        for text, want in self.CASES:
            with self.subTest(text=text):
                self.assertEqual(norm_currency(text), want)

    def test_unknown_currency_is_marked(self):
        self.assertTrue(norm_currency("неясно").startswith("?"))
        self.assertIsNone(norm_currency(""))


class Money_(unittest.TestCase):
    m = Money({}, 2025)

    def test_leva(self):
        v, note = self.m.eur("1000", "лв", "", "BGN", "BGN")
        self.assertAlmostEqual(v, 1000 / BGN_PER_EUR)
        self.assertIsNone(note)

    def test_equivalent_settles_format(self):
        v, note = self.m.eur("46.598", "лв", "46598", "BGN", "BGN")
        self.assertAlmostEqual(v, 46598 / BGN_PER_EUR)

    def test_leva_euro_mixed_up_takes_lower(self):
        v, note = self.m.eur("1000", "лв", "1955.83", "BGN", "BGN")
        self.assertEqual(note, "leva/euro mixed up")
        self.assertAlmostEqual(v, 1000 / BGN_PER_EUR, places=2)

    def test_disagreeing_equivalent_takes_lower(self):
        v, note = self.m.eur("1000", "лв", "5000", "BGN", "BGN")
        self.assertEqual(note, "amount and equivalent disagree")
        self.assertAlmostEqual(v, 1000 / BGN_PER_EUR, places=2)


class FilingDates(unittest.TestCase):
    """The year a declaration was filed, from dates typed by hand."""

    def test_plain_dates(self):
        for text, year in (("27.12.2019", 2019), ("2019-12-27", 2019), ("25. 04. 2023 г.", 2023), ("12.12.19", 2019),
                           ("19.12.19год.", 2019), ("26.03.219", 2019), ("20082025", 2025)):
            with self.subTest(text=text):
                self.assertEqual(date_year(text), year)

    def test_implausible_years_are_none(self):
        for text in ("29.11.2029", "10.01.2010", "Ивайло", "", "27.12.20019"):  # future, before the register, no year
            with self.subTest(text=text):
                self.assertIsNone(date_year(text))

    def test_a_digit_too_many_is_settled_by_the_folder_year(self):
        self.assertEqual(date_year("27.12.20019", 2019), 2019)  # not 2001
        self.assertEqual(date_year("13.12.20022", 2022), 2022)  # not 2002
        self.assertEqual(date_year("06.11.20205", 2024), 2025)  # not 2020
        self.assertEqual(date_year("20.12.20109", 2019), 2019)  # not 2010


class TextRepair(unittest.TestCase):
    def test_mojibake(self):
        self.assertEqual(fix_mojibake("Íåóñïåøíà Âàëèäàöèÿ"), "Неуспешна Валидация")
        self.assertEqual(fix_mojibake("Café"), "Café")

    def test_personal_numbers_are_masked(self):
        self.assertTrue(is_egn("7411190548"))
        self.assertFalse(is_egn("1234567890"))
        self.assertFalse(is_egn("0888123456"))  # a phone number
        self.assertEqual(mask_egn("ИД 7411190548 и 1234567890"), "ИД ########## и 1234567890")


if __name__ == "__main__":
    unittest.main()
