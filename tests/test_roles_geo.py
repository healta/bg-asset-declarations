"""Positions to roles, and institutions and addresses to places (scripts/geo.py)."""

import unittest

from tests import ROOT  # noqa: F401
from geo import Geo, role_of


class Roles(unittest.TestCase):
    CASES = [
        (("Кмет", "Столична община"), "mayor"),
        (("Кмет", "Община Елхово"), "mayor"),
        (("Кмет", "Район Младост"), "district_mayor"),  # Sofia's districts have mayors of their own
        (("Кмет", "Кметство Горна баня"), "village_mayor"),
        (("Кмет на кметство", "с. Лесово"), "village_mayor"),
        (("Заместник-кмет", "Община Варна"), "deputy_mayor"),
        (("Общински съветник", "Общински съвет Русе"), "councillor"),
        (("Председател на общински съвет", "ОбС Плевен"), "council_chair"),
        (("Народен представител", "Народно събрание"), "mp"),
        (("Заместник-министър", "Министерство на финансите"), "deputy_minister"),
        (("Министър", "Министерство на финансите"), "minister"),
        (("Областен управител", "Областна администрация Бургас"), "governor"),
        (("Ректор", "Софийски университет"), "rector"),
        (("Проректор", "Технически университет"), "rector"),
        (("Директор", "РИОСВ Пловдив"), "director"),  # "директор" must not read as "ректор"
        (("Директор", "СУ Христо Ботев", "училища"), "school_head"),
        (("Съдия", "Районен съд Ямбол"), "judge"),
    ]

    def test_roles(self):
        for args, want in self.CASES:
            with self.subTest(args=args):
                self.assertEqual(role_of(*args), want)


class Places(unittest.TestCase):
    g = Geo()

    def test_locate(self):
        cases = [("гр. София", "SOF46"), ("с.Лесово", "JAM07"), ("Община Елхово", "JAM07"), ("ПЛОВДИВ", "PDV22"),
                 ("район Младост", "SOF46")]
        for text, want in cases:
            with self.subTest(text=text):
                self.assertEqual(self.g.locate(text), want)

    def test_unknown(self):
        self.assertIsNone(self.g.locate("Министерство на финансите"))


if __name__ == "__main__":
    unittest.main()
