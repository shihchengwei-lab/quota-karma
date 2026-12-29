"""Offline evidence gates, no personal cases or model calls."""
import sys
from pathlib import Path
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from review_value import assess
from value_fixture import value


class ReviewValueTests(unittest.TestCase):
    def test_missing_stale_and_negative_evidence(self):
        pr, base, head = "https://github.com/example/lib/pull/1", "a" * 40, "b" * 40
        record = value(pr, base, head)
        self.assertEqual("consider", assess(record, pr, base, head)["decision"])
        for changed in (None, {}, dict(record, gap=""), dict(record, sources=[]),
                        dict(record, worth_cost="true"), dict(record, head="c" * 40)):
            self.assertEqual("defer", assess(changed, pr, base, head)["decision"])
        for field in ("unresolved", "worth_cost"):
            self.assertEqual("stop", assess(dict(record, **{field: False}), pr)["decision"])

