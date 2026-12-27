"""Version checks against synthetic GitHub trees in a disposable workspace."""

from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from pr_workflow import parser, run
from review_cases import initialize

REPO = "example/project"
GUIDE = "CONTRIBUTING.md"
POLICY = ("--policy", "review:src", GUIDE)
BACKGROUND = ("--background", "build", "README.md")
NOTES = {"policy": "Disclose assistance.", "background": "Build with Python."}


class ProjectEvidenceTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.ws = initialize(Path(scratch.name).resolve() / "private")
        self.registry = self.ws.registry.read_bytes()
        self.cli = parser()
        self.responses = {}
        self.api = self.enterContext(patch("project_evidence.api", side_effect=self.responses.__getitem__))
        self.files = {GUIDE: "a" * 40, "README.md": "b" * 40}
        self.snapshot(1)

    def tearDown(self):
        self.assertEqual(self.registry, self.ws.registry.read_bytes())

    def snapshot(self, revision, repo=REPO, *, truncated=False):
        root = f"repos/{repo}"
        tree = f"{revision:040x}"
        self.responses[root] = dict(id=1 if repo == REPO else 2, full_name=repo, default_branch="main")
        self.responses[root + "/commits?sha=main&per_page=1"] = [
            dict(sha=f"{100 + revision:040x}", commit=dict(tree=dict(sha=tree)))]
        self.responses[f"{root}/git/trees/{tree}"] = dict(sha=tree, truncated=truncated, tree=[
            dict(path=path, type="blob", mode="100644", sha=sha) for path, sha in self.files.items()])

    def call(self, *flags):
        args = ["--workspace", str(self.ws.root), "project-evidence", REPO, *flags]
        return run(self.cli.parse_args(args))

    def record_both(self):
        first = self.call(*POLICY, *BACKGROUND)
        keys = {row["kind"]: row["key"] for row in first["check"]}
        saved = self.call(*POLICY, *BACKGROUND, "--record", keys["policy"], NOTES["policy"],
                          "--record", keys["background"], NOTES["background"])
        self.assertCountEqual([row["note"] for row in saved["reused"]], NOTES.values())
        self.assertEqual([], saved["check"])
        return keys

    def test_only_changed_file_needs_rechecking(self):
        keys = self.record_both()
        self.files["other.txt"] = "c" * 40
        self.snapshot(2)
        same = self.call(*POLICY, *BACKGROUND)
        self.assertCountEqual([row["note"] for row in same["reused"]], NOTES.values())
        self.assertEqual([], same["check"])

        self.files[GUIDE] = "d" * 40
        self.snapshot(3)
        changed = self.call(*POLICY, *BACKGROUND)
        self.assertEqual([NOTES["background"]], [row["note"] for row in changed["reused"]])
        policy, = changed["check"]
        self.assertEqual("policy", policy["kind"])
        self.assertNotEqual(keys["policy"], policy["key"])

    def test_source_changed_between_read_and_record(self):
        pending = self.call(*POLICY, *BACKGROUND)["check"]
        keys = {row["kind"]: row["key"] for row in pending}
        self.files["README.md"] = "e" * 40
        self.snapshot(2)
        result = self.call(*POLICY, *BACKGROUND, "--record", keys["background"], "Outdated.",
                           "--record", keys["policy"], NOTES["policy"])
        self.assertFalse(result["valid"])
        self.assertEqual([keys["background"]], result["rejected"])
        self.assertNotEqual(keys["background"], result["check"][0]["key"])
        again = self.call(*POLICY, *BACKGROUND)
        self.assertEqual([NOTES["policy"]], [row["note"] for row in again["reused"]])
        self.assertEqual(result["check"], again["check"])

    def test_same_blob_cannot_transfer_notes_across_scopes_or_sources(self):
        self.record_both()
        self.files["RULES.md"] = self.files[GUIDE]
        self.snapshot(2)
        self.snapshot(3, "example/.github")
        for flag, scope, source in [
            ("--policy", "review:docs", GUIDE),
            ("--policy", "reply:src", GUIDE),
            ("--policy", "review:src", "RULES.md"),
            ("--policy", "review:src", "example/.github:" + GUIDE),
            ("--background", "review:src", GUIDE),
        ]:
            with self.subTest(flag=flag, scope=scope, source=source):
                result = self.call(*POLICY, flag, scope, source)
                self.assertEqual([NOTES["policy"]], [row["note"] for row in result["reused"]])
                row, = result["check"]
                self.assertEqual(scope, row["scope"])
                self.assertEqual(source if ":" in source else f"{REPO}:{source}", row["source"])

    def test_unverified_sources_never_return_saved_notes(self):
        def assert_unverified():
            result = self.call(*POLICY)
            self.assertEqual([], result["reused"])
            self.assertEqual(["policy"], [row["kind"] for row in result["unverified"]])
            self.assertNotIn(NOTES["policy"], str(result))

        self.record_both()
        self.snapshot(2, truncated=True)
        assert_unverified()
        del self.files[GUIDE]
        self.snapshot(3)
        assert_unverified()

    def test_organization_rule_still_depends_on_target_identity(self):
        self.snapshot(2, "example/.github")
        rule = ("--policy", "review", "example/.github:" + GUIDE)
        key = self.call(*rule)["check"][0]["key"]
        self.call(*rule, "--record", key, NOTES["policy"])
        self.responses[f"repos/{REPO}"]["id"] = 3
        changed = self.call(*rule)
        self.assertEqual([], changed["reused"])
        self.assertNotEqual(key, changed["check"][0]["key"])
        self.responses[f"repos/{REPO}"] = None
        self.assertEqual(1, len(self.call(*rule)["unverified"]))

    def test_old_scopes_are_hints_only_and_cannot_supply_a_policy(self):
        self.record_both()
        self.files[GUIDE] = "f" * 40
        self.snapshot(2)
        key = self.call(*POLICY)["check"][0]["key"]
        self.call(*POLICY, "--record", key, "Revised rule.")
        self.responses.clear()
        hints = self.call("--list")["previous"]
        self.assertCountEqual(["policy", "background"], [row["kind"] for row in hints])
        self.assertTrue(all(set(row) == {"kind", "scope", "source"} for row in hints))
        with self.assertRaises(ValueError):
            self.call("--list", *POLICY)

    def test_failed_lookup_only_withholds_the_affected_fact(self):
        self.record_both()
        self.snapshot(2, "example/.github")
        self.responses["repos/example/.github"] = None
        result = self.call(*BACKGROUND, "--policy", "review", "example/.github:" + GUIDE)
        self.assertEqual(["policy"], [row["kind"] for row in result["unverified"]])
        self.assertEqual([NOTES["background"]], [row["note"] for row in result["reused"]])

    def test_conflicting_batch_cannot_overwrite_or_save_new_notes(self):
        keys = self.record_both()
        self.files[GUIDE] = "f" * 40
        self.snapshot(2)
        key = self.call(*POLICY)["check"][0]["key"]
        with self.assertRaises(ValueError):
            self.call(*POLICY, *BACKGROUND, "--record", key, "New.",
                      "--record", keys["background"], "Conflicting.")
        self.assertEqual(key, self.call(*POLICY)["check"][0]["key"])
        self.assertEqual(NOTES["background"], self.call(*BACKGROUND)["reused"][0]["note"])

    def test_only_file_mode_changes_and_shared_tree_is_read_once_per_check(self):
        root = f"repos/{REPO}/git/trees/"
        subtree = "d" * 40
        self.responses[root + f"{1:040x}"]["tree"].append(
            dict(path="scripts", type="tree", mode="040000", sha=subtree))
        script = dict(path="build.sh", type="blob", mode="100755", sha="e" * 40)
        self.responses[root + subtree] = dict(sha=subtree, tree=[script], truncated=False)
        sources = (*POLICY, "--background", "build:linux", "scripts/build.sh")
        rows = self.call(*sources)["check"]
        self.assertEqual(4, self.api.call_count)  # repository, revision, root and scripts
        self.call(*sources, "--record", rows[0]["key"], NOTES["policy"],
                  "--record", rows[1]["key"], "Run ./scripts/build.sh directly.")
        self.snapshot(2)
        self.responses[root + f"{2:040x}"]["tree"].append(
            dict(path="scripts", type="tree", mode="040000", sha="c" * 40))
        self.responses[root + "c" * 40] = dict(sha="c" * 40, truncated=False,
                                                tree=[dict(script, mode="100644")])
        result = self.call(*sources)
        self.assertEqual(["policy"], [row["kind"] for row in result["reused"]])
        self.assertEqual(["background"], [row["kind"] for row in result["check"]])

    def test_same_content_on_new_default_branch_needs_confirmation(self):
        self.record_both()
        root = f"repos/{REPO}"
        self.responses[root]["default_branch"] = "stable/v1"
        self.responses[root + "/commits?sha=stable%2Fv1&per_page=1"] = self.responses[
            root + "/commits?sha=main&per_page=1"]
        result = self.call(*POLICY)
        self.assertEqual([], result["reused"])
        self.assertEqual(1, len(result["check"]))
