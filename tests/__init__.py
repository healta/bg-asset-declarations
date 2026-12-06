"""Tests. Run from the project root:  python -I -X utf8 -m unittest discover -s tests -t .

test_corpus.py reads every downloaded declaration (data/raw/decl) and fails while any value of
any field is unknown; the other tests need no downloads.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))
