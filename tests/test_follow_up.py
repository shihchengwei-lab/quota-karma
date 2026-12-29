"""Offline follow-up transitions and compatibility with existing public reviews."""
import contextlib
import io
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from case_views import project_case
from follow_up import after_comment
from migration import _compatible_copy
from review_cases import check_views, initialize, main, statistics
from review_session import ReviewStore, empty_registry, load_registry, validate_registry
from workload import commitments
from workspace import as_json

PR = "https://github.com/example/lib/pull/7"


class FollowUpTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ws = initialize(Path(tmp.name).resolve() / "ws")
        self.data = empty_registry()
        self.life = dict(technical_result="confirmed", pr_responsibility="accepted",
                         author_action="reproduced", fix_status="unknown",
                         next_action="author_or_maintainer", outcome="pending")
        self.data["cases"].append(dict(pr_url=PR, review=dict(kind="legacy_unknown"),
                                       legacy_public_comments=[dict(url=PR+"#issuecomment-1")],
                                       lifecycle=self.life))
        self.seed()

    def seed(self):
        self.ws.registry.write_text(as_json(self.data), encoding="utf8")
        ReviewStore(self.ws).refresh_views()

    def cli(self, *args):
        with contextlib.redirect_stdout(io.StringIO()):
            return main(["--workspace", str(self.ws.root), "update-lifecycle", PR, *args])

    def test_actor_alone_controls_both_lists_and_planner(self):
        for actor, outcome, queue in [("none", "closed", None), ("reviewer", "pending", "owed"),
                                      ("author_or_maintainer", "pending", "waiting")]:
            with self.subTest(actor=actor):
                self.assertEqual(0, self.cli("--next-action", actor))
                data = load_registry(self.ws)
                case = data["cases"][0]
                self.assertEqual(dict(self.life, next_action=actor, outcome=outcome), case["lifecycle"])
                self.assertEqual([], check_views(self.ws, data))
                for filename, expected in [("log", bool(queue)), ("archive", not queue)]:
                    self.assertEqual(expected, PR in self.ws.path(f"PR-review-{filename}.md").read_text("utf8"))
                self.assertEqual([queue] if queue else [],
                                 [k for k, v in commitments(data["cases"], []).items() if v])
                self.assertEqual("legacy_unknown", project_case(case)["review_completion"]["state"])

    def test_contradictions_rejected_before_write_and_on_load(self):
        before = self.ws.registry.read_bytes()
        for actor, outcome in [("author_or_maintainer", "closed"), ("reviewer", "closed"), ("none", "pending")]:
            with self.subTest(actor=actor):
                with self.assertRaisesRegex(ValueError, "conflicts"):
                    ReviewStore(self.ws).update_lifecycle(PR, next_action=actor, outcome=outcome)
                self.assertEqual(1, self.cli("--next-action", actor, "--outcome", outcome))
                self.assertEqual(before, self.ws.registry.read_bytes())
                self.life.update(next_action=actor, outcome=outcome)
                self.assertTrue(validate_registry(self.data))
                with self.assertRaisesRegex(ValueError, "Conflicting"):
                    _compatible_copy(as_json(self.data).encode())
        self.assertEqual(1, self.cli("--outcome", "closed"))
        self.assertEqual(before, self.ws.registry.read_bytes())

    def test_historical_confirmation_preserves_facts_and_statistics(self):
        self.life.update(next_action="none", outcome="confirmed")
        self.assertTrue(validate_registry(self.data))
        self.assertFalse(validate_registry(self.data, reading_history=True))
        self.seed()
        before = self.ws.registry.read_bytes()
        store = ReviewStore(self.ws)
        expected = dict(self.life, outcome="closed")
        migrated, payload = _compatible_copy(before)
        self.assertEqual(expected, migrated["cases"][0]["lifecycle"])
        self.assertEqual(payload, _compatible_copy(payload)[1])
        self.assertEqual(expected, store.case(PR)["lifecycle"])
        self.assertEqual(before, self.ws.registry.read_bytes())
        store.save()
        converted = load_registry(self.ws)
        self.assertFalse(validate_registry(converted))
        self.assertEqual(expected, converted["cases"][0]["lifecycle"])
        self.assertEqual([], check_views(self.ws, converted))
        self.assertEqual(statistics(self.data) | {"as_of": None}, statistics(converted) | {"as_of": None})
        self.assertEqual(0, self.cli("--author-action", "fixed", "--fix-status", "committed"))
        self.assertEqual(dict(expected, author_action="fixed", fix_status="committed"),
                         load_registry(self.ws)["cases"][0]["lifecycle"])

    def test_new_comment_reopens_without_erasing_responsibility_or_evidence(self):
        facts = dict(self.life)
        del facts["outcome"]
        closed = after_comment(facts, close=True)
        self.assertEqual("none", closed["next_action"])
        self.assertEqual(facts, after_comment(closed))
        reviewer = dict(facts, next_action="reviewer")
        self.assertEqual(reviewer, after_comment(reviewer))

    def test_legacy_label_cannot_create_evidence_or_hide_responsibility(self):
        self.life.update(outcome="confirmed", next_action="reviewer")
        converted, _ = _compatible_copy(as_json(self.data).encode())
        self.assertEqual(dict(self.life, outcome="pending"), converted["cases"][0]["lifecycle"])
        self.life["technical_result"] = "unknown"
        with self.assertRaises(ValueError):
            _compatible_copy(as_json(self.data).encode())

    def test_conversion_rejects_stale_projection_and_changed_actor(self):
        self.life.update(outcome="confirmed", next_action="none")
        original = as_json(self.data).encode()
        with patch("migration._migrate", side_effect=lambda data: data), self.assertRaises(ValueError):
            _compatible_copy(original)

        def reassign(data):
            data["cases"][0]["lifecycle"].update(next_action="reviewer", outcome="pending")
            return data

        with patch("migration._migrate", side_effect=reassign), self.assertRaisesRegex(ValueError, "history"):
            _compatible_copy(original)
