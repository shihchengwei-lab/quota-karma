"""No live GitHub, Docker or model calls."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import disclosure
import issue_publication
from pr_workflow import parser, run
import publication
from review_cases import initialize

POLICY = dict(review="allowed", comment="silent", source="guide", basis="checked")
LINE = "*AI-assisted review and testing.*"
ISSUE = "*AI-assisted analysis and testing.*"


class DisclosureTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.ws = initialize(Path(folder.name).resolve() / "private")
        self.parser = parser()

    def call(self, action, *args):
        return run(self.parser.parse_args(["--workspace", str(self.ws.root), action, *args]))

    @patch("issue_publication.github_login", return_value="reviewer")
    @patch("issue_publication.verify")
    @patch("issue_publication.api")
    @patch("subprocess.run")
    def test_issue_replay_with_elapsed_time_and_annotations(self, post, api, replay, login):
        from hashlib import sha256

        def run(time, actual=1):
            text = f"JUnit version 4.13.2\n.\nTime: {time}\n\nOK (1 test)\n"
            return dict(verified=True, actual=actual, stdout=text, stdout_sha256=sha256(text.encode()).hexdigest())

        self.ws.strategy.write_text('\x60\x60\x60cooldown\n{"hours":72,"limit":2,"days":10,'
                                    '"ledger":"events.json"}\n\x60\x60\x60\n', encoding="utf8")
        self.ws.create_json("events.json", [])
        report = dict(repository="example/lib", title="Incorrect value", policy=POLICY,
                      body="Example\n\x60\x60\x60java\n@Rule\n@Test\n\x60\x60\x60\nSee @Writer",
                      head_commit="a"*40, duplicate_check="checked", security="non_security")
        replay.side_effect = [run("0.1"), run("0.2", True), run("0.3")]
        preview = issue_publication.prepare(self.ws, report)
        key = preview["prepared_id"]
        with self.assertRaisesRegex(ValueError, "Replay changed"):
            issue_publication.publish(self.ws, report, key, "approved")
        api.assert_not_called()
        post.assert_not_called()
        api.side_effect = [{"sha": report["head_commit"]},
                           dict(html_url="https://github.com/example/lib/issues/33", title=report["title"],
                                user=dict(login="reviewer"), body=preview["draft"])]
        post.return_value = subprocess.CompletedProcess([], 0, b'{"number":33}')
        issue_publication.publish(self.ws, report, key, "approved")
        self.assertEqual(["writer"], [r["login"] for r in self.ws.read_json("events.json")])
        self.assertIn("Time: 0.1", self.ws.read_json(f".review-state/issues/{key}.json")["replay"]["stdout"])
        post.assert_called_once()

    def test_preview_is_idempotent_for_each_record_type(self):
        for kind, evidence, expected in (("pr", "tested", LINE), ("pr", "static", "*AI-assisted review.*"),
                                         ("issue", "tested", ISSUE)):
            name = kind + evidence + ".json"
            self.ws.create_json(name, dict(kind=kind, evidence=dict(kind=evidence, basis="offline record"),
                                           policy=POLICY, body="Example.\r\n"))
            preview = self.call("draft", "--report", name)
            self.assertFalse(preview["approved"])
            self.assertEqual("Example.\n\n" + expected, preview["draft"])
            self.assertEqual(preview["draft"], disclosure.render(preview["draft"], kind, evidence == "tested", POLICY))
        with self.assertRaises(ValueError):
            disclosure.render("Example", "issue", False, POLICY)

    def test_policy_requires_evidence_and_plain_tool_name(self):
        rule = dict(tool="OpenAI Codex", source="project guide", requirement="identify tool")
        policy = dict(POLICY, disclosure=rule)
        expected = "Body\n\n*AI-assisted review with OpenAI Codex.*"
        self.assertEqual(expected, disclosure.render("Body", "pr", False, policy))
        draft = "Body\n\n*AI-assisted review and testing with OpenAI Codex.*"
        self.assertEqual(policy, disclosure.check_artifact(dict(policy=policy, draft=draft)))
        with self.assertRaises(ValueError):
            disclosure.check_artifact(dict(policy=policy, draft="Body\n\n" + LINE))
        with self.assertRaises(ValueError):
            disclosure.check_artifact(dict(report=dict(policy=POLICY), draft="Body"))
        for bad in (None, {}, dict(rule, source=""), dict(rule, tool="<!-- AI -->"),
                    dict(rule, tool="AI\n\nOther"), dict(rule, text="Custom")):
            with self.assertRaises(ValueError):
                disclosure.render("Body", "pr", True, dict(POLICY, disclosure=bad))

    def test_invalid_bytes_cannot_be_approved(self):
        self.assertFalse(hasattr(publication, "send_comment"))
        for raw in ("Body", "Body\n\n" + ISSUE, "Body\n\n*AI-assisted review.*",
                    "Body\n\n" + LINE + "\n\n" + LINE, "Body\n\n" + LINE + "\nMore",
                    "Body\n\n*AI assistance was used.*\n\n" + LINE,
                    "Body\n\n<!--\n\n" + LINE, "Body\n~~~js\n\n" + LINE,
                    "Body\n<details><summary>More</summary>\n\n" + LINE,
                    "<details>\n\n    </details>\n\n" + LINE,
                    LINE, "Body\n\n" + LINE + "\n"):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                disclosure.check_artifact(dict(draft=raw, policy=POLICY))

    def test_disclosure_outside_closed_examples_and_details(self):
        example = "<details>\n\n~~~md\n<!--\n" + LINE + "\n~~~\n\n</details>"
        self.assertEqual(example + "\n\n" + LINE, disclosure.render(example, "pr", True, POLICY))
        disclosure.check("Use \x60<details>\x60\n\n" + LINE, "pr", True, POLICY)

    @patch("issue_publication.github_login", return_value="reviewer")
    @patch("issue_publication.verify", return_value={"verified": True})
    @patch("issue_publication.api")
    @patch("subprocess.run")
    def test_issue_readback_mismatch_does_not_retry(self, post, api, replay, login):
        report = dict(repository="example/lib", title="Incorrect value", body="Evidence", policy=POLICY,
                      head_commit="a" * 40, duplicate_check="no match", security="non_security")
        key = issue_publication.prepare(self.ws, report)["prepared_id"]
        fetched = dict(html_url="https://github.com/example/lib/issues/33", title=report["title"],
                       user=dict(login="reviewer"), body="Evidence")
        api.side_effect = [{"sha": report["head_commit"]}, fetched]
        post.return_value = subprocess.CompletedProcess([], 0, b'{"number":33}')
        with self.assertRaisesRegex(ValueError, "Do not resend"):
            issue_publication.publish(self.ws, report, key, "approved")
        post.assert_called_once()

    @patch("issue_publication.github_login", return_value="reviewer")
    @patch("issue_publication.verify", return_value={"verified": True})
    @patch("issue_publication.api", return_value={"sha":"a"*40})
    @patch("subprocess.run")
    def test_issue_mention_respects_contact_limit(self, post, api, replay, login):
        from datetime import datetime, timezone
        self.ws.strategy.write_text('```cooldown\n{"hours":72,"limit":2,"days":10,'
                                    '"ledger":"events.json"}\n```\n', encoding="utf8")
        other = "https://github.com/org/another/pull/8"
        self.ws.create_json("events.json", [dict(login="writer", target=other, source=other,
                            at=datetime.now(timezone.utc).isoformat(), kind="initial")])
        report = dict(repository="example/lib", title="Incorrect value", body="Evidence for @WRITER",
                      policy=POLICY, head_commit="a"*40, duplicate_check="checked", security="non_security")
        key = issue_publication.prepare(self.ws, report)["prepared_id"]
        with self.assertRaisesRegex(ValueError, "cooldown"):
            issue_publication.publish(self.ws, report, key, "approved")
        post.assert_not_called()

    @patch("issue_publication.github_login", return_value="reviewer")
    @patch("issue_publication.verify", return_value={"verified": True})
    @patch("issue_publication.api")
    @patch("subprocess.run")
    def test_issue_approval_recheck_and_readback(self, post, api, replay, login):
        report = dict(repository="example/lib", title="Incorrect value", body="Evidence", policy=POLICY,
                      head_commit="a" * 40, duplicate_check="no match", security="non_security")
        self.ws.create_json("bug.json", report)
        prepared = self.call("issue-prepare", "--report", "bug.json")
        expected = "Evidence\n\n" + ISSUE
        self.assertEqual(expected, prepared["draft"])
        key = prepared["prepared_id"]
        with self.assertRaises(ValueError):
            issue_publication.publish(self.ws, dict(report, body="Different"), key, "approval")
        with self.assertRaises(ValueError):
            issue_publication.publish(self.ws, report, key, " ")
        post.assert_not_called()
        url = "https://github.com/example/lib/issues/33"
        fetched = dict(html_url=url, title=report["title"], user=dict(login="reviewer"), body=expected)
        api.side_effect = [{"sha": report["head_commit"]}, fetched, {"sha": report["head_commit"]}]
        post.return_value = subprocess.CompletedProcess([], 0, b'{"number":33}')
        flags = ("--report", "bug.json", "--prepared", key, "--user-event", "approved exact issue")
        self.assertEqual({"posted": url}, self.call("issue-publish", *flags))
        self.assertEqual(expected, json.loads(post.call_args.kwargs["input"])["body"])
        with self.assertRaises(FileExistsError):
            self.call("issue-publish", *flags)
        post.assert_called_once()
