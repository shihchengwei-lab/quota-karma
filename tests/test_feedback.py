"""Offline first reports and pre-draft decisions using synthetic observations."""

from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from feedback import assess_comment
from pr_workflow import parser, run
from review_cases import initialize


def observation():
    return dict(
        kind="pr", pr_url="https://github.com/example/table/pull/7",
        base_commit="a" * 40, head_commit="b" * 40, security="non_security",
        policy=dict(review="allowed", comment="allowed", source="guide", basis="Public discussion allowed"),
        trigger="Filter a saved table by the year 2000", usage_evidence="The default writer emits years.",
        expectation_basis="The reader must round-trip a saved row.", impact="Filtering hides a matching row.",
        attribution="introduced", attribution_basis="The same file matched on base.",
        discussion_digest="c" * 64, discussion_check="The current tests cover full dates only.",
        why_comment="The author can test formatted years without changing full dates.",
        comment_value=dict(use="supported", contract="violated", benefit="decision",
                           countercheck="An unfiltered read still returns the row."),
        evidence=dict(kind="tested", basis="Both runs used the same table."),
        verification=dict(expected=[1], result=[]),
        brief=dict(reader="author", purpose="evidence", decision="How to distinguish years from dates?",
                   next_action="Use this table to check both branches."),
    )


class FeedbackTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.ws = initialize(Path(scratch.name).resolve() / "private")
        self.cli = parser()
        self.n = 0

    def call(self, action, report):
        self.n += 1
        name = f"review-materials/input-{self.n}.json"
        self.ws.create_json(name, report)
        return run(self.cli.parse_args(["--workspace", str(self.ws.root), action, "--report", name]))

    def test_value_before_wording(self):
        report = observation()
        for attr, value, decision in [
            ("introduced", {}, "pr_comment"),
            ("promised_fix", {"benefit": "saved_work"}, "pr_comment"),
            ("pre_existing", {}, "assess_issue"),
            ("pre_existing", {"benefit": "covered"}, "keep_private"),
            ("unknown", {}, "clarify"),
            ("introduced", {"use": "artificial"}, "keep_private"),
            ("introduced", {"use": "unknown"}, "clarify"),
            ("introduced", {"benefit": "low"}, "keep_private"),
            ("introduced", {"contract": "unknown"}, "clarify"),
            ("introduced", {"countercheck": "  "}, "clarify"),
        ]:
            with self.subTest(attr=attr, value=value):
                data = dict(report, attribution=attr, comment_value={**report["comment_value"], **value})
                self.assertEqual(decision, self.call("assess-comment", data)["decision"])
                if decision != "pr_comment":
                    with self.assertRaisesRegex(ValueError, "No PR draft"):
                        self.call("brief", data)
        del report["why_comment"]
        self.assertEqual("clarify", assess_comment(report)["decision"])
        report["comment_value"]["contract"] = "as_designed"
        self.assertEqual("keep_private", assess_comment(report)["decision"])

    def test_permission_does_not_decide_usefulness(self):
        report = observation()
        blocked = dict(report["policy"], comment="blocked")
        for benefit, merit in (("decision", "pr_comment"), ("low", "keep_private"), ("unknown", "clarify")):
            data = dict(report, comment_value=dict(report["comment_value"], benefit=benefit))
            allowed = self.call("assess-comment", data)
            denied = self.call("assess-comment", dict(data, policy=blocked))
            self.assertEqual(merit, allowed["decision"])
            self.assertEqual((merit, allowed["reason"]), (denied["value_decision"], denied["value_reason"]))
            self.assertEqual("keep_private", denied["decision"])
            with self.assertRaisesRegex(ValueError, "policy"):
                self.call("brief", dict(data, policy=blocked))

    def test_missing_discussion_or_unsubstantiated_preview_cannot_advance(self):
        report = observation()
        for field in ("discussion_digest", "discussion_check", "usage_evidence", "impact", "attribution_basis"):
            data = dict(report, **{field: ""})
            with self.subTest(field=field):
                result = self.call("assess-comment", data)
                self.assertEqual("clarify", result["decision"])
                self.assertIn(field, result["reason"])
                with self.assertRaisesRegex(ValueError, "No PR draft"):
                    self.call("brief", data)
        self.call("assess-comment", report)
        for evidence in (None, {"kind": "intended"}, {"kind": "tested", "basis": " "}):
            with self.subTest(evidence=evidence), self.assertRaises(ValueError):
                self.call("brief", dict(report, evidence=evidence))

    def test_restricted_observation_stays_out_of_feedback_files(self):
        report = dict(observation(), security="unknown")
        result = self.call("assess-comment", report)
        self.assertEqual("keep_private", result["decision"])
        self.assertNotIn("trigger", result)
        self.assertFalse(self.ws.path(".review-state/feedback").exists())

    def test_preview_follows_evidence_then_brief(self):
        report = observation()
        original = self.ws.registry.read_bytes()
        with self.assertRaisesRegex(ValueError, "assess-comment"):
            self.call("brief", report)
        for field in (dict(body="Written first"), dict(draft="Written first"), dict(comment={"draft": "text"})):
            for command in ("assess-comment", "brief"):
                with self.assertRaisesRegex(ValueError, "before writing"):
                    self.call(command, dict(report, **field))
        self.call("assess-comment", report)
        with self.assertRaisesRegex(ValueError, "Run brief"):
            self.call("draft", dict(report, body="Effect"))
        plan = self.call("brief", report)
        self.assertFalse(plan["approved"])
        for field, new in (("head_commit", "d"*40), ("pr_url", report["pr_url"] + "1"),
                           ("discussion_digest", "e"*64), ("why_comment", "Another reason"),
                           ("evidence", dict(report["evidence"], kind="static")),
                           ("evidence", dict(report["evidence"], basis="Different runs.")),
                           ("verification", dict(expected=[True], result=[])),
                           ("brief", dict(report["brief"], reader="maintainers"))):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.call("draft", {**report, field: new, "body": "Effect"})
        for body in ("Effect", "Effect with clearer conditions"):
            preview = self.call("draft", dict(report, body=body))
            self.assertEqual(body + "\n\n*AI-assisted review and testing.*", preview["draft"])
            self.assertFalse(preview["approved"])
        self.assertEqual(original, self.ws.registry.read_bytes())
        path = self.ws.path(".review-state/feedback/brief/" + plan["brief_id"] + ".json")
        path.write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Run brief"):
            self.call("draft", dict(report, body="Effect"))

    def test_project_choice_belongs_to_maintainers_and_offer_requires_no_assignment(self):
        report = observation()
        issue = dict(kind="issue", issue="https://github.com/example/table/issues/3",
                     head_commit=report["head_commit"], policy=report["policy"], evidence=report["evidence"])
        choice = dict(reader="maintainers", purpose="project_decision", decision="Keep the current file format?",
                      tradeoff="The dependency changes the default format.", next_action="Pin the writer if needed.")
        for key in ("reader", "purpose", "decision", "tradeoff", "next_action"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.call("brief", dict(issue, brief={**choice, key: " "}))
        with self.assertRaisesRegex(ValueError, "maintainers"):
            self.call("brief", dict(issue, brief=dict(choice, reader="reporter")))
        with self.assertRaisesRegex(ValueError, "tested"):
            self.call("brief", dict(issue, brief=choice, evidence=dict(kind="static", basis="Not run.")))
        for plan in (choice, dict(reader="maintainers", purpose="offer", decision="Is this work still useful?",
                                  next_action="I can add a regression test.")):
            msg = dict(issue, brief=plan)
            self.assertEqual(plan, self.call("brief", msg)["brief"])
            self.assertFalse(self.call("draft", dict(msg, body="Results"))["approved"])
            with self.assertRaisesRegex(ValueError, "Run brief"):
                self.call("draft", dict(msg, issue=issue["issue"] + "5", body="Results"))

    def test_issue_preparation_cannot_skip_the_brief(self):
        for action, destination in (("issue-prepare", dict(repository="example/table")),
                                    ("issue-comment-prepare", dict(issue="https://github.com/example/table/issues/3"))):
            report = observation()
            report.update(kind="issue", body="Observations", **destination)
            with self.subTest(action=action), patch("issue_publication.api") as api, \
                    patch("issue_publication.verify") as verify:
                with self.assertRaisesRegex(ValueError, "Run brief"):
                    self.call(action, report)
                api.assert_not_called()
                verify.assert_not_called()
