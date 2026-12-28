"""Offline checks for person-level contact limits."""
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import contact_limits as limits
from review_cases import initialize
from shortlist import run
from pr_workflow import parser, run as workflow

RULE = dict(hours=72, limit=2, days=10, ledger="events.json")
FIRST = "https://github.com/example/one/issues/1"
SECOND = "https://github.com/example/two/pull/2"
NEXT = "https://github.com/other/three/pull/3"
NOW = datetime.now(timezone.utc)


def event(url, hours, kind="initial"):
    return dict(login="Writer", target=url, kind=kind, source=url+"#ref",
                at=(NOW-timedelta(hours=hours)).isoformat())


class ContactTests(unittest.TestCase):
    def test_real_mentions_survive_code_and_email_exclusions(self):
        body = ("@One, \x60@Test\x60 and \x60\x60@Rule \x60 @hidden\x60\x60 (@Two-2)\r\n"
                "  ~~~java\r\n@Test @Rule\r\n  ~~~~\r\n"
                "\x60\x60\x60\x60md\n\x60\x60\x60\n@hidden\n\x60\x60\x60\x60\n"
                "x@example.org @ThRee\n\x60unclosed @four\n@one")
        self.assertEqual(["author", "four", "one", "three", "title", "two-2"],
                         limits.recipients(body, "Author", title="For @title"))
        self.assertEqual(["rule", "test"], limits.recipients("@Rule \x60@rule\x60 @Test"))
        self.assertEqual(["test"], limits.recipients("~~~\n@Test\n~~~", "Test"))
        with self.assertRaisesRegex(ValueError, "fence"):
            limits.recipients("~~~\n@hidden")

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.ws = initialize(Path(temp.name).resolve()/"private")
        self.ws.strategy.write_text('```cooldown\n{"hours":72,"limit":2,"days":10,'
                                    '"ledger":"events.json"}\n```\n', encoding="utf8")

    def test_exact_limits_and_latest_expiry(self):
        for ages, allowed in [([72], True), ([71.99], False), ([239.99, 100], False),
                              ([240, 100], True), ([240, 71], False), ([250, 72], True)]:
            rows = [event(url, h) for url,h in zip((FIRST, SECOND), ages)]
            self.assertEqual(limits.evaluate(RULE, rows, "WRITER", NEXT, NOW)[1] is None, allowed)
            self.assertIsNone(limits.evaluate(RULE, rows, "another", NEXT, NOW)[1])

    def test_followups_and_duplicate_records(self):
        rows = [event(FIRST, 80), event(FIRST+"#ref", 80), event(FIRST, 3, "reply")]
        self.assertIsNone(limits.evaluate(RULE, rows, "writer", NEXT, NOW)[1])
        rows.extend([event(SECOND, 2), event(NEXT, 1, "invited")])
        self.assertEqual(limits.evaluate(RULE, rows, "writer", NEXT, NOW)[0], "follow_up")
        self.assertEqual(limits.evaluate(RULE, rows, "writer", FIRST, NOW)[0], "follow_up")
        self.assertEqual(limits.evaluate(RULE, rows, "writer", NEXT+"0", NOW)[0], "defer")

    def test_pending_and_cancellation(self):
        self.ws.create_json("events.json", [])
        limits.check(self.ws, FIRST, ["writer"], reserve=True)
        with self.assertRaisesRegex(ValueError, "Reconcile"):
            limits.check(self.ws, NEXT, ["writer"], reserve=True)
        limits.finish(self.ws, FIRST)
        limits.check(self.ws, NEXT, ["writer"], reserve=True)
        limits.finish(self.ws, NEXT, NEXT+"#comment")
        self.assertEqual([e["kind"] for e in self.ws.read_json("events.json")], ["initial"])
        with self.assertRaisesRegex(ValueError, "cooldown"):
            limits.check(self.ws, SECOND, ["new", "writer"], reserve=True)
        self.assertEqual(len(self.ws.read_json("events.json")), 1)

    def test_defer_before_lookup_and_offline_plan(self):
        self.ws.create_json("events.json", [event(FIRST, 2)])
        self.ws.create_json("commitments.json", [])
        self.ws.create_json("policy.json", dict(pr=NEXT,policy=dict(review="silent",comment="silent",
                            compatibility="compatible",source="Guide",basis="checked")))
        row = dict(candidate=NEXT, author="writer", excluded=False, policy="policy.json",
                   capacity="available", project="clear", impact="material", benefit="check",
                   simplest="compare", cost="check")
        with patch("shortlist.sample") as sample:
            result = run(self.ws, dict(mode="review", items=[row], viewer="me"), True)
            self.assertEqual(result["order"], [])
            self.assertIn("cooldown", str(result["skipped"]))
            sample.assert_not_called()
        result = workflow(parser().parse_args(["--workspace", str(self.ws.root), "plan",
            "--candidate", NEXT, "--policy","policy.json","--author","writer","--capacity","available",
            "--project","clear","--impact","material","--cost","check","--benefit","check","--simplest","compare"]))
        self.assertEqual(result["decision"], "defer")
        self.assertIn("cooldown", str(result["reasons"]))
