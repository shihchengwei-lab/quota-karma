"""Exercise selection through review startup with a synthetic PR and private workspace."""

from copy import deepcopy
from value_fixture import value
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from github_pr import PullRequest
from pr_workflow import parser, run
from review_cases import initialize
from review_session import BOUNDARIES, digest

PR = "https://github.com/example/project/pull/4"
MODEL = dict(model="test-model", effort="test-effort", tier="test-tier")
POLICY = dict(review="allowed", comment="allowed", compatibility="compatible",
              source="CONTRIBUTING.md", basis="External reviews welcome.")


class SelectionHandoffTests(unittest.TestCase):
    def setUp(self):
        self.ws = initialize(Path(self.enterContext(TemporaryDirectory())))
        self.cli = parser()
        self.before = self.ws.registry.read_bytes()
        self.meta = dict(created_at=(datetime.now(timezone.utc) - timedelta(hours=12)).isoformat(),
                         state="open", draft=False, merged=False, author_association="MEMBER",
                         user=dict(login="author"), title="Count records", body="Count each row once.",
                         head=dict(sha="1" * 40), base=dict(sha="2" * 40), changed_files=1)
        self.file = dict(filename="count.py", status="modified", sha="a" * 40,
                         additions=1, deletions=1, patch="@@ -1 +1 @@\n-old\n+new")
        self.comment = dict(author="author", body="Counting details. " * 20 + "Empty rows count.")
        self.enterContext(patch("subprocess.Popen", side_effect=AssertionError("Unexpected process")))
        self.settings = self.enterContext(patch("arc9_bridge.settings", return_value=MODEL))
        self.enterContext(patch.object(PullRequest, "metadata", return_value=self.meta))
        self.enterContext(patch.object(PullRequest, "_changed_file_entries", return_value=[self.file]))
        self.enterContext(patch.object(PullRequest, "snapshot", side_effect=self.snapshot))
        self.review = self.enterContext(patch.object(PullRequest, "independent_review", return_value=None))
        self.ws.create_json("commitments.json", [])
        self.ws.create_json("policy.json", dict(pr=PR, policy=POLICY))
        self.ws.create_json("grant.json", dict(pr=PR, base=self.meta["base"]["sha"], head=self.meta["head"]["sha"],
                                               policy=POLICY, scope="counts", user_event="approved", arc9=MODEL,
                                               max_calls=1, review_value=value(PR, self.meta["base"]["sha"], self.meta["head"]["sha"])))
        boundaries = {key: dict(decision="required", basis="Verify " + key) for key in BOUNDARIES}
        self.ws.create_json("plan.json", dict(slices=[dict(id="count", paths=["count.py"], boundaries=boundaries)]))
        screen = self.call("screen", PR, "--compact", "--policy", "policy.json")
        self.assertTrue(screen["valid"])
        captured = self.call("discussion", PR, "--compact", "--screen", screen["result_id"])
        self.assertEqual(digest(self.snapshot()), captured["discussion_digest"])
        self.origin = captured["selection_id"]
        note = self.call("selection-note", PR, "--selection", self.origin,
                         "--fact", "goal", "One count per row.", "description",
                         "--fact", "test", "Check the new counter.", "file:count.py",
                         "--fact", "thread", "Include empty rows.", "comment:7")
        self.selection = note["selection_id"]
        self.path = self.ws.path(f"review-materials/selection/{self.selection}.json")
        self.note = self.ws.read_json(self.path)

    def snapshot(self, before=None):
        meta = self.meta if before is None else before
        return dict(base=meta["base"]["sha"], head=meta["head"]["sha"], state=meta["state"], draft=meta["draft"],
                    author_association=meta["author_association"], title=meta["title"], description=meta["body"],
                    discussion={"comment:7": deepcopy(self.comment)}, related={})

    def call(self, *args):
        return run(self.cli.parse_args(["--workspace", str(self.ws.root), *args]))

    def check(self, pr=PR):
        return self.call("selection-check", pr, "--selection", self.selection)

    def start(self):
        return self.call("session-start", PR, "--plan", "plan.json", "--authorization", "grant.json",
                         "--selection", self.selection)

    def assert_unstarted(self):
        self.settings.assert_not_called()
        self.assertEqual(self.before, self.ws.registry.read_bytes())

    def test_unchanged_facts_start_after_fresh_screening(self):
        report = self.check()
        self.assertTrue(report["valid"])
        self.assertEqual({key: fact["text"] for key, fact in self.note["facts"].items()}, report["reused"])
        self.assertFalse(report["recheck"])
        self.assert_unstarted()
        self.review.reset_mock()
        started = self.start()
        self.review.assert_called_with("author")
        self.assertIn("session_id", started)
        self.assertEqual(report, started["selection"])

    def test_discovery_checks_threads_before_files_and_requires_real_history(self):
        with patch.object(PullRequest, "_changed_file_entries", side_effect=AssertionError("Unexpected diff")):
            first = self.call("discovery-check", PR, "--checked", self.note["discussion_digest"])
            self.assertEqual("screen", first["decision"])
            repeat = self.call("discovery-check", PR, "--selection", self.selection)
            self.assertEqual("reuse", repeat["decision"])
            self.comment["body"] += " Correction at the end."
            changed = self.call("discovery-check", PR, "--selection", self.selection)
            self.assertEqual("inspect_changes", changed["decision"])
            self.assertEqual({"thread": ["comment:7"]}, changed["selection"]["recheck"])
            self.assertEqual({"goal", "test"}, changed["selection"]["reused"].keys())
            self.assertEqual({}, changed["changes"]["files"]["index"])
        self.assert_unstarted()

    def test_discovery_compares_both_revisions_and_reports_only_changed_sources(self):
        for name in ("base", "head"):
            with self.subTest(name=name), patch.dict(self.meta[name], sha="3"*40), patch.dict(self.file, patch="new"):
                report = self.call("discovery-check", PR, "--selection", self.selection)
                self.assertEqual([name], report["changed_revisions"])
                self.assertEqual({"test": ["file:count.py"]}, report["selection"]["recheck"])
                self.assertEqual(["count.py"], list(report["changes"]["files"]["index"]))
        self.assert_unstarted()

    def test_saved_screen_cannot_reopen_files_after_review_started(self):
        self.start()
        original = self.ws.registry.read_bytes()
        screen = self.note["screen_id"]
        rows = [{"url": PR+"#discussion"}, {"repo": "Example/Project", "number": 4},
                {"url": PR.replace("/pull/", "/issues/")}]
        self.ws.create_json("batch.json", rows)
        with patch.object(PullRequest, "_changed_file_entries", side_effect=AssertionError("Unexpected diff")):
            page = self.call("candidates", "--input", "batch.json", "--full")
            self.assertEqual(rows, page["candidates"])
            self.assertEqual({"1": PR, "2": PR}, page["prior_reviews"])
            self.assertFalse(self.call("discussion", PR, "--compact", "--screen", screen)["valid"])
            self.assertFalse(self.check()["valid"])
            self.assertFalse(self.start()["valid"])
            check = self.call("discovery-check", PR)
            self.assertEqual("check_context", check["decision"])
            since = check["changes"]["discussion_digest"]
            self.assertEqual("skip", self.call("discovery-check", PR, "--checked", since)["decision"])
            self.comment["body"] += " Correction."
            changed = self.call("discovery-check", PR, "--checked", since)
            self.assertEqual("inspect_changes", changed["decision"])
            self.assertEqual(["comment:7"], list(changed["changes"]["discussion"]["index"]))
            self.meta["head"]["sha"] = "d"*40
            changed = self.call("discovery-check", PR, "--checked", since)
            self.assertEqual(["head"], changed["changed_revisions"])
            checked = changed["changes"]["discussion_digest"]
            self.assertEqual("skip", self.call("discovery-check", PR, "--checked", checked)["decision"])
            self.ws.create_json("meta.json", dict(self.meta, html_url=PR))
            check = self.call("discovery-check", PR, "--metadata", "meta.json")
            self.assertEqual(("check_context", ["head"]), (check["decision"], check["changed_revisions"]))
            with self.assertRaises(ValueError):
                self.call("discovery-check", PR+"5", "--selection", self.selection)
        self.assertEqual(original, self.ws.registry.read_bytes())

    def test_new_human_review_still_blocks_start(self):
        self.review.return_value = dict(author="reviewer", state="APPROVED")
        self.assertFalse(self.start()["valid"])
        self.assert_unstarted()

    def test_edit_beyond_excerpt_blocks_only_thread_until_rechecked(self):
        self.comment["body"] = self.comment["body"].replace("Empty rows count.", "Skip empty rows.")
        report = self.check()
        self.assertFalse(report["valid"])
        self.assertEqual({"goal", "test"}, report["reused"].keys())
        self.assertEqual({"thread": ["comment:7"]}, report["recheck"])
        blocked = self.start()
        self.assertFalse(blocked["valid"])
        self.assertNotIn("session_id", blocked)
        self.assertEqual(report, blocked["selection"])
        self.assert_unstarted()
        self.selection = report["current_id"]
        stale = self.start()
        self.assertFalse(stale["valid"])
        self.assertEqual(report["recheck"], stale["selection"]["recheck"])
        self.assert_unstarted()
        revised = self.call("selection-note", PR, "--selection", self.selection,
                            "--reviewed", "--fact", "thread", "Skip empty rows.", "comment:7")
        self.selection = revised["selection_id"]
        start = self.start()
        self.assertIn("session_id", start)
        self.assertEqual("Skip empty rows.", start["selection"]["reused"]["thread"])
        self.assertEqual(self.note, self.ws.read_json(self.path))

    def test_file_content_change_or_rename_invalidates_its_fact(self):
        for edits in (dict(sha="b" * 40, patch="@@ -1 +1 @@\n-old\n+other"),
                      dict(status="renamed", filename="total.py", previous_filename="count.py")):
            with self.subTest(edits=edits), patch.dict(self.file, edits):
                report = self.check()
                self.assertFalse(report["valid"])
                self.assertEqual({"test": ["file:count.py"]}, report["recheck"])
                self.assertEqual({"goal", "thread"}, report["reused"].keys())
        self.assert_unstarted()

    def test_new_reply_requires_review_even_if_no_existing_message_was_edited(self):
        snapshot = self.snapshot()
        snapshot["discussion"]["comment:8"] = dict(author="author", body="Correction: skip empty rows.")
        with patch.object(PullRequest, "snapshot", return_value=snapshot):
            changed = self.check()
            self.assertFalse(changed["valid"])
            self.assertEqual({}, changed["recheck"])
            self.assertEqual("added", changed["changes"]["discussion"]["index"]["comment:8"]["change"])
            self.selection = changed["current_id"]
            self.assertFalse(self.start()["valid"])
            self.assert_unstarted()
            updated = self.call("selection-note", PR, "--selection", self.selection, "--reviewed",
                                "--fact", "thread", "Skip empty rows.", "comment:8")
            self.selection = updated["selection_id"]
            report = self.start()["selection"]
            self.assertEqual("Skip empty rows.", report["reused"]["thread"])
            self.assertEqual(self.note["facts"]["goal"]["text"], report["reused"]["goal"])

    def test_acknowledging_a_delta_cannot_refresh_a_stale_fact(self):
        self.meta["body"] = "Skip duplicate records."
        changed = self.check()
        self.assertEqual({"goal": ["description"]}, changed["recheck"])
        self.selection = self.call("selection-note", PR, "--selection", changed["current_id"],
                                   "--reviewed")["selection_id"]
        blocked = self.start()
        self.assertFalse(blocked["valid"])
        self.assertEqual(changed["recheck"], blocked["selection"]["recheck"])
        self.assertNotIn("goal", blocked["selection"]["reused"])
        self.assert_unstarted()

    def test_scope_uses_both_names_and_ignores_api_order(self):
        other = dict(self.file, filename="helper.py", status="renamed", previous_filename="old.py")
        entries = [self.file, other]
        with patch.object(PullRequest, "_changed_file_entries", return_value=entries), \
                patch.dict(self.meta, changed_files=2):
            change = self.check()
            self.assertEqual("added", change["changes"]["files"]["index"]["helper.py"]["change"])
            self.selection = self.call("selection-note", PR, "--selection", change["current_id"], "--reviewed",
                                       "--fact", "scope", "Moved a helper.", "scope")["selection_id"]
            entries.reverse()
            self.assertTrue(self.check()["valid"])
            other["previous_filename"] = "another.py"
            result = self.check()
            self.assertEqual({"scope": ["scope"]}, result["recheck"])
            self.assertEqual("another.py", result["changes"]["files"]["index"]["helper.py"]["previous_filename"])
        self.assert_unstarted()

    def test_screen_and_observations_must_match(self):
        screen_id = self.note["screen_id"]
        with patch.dict(self.meta, body="Edited after screening."):
            with self.assertRaisesRegex(ValueError, "screening"):
                self.call("discussion", PR, "--compact", "--screen", screen_id)
        with patch.object(PullRequest, "snapshot", return_value=dict(self.snapshot(), head="9" * 40)):
            with self.assertRaisesRegex(ValueError, "changed"):
                self.start()
        with self.assertRaisesRegex(ValueError, "source"):
            self.call("selection-note", PR, "--selection", self.selection, "--fact", "claim", "Text", "comment:99")
        self.assert_unstarted()

    def test_old_authorization_never_transfers_to_another_revision(self):
        for revision in ("base", "head"):
            with self.subTest(revision=revision), patch.dict(self.meta[revision], sha="3" * 40):
                self.selection = self.path.stem
                blocked = self.start()
                self.assertFalse(blocked["valid"])
                self.assertNotIn("session_id", blocked)
                self.assertEqual([revision], blocked["selection"]["changes"]["changed_fields"])
                updated = self.call("selection-note", PR, "--selection", blocked["selection"]["current_id"],
                                    "--reviewed")
                self.selection = updated["selection_id"]
                with self.assertRaisesRegex(ValueError, "revision"):
                    self.start()
                self.assert_unstarted()

    def test_foreign_missing_and_tampered_records_fail_closed(self):
        with self.assertRaises(ValueError):
            self.check(PR + "5")
        record = self.path
        saved = self.ws.read_json(record)
        saved["facts"]["thread"]["sources"] = saved["facts"]["goal"]["sources"]
        record.write_text(json.dumps(saved), encoding="utf-8")
        with self.assertRaises(ValueError):
            self.start()
        record.rename(record.with_suffix(".bak"))
        with self.assertRaises((FileNotFoundError, ValueError)):
            self.start()
        self.assert_unstarted()
