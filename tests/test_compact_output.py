"""Compact decisions and offline retrieval from synthetic workspaces."""

from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from github_pr import PullRequest
from pr_workflow import main, parser, run
from review_cases import initialize
from review_session import digest, load_registry

PR = "https://github.com/example/project/pull/4"
POLICY = dict(review="allowed", comment="allowed", compatibility="compatible",
              source="CONTRIBUTING.md", basis="External reviews welcome.")


class CompactOutputTests(unittest.TestCase):
    def setUp(self):
        self.ws = initialize(Path(self.enterContext(TemporaryDirectory())))
        self.cli = parser()
        self.enterContext(patch("subprocess.Popen", side_effect=AssertionError("Unexpected process")))
        self.waiting = [dict(url=PR[:-1] + str(i), state="waiting", task="Review patch") for i in (1, 2, 3)]

    def call(self, *flags):
        return run(self.cli.parse_args(["--workspace", str(self.ws.root), *flags]))

    def compare(self, *flags):
        full = self.call(*flags)
        brief = self.call(*flags, "--compact")
        self.assertNotIn("result_id", full)
        self.assertTrue(brief["result_id"])
        self.assertFalse({"commitments", "project_contacts", "archived_contacts", "description"} & brief.keys())
        for key in ("decision", "task", "candidate", "pr", "valid", "warnings", "reasons", "waiting_prs",
                    "candidate_contact", "prior_review", "title", "author", "base", "head"):
            if key in full:
                self.assertEqual(full[key], brief[key], key)
        return full, brief

    def test_plan_preserves_follow_up_and_reads_original_queues_after_input_changes(self):
        entries = self.waiting + [dict(url=PR, state="requested", task="Repeat benchmark")]
        path = self.ws.create_json("commitments.json", entries)
        ledger = load_registry(self.ws)
        ledger["cases"].append(dict(pr_url=PR, review=dict(kind="legacy_unknown"),
                                    legacy_projection=dict(tracking_state="archived")))
        self.ws.registry.write_text(json.dumps(ledger), encoding="utf-8")
        before = self.ws.registry.read_bytes()
        full, brief = self.compare("plan", "--candidate", PR, "--direct")
        self.assertEqual("follow_up", brief["decision"])
        self.assertEqual("Repeat benchmark", brief["task"]["task"])
        self.assertEqual("archived", brief["prior_review"]["tracking"])
        self.assertTrue(brief["warnings"])
        self.assertEqual(dict(owed=0, requested=1, waiting=3, recent=0), brief["commitment_counts"])
        self.assertEqual(entries, self.ws.read_json("commitments.json"))
        path.write_text("[]", encoding="utf-8")
        saved = brief["result_id"]
        self.assertEqual(dict(saved=saved, result=full), self.call("plan", "--read", saved))
        items = dict(full["commitments"], project_contacts=full["project_contacts"])
        flags = [arg for key in items for arg in ("--item", key)]
        self.assertEqual(dict(saved=saved, items=items), self.call("plan", "--read", saved, *flags))
        with self.assertRaises(ValueError):
            self.call("plan", "--read", saved, "--item", "unknown")
        self.assertEqual(before, self.ws.registry.read_bytes())

    def test_inventory_and_errors_keep_their_original_meaning(self):
        self.ws.create_json("commitments.json", self.waiting)
        full, brief = self.compare("plan")
        self.assertEqual(3, brief["commitment_counts"]["waiting"])
        self.assertNotIn("decision", brief)
        identity = brief["result_id"]
        self.assertEqual(full, self.call("plan", "--read", identity)["result"])
        for flags in (("--item", "waiting"), ("--read", identity, "--candidate", PR),
                      ("--read", "../settings"), ("--read", identity, "--direct")):
            with self.assertRaises(ValueError):
                self.call("plan", *flags)
        path = self.ws.path(f"review-materials/plan/{identity}.json")
        path.write_text("{}", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.call("plan", "--read", identity)

    def test_plan_retains_long_supporting_material_only_in_the_saved_result(self):
        self.ws.create_json("commitments.json", [])
        self.ws.create_json("policy.json", dict(pr=PR, policy=POLICY))
        text = "Verified benefit " * 500
        full, brief = self.compare("plan", "--candidate", PR, "--policy", "policy.json",
                                   "--capacity", "available", "--project", "clear", "--impact", "material",
                                   "--cost", "change", "--benefit", text, "--simplest", text, "--extra", text)
        self.assertEqual("consider", brief["decision"])
        self.assertNotIn(text, json.dumps(brief))
        self.assertEqual(full["extra"], self.call("plan", "--read", brief["result_id"],
                                                  "--item", "extra")["items"]["extra"])

    def test_failed_screen_still_exits_unsuccessfully(self):
        with patch.object(PullRequest, "metadata", return_value={"state": "closed"}):
            with redirect_stdout(StringIO()) as output:
                code = main(["--workspace", str(self.ws.root), "screen", PR, "--compact"])
        result = json.loads(output.getvalue())
        self.assertEqual(1, code)
        self.assertFalse(result["valid"])
        self.assertTrue(result["warnings"])
        self.assertTrue(result["reasons"])

    def test_identical_snapshots_require_independent_pr_reads(self):
        other = PR + "2"
        snapshot = dict(base="1" * 40, head="2" * 40, title="Same", discussion={}, related={})
        with patch.object(PullRequest, "snapshot", return_value=snapshot):
            saved = self.call("discussion", PR)
            identity = saved["discussion_digest"]
            with self.assertRaises(ValueError):
                self.call("discussion", other, "--read", identity)
            self.assertEqual(identity, self.call("discussion", other, "--compact")["discussion_digest"])
        for url in (PR, other):
            self.assertEqual(saved, self.call("discussion", url, "--read", identity)["result"])
        self.ws.path(f".review-state/discussions/{identity}.json").write_text("{", encoding="utf-8")
        self.assertEqual(saved, self.call("discussion", other, "--read", identity)["result"])
        with self.assertRaises(ValueError):
            self.call("discussion", PR, "--read", identity)

    def test_discussion_diff_indexes_changes_to_the_entire_snapshot(self):
        related = PR + "5"
        text = "First line " * 100
        original = dict(base="1" * 40, head="2" * 40, title="Example", description=text,
                        state="open", draft=False, author_association="MEMBER", discussion={
                            "comment:1": dict(body=text, author="one"),
                            "inline:2": dict(body="See here", path="lib.py"),
                            "review:3": dict(body=None, state="APPROVED")},
                        related={related: dict(title="Related", description=text, head="3" * 40)})
        current = deepcopy(original)
        with patch.object(PullRequest, "snapshot", side_effect=lambda: deepcopy(current)) as fetch:
            full = self.call("discussion", PR)
            first = self.call("discussion", PR, "--compact")
            old = first["discussion_digest"]
            self.assertEqual(digest(original), old)
            self.assertEqual(dict(discussion_digest=old, snapshot=original), full)
            self.assertNotIn(text, json.dumps(first))
            self.assertEqual(original["discussion"].keys(), first["discussion"]["index"].keys())
            self.assertEqual("lib.py", first["discussion"]["index"]["inline:2"]["path"])
            current["head"] = "4" * 40
            current["description"] += "Updated"
            current["discussion"]["comment:1"]["body"] += "Now fixed."
            current["discussion"].pop("inline:2")
            current["discussion"]["inline:4"] = dict(body="New", path="test.py")
            current["related"][related]["description"] += "Fixed here."
            delta = self.call("discussion", PR, "--compact", "--since", old)
            new = delta["discussion_digest"]
            self.assertEqual(digest(current), new)
            self.assertEqual(["description", "head"], delta["changed_fields"])
            self.assertEqual(["inline:2"], delta["discussion"]["removed"])
            self.assertEqual({"comment:1": "changed", "inline:4": "added"},
                             {k: v["change"] for k, v in delta["discussion"]["index"].items()})
            self.assertEqual("changed", delta["related"]["index"][related]["change"])
            unchanged = self.call("discussion", PR, "--compact", "--since", new)
            self.assertEqual({}, unchanged["discussion"]["index"])
            self.assertEqual(3, unchanged["discussion"]["total"])
            self.assertEqual({}, unchanged["related"]["index"])
            self.assertEqual([], unchanged["changed_fields"])
            fetch.reset_mock()
            self.assertEqual(full, self.call("discussion", PR, "--read", old)["result"])
            items = self.call("discussion", PR, "--read", new, "--item", "comment:1",
                              "--item", related, "--item", "description")["items"]
            self.assertEqual(current["discussion"]["comment:1"], items["comment:1"])
            self.assertEqual(current["related"][related], items[related])
            self.assertEqual(current["description"], items["description"])
            with self.assertRaises(ValueError):
                self.call("discussion", PR, "--read", new, "--item", "inline:2")
            with self.assertRaises(ValueError):
                self.call("discussion", PR, "--read", old, "--since", new)
            with self.assertRaises(ValueError):
                self.call("discussion", related, "--compact", "--since", old)
            self.ws.path(f".review-state/discussions/{old}.json").write_text(
                json.dumps(dict(pr=PR, snapshot=current)), encoding="utf-8")
            for flags in (("--read", old), ("--compact", "--since", old)):
                with self.assertRaises(ValueError):
                    self.call("discussion", PR, *flags)
            fetch.assert_not_called()

    def test_screen_keeps_warnings_and_rejections_and_reads_only_the_saved_pr(self):
        before = self.ws.registry.read_bytes()
        self.ws.create_json("commitments.json", self.waiting)
        self.ws.create_json("policy.json", dict(pr=PR, policy=POLICY))
        meta = dict(state="open", draft=False, author_association="MEMBER", user=dict(login="author"),
                    title="Count records", body="Large description " * 500,
                    base=dict(sha="1" * 40), head=dict(sha="2" * 40))
        with patch.object(PullRequest, "metadata", return_value=meta):
            full, brief = self.compare("screen", PR, "--direct", "--policy", "policy.json")
            self.assertTrue(brief["valid"])
            self.assertTrue(brief["warnings"])
            meta["draft"] = True
            _, rejected = self.compare("screen", PR, "--direct", "--policy", "policy.json")
            self.assertFalse(rejected["valid"])
            self.assertTrue(rejected["reasons"])
        saved = brief["result_id"]
        with patch.object(PullRequest, "metadata", side_effect=AssertionError("Unexpected GitHub read")):
            self.assertEqual(dict(saved=saved, result=full), self.call("screen", PR, "--read", saved))
            items = dict(description=meta["body"], head=meta["head"]["sha"])
            self.assertEqual(dict(saved=saved, items=items),
                             self.call("screen", PR, "--read", saved, "--item", "description", "--item", "head"))
            with self.assertRaises(ValueError):
                self.call("screen", PR + "1", "--read", saved)
            with self.assertRaises(ValueError):
                self.call("screen", PR, "--read", saved, "--item", "waiting")
        self.assertEqual(before, self.ws.registry.read_bytes())
