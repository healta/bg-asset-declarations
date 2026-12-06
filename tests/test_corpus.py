"""Every value of every field of every downloaded declaration is understood.

Reads data/raw/decl (skipped when nothing is downloaded) with the same checks build.py runs, and
writes data/unknowns-test.md and .json. Fails while any value is unknown: add a rule to
scripts/fields.py for it (and a case to tests/test_fields.py), or list it as unreadable.

Invalid values (recognised as wrong for their column) are allowed, but a field whose invalid share
jumps above INVALID_LIMIT means a reader is broken.
"""

import unittest

from tests import ROOT
from fields import INVALID, OK, NONE, UNKNOWN, check_corpus, corpus_files

INVALID_LIMIT = 0.05
MIN_VALUES = 1000
ALWAYS_INVALID = {"DeclarationData/NAOConclusion"}  # never holds a real audit conclusion when filled in


class Corpus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = corpus_files(ROOT / "data" / "raw" / "decl")
        if not cls.files:
            raise unittest.SkipTest("no declarations downloaded (run scripts/fetch.py)")
        cls.report = check_corpus(cls.files)
        cls.report.write(ROOT / "data" / "unknowns-test", len(cls.files))
        cls.rows = cls.report.rows()

    def test_no_unknown_values(self):
        bad = [(r["field"], r[UNKNOWN], [v for v, _, _ in r["unknown_values"][:5]]) for r in self.rows if r[UNKNOWN]]
        self.assertEqual(bad, [], f"{self.report.total} unknown values in {len(self.files)} declarations; "
                                  f"see data/unknowns-test.md")

    def test_invalid_rate(self):
        bad = []
        for r in self.rows:
            filled = r[OK] + r[NONE] + r[INVALID] + r[UNKNOWN]
            if r["field"] not in ALWAYS_INVALID and filled >= MIN_VALUES and r[INVALID] / filled > INVALID_LIMIT:
                bad.append((r["field"], f"{r[INVALID]}/{filled}"))
        self.assertEqual(bad, [], "fields with too many invalid values")


if __name__ == "__main__":
    unittest.main()
