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
BRIEF = dict(reader="maintainers", purpose="evidence", decision="Which paths should reject these rows?",
             next_action="Use the failing example in the reader tests.")


class DisclosureTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.ws = initialize(Path(folder.name).resolve() / "private")
        self.parser = parser()

    def call(self, action, *args):
        return run(self.parser.parse_args(["--workspace", str(self.ws.root), action, *args]))

    def plan(self, report):
        report.setdefault("kind", "issue")
        report.setdefault("brief", BRIEF.copy())
        report.setdefault("evidence", dict(kind="tested", basis="One value is returned."))
        data = {k: v for k, v in report.items() if k not in ("body", "draft")}
        name = "plan-" + str(len(list(self.ws.root.glob("plan-*.json")))) + ".json"
        self.ws.create_json(name, data)
        if report["kind"] == "pr":
            self.call("assess-comment", "--report", name)
        return self.call("brief", "--report", name)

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
        self.plan(report)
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

    @patch("issue_publication.github_login", return_value="me")
    @patch("issue_publication.api")
    @patch("subprocess.run")
    def test_existing_issue_reply_checks_and_readback(self, post, api, login):
        url = "https://github.com/example/lib/issues/12"
        issue = dict(html_url=url, title="Sample", body="description", user=dict(login="writer"),
                     node_id="I", state="open", locked=False, comments=0, assignees=[], updated_at="a")
        draft = "Observations\n\n" + ISSUE
        report = dict(kind="issue", issue=url, head_commit="c"*40, security="non_security",
                      policy=dict(POLICY, compatibility="compatible"), duplicate_check="checked",
                      evidence=dict(kind="tested", basis="test", files=["review-materials/probe.json"]),
                      draft=draft, body="Observations")
        self.ws.create_json("review-materials/probe.json", {"value": 1})
        self.ws.strategy.write_text('\x60\x60\x60cooldown\n{"hours":72,"limit":2,"days":10,'
                                    '"ledger":"events.json"}\n\x60\x60\x60\n', encoding="utf8")
        self.ws.create_json("events.json", [])
        link = url+"#issuecomment-123"
        payload = dict(html_url=link, body=draft, user=dict(login="me"), created_at="2026-01-01T00:00:00Z")
        endpoints = {"commits/HEAD":dict(sha="c"*40), "issues/12":issue,
                     "issues/12/comments?per_page=100":[], "issues/12/timeline?per_page=100":[],
                     "issues/comments/123":payload}
        api.side_effect = lambda path, **kwargs: endpoints[path.removeprefix("repos/example/lib/")]
        def prepare(data):
            self.plan(data)
            name = "r"+str(len(list(self.ws.root.glob("r*.json"))))+".json"
            self.ws.create_json(name, data)
            preview = self.call("issue-comment-prepare", "--report", name)
            self.assertEqual((url, data["draft"], False),
                             (preview["destination"], preview["draft"], preview["approved"]))
            return ["--report", name, "--prepared", preview["prepared_id"], "--user-event"]
        for invalid in (dict(report, draft="Observations"), dict(report, issue=url.replace("issues", "pull"))):
            with self.assertRaises(ValueError):
                prepare(invalid)
        flags = prepare(report)
        def send(event="approved"):
            return self.call("issue-comment-publish", *flags, event)
        with self.assertRaises(ValueError):
            send(" ")
        for change in [dict(assignees=[{"login":"other"}]), dict(state="closed"), dict(pull_request={}),
                       dict(comments=1), dict(updated_at="b"), dict(locked=True)]:
            with patch.dict(issue, change), self.assertRaises(ValueError):
                send()
        with patch.dict(endpoints, {"issues/12/timeline?per_page=100":[dict(event="connected")]}), self.assertRaises(ValueError):
            send()
        with patch.dict(endpoints["commits/HEAD"], sha="d"*40), self.assertRaises(ValueError):
            send()
        with patch("issue_publication.github_login", return_value="someone"), self.assertRaises(ValueError):
            send()
        evidence = self.ws.material("review-materials/probe.json")
        original = evidence.read_bytes()
        evidence.write_text("{}", encoding="utf8")
        with self.assertRaises(ValueError):
            send()
        evidence.write_bytes(original)
        ledger = self.ws.path("events.json")
        ledger.write_text(json.dumps([dict(login="writer", kind="pending", at="2026-01-01T00:00:00Z",
                                          source=url, target="https://github.com/other/lib/pull/1")]))
        with self.assertRaisesRegex(ValueError, "Reconcile"):
            send()
        ledger.write_text("[]")
        post.assert_not_called()
        post.return_value = subprocess.CompletedProcess([], 0, b'{"id":123}')
        self.assertEqual(send(), {"posted":link})
        self.assertEqual(post.call_args.args[0][-3:], ["repos/example/lib/issues/12/comments", "--input", "-"])
        self.assertEqual(json.loads(post.call_args.kwargs["input"]), {"body":draft})
        self.assertEqual(self.ws.read_json("events.json")[0]["source"], link)
        with self.assertRaisesRegex(ValueError, "already delivered"):
            send()
        post.assert_called_once()

        report.update(body="Second", draft="Second\n\n"+ISSUE)
        draft = report["draft"]
        flags = prepare(report)
        with self.assertRaisesRegex(ValueError, "Do not resend"):
            send()
        with self.assertRaisesRegex(ValueError, "Uncertain delivery"):
            send()
        self.assertEqual(post.call_count, 2)

        # A later GET can resolve a lost response even after assignment or closure.
        recovery = ("issue-comment-reconcile", "--prepared", flags[3])
        with self.assertRaisesRegex(ValueError, "uncertain"):
            self.call(*recovery)
        from review_session import digest
        pending, = [path for path in self.ws.path(".review-state/issue-comments").glob("*.attempt.json")
                    if not path.with_name(path.name.replace(".attempt.", ".receipt.")).exists()]
        current = self.ws.read_json(pending)
        old = dict(issue=url, prepared=current["artifact_id"], author=current["author"],
                   body_digest=digest(draft), approval=current["approval"])
        pending.write_text(json.dumps(old), encoding="utf8")
        self.assertEqual(self.call("pending-deliveries")["pending"][0]["prepared"], flags[3])
        link2 = url+"#issuecomment-124"
        replies = endpoints["issues/12/comments?per_page=100"]
        replies.extend([payload, dict(payload, html_url=link2, body=draft.replace("\n", "\r\n"))])
        issue.update(state="closed", comments=2)
        self.assertEqual({"posted":link2}, self.call(*recovery))
        self.assertEqual([], self.call("pending-deliveries")["pending"])
        self.assertEqual(post.call_count, 2)
        issue.update(state="open")
        report.update(body="Third", draft="Third\n\n"+ISSUE)
        draft = report["draft"]
        for reply in replies:
            reply["updated_at"] = "b"
        flags = prepare(report)
        link3 = url+"#issuecomment-125"
        endpoints["issues/comments/125"] = dict(payload, html_url=link3, body=draft)
        post.return_value = subprocess.CompletedProcess([], 0, b'{"id":125}')
        self.assertEqual({"posted":link3}, send("approved third"))
        self.assertEqual(post.call_count, 3)
        report.update(body="Fourth", draft="Fourth\n\n"+ISSUE)
        flags = prepare(report)
        post.side_effect = subprocess.TimeoutExpired("fake", 1)
        with self.assertRaisesRegex(ValueError, "Do not resend"):
            send("fourth")
        recovery = ("issue-comment-reconcile", "--prepared", flags[3])
        replies.append(dict(payload, html_url=url+"#issuecomment-126", body=report["draft"]))
        with patch.object(type(self.ws), "create_json", side_effect=OSError("receipt interrupted")):
            with self.assertRaises(OSError):
                self.call(*recovery)
        self.assertEqual({"posted":url+"#issuecomment-126"}, self.call(*recovery))
        self.assertEqual(4, post.call_count)
        self.assertEqual(len(self.ws.read_json("events.json")), 1)

    @patch("issue_publication.github_login", return_value="reviewer")
    @patch("issue_publication.verify", return_value={"verified": True})
    @patch("issue_publication.api")
    @patch("subprocess.run", side_effect=subprocess.TimeoutExpired("fake", 1))
    def test_issue_timeout_reconcile_requires_one_exact_issue(self, post, api, replay, login):
        report = dict(repository="example/lib", title="Incorrect value", body="Evidence", policy=POLICY,
                      head_commit="a"*40, duplicate_check="no match", security="non_security", recipient="writer")
        self.plan(report)
        self.ws.strategy.write_text('```cooldown\n{"hours":72,"limit":2,"days":10,'
                                    '"ledger":"events.json"}\n```\n', encoding="utf8")
        self.ws.create_json("events.json", [])
        preview = issue_publication.prepare(self.ws, report)
        key = preview["prepared_id"]
        api.return_value = {"sha":report["head_commit"]}
        with self.assertRaisesRegex(ValueError, "Do not resend"):
            issue_publication.publish(self.ws, report, key, "approved")
        self.assertEqual("pending", self.ws.read_json("events.json")[0]["kind"])
        link = "https://github.com/example/lib/issues/33"
        match = dict(html_url=link, user=dict(login="Reviewer"), body=preview["draft"], title=report["title"])
        args = ("issue-reconcile", "--prepared", key)
        self.assertEqual(self.call("pending-deliveries")["pending"][0]["prepared"], key)
        api.return_value = [dict(match, pull_request={}), dict(match, user=dict(login="other"))]
        with self.assertRaisesRegex(ValueError, "uncertain"):
            self.call(*args)
        api.assert_called_with("repos/example/lib/issues?per_page=100&state=all&creator=reviewer", pages=True)
        api.return_value = [match, dict(match, html_url=link+"1")]
        with self.assertRaisesRegex(ValueError, "uncertain"):
            self.call(*args)
        api.return_value = [match]
        with self.assertRaisesRegex(ValueError, "conflicts"):
            self.call(*args, "--not-sent", "contrary", "--user-event", "no")
        # The earlier new-issue format had no body digest or timestamp.
        from review_session import digest
        legacy = digest(["example/lib", report["title"], preview["draft"]])
        folder = self.ws.path(".review-state/issues")
        attempt, = folder.glob("*.attempt.json")
        attempt = attempt.rename(folder / f"{legacy}.attempt.json")
        attempt.write_text(json.dumps(dict(prepared=key, author="reviewer", approval="approved")), encoding="utf8")
        self.assertEqual(self.call(*args), {"posted":link})
        self.assertEqual(self.ws.read_json("events.json")[0]["source"], link)
        api.return_value = {"sha":report["head_commit"]}
        with self.assertRaises(FileExistsError):
            issue_publication.publish(self.ws, report, key, "more")
        post.assert_called_once()

    @patch("issue_publication.github_login", return_value="reviewer")
    @patch("issue_publication.verify", return_value={"verified": True})
    @patch("issue_publication.api")
    @patch("subprocess.run")
    def test_unsent_issue_needs_proof_and_fresh_approval(self, post, api, replay, login):
        self.ws.strategy.write_text('```cooldown\n{"hours":72,"limit":2,"days":10,'
                                    '"ledger":"events.json"}\n```\n', encoding="utf8")
        self.ws.create_json("events.json", [])
        report = dict(repository="example/lib", title="Example", body="Details", policy=POLICY,
                      head_commit="a"*40, duplicate_check="checked", security="non_security", recipient="writer")
        self.plan(report)
        preview = issue_publication.prepare(self.ws, report)
        key = preview["prepared_id"]
        def send(event):
            return issue_publication.publish(self.ws, report, key, event)
        post.side_effect = subprocess.TimeoutExpired("fake", 1)
        api.return_value = {"sha":report["head_commit"]}
        with self.assertRaisesRegex(ValueError, "Do not resend"):
            send("first")
        args = ("issue-reconcile", "--prepared", key)
        api.return_value = []
        with self.assertRaises(ValueError):
            self.call(*args, "--not-sent", "failure before transmission")
        self.assertEqual("pending", self.ws.read_json("events.json")[0]["kind"])
        self.assertEqual({"not_sent":True}, self.call(*args, "--not-sent", "confirmed rejection",
                                                      "--user-event", "confirmed not sent"))
        self.assertEqual([], self.ws.read_json("events.json"))
        post.assert_called_once()
        api.return_value = {"sha":report["head_commit"]}
        with self.assertRaisesRegex(ValueError, "fresh approval"):
            send("first")
        post.side_effect = None
        post.return_value = subprocess.CompletedProcess([], 0, b'{"number":31}')
        link = "https://github.com/example/lib/issues/31"
        api.side_effect = [api.return_value, dict(html_url=link, title="Example", user=dict(login="reviewer"),
                                                 body=preview["draft"])]
        self.assertEqual({"posted":link}, send("second"))
        self.assertEqual(2, post.call_count)

    def test_preview_is_idempotent_for_each_record_type(self):
        for kind, evidence, expected in (("pr", "tested", LINE), ("pr", "static", "*AI-assisted review.*"),
                                         ("issue", "tested", ISSUE)):
            name = kind + evidence + ".json"
            report = dict(kind=kind, evidence=dict(kind=evidence, basis="offline record"),
                          policy=POLICY, body="Example.\r\n", head_commit="b"*40)
            if kind == "pr":
                report.update(pr_url="https://github.com/example/lib/pull/1", base_commit="a"*40,
                              trigger="Read twice", usage_evidence="Default reader", impact="Missing row",
                              security="non_security", expectation_basis="Reader contract", attribution="introduced",
                              attribution_basis="Worked on base", why_comment="Use the case to restore the row",
                              discussion_digest="c"*64, discussion_check="No overlap",
                              comment_value=dict(use="supported", contract="violated",
                              benefit="decision", countercheck="The unfiltered control preserves the row."))
            else:
                report.update(repository="example/lib")
            self.plan(report)
            self.ws.create_json(name, report)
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
        self.plan(report)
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
        self.plan(report)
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
        self.plan(report)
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
