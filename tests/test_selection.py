from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch
import json

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import github_pr  # noqa: E402
from materials_contract import materials_sha256  # noqa: E402
from selection import screen, Preferences, require_policy  # noqa: E402

PR = "https://github.com/example/project/pull/5"
HEAD = "a" * 40
BASE = "b" * 40
NOW = datetime(2030, 1, 1, tzinfo=timezone.utc)


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.pr = Mock(url=PR)
        self.pr.independent_review.return_value = None
        self.store = Mock(data={"cases": []})
        self.store.workspace.read_json.return_value = []
        self.store.workspace.strategy.read_text.return_value = ""

    def check(self, age=24, direct=False, prefs=Preferences(), **meta):
        self.pr.metadata.return_value = {
            "user": {"login": "example-author"}, "author_association": "CONTRIBUTOR",
            "state": "open", "draft": False, "created_at": (NOW - timedelta(hours=age)).isoformat(),
            "title": "Adjust formatting", "body": "", "head": {"sha": HEAD}, "base": {"sha": BASE}, **meta,
        }
        policy = dict(review="allowed", comment="silent", compatibility="compatible",
                      source="CONTRIBUTING.md", basis="Checked review, communication and reply rules.")
        return screen(self.pr, self.store, direct=direct, preferences=prefs, now=NOW,
                      assessment=dict(pr=PR, policy=policy))

    def test_default_does_not_require_a_bug_or_ranking(self):
        for age in (8, 168):
            self.assertTrue(self.check(age)["valid"])
        for age in (7.9, 168.1):
            self.assertFalse(self.check(age)["valid"])
            self.assertTrue(self.check(age, direct=True)["valid"])
            self.assertTrue(self.check(age, prefs=Preferences(1, 200))["valid"])
        self.pr.repository.assert_not_called()

    def test_direct_and_preferences_do_not_override_fixed_rules(self):
        for item in ({"author_association": name} for name in ("NONE", "FIRST_TIMER",
                      "FIRST_TIME_CONTRIBUTOR", None, "UNKNOWN")):
            for direct in (True, False):
                self.assertFalse(self.check(direct=direct, **item)["valid"])
        for opts in ({"draft": True}, {"state": "closed"}, {"merged": True}):
            self.assertFalse(self.check(direct=True, prefs=Preferences(0, 200, True), **opts)["valid"])
        for name in ("COLLABORATOR", "MEMBER", "OWNER"):
            self.assertTrue(self.check(author_association=name)["valid"])

    def test_previously_reviewed_and_replies_pending(self):
        self.pr.independent_review.return_value = {"author": "someone"}
        self.assertFalse(self.check()["valid"])
        self.assertTrue(self.check(direct=True)["valid"])
        self.assertTrue(self.check(prefs=Preferences(allow_reviewed=True))["valid"])
        self.pr.independent_review.return_value = None
        self.store.data["cases"] = [
            {"pr_url": PR[:-1] + str(i), "lifecycle": {"next_action": "author_or_maintainer", "outcome": "pending"}}
            for i in range(1, 4)
        ]
        self.assertFalse(self.check()["valid"])
        self.assertTrue(self.check(prefs=Preferences(waiting_limit=4))["valid"])
        direct = self.check(direct=True)
        self.assertTrue(direct["valid"])
        self.assertTrue(direct["warnings"])
        self.store.data["cases"][0]["lifecycle"]["next_action"] = "reviewer"
        self.assertTrue(self.check()["valid"])

    def test_only_screened_out_cases_can_be_selected_again(self):
        case = {"pr_url": PR.upper() + "#note", "review": {"kind": "screened_out"}}
        self.store.data["cases"] = [case]
        self.assertTrue(self.check()["valid"])
        case["review"]["kind"] = "legacy_unknown"
        self.assertFalse(self.check(direct=True)["valid"])

    def test_policy_must_be_checked_separately_for_publication(self):
        for verdict in ("blocked", None, "unknown"):
            with self.assertRaises(ValueError):
                require_policy({"review": verdict, "source": "policy", "basis": "checked"})
        private = {"review": "allowed", "comment": "blocked", "source": "guide", "basis": "private only"}
        require_policy(private)
        with self.assertRaises(ValueError):
            require_policy(private, public=True)

    def test_bot_and_self_review_do_not_count(self):
        entries = [{"user": {"login": name}, "state": "APPROVED"}
                   for name in ("helper[bot]", "Example-Author")]
        with patch.object(github_pr, "api", return_value=entries):
            self.assertIsNone(github_pr.PullRequest(PR).independent_review("example-author"))

    def test_rename_and_unsorted_inventory_keep_the_previous_filename(self):
        pr = github_pr.PullRequest(PR)
        entries = [{"filename": f, "status": "renamed", "previous_filename": "old/" + f,
                    "additions": 1, "deletions": 1, "patch": "@@ -1 +1 @@\n-x\n+y"} for f in ("z", "a")]
        with patch.object(pr, "_changed_file_entries", return_value=entries):
            pinned = sorted(pr.changed_files(), key=lambda item: item["path"])
            evidence = pr.changed_file_evidence({}, pinned)
            self.assertEqual("old/a", evidence["a"]["previous_filename"])

    def test_github_changed_files_feed_review_session_paths(self):
        before = {"head": {"sha": HEAD}, "base": {"sha": BASE}, "changed_files": 1}
        files = [{"filename": "src/a.py", "status": "modified"}]
        request = github_pr.PullRequest(PR)
        with patch.object(request, "metadata", return_value=before), \
             patch.object(github_pr, "api", return_value=files):
            self.assertEqual([{"path": "src/a.py", "status": "modified"}], request.changed_files(before))

    def test_large_changed_file_uses_every_hunk_and_declares_omitted_context(self):
        lines = [f"line {i}" for i in range(1, 10001)]
        patch_text = (
            "@@ -3,1 +3,1 @@\n-old three\n+new three\n"
            "@@ -9000,1 +9000,1 @@\n-old late\n+new late"
        )
        evidence = {"CMakeLists.txt": {
            "path": "CMakeLists.txt", "status": "modified", "previous_filename": None,
            "additions": 2, "deletions": 2, "patch": patch_text,
        }}
        session = {"base": BASE, "head": HEAD}
        request = github_pr.PullRequest(PR)
        full = {"request": "x", "materials": {
            "text": "x", "scope": ["CMakeLists.txt"],
            "files": {"CMakeLists.txt": "\n".join(lines)},
        }}
        with patch.object(github_pr, "material_bundle", return_value=full):
            bundle = github_pr.diff_material_bundle(
                request, session, ["CMakeLists.txt"], evidence, "review"
            )
        text = bundle["materials"]["files"]["CMakeLists.txt"]
        self.assertIn("@@ -3,1 +3,1 @@", text)
        self.assertIn("@@ -9000,1 +9000,1 @@", text)
        self.assertIn("omitted unchanged source lines", text)
        self.assertLess(len(json.dumps(bundle["materials"]).encode()), 500_000)

    def test_incomplete_github_patch_is_rejected(self):
        request = github_pr.PullRequest(PR)
        entries = [{"filename": "src/a.py", "status": "modified", "additions": 2,
                    "deletions": 0, "patch": "@@ -1 +1 @@\n+x"}]
        with patch.object(request, "_changed_file_entries", return_value=entries):
            with self.assertRaisesRegex(ValueError, "Incomplete patch"):
                request.changed_file_evidence(
                    {"head": {"sha": HEAD}, "base": {"sha": BASE}},
                    [{"path": "src/a.py", "status": "modified"}],
                )

    def test_material_hash_matches_arc9_snapshot_contract(self):
        materials = {"scope": ["src/a.py"], "files": {"src/a.py": "x"}, "text": "review"}
        arc9_view = {"scope": ["src/a.py"], "omitted_paths": [], "text": "review",
                     "files": {"src/a.py": "x"}}
        import hashlib
        expected = hashlib.sha256(json.dumps(arc9_view, sort_keys=True).encode("utf-8")).hexdigest()
        self.assertEqual(expected, materials_sha256(materials))
