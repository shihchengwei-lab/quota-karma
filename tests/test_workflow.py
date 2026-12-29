"""Walk the CLI using a synthetic PR. No live GitHub, model or Docker calls."""

from contextlib import ExitStack
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from github_pr import PullRequest  # noqa: E402
import pr_workflow as cli  # noqa: E402
from review_cases import check_views, initialize, statistics  # noqa: E402
from review_session import ReviewStore, digest, load_registry, validate_registry  # noqa: E402
from value_fixture import value

PR = "https://github.com/example/project/pull/4"
HEAD, BASE = "1" * 40, "2" * 40
MODEL = {"model": "test-model", "effort": "test-effort", "tier": "test-tier"}
POLICY = {"review": "allowed", "comment": "allowed", "basis": "External reviews welcome.",
          "source": "CONTRIBUTING.md", "compatibility": "compatible"}
INPUT = "review-materials/part.json"
SNIPPET = "```py\nprint(count())\n```"
BODY = f"The count is duplicated.\n{SNIPPET}\nExpected one record, got two records."
DRAFT = BODY + "\n\n*AI-assisted review and testing.*"


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.ws = initialize(Path(stack.enter_context(TemporaryDirectory())))
        self.meta = {
            "created_at": (datetime.now(timezone.utc) - timedelta(hours=12)).isoformat(),
            "state": "open", "draft": False, "author_association": "MEMBER",
            "user": {"login": "author"}, "title": "Count records",
            "body": "Do not pass this opinion to the independent reviewer.",
            "head": {"sha": HEAD}, "base": {"sha": BASE}, "changed_files": 1,
        }
        self.snapshot = {
            "base": BASE, "head": HEAD, "state": "open", "draft": False, "author_association": "MEMBER",
            "discussion": {}, "related": {}, "title": "Count records", "description": self.meta["body"],
        }
        entries = [{"filename": "count.py", "status": "modified", "additions": 1,
                    "deletions": 1, "patch": "@@ -1 +1 @@\n-old\n+new"}]
        self.post = stack.enter_context(patch("subprocess.run", side_effect=AssertionError("Unexpected process")))
        stack.enter_context(patch("subprocess.Popen", side_effect=AssertionError("Unexpected process")))
        self.settings = stack.enter_context(patch("arc9_bridge.settings", return_value=MODEL))
        stack.enter_context(patch.object(PullRequest, "metadata", return_value=self.meta))
        stack.enter_context(patch.object(PullRequest, "independent_review", return_value=None))
        stack.enter_context(patch.object(PullRequest, "_changed_file_entries", return_value=entries))
        stack.enter_context(patch.object(PullRequest, "snapshot", side_effect=lambda: deepcopy(self.snapshot)))
        stack.enter_context(patch.object(PullRequest, "discussion", return_value=self.snapshot["discussion"]))
        stack.enter_context(patch("github_pr.material_bundle",
                                  return_value={"materials": {"files": {"count.py": "new"}}}))
        stack.enter_context(patch("publication.github_login", return_value="reviewer"))
        self.replay = stack.enter_context(patch("check_review_report.verify", return_value={"verified": True}))
        self.grant = {"pr": PR, "base": BASE, "head": HEAD, "scope": "record counts",
                      "policy": POLICY, "user_event": "review consent", "arc9": MODEL, "max_calls": 1}
        self.grant["review_value"] = value(PR, BASE, HEAD)
        categories = ["success", "error", "stale_state", "alternate_key_or_variant", "ordering"]
        boundaries = {c: {"decision": "required", "basis": "Verify " + c} for c in categories}
        self.ws.create_json("plan.json", {"slices": [
            {"id": "count", "paths": ["count.py"], "boundaries": boundaries}
        ]})
        self.ws.create_json("settings-arc9.json", MODEL)
        self.ws.create_json("policy.json", dict(pr=PR, policy=POLICY))
        self.ws.create_json("settled.json", [{"id": f"count:{c}", "evidence": "Checked " + c}
                                             for c in categories])

    def assert_sent(self, draft):
        self.post.assert_called_once()
        self.assertEqual(self.post.call_args.args[0], [
            "gh", "api", "--hostname", "github.com", "--method", "POST",
            "repos/example/project/issues/4/comments", "--input", "-"])
        self.assertEqual(json.loads(self.post.call_args.kwargs["input"]), {"body": draft})

    def call(self, action, *args):
        if action == "screen" and "--policy" not in args:
            args = (*args, "--policy", "policy.json")
        return cli.run(cli.parser().parse_args(["--workspace", str(self.ws.root), action, PR, *args]))

    def test_workflow_policy_rechecked_before_settings_or_session(self):
        before = self.ws.registry.read_bytes()
        for i, changes in enumerate((
            dict(compatibility="conditional", basis="Personal editing and verification required."),
            dict(compatibility="incompatible"), dict(compatibility=None),
            dict(comment="blocked"),
        )):
            path = f"grant-{i}.json"
            self.ws.create_json(path, dict(self.grant, policy=dict(POLICY, **changes)))
            result = self.call("screen", "--policy", path)
            self.assertFalse(result["valid"])
            start = self.call("session-start", "--plan", "plan.json", "--authorization", path)
            self.assertFalse(start["valid"])
            direct = self.call("screen", "--policy", path, "--direct")
            self.assertEqual(i == 0 or changes.get("comment") == "blocked", direct["valid"])
            if i == 0:
                self.assertIn("Personal editing", " ".join(direct["warnings"]))
        self.settings.assert_not_called()
        self.assertEqual(before, self.ws.registry.read_bytes())

    def start(self, *flags):
        self.ws.create_json("grant.json", self.grant)
        self.call("session-start", "--plan", "plan.json", "--authorization", "grant.json", *flags)
        self.assess_value()

    def assess_value(self):
        context = self.call("value-context")
        record = dict(self.grant["review_value"], **{k: context[k] for k in ("snapshot", "answers", "calls_seen")})
        self.ws.path("value.json").write_text(json.dumps(record), encoding="utf-8")
        return self.call("assess-value", "--assessment", "value.json")

    def test_project_load_is_rechecked_before_start(self):
        self.ws.create_json("grant.json", self.grant)
        begin = ("session-start", "--plan", "plan.json", "--authorization", "grant.json")
        missing = self.call("screen")
        self.assertTrue(missing["valid"])
        self.assertTrue(missing["warnings"])
        self.ws.create_json("commitments.json", [])
        self.assertEqual([], self.call("screen")["warnings"])
        ledger = load_registry(self.ws)
        for i in (1, 2, 3):
            url = PR[:-1] + str(i)
            ledger["cases"].append({
                "pr_url": url, "review": {"kind": "legacy_unknown"},
                "legacy_public_comments": [{"url": url + "#issuecomment-1"}],
                "lifecycle": {"outcome": "pending", "technical_result": "unknown",
                              "next_action": "author_or_maintainer", "author_action": "none",
                              "pr_responsibility": "unknown", "fix_status": "none"},
            })
        self.ws.registry.write_text(json.dumps(ledger), encoding="utf-8")
        ReviewStore(self.ws).update_lifecycle(PR[:-1] + "3", next_action="none", outcome="closed")
        before = self.ws.registry.read_bytes()
        screened = self.call("screen")
        self.assertTrue(screened["valid"])
        self.assertEqual(2, screened["waiting_prs"])
        self.assertIsNone(screened["archived_contacts"][0]["comments"][0]["recorded_at"])
        external = [{"url": PR[:-1] + "7", "state": "waiting", "task": "Review patch"}]
        self.ws.path("commitments.json").write_text(json.dumps(external), encoding="utf-8")
        planned = cli.run(cli.parser().parse_args(["--workspace", str(self.ws.root), "plan", "--candidate", PR]))
        self.assertEqual("defer", planned["decision"])
        self.assertEqual(3, planned["waiting_prs"])
        for result in (self.call("screen"), self.call(*begin)):
            self.assertFalse(result["valid"])
            for key in ("waiting_prs", "project_contacts", "archived_contacts"):
                self.assertEqual(planned[key], result[key])
        self.assertEqual(before, self.ws.registry.read_bytes())
        self.settings.assert_not_called()
        archived = PR[:-1] + "3"
        external.append({"url": archived, "state": "requested", "task": "Check the revised fix"})
        self.ws.path("commitments.json").write_text(json.dumps(external), encoding="utf-8")
        for action in (["plan", "--candidate", archived], ["screen", archived]):
            contact = cli.run(cli.parser().parse_args(["--workspace", str(self.ws.root), *action]))
            self.assertEqual("archived", contact["prior_review"]["tracking"])
            self.assertEqual("requested", contact["candidate_contact"]["state"])
            self.assertEqual(3, contact["waiting_prs"])
        direct = self.call("screen", "--direct")
        started = self.call(*begin, "--direct")
        self.assertIn("3 PRs", direct["warnings"][0])
        self.assertEqual(direct["warnings"], started["warnings"])
        self.assertEqual(planned["archived_contacts"], started["archived_contacts"])

    def test_legacy_pr_identity_cannot_block_an_unrelated_project(self):
        ledger = load_registry(self.ws)
        old = "https://github.com/old.team/lib/pull/7"
        ledger["cases"].append({"pr_url": old, "review": {"kind": "legacy_unknown"},
                                "legacy_projection": {"tracking_state": "tracking"}})
        self.assertEqual([], validate_registry(ledger))
        self.ws.registry.write_text(json.dumps(ledger), encoding="utf-8")
        self.ws.create_json("commitments.json", [])
        self.ws.create_json("grant.json", self.grant)
        plan = cli.run(cli.parser().parse_args(["--workspace", str(self.ws.root), "plan", "--candidate", PR]))
        self.assertEqual(old, plan["commitments"]["recent"][0]["url"])
        screen = self.call("screen")
        self.assertTrue(screen["valid"])
        start = self.call("session-start", "--plan", "plan.json", "--authorization", "grant.json")
        self.assertIn("session_id", start)
        for result in (plan, screen, start):
            self.assertEqual([], result["project_contacts"])
            self.assertEqual(0, result["waiting_prs"])
        self.assertIn(ledger["cases"][0], load_registry(self.ws)["cases"])

    def test_invalid_external_list_never_means_empty(self):
        self.ws.create_json("grant.json", self.grant)
        for content in ("null", "{", "[{}]"):
            self.ws.path("commitments.json").write_text(content, encoding="utf-8")
            with self.assertRaises(ValueError):
                self.call("screen", "--direct")
            with self.assertRaises(ValueError):
                self.call("session-start", "--plan", "plan.json", "--authorization", "grant.json")
        self.settings.assert_not_called()

    def test_candidate_contact_is_specific_to_the_task(self):
        self.ws.create_json("commitments.json", [
            {"url": PR[:-1] + "5", "state": "requested", "task": "Other review"},
            {"url": PR.upper() + "#note", "state": "requested", "task": "Repeat benchmark"},
            {"url": PR.replace("/pull/", "/issues/") + "1", "state": "waiting", "task": "Scope"},
            {"url": PR.replace("project", "other"), "state": "waiting", "task": "Elsewhere"},
        ])
        self.ws.create_json("grant.json", self.grant)
        plan = cli.run(cli.parser().parse_args(["--workspace", str(self.ws.root), "plan", "--candidate", PR]))
        self.assertEqual("follow_up", plan["decision"])
        self.assertEqual("Repeat benchmark", plan["task"]["task"])
        for result in (self.call("screen"), self.call("session-start", "--plan", "plan.json",
                                                       "--authorization", "grant.json")):
            self.assertEqual(plan["task"], result["candidate_contact"])
            self.assertEqual(0, result["waiting_prs"])
            self.assertEqual(3, len(result["project_contacts"]))
            self.assertFalse(result["valid"])
            self.assertIn("external entry", result["reasons"][0])
        self.assertIsNone(ReviewStore(self.ws).case(PR))

    def export(self, *flags):
        self.start(*flags)
        self.issued = self.call("materials", "--slice", "count", "--request", "Verify counts", "--output", INPUT)
        self.bundle = ["--slice", "count", "--bundle", self.issued["bundle_id"]]
        self.ws.create_json("answer.json", {
            "status": "completed", "answer": "Verified", "snapshot": {
                "materials_sha256": self.issued["materials_sha256"]
            }
        })

    def reserve(self):
        return self.call("reserve-call", *self.bundle, "--settings", "settings-arc9.json")

    def test_value_missing_at_start_cannot_be_bypassed_by_direct_selection(self):
        del self.grant["review_value"]
        before = self.ws.registry.read_bytes()
        with self.assertRaisesRegex(ValueError, "Review value"):
            self.start("--direct")
        self.assertEqual(before, self.ws.registry.read_bytes())

    def test_changed_discussion_blocks_both_paths_without_spending(self):
        self.export()
        old = self.ws.read_json("value.json")
        self.snapshot["discussion"] = {"comment": "The requested check is now answered."}
        with patch("arc9_bridge.review") as model:
            for action, flags in (("arc9-run", ()), ("reserve-call", ("--settings", "settings-arc9.json"))):
                with self.assertRaisesRegex(ValueError, "Reassess"):
                    self.call(action, *self.bundle, *flags)
            with self.assertRaisesRegex(ValueError, "actually assessed"):
                self.call("assess-value", "--assessment", "value.json")
            model.assert_not_called()
        self.assertEqual([], ReviewStore(self.ws).active(PR)["calls"])
        context = self.call("value-context")
        old.update({k: context[k] for k in ("snapshot", "answers", "calls_seen")})
        old.update(unresolved=False, basis="New author evidence answers the question.")
        self.ws.path("value.json").write_text(json.dumps(old), encoding="utf-8")
        self.call("assess-value", "--assessment", "value.json")
        with self.assertRaisesRegex(ValueError, "New author evidence"):
            self.reserve()
        self.assertEqual([], ReviewStore(self.ws).active(PR)["calls"])

    def test_answer_arrival_invalidates_assessment_without_new_commit(self):
        self.grant["max_calls"] = 2
        self.export()
        store = ReviewStore(self.ws)
        receipt, _ = store.reserve_call(PR, "count", self.issued["bundle_id"], MODEL,
                                       timeout_seconds=900, value_snapshot=digest(self.snapshot))
        self.assess_value()
        old = self.ws.read_json("value.json")
        ReviewStore(self.ws).record_answer(PR, receipt, self.ws.read_json("answer.json"))
        with self.assertRaisesRegex(ValueError, "actually assessed"):
            self.call("assess-value", "--assessment", "value.json")
        with self.assertRaisesRegex(ValueError, "Reassess"):
            self.call("arc9-run", *self.bundle)
        self.assertEqual(1, len(ReviewStore(self.ws).active(PR)["calls"]))

    def ingest(self):
        return self.call("ingest", *self.bundle, "--result", "answer.json", "--settlements", "settled.json")

    def review(self, *flags):
        self.export(*flags)
        self.assertEqual(0, self.reserve()["remaining"])
        self.result = self.ingest()["id"]

    def report(self):
        discussion = self.call("discussion")
        return {
            "kind": "pr", "pr_url": PR, "head_commit": HEAD, "base_commit": BASE, "security": "non_security",
            "security_basis": "Counting behavior", "trigger": "Count a single row",
            "usage_evidence": "Default count workflow", "expectation_basis": "One input",
            "impact": "Double count", "discussion_check": "No overlap", "attribution": "introduced",
            "attribution_basis": "The base counted one", "why_comment": "The author can add the one-row case",
            "comment_value": {"use": "supported", "contract": "violated", "benefit": "saved_work",
                              "countercheck": "A single row rules out duplicate input."},
            "brief": {"reader": "author", "purpose": "evidence", "decision": "Which count needs correction?",
                      "next_action": "The author can use the example as a regression test."},
            "evidence": {"kind": "tested", "basis": "Observed one row on base and two on head."},
            "discussion_digest": discussion["discussion_digest"], "policy": POLICY,
            "verification": {"expected": "one record", "result": "two records",
                             "replay": {"image_id": "sha256:" + "a" * 64, "argv": ["verify"]}},
            "comment": {"snippet": SNIPPET, "draft": BODY},
        }

    def finding(self, report, name="report.json", *, plan=True, flags=()):
        before = "before-" + name
        self.ws.create_json(before, {k: v for k, v in report.items() if k != "comment"})
        record = self.call("finding", "--slice", "count", "--result", self.result,
                           "--obligation", "count:success", "--report", before, *flags)
        self.find = ["--finding", record["id"]]
        if plan:
            self.assertEqual("pr_comment", record["first_report"]["decision"])
            cli.run(cli.parser().parse_args(["--workspace", str(self.ws.root), "brief", "--report", before]))
        self.ws.create_json(name, report)
        return record

    def prepare(self, *, approve=True):
        self.review()
        self.finding(self.report())
        artifact = self.call("prepare", *self.find, "--report", "report.json")
        self.assertEqual(DRAFT, artifact["draft"])
        self.assertFalse(artifact["approved"])
        if approve:
            self.call("approve", *self.find, "--prepared", artifact["prepared_id"],
                      "--user-event", "approved this exact comment")

    def combined(self):
        self.review()
        one, two = self.report(), self.report()
        two["trigger"] = "Count an empty row"
        two["verification"].update(expected=0, result=3)
        two["comment"]["snippet"] = SNIPPET.replace("count()", "empty()")
        draft = BODY + "\n" + two["comment"]["snippet"] + "\nExpected 0, got 3."
        ids, args = [], []
        for name, report in (("first.json", one), ("second.json", two)):
            report["comment"]["draft"] = draft
            flags = ("--distinct", "--basis", "The empty input has a different failure.") if ids else ()
            fid = self.finding(report, name, flags=flags)["id"]
            ids.append(fid)
            args.extend(["--finding", fid, "--report", name])
        prepared = self.call("prepare", *args)
        self.assertEqual(ids, prepared["finding_ids"])
        self.call("approve", "--finding", ids[0], "--prepared", prepared["prepared_id"],
                  "--user-event", "Approved both examples together")
        self.assertEqual(draft + "\n\n*AI-assisted review and testing.*", prepared["draft"])
        return ids, prepared["draft"]

    def test_two_replays_one_approval_one_delivery_after_timeout(self):
        ids, draft = self.combined()
        saved = load_registry(self.ws)
        session = saved["cases"][0]["review"]["sessions"][0]
        comment, = session["comments"]
        self.assertTrue(all("state" not in f for f in session["findings"]))
        self.assertEqual(2, len(comment["artifact"]["checks"]))
        self.assertNotIn("report", comment["artifact"])
        self.assertNotIn("Count an empty row", json.dumps(comment))
        comment["finding_ids"].reverse()
        self.assertTrue(validate_registry(saved))
        self.post.side_effect = subprocess.TimeoutExpired("fake", 1)
        with self.assertRaisesRegex(ValueError, "reconcile"):
            self.call("publish", "--finding", ids[0])
        self.assertEqual(4, self.replay.call_count)
        with self.assertRaises(ValueError):
            self.call("publish", "--finding", ids[1])
        with self.assertRaises(ValueError):
            self.call("dispose", "--finding", ids[1], "--disposition", "withdrawn")
        self.message(body=draft)
        self.call("reconcile")
        self.assert_sent(draft)
        self.assertEqual("completed", self.call("status")["review"]["sessions"][0]["status"]["kind"])
        self.assertEqual(1, statistics(load_registry(self.ws))["commented"])

    def test_revision_retires_whole_approval_but_preserves_exact_artifact(self):
        ids, draft = self.combined()
        before = ReviewStore(self.ws).active(PR)
        previous = before["comments"][0]
        report = dict(self.report(), attribution_basis="A smaller control explains the observed double count.")
        updated = self.finding(report, "revised.json",
                               flags=("--revises", ids[0], "--basis", "Same row, stronger control."))
        self.assertEqual((ids[0], updated["id"], 2), tuple(updated["lineage"][k]
                         for k in ("root_id", "current_id", "versions")))
        self.assertEqual(2, len(self.call("status")["current_findings"]))
        for fid in ids:
            with self.assertRaises(ValueError):
                self.call("publish", "--finding", fid)
            with self.assertRaises(ValueError):
                self.call("approve", "--finding", fid, "--prepared", previous["artifact"]["id"],
                          "--user-event", "Old text")
        with self.assertRaisesRegex(ValueError, "current version"):
            self.call("prepare", "--finding", ids[0], "--report", "first.json")
        with self.assertRaisesRegex(ValueError, "current version"):
            self.call("dispose", "--finding", ids[0], "--disposition", "withdrawn")
        with self.assertRaisesRegex(ValueError, "current version"):
            self.call("record-comment", *self.message(), "--finding", ids[0])
        self.snapshot["discussion"].clear()
        self.call("dispose", "--finding", ids[1], "--disposition", "kept_private")
        prepared = self.call("prepare", "--finding", updated["id"], "--report", "revised.json")
        self.assertFalse(prepared["approved"])
        with self.assertRaisesRegex(ValueError, "approval"):
            self.call("publish", "--finding", updated["id"])
        self.call("dispose", "--finding", updated["id"], "--disposition", "kept_private")
        after = ReviewStore(self.ws).current(PR)
        self.assertEqual("completed", after["status"]["kind"])
        self.assertEqual([previous], after["comments"])
        self.assertEqual(draft, previous["artifact"]["draft"])
        self.assertEqual(before["calls"], after["calls"])
        self.assertEqual(2, statistics(load_registry(self.ws))["technical_findings"])
        self.assertEqual(0, statistics(load_registry(self.ws))["commented"])
        self.post.assert_not_called()

    def test_pending_delivery_cannot_be_revised(self):
        self.prepare()
        self.post.side_effect = subprocess.TimeoutExpired("fake", 1)
        with self.assertRaisesRegex(ValueError, "reconcile"):
            self.call("publish", *self.find)
        original = self.ws.registry.read_bytes()
        with self.assertRaisesRegex(ValueError, "Reconcile"):
            self.technical("revised", confirmed=True, flags=("--revises", self.find[1], "--basis", "Control"))
        self.assertEqual(original, self.ws.registry.read_bytes())
        self.post.assert_called_once()

    def test_changed_second_receipt_or_membership_blocks_shared_approval(self):
        ids, _ = self.combined()
        self.replay.side_effect = [{"verified": True}, {"verified": True, "stdout": "changed"}]
        with self.assertRaisesRegex(ValueError, "Replay changed"):
            self.call("publish", "--finding", ids[0])
        self.call("dispose", "--finding", ids[1], "--disposition", "withdrawn")
        with self.assertRaisesRegex(ValueError, "approval"):
            self.call("publish", "--finding", ids[0])
        with self.assertRaisesRegex(ValueError, "Unfinished"):
            self.call("complete")
        self.post.assert_not_called()

    def test_manual_subset_invalidates_whole_draft_and_leaves_other_finding_open(self):
        ids, _ = self.combined()
        self.call("record-comment", *self.message(), "--finding", ids[1])
        with self.assertRaisesRegex(ValueError, "approval"):
            self.call("publish", "--finding", ids[0])
        with self.assertRaisesRegex(ValueError, "Unfinished"):
            self.call("complete")
        self.call("dispose", "--finding", ids[0], "--disposition", "kept_private")
        self.assertEqual(1, statistics(load_registry(self.ws))["commented"])
        self.post.assert_not_called()

    def test_old_manual_link_survives_new_comment_in_same_session(self):
        self.review()
        fid = self.technical()["id"]
        args = self.message() + ["--finding", fid]
        self.call("record-comment", *args)
        data = load_registry(self.ws)
        case = data["cases"][0]
        session = case["review"]["sessions"][0]
        data["workflow_version"] = "2.2"
        old, = session.pop("comments")
        del old["kind"]
        case["manual_comments"] = [old]
        session["findings"][0]["state"] = {"kind": "disposed", "disposition": "handled_by_reviewer"}
        self.ws.path("review-cases.json").write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(old, self.call("record-comment", *args))
        self.call("record-comment", *self.message(key="comment:8", fragment="issuecomment-8"), "--finding", fid)
        updated = load_registry(self.ws)
        self.assertEqual("2.3", updated["workflow_version"])
        self.assertEqual([old], updated["cases"][0]["manual_comments"])
        self.assertEqual(1, statistics(updated)["commented"])
        updated["workflow_version"] = "2.2"
        self.assertTrue(validate_registry(updated))

    def test_old_approved_report_can_still_publish_and_reconcile(self):
        self.review()
        report = self.report()
        report["comment"]["draft"] = DRAFT
        self.finding(report)
        data = load_registry(self.ws)
        data["workflow_version"] = "2.2"
        session = data["cases"][0]["review"]["sessions"][0]
        del session["comments"]
        body = {"finding_id": self.find[1], "draft": DRAFT, "report": report,
                "replay": {"verified": True}, "snapshot": deepcopy(self.snapshot)}
        session["findings"][0]["state"] = {
            "kind": "approved", "artifact": dict(body, id=digest(body)),
            "approval": {"artifact_id": digest(body), "user_event": {
                "kind": "explicit_user_instruction", "reference": "Approved original draft"}}}
        self.ws.path("review-cases.json").write_text(json.dumps(data), encoding="utf-8")
        self.post.side_effect = subprocess.TimeoutExpired("fake", 1)
        with self.assertRaisesRegex(ValueError, "reconcile"):
            self.call("publish", *self.find)
        self.message(body=DRAFT)
        self.call("reconcile")
        state = self.call("status")["review"]["sessions"][0]["findings"][0]["state"]
        self.assertEqual(digest(body), state["approval"]["artifact_id"])
        self.assertEqual("published", state["kind"])
        self.assert_sent(DRAFT)

    def test_only_scoped_materials_reach_the_bundle(self):
        self.export()
        payload = self.ws.read_json(INPUT)
        self.assertEqual({"request", "materials"}, set(payload))
        self.assertNotIn(self.meta["body"], str(payload))
        self.assertNotIn(str(self.ws.root), str(payload))
        self.assertNotIn(str(self.ws.root), str(load_registry(self.ws)))
        self.assertIn("+new", payload["materials"]["files"]["count.py"])

    def test_only_the_question_changes_between_perspectives(self):
        self.review()  # Settle the first review before exporting a different question.
        path = "review-materials/cost.json"
        second = self.call("materials", "--slice", "count", "--request", "Check the cost", "--output", path)
        self.assertEqual(self.issued["materials_sha256"], second["materials_sha256"])
        first = self.ws.read_json(INPUT)["request"]
        question, criteria = first.rsplit("\n\nShared review criteria\n", 1)
        self.assertEqual(question, "Verify counts")
        self.assertIn("Cover the named obligations", criteria)
        self.assertIn("Within the authorized scope", criteria)
        self.assertIn("failure paths the plan may have missed", criteria)
        self.assertIn("simplest viable alternative", criteria)
        self.assertIn("required behavior and safety", criteria)
        self.assertIn("rejecting the approach", criteria)
        self.assertIn("incomplete promised fix", criteria)
        self.assertIn("change whether to comment", criteria)
        self.assertEqual(self.ws.read_json(path)["request"], first.replace("Verify counts", "Check the cost", 1))

    def test_tradeoff_questions_cannot_replace_the_review_request(self):
        self.start()
        with self.assertRaises(ValueError):
            self.call("materials", "--slice", "count", "--request", "  ", "--output", INPUT)
        self.assertFalse(self.ws.path(INPUT).exists())

    def test_full_no_comment_and_private_projections(self):
        self.review()
        with self.assertRaisesRegex(ValueError, "Unfinished"):
            self.call("complete")
        result = self.call("no-finding", "--slice", "count", "--result", self.result, "--basis", "Expected behavior")
        self.assertEqual({"decision": "keep_private", "reason": "Expected behavior"}, result["first_report"])
        self.assertEqual("completed", self.call("complete")["status"]["kind"])
        data = load_registry(self.ws)
        self.assertEqual(1, statistics(data)["no_comment"])
        self.assertIn(PR, self.ws.path("PR-review-no-comment.md").read_text(encoding="utf-8"))
        self.assertEqual([], check_views(self.ws, data))
        self.post.assert_not_called()

    def test_security_referral_is_never_replayed_or_counted(self):
        self.review()
        with self.assertRaisesRegex(ValueError, "official private"):
            self.finding(dict(self.report(), security="uncertain"))
        self.call("refer", "--slice", "count", "--result", self.result)
        self.assertEqual(0, statistics(load_registry(self.ws))["included"])
        self.replay.assert_not_called()
        self.post.assert_not_called()

    def test_authorization_pins_revision_and_policy(self):
        self.grant["head"] = "b" * 40
        with self.assertRaisesRegex(ValueError, "another PR or revision"):
            self.start()
        self.assertEqual([], load_registry(self.ws)["cases"])

    def test_direct_session_rechecks_author_association(self):
        self.meta["author_association"] = "NONE"
        with self.assertRaisesRegex(ValueError, "association"):
            self.call("session-start", "--direct", "--plan", "plan.json", "--authorization", "absent.json")

    def test_budget_survives_restart_and_counts_unknown_attempts(self):
        self.export()
        with self.assertRaisesRegex(ValueError, "No reserved"):
            self.ingest()
        self.ws.create_json("changed.json", dict(MODEL, model="different"))
        with self.assertRaisesRegex(ValueError, "changed arc9"):
            self.call("reserve-call", *self.bundle, "--settings", "changed.json")
        self.reserve()
        with self.assertRaisesRegex(ValueError, "limit"):
            self.reserve()
        self.ingest()

    def test_renewal_preserves_prior_attempts_and_requires_new_consent(self):
        self.export()
        self.reserve()
        self.ws.create_json("wrong.json", dict(self.grant, max_calls=3))
        with self.assertRaisesRegex(ValueError, "new user decision"):
            self.call("renew", "--authorization", "wrong.json")
        self.ws.create_json("renewed.json", dict(self.grant, max_calls=2, user_event="second decision"))
        self.assertEqual(1, self.call("renew", "--authorization", "renewed.json")["remaining"])
        with self.assertRaisesRegex(ValueError, "Reassess"):
            self.reserve()
        self.assess_value()
        self.assertEqual(2, self.reserve()["index"])
        with self.assertRaisesRegex(ValueError, "limit"):
            self.reserve()

    def test_changed_bundle_and_head_block_reservation(self):
        self.export()
        self.meta["head"]["sha"] = "c" * 40
        with self.assertRaisesRegex(ValueError, "revision"):
            self.reserve()
        self.meta["head"]["sha"] = HEAD
        self.ws.path(INPUT).write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "contents changed"):
            self.reserve()

    def test_managed_dispatch_spends_first_binds_answer_and_requires_separate_triage(self):
        self.export()
        original = self.ws.path(INPUT).read_bytes()

        def reply(skill, payload, settings, *, timeout_seconds):
            self.assertEqual(900, timeout_seconds)
            session = load_registry(self.ws)["cases"][0]["review"]["sessions"][0]
            self.assertEqual(1, len(session["calls"]))
            self.assertEqual(original, payload)
            self.assertEqual(MODEL, settings)
            self.assertNotIn(self.grant["user_event"].encode(), payload)
            return self.ws.read_json("answer.json")

        with patch("arc9_bridge.review", side_effect=reply) as run:
            receipt = self.call("arc9-run", *self.bundle)
            self.assertEqual(0, receipt["remaining"])
            self.assertEqual(self.ws.read_json("answer.json"), self.ws.read_json(receipt["response_path"]))
            with self.assertRaisesRegex(ValueError, "limit"):
                self.call("arc9-run", *self.bundle)
            run.assert_called_once()
        self.ws.create_json("edited.json", dict(self.ws.read_json("answer.json"), answer="Changed"))
        with self.assertRaisesRegex(ValueError, "matching completed"):
            self.call("ingest", *self.bundle, "--result", "edited.json", "--settlements", "settled.json")
        self.meta["head"]["sha"] = "f" * 40
        with self.assertRaisesRegex(ValueError, "revision"):
            self.ingest()
        self.meta["head"]["sha"] = HEAD
        result = self.call("ingest", *self.bundle, "--result", receipt["response_path"],
                           "--settlements", "settled.json")
        self.assertEqual("untriaged", result["triage"]["kind"])
        with self.assertRaisesRegex(ValueError, "Unfinished"):
            self.call("complete")
        self.post.assert_not_called()

    def test_timeout_stays_spent_and_cannot_be_filled_by_an_unrelated_answer(self):
        self.export()
        with patch("arc9_bridge.review", side_effect=subprocess.TimeoutExpired("arc9", 1)) as run:
            with self.assertRaisesRegex(ValueError, "attempt 1 is spent"):
                self.call("arc9-run", *self.bundle)
            with self.assertRaisesRegex(ValueError, "limit"):
                self.call("arc9-run", *self.bundle)
            run.assert_called_once()
        with self.assertRaisesRegex(ValueError, "matching completed"):
            self.ingest()
        self.ws.create_json("more.json", dict(self.grant, user_event="one more", max_calls=2))
        self.call("renew", "--authorization", "more.json")
        self.assess_value()
        with self.assertRaisesRegex(ValueError, "new user decision"):
            self.call("renew", "--authorization", "grant.json")
        with self.assertRaisesRegex(ValueError, "managed"):
            self.reserve()
        with patch("arc9_bridge.review", return_value=self.ws.read_json("answer.json")):
            self.assertEqual(2, self.call("arc9-run", *self.bundle)["index"])

    def test_each_effective_setting_is_rechecked_before_spending(self):
        self.export()
        with patch("arc9_bridge.review") as run:
            for key in MODEL:
                self.settings.return_value = {**MODEL, key: "different"}
                with self.subTest(key), self.assertRaisesRegex(ValueError, "settings changed"):
                    self.call("arc9-run", *self.bundle)
            run.assert_not_called()
        self.assertEqual([], load_registry(self.ws)["cases"][0]["review"]["sessions"][0]["calls"])

    def test_stale_writer_cannot_dispatch_while_the_last_slot_is_in_use(self):
        self.export()
        args = cli.parser().parse_args(["--workspace", str(self.ws.root), "arc9-run", PR, *self.bundle])
        first, stale = cli.ReviewStore(self.ws), cli.ReviewStore(self.ws)

        def while_running(*unused, **kwargs):
            with self.assertRaisesRegex(ValueError, "Concurrent registry update"):
                cli.handoff(stale, args, PR)
            return self.ws.read_json("answer.json")

        with patch("arc9_bridge.review", side_effect=while_running) as run:
            cli.handoff(first, args, PR)
            run.assert_called_once()
        self.assertEqual(1, len(cli.ReviewStore(self.ws).active(PR)["calls"]))

    def test_lost_ingest_acknowledgment_does_not_require_another_review(self):
        self.grant["max_calls"] = 2
        self.export()
        with patch("arc9_bridge.review", return_value=self.ws.read_json("answer.json")) as run:
            receipt = self.call("arc9-run", *self.bundle)
            args = [*self.bundle, "--result", receipt["response_path"], "--settlements", "settled.json"]
            first = self.call("ingest", *args)
            original = self.ws.registry.read_bytes()
            self.assertEqual(first, self.call("ingest", *args))
            with self.assertRaisesRegex(ValueError, "issued bundle"):
                self.call("reserve-call", *self.bundle, "--settings", "settings-arc9.json")
            edited = load_registry(self.ws)
            edited["cases"][0]["review"]["sessions"][0]["calls"][0]["result_digest"] = "f" * 64
            self.assertTrue(validate_registry(edited))
            self.assertEqual(original, self.ws.registry.read_bytes())
            self.ws.create_json("other.json", [{"id": "count:success", "evidence": "different"}])
            with self.assertRaises(ValueError):
                self.call("ingest", *args[:-1], "other.json")
            self.assertEqual(original, self.ws.registry.read_bytes())
            run.assert_called_once()

    def test_invalid_claims_never_reach_replay(self):
        self.review()
        report = self.report()
        from check_review_report import check_public_report
        for patch_data in ({"usage_evidence": ""}, {"why_comment": "  "},
                           {"attribution": "unknown"}, {"base_commit": HEAD},
                           {"comment": {"draft": DRAFT, "snippet": "missing"}},
                           {"policy": dict(POLICY, comment="blocked")}):
            with self.subTest(patch_data=patch_data), self.assertRaises(ValueError):
                check_public_report(dict(report, **patch_data), PR, ReviewStore(self.ws).active(PR))
        self.replay.assert_not_called()

    def test_preparation_does_not_authorize_posting(self):
        self.prepare(approve=False)
        with self.assertRaisesRegex(ValueError, "Missing explicit approval"):
            self.call("publish", *self.find)
        self.post.assert_not_called()

    def test_cli_denial_has_no_alternative_write(self):
        self.prepare()
        self.post.side_effect = subprocess.CalledProcessError(1, ["gh"], stderr=b"HTTP 403")
        with self.assertRaisesRegex(ValueError, "reconcile"):
            self.call("publish", *self.find)
        with self.assertRaises(ValueError):
            self.call("publish", *self.find)
        self.assert_sent(DRAFT)

    def test_legacy_approval_missing_disclosure_is_rejected_before_post(self):
        self.prepare()
        data = load_registry(self.ws)
        session = data["cases"][0]["review"]["sessions"][0]
        comment = session["comments"][0]
        artifact = comment["artifact"]
        artifact["draft"] = BODY
        del artifact["id"]
        artifact["id"] = digest([session["id"], comment["finding_ids"], artifact])
        comment["approval"]["artifact_id"] = artifact["id"]
        self.ws.registry.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "disclosure"):
            self.call("publish", *self.find)
        self.post.assert_not_called()

    def test_cannot_substitute_body_after_approval(self):
        self.prepare()
        saved = ReviewStore(self.ws).approved_artifact(PR, self.find[1])
        for draft in (BODY, "Changed " + DRAFT):
            with patch("publication.preflight", return_value=dict(saved, draft=draft)):
                with self.assertRaisesRegex(ValueError, "Approval changed"):
                    self.call("publish", *self.find)
        self.post.assert_not_called()

    def test_cli_delivery_matches_approved_bytes_and_readback(self):
        self.prepare()
        url = PR + "#issuecomment-7"

        def deliver(*args, **kwargs):
            self.snapshot["discussion"]["comment:7"] = {
                "author": "reviewer", "url": url, "body": json.loads(kwargs["input"])["body"]}
            return subprocess.CompletedProcess(args, 0, json.dumps({"html_url": url.replace("example", "Example")}).encode())

        self.post.side_effect = deliver
        self.assertEqual({"posted": url}, self.call("publish", *self.find))
        self.assert_sent(DRAFT)
        with self.assertRaises(ValueError):
            self.call("publish", *self.find)
        self.post.assert_called_once()

    def test_changed_discussion_requires_rechecking_before_prepare(self):
        self.review()
        self.finding(self.report())
        self.snapshot["related"]["another"] = {"state": "closed"}
        with self.assertRaisesRegex(ValueError, "Discussion changed"):
            self.call("prepare", *self.find, "--report", "report.json")
        self.post.assert_not_called()

    def test_stale_approval_and_duplicate_are_blocked(self):
        self.prepare()
        self.snapshot["discussion"]["comment:1"] = {"body": "reviewing"}
        with self.assertRaisesRegex(ValueError, "context has changed"):
            self.call("publish", *self.find)
        self.snapshot["discussion"]["comment:1"]["body"] = DRAFT
        with self.assertRaisesRegex(ValueError, "already present"):
            self.call("publish", *self.find)
        self.post.assert_not_called()

    def test_preflight_allows_only_junit_elapsed_time_to_change(self):
        from hashlib import sha256

        def run(output):
            return dict(verified=True, stdout=output, stdout_sha256=sha256(output.encode()).hexdigest())

        before = "JUnit version 4.13.2\nTime: 7\n.E\nTime: 0.09\nThere was 1 failure:\nrow=1\n"
        after = before.replace("0.09", "1.125")
        self.replay.return_value = run(before)
        self.prepare()
        self.replay.return_value = run(after)
        self.assertTrue(self.call("preflight", *self.find)["ready"])
        for change in (run(after.replace("row=1", "row=2")), run(after.replace("7", "8")),
                       dict(run(after), actual=False), dict(run(after), stderr="warning"),
                       dict(run(after), stdout_sha256="invalid"), run(after.replace("1 failure", "2 failures"))):
            self.replay.return_value = change
            with self.assertRaisesRegex(ValueError, "Replay changed"):
                self.call("preflight", *self.find)
        self.post.assert_not_called()

    def test_changed_replay_needs_a_fresh_approval(self):
        self.prepare()
        self.replay.return_value = {"verified": True, "actual": "another result"}
        with self.assertRaisesRegex(ValueError, "Replay changed"):
            self.call("publish", *self.find)
        self.post.assert_not_called()

    def test_author_cooldown_after_approval(self):
        self.ws.strategy.write_text('```cooldown\n{"hours":72,"limit":2,"days":10,'
                                    '"ledger":"events.json"}\n```\n', encoding="utf8")
        self.ws.create_json("events.json", [])
        self.assertTrue(self.call("screen")["valid"])
        self.prepare()
        self.call("preflight", *self.find)
        other = "https://github.com/example/other/pull/345"
        import contact_limits
        contact_limits.finish(self.ws, other, other+"#comment", people=["author"])
        for action in ("preflight", "publish"):
            with self.assertRaisesRegex(ValueError, "cooldown"):
                self.call(action, *self.find)
        self.post.assert_not_called()

    def test_direct_selection_still_respects_cooldown(self):
        self.ws.strategy.write_text('```cooldown\n{"hours":72,"limit":2,"days":10,'
                                    '"ledger":"events.json"}\n```\n', encoding="utf8")
        other = "https://github.com/example/other/pull/345"
        self.ws.create_json("events.json", [dict(login="AUTHOR", target=other, source=other,
                            at=datetime.now(timezone.utc).isoformat(), kind="initial")])
        for args in ((), ("--direct",)):
            result = self.call("screen", *args)
            self.assertFalse(result["valid"])
            self.assertIn("cooldown", str(result["reasons"]))

    def test_cooldown_timeout_reconciliation(self):
        self.ws.strategy.write_text('```cooldown\n{"hours":72,"limit":2,"days":10,'
                                    '"ledger":"events.json"}\n```\n', encoding="utf8")
        self.ws.create_json("events.json", [])
        self.prepare()
        self.post.side_effect = subprocess.TimeoutExpired("fake", 1)
        with self.assertRaisesRegex(ValueError, "reconcile"):
            self.call("publish", *self.find)
        self.assertEqual(self.ws.read_json("events.json")[0]["kind"], "pending")
        self.message(body=DRAFT)
        self.call("reconcile")
        self.assertEqual([e["kind"] for e in self.ws.read_json("events.json")], ["initial"])
        self.assert_sent(DRAFT)

    def test_cli_launch_failure_does_not_leave_a_pending_delivery(self):
        self.prepare()
        self.post.side_effect = FileNotFoundError("gh unavailable")
        with self.assertRaisesRegex(ValueError, "did not start"):
            self.call("publish", *self.find)
        self.assertEqual([], cli.run(cli.parser().parse_args(
            ["--workspace", str(self.ws.root), "pending-deliveries"]))["pending"])
        with self.assertRaises(ValueError):
            self.call("publish", *self.find)
        self.post.assert_called_once()

    def test_proven_unsent_comment_releases_findings_without_retry(self):
        self.prepare()
        self.post.side_effect = subprocess.TimeoutExpired("fake", 1)
        with self.assertRaisesRegex(ValueError, "reconcile"):
            self.call("publish", *self.find)
        with self.assertRaisesRegex(ValueError, "uncertain"):
            self.call("reconcile")
        with self.assertRaises(ValueError):
            self.call("reconcile", "--user-event", "unverified")
        result = self.call("reconcile", "--not-sent", "confirmed rejection", "--user-event", "confirmed")
        self.assertEqual({"not_sent": True}, result)
        session = ReviewStore(self.ws).active(PR)
        self.assertEqual("confirmed rejection", session["undelivered"][0]["resolution"]["evidence"])
        with self.assertRaises(ValueError):
            self.call("publish", *self.find)
        prepared = self.call("prepare", *self.find, "--report", "report.json")
        with self.assertRaisesRegex(ValueError, "fresh approval"):
            self.call("approve", *self.find, "--prepared", prepared["prepared_id"],
                      "--user-event", "approved this exact comment")
        self.call("dispose", *self.find, "--disposition", "kept_private")
        self.post.assert_called_once()

    def test_timeout_reconciles_without_reposting_and_closes_independently(self):
        self.prepare()
        self.post.side_effect = subprocess.TimeoutExpired("fake", 1)
        with self.assertRaisesRegex(ValueError, "reconcile"):
            self.call("publish", *self.find)
        with self.assertRaises(ValueError):
            self.call("publish", *self.find)
        url = PR + "#issuecomment-6"
        pending = cli.run(cli.parser().parse_args(["--workspace", str(self.ws.root), "pending-deliveries"]))
        self.assertEqual([PR], [item["destination"] for item in pending["pending"]])
        message = {"author": "other", "url": url, "body": DRAFT.replace("\n", "\r\n")}
        self.snapshot["discussion"]["comment:6"] = message
        with self.assertRaisesRegex(ValueError, "uncertain"):
            self.call("reconcile")
        message["author"] = "reviewer"
        self.assertEqual(url, self.call("reconcile")["posted"])
        self.assert_sent(DRAFT)
        changed = load_registry(self.ws)
        changed["cases"][0]["review"]["sessions"][0]["status"]["kind"] = "user_stopped"
        self.assertTrue(validate_registry(changed))
        self.assertIn(url, self.ws.path("PR-review-log.md").read_text(encoding="utf-8"))
        closed = ReviewStore(self.ws).update_lifecycle(PR, next_action="none")
        self.assertEqual("closed", closed["outcome"])
        self.assertEqual("completed", ReviewStore(self.ws).current(PR)["status"]["kind"])
        self.assertIn(url, self.ws.path("PR-review-archive.md").read_text(encoding="utf-8"))
        self.assertNotIn(url, self.ws.path("PR-review-log.md").read_text(encoding="utf-8"))

    def test_resume_retains_evidence_and_spent_budget(self):
        self.prepare(approve=False)
        before = ReviewStore(self.ws).active(PR)
        args = ("session-resume", "--session", before["id"])
        with self.assertRaisesRegex(ValueError, "user-stopped"):
            self.call(*args)
        stop = self.call("user-stop", "--reason", "Pause for update")["status"]
        with self.assertRaises(ValueError):
            ReviewStore(self.ws).active(PR)
        self.call(*args)
        store = ReviewStore(self.ws)
        self.assertNotIn("stop", store.case(PR))
        after = store.active(PR)
        event, = after.pop("resumptions")
        self.assertEqual(stop, event["stop"])
        self.assertEqual(before, after)
        self.assertEqual(1, len(after["calls"]))
        with self.assertRaisesRegex(ValueError, "user-stopped"):
            self.call(*args)
        self.post.assert_not_called()

    def test_resume_rejects_changed_or_ineligible_pr_without_writing(self):
        self.start()
        sid = self.call("user-stop", "--reason", "Pause")["id"]
        before = load_registry(self.ws)
        for change in ({"head": {"sha": BASE}}, {"base": {"sha": HEAD}},
                       {"state": "closed"}, {"draft": True}, {"merged": True}):
            with self.subTest(change=change), patch.dict(self.meta, change), self.assertRaises(ValueError):
                self.call("session-resume", "--session", sid)
        with self.assertRaisesRegex(ValueError, "user-stopped"):
            self.call("session-resume", "--session", "other")
        with patch.object(PullRequest, "changed_files", return_value=[]), self.assertRaises(ValueError):
            self.call("session-resume", "--session", sid)
        self.assertEqual(before, load_registry(self.ws))

    def test_stop_preserves_later_delivery_confirmation_without_reposting(self):
        self.prepare()
        self.post.side_effect = subprocess.TimeoutExpired("fake", 1)
        with self.assertRaisesRegex(ValueError, "reconcile"):
            self.call("publish", *self.find)
        stopped = self.call("user-stop", "--reason", "End review")["status"]
        sid = ReviewStore(self.ws).current(PR)["id"]
        with self.assertRaisesRegex(ValueError, "Reconcile"):
            self.call("session-resume", "--session", sid)
        url = PR + "#issuecomment-7"
        self.snapshot["discussion"]["comment:7"] = {"author": "reviewer", "url": url, "body": DRAFT}
        self.assertEqual(url, self.call("reconcile")["posted"])
        restored = ReviewStore(self.ws).current(PR)
        self.assertEqual(stopped, restored["status"])
        changed = load_registry(self.ws)
        changed["cases"][0]["stop"]["reason"] = "different decision"
        self.assertTrue(validate_registry(changed))
        self.assertEqual(url, restored["comments"][0]["publication"]["url"])
        self.assert_sent(DRAFT)

    def technical(self, name="observation", *, trigger="Count a single row", confirmed=False, flags=()):
        report = self.report()
        for field in ("comment", "policy", "discussion_digest", "discussion_check", "why_comment"):
            del report[field]
        del report["verification"]["replay"]
        if confirmed:
            report["verification"]["confirmation_basis"] = "Control returned one, head returned two."
        report["trigger"] = trigger
        self.ws.create_json(name + ".json", report)
        return self.call("finding", "--slice", "count", "--result", self.result,
                         "--obligation", "count:success", "--report", name + ".json", *flags)

    def message(self, *, key="comment:7", fragment="issuecomment-7", author="Reviewer", body="My observations"):
        url = PR + "#" + fragment
        self.snapshot["discussion"][key] = {"url": url, "author": author, "body": body}
        return ["--url", url, "--discussion", self.call("discussion")["discussion_digest"]]

    def test_private_finding_survives_closure_without_a_draft_or_a_comment(self):
        self.grant["policy"] = dict(POLICY, comment="blocked")
        self.review("--direct")
        finding = self.technical(confirmed=True)
        self.assertEqual("keep_private", finding["first_report"]["decision"])
        self.assertNotIn("comment", finding["evidence"])
        self.assertEqual("two records", finding["evidence"]["verification"]["result"])
        with self.assertRaisesRegex(ValueError, "already triaged"):
            self.call("no-finding", "--slice", "count", "--result", self.result, "--basis", "cannot post")
        self.ws.create_json("permissive.json", self.report())
        with self.assertRaisesRegex(ValueError, "policy"):
            self.call("prepare", "--finding", finding["id"], "--report", "permissive.json")
        self.call("dispose", "--finding", finding["id"], "--disposition", "kept_private")
        session = self.call("complete")
        self.assertEqual("findings", session["slices"][0]["results"][0]["triage"]["kind"])
        self.assertEqual(finding["evidence"], session["findings"][0]["evidence"])
        stats = statistics(load_registry(self.ws))
        self.assertEqual((1, 1, 0), (stats["reviews_with_recorded_findings"], stats["no_comment"], stats["commented"]))
        self.assertEqual(1, stats["reviews_with_confirmed_observations"])
        self.assertEqual(0, stats["technical_confirmed"])
        self.assertIn("Technical findings: 1 (1 confirmed)",
                      self.ws.path("PR-review-no-comment.md").read_text(encoding="utf-8"))
        self.replay.assert_not_called()
        self.post.assert_not_called()

    def test_first_report_is_per_finding_and_precedes_any_replay(self):
        self.review()
        one = self.finding(self.report())
        self.assertEqual(self.report()["why_comment"], one["first_report"]["reason"])
        report = dict(self.report(), trigger="Another input", attribution="pre_existing")
        other = self.finding(report, "other.json", plan=False,
                             flags=("--distinct", "--basis", "Separate failure on the base."))
        self.assertEqual("assess_issue", other["first_report"]["decision"])
        with self.assertRaisesRegex(ValueError, "No PR draft"):
            self.call("prepare", "--finding", one["id"], "--report", "report.json",
                      "--finding", other["id"], "--report", "other.json")
        self.assertEqual(2, len(ReviewStore(self.ws).active(PR)["findings"]))
        self.replay.assert_not_called()
        self.post.assert_not_called()

    def test_standalone_reassessment_respects_initial_policy_and_revisions(self):
        self.grant["policy"] = dict(POLICY, comment="blocked")
        self.review("--direct")
        report = self.report()
        report.pop("comment")
        self.ws.create_json("claim.json", report)
        self.ws.create_json("stale.json", dict(report, base_commit="d"*40))

        def standalone(action, name):
            args = ["--workspace", str(self.ws.root), action, "--report", name]
            return cli.run(cli.parser().parse_args(args))

        result = standalone("assess-comment", "claim.json")
        self.assertEqual(("pr_comment", "keep_private"), (result["value_decision"], result["decision"]))
        with self.assertRaisesRegex(ValueError, "policy"):
            standalone("brief", "claim.json")
        with self.assertRaisesRegex(ValueError, "revisions"):
            standalone("assess-comment", "stale.json")
        self.assertFalse(ReviewStore(self.ws).active(PR)["findings"])

    def test_draft_or_wrong_target_is_rejected_before_registration(self):
        self.review()
        wrong = dict(self.report(), kind="issue")
        wrong.pop("comment")
        for name, report in (("wrong.json", wrong), ("draft.json", self.report())):
            self.ws.create_json(name, report)
            with self.assertRaises(ValueError):
                self.call("finding", "--slice", "count", "--result", self.result,
                          "--obligation", "count:success", "--report", name)
        self.assertFalse(ReviewStore(self.ws).active(PR)["findings"])

    def test_direct_preparation_also_requires_a_matching_brief(self):
        self.review()
        report = self.report()
        finding = self.finding(report, plan=False)
        with self.assertRaisesRegex(ValueError, "Run brief"):
            self.call("prepare", *self.find, "--report", "report.json")
        report["brief_id"] = "0" * 64
        report["comment"]["draft"] = DRAFT
        before = self.ws.registry.read_bytes()
        with self.assertRaisesRegex(ValueError, "Run brief"):
            ReviewStore(self.ws).prepare_comment(PR, [finding["id"]], [report], [{"verified": True}], self.snapshot)
        with self.assertRaisesRegex(ValueError, "technical observation"):
            ReviewStore(self.ws).add_finding(PR, "count", self.result, ["count:success"],
                                             report=report, channel="public")
        self.assertEqual(before, self.ws.registry.read_bytes())
        self.replay.assert_not_called()
        self.post.assert_not_called()

    def test_separately_valid_briefs_must_agree_in_a_combined_message(self):
        self.review()
        first = self.finding(self.report())
        second = self.report()
        second.update(trigger="Another input", brief=dict(second["brief"], reader="maintainers"))
        other = self.finding(second, "second.json", flags=("--distinct", "--basis", "Independent input."))
        with self.assertRaisesRegex(ValueError, "same reader"):
            self.call("prepare", "--finding", first["id"], "--report", "report.json",
                      "--finding", other["id"], "--report", "second.json")
        self.replay.assert_not_called()
        self.post.assert_not_called()

    def test_draft_can_follow_observation_but_cannot_change_the_underlying_claim(self):
        self.review()
        finding = self.technical()
        self.finding(self.report())
        self.assertEqual(self.find[1], finding["id"])
        self.assertEqual(1, len(self.call("status")["review"]["sessions"][0]["findings"]))
        self.ws.create_json("changed.json", dict(self.report(), impact="A different impact"))
        with self.assertRaisesRegex(ValueError, "does not match"):
            self.call("prepare", *self.find, "--report", "changed.json")
        self.replay.assert_not_called()
        self.assertEqual(DRAFT, self.call("prepare", *self.find, "--report", "report.json")["draft"])
        self.post.assert_not_called()

    def partial_review(self):
        items = self.ws.read_json("settled.json")
        self.ws.path("settled.json").write_text(json.dumps(items[1:]), encoding="utf-8")
        self.review()

    def supplement(self, name, outcome, **changes):
        report = {"base": BASE, "head": HEAD, "result_id": self.result, "observations": [
            {"id": "count:success", "outcome": outcome, "evidence": "Observed two rows"}
        ]}
        path = "review-materials/" + name + ".json"
        self.ws.create_json(path, {**report, **changes})
        return self.call("supplement", "--slice", "count", "--result", self.result, "--report", path)

    def test_supplement_preserves_original_result_and_waiting_comment(self):
        self.partial_review()
        self.ws.create_json("technical.json", {k: v for k, v in self.report().items() if k != "comment"})
        finding = self.call("finding", "--slice", "count", "--result", self.result,
                            "--obligation", "count:error", "--report", "technical.json")
        prior = load_registry(self.ws)
        prior["workflow_version"] = "2.3"
        self.ws.registry.write_text(json.dumps(prior), encoding="utf-8")
        self.call("record-comment", *self.message(), "--finding", finding["id"])
        before = load_registry(self.ws)["cases"][0]
        original = before["review"]["sessions"][0]
        with self.assertRaisesRegex(ValueError, "count:success"):
            self.call("complete")
        event = self.supplement("run", "reproduced")
        self.assertEqual("2.4", load_registry(self.ws)["workflow_version"])
        self.call("complete")
        after = load_registry(self.ws)
        case = after["cases"][0]
        session = case["review"]["sessions"][0]
        self.assertEqual("completed", session["status"]["kind"])
        self.assertEqual("author_or_maintainer", case["lifecycle"]["next_action"])
        self.assertEqual(before["lifecycle"], case["lifecycle"])
        for field in ("comments", "findings", "calls"):
            self.assertEqual(original[field], session[field])
        part = session["slices"][0]
        self.assertEqual(original["slices"][0]["results"], part["results"])
        self.assertEqual(event, self.supplement("run", "reproduced"))
        self.assertEqual(after, load_registry(self.ws))
        self.assertEqual("reproduced", part["obligations"][0]["state"]["outcome"])
        part["runtime_evidence"][0]["observations"][0]["outcome"] = "matched"
        self.assertTrue(validate_registry(after))
        self.post.assert_not_called()

    def test_unverified_requires_later_evidence_and_does_not_authorize_finding(self):
        self.partial_review()
        self.supplement("partial", "unverified")
        with self.assertRaisesRegex(ValueError, "count:success"):
            self.call("complete")
        with self.assertRaisesRegex(ValueError, "Obligations"):
            self.technical("premature")
        self.supplement("verified", "reproduced")
        finding = self.technical()
        self.call("dispose", "--finding", finding["id"], "--disposition", "kept_private")
        session = load_registry(self.ws)["cases"][0]["review"]["sessions"][0]
        self.assertEqual("completed", session["status"]["kind"])
        self.assertEqual(2, len(session["slices"][0]["runtime_evidence"]))

    def test_runtime_observation_keeps_the_original_assessment_and_finding(self):
        self.review()
        fid = self.technical()["id"]
        before = load_registry(self.ws)["cases"][0]["review"]["sessions"][0]
        self.supplement("incomplete", "unverified")
        self.call("record-comment", *self.message(), "--finding", fid)
        with self.assertRaisesRegex(ValueError, "count:success"):
            self.call("complete")
        self.supplement("observed", "reproduced")
        after = self.call("complete")
        self.assertEqual(before["slices"][0]["results"], after["slices"][0]["results"])
        self.assertEqual(before["findings"], after["findings"])
        self.assertEqual("reproduced", after["slices"][0]["obligations"][0]["state"]["outcome"])

    def test_supplement_rejects_wrong_revision_and_invalid_batches_atomically(self):
        self.partial_review()
        before = load_registry(self.ws)
        valid = {"id": "count:success", "outcome": "matched", "evidence": "One row"}
        for i, change in enumerate([{"head": BASE}, {"base": HEAD}, {"result_id": "f" * 64},
                                    {"observations": []}] + [
            {"observations": [valid, {**valid, **edit}]} for edit in
            ({}, {"id": "other:success"})] + [
            {"observations": [{**valid, "evidence": " "}]},
            {"observations": [{**valid, "outcome": "unknown"}]}]):
            with self.assertRaises(ValueError):
                self.supplement(f"bad-{i}", "matched", **change)
            self.assertEqual(before, load_registry(self.ws))
        self.supplement("ok", "matched")
        with self.assertRaisesRegex(ValueError, "Cannot supplement"):
            self.supplement("overwrite", "reproduced")
        self.call("no-finding", "--slice", "count", "--result", self.result, "--basis", "One row")
        self.assertEqual(1, statistics(load_registry(self.ws))["no_comment"])

    def test_one_manual_comment_can_cover_multiple_findings_without_publication_permission(self):
        self.grant["policy"] = dict(POLICY, comment="blocked")
        self.review("--direct")
        one = self.technical()["id"]
        two = self.technical("second", trigger="Read the second row",
                             flags=("--distinct", "--basis", "Different row."))["id"]
        args = self.message() + ["--finding", one, "--finding", two, "--close"]
        record = self.call("record-comment", *args)
        self.assertEqual(sorted([one, two]), record["finding_ids"])
        self.assertEqual("reviewer", record["author"])
        generation = load_registry(self.ws)["generation"]
        self.assertEqual(record, self.call("record-comment", *args))
        data = load_registry(self.ws)
        self.assertEqual(generation, data["generation"])
        case = data["cases"][0]
        self.assertEqual("completed", case["review"]["sessions"][0]["status"]["kind"])
        self.assertEqual([record], case["review"]["sessions"][0]["comments"])
        self.assertNotIn("legacy_public_comments", case)
        self.assertEqual("unknown", case["lifecycle"]["technical_result"])
        self.assertEqual("closed", case["lifecycle"]["outcome"])
        self.assertEqual(1, statistics(data)["commented"])
        self.assertEqual(0, statistics(data)["author_acted"])
        self.assertIn(record["url"], self.ws.path("PR-review-archive.md").read_text(encoding="utf-8"))
        self.assertNotIn(PR, self.ws.path("PR-review-no-comment.md").read_text())
        self.assertFalse(check_views(self.ws, data))
        self.replay.assert_not_called()
        self.post.assert_not_called()

    def test_manual_tracking_after_completed_review_preserves_subsequent_evidence(self):
        self.review()
        finding = self.technical()
        self.call("dispose", "--finding", finding["id"], "--disposition", "kept_private")
        args = self.message(key="inline:20", fragment="discussion_r20") + ["--finding", finding["id"]]
        self.call("record-comment", *args)
        self.assertIn(PR, self.ws.path("PR-review-log.md").read_text(encoding="utf-8"))
        ReviewStore(self.ws).update_lifecycle(PR, technical_result="confirmed", author_action="reproduced")
        self.call("record-comment", *args, "--close")
        self.call("record-comment", *args)
        case = self.call("status")
        self.assertEqual(1, len(case["review"]["sessions"][0]["comments"]))
        state = case["review"]["sessions"][0]["findings"][0]["state"]
        self.assertEqual("kept_private", state["disposition"])
        self.assertEqual("manual", case["review"]["sessions"][0]["comments"][0]["kind"])
        self.assertEqual("confirmed", case["lifecycle"]["technical_result"])
        self.assertEqual("reproduced", case["lifecycle"]["author_action"])
        self.assertEqual("none", case["lifecycle"]["next_action"])
        self.post.assert_not_called()

    def test_manual_comment_verifies_identity_url_and_live_body_before_saving(self):
        self.review()
        self.call("no-finding", "--slice", "count", "--result", self.result, "--basis", "Already resolved")
        initial = self.call("status")
        for author, body in (("other", "A comment"), ("reviewer", " ")):
            with self.assertRaises(ValueError):
                self.call("record-comment", *self.message(author=author, body=body))
        args = self.message()
        with self.assertRaises(ValueError):
            self.call("record-comment", "--url", PR + "#issuecomment-99", *args[2:])
        entry = self.snapshot["discussion"]["comment:7"]
        for change in ({"author": "other"}, {"body": "Revised"}, {"url": PR + "#issuecomment-99"}):
            self.snapshot["discussion"]["comment:7"] = dict(entry, **change)
            with self.assertRaises(ValueError):
                self.call("record-comment", *args)
        self.snapshot["discussion"].clear()
        with self.assertRaises(ValueError):
            self.call("record-comment", *args)
        self.assertEqual(initial, self.call("status"))
        self.call("record-comment", *self.message(), "--close")
        self.assertEqual(1, statistics(load_registry(self.ws))["commented"])
        self.post.assert_not_called()

    def test_manual_comment_does_not_silently_resolve_other_findings(self):
        self.review()
        one = self.technical()["id"]
        two = self.technical("other", trigger="Independent case",
                             flags=("--distinct", "--basis", "Separate failure."))["id"]
        args = self.message() + ["--finding", one]
        with self.assertRaisesRegex(ValueError, "remaining review"):
            self.call("record-comment", *args, "--close")
        self.assertFalse(any(c["kind"] == "manual" for c in self.call("status")["review"]["sessions"][0]["comments"]))
        self.call("record-comment", *args)
        with self.assertRaisesRegex(ValueError, "remaining review"):
            ReviewStore(self.ws).update_lifecycle(PR, next_action="none", outcome="closed")
        with self.assertRaisesRegex(ValueError, "Unfinished"):
            self.call("complete")
        self.call("record-comment", *self.message(key="comment:8", fragment="issuecomment-8"),
                  "--finding", two, "--close")
        self.assertEqual(2, len(self.call("status")["review"]["sessions"][0]["comments"]))
        self.assertEqual(1, statistics(load_registry(self.ws))["commented"])

    def test_manual_record_cannot_bypass_reconciliation(self):
        self.prepare()
        self.post.side_effect = subprocess.TimeoutExpired("fake", 1)
        with self.assertRaisesRegex(ValueError, "reconcile"):
            self.call("publish", *self.find)
        with self.assertRaisesRegex(ValueError, "Reconcile"):
            self.call("record-comment", *self.message(body=DRAFT), *self.find, "--close")
        self.assertFalse(any(c["kind"] == "manual" for c in self.call("status")["review"]["sessions"][0]["comments"]))
        self.call("reconcile")
        with self.assertRaisesRegex(ValueError, "already recorded"):
            self.call("record-comment", *self.message(body=DRAFT))
        self.post.assert_called_once()

    def test_manual_comment_cannot_turn_a_referral_into_a_public_case(self):
        self.review()
        self.call("refer", "--slice", "count", "--result", self.result)
        with self.assertRaisesRegex(ValueError, "referral"):
            self.call("record-comment", *self.message(), "--close")
        self.assertEqual(0, statistics(load_registry(self.ws))["included"])

    def test_timeout_override_is_checked_before_spending_and_saved_on_failure(self):
        self.export()
        with patch("arc9_bridge.review", side_effect=subprocess.TimeoutExpired("arc9", 17)) as run:
            for value in ("0", "-1", "99999999999"):
                with self.assertRaisesRegex(ValueError, "timeout"):
                    self.call("arc9-run", *self.bundle, "--timeout-seconds", value)
            run.assert_not_called()
            with self.assertRaisesRegex(ValueError, "attempt 1 is spent"):
                self.call("arc9-run", *self.bundle, "--timeout-seconds", "17")
            self.assertEqual(17, run.call_args.kwargs["timeout_seconds"])
            calls = self.call("status")["review"]["sessions"][0]["calls"]
            self.assertEqual([17], [entry["timeout_seconds"] for entry in calls])
            with self.assertRaisesRegex(ValueError, "limit"):
                self.call("arc9-run", *self.bundle)
            run.assert_called_once()

    def test_changed_wording_keeps_finding_and_requires_new_approval(self):
        self.prepare()
        report = self.report()
        report["comment"]["draft"] += " Please check."
        self.ws.create_json("revision.json", report)
        finding_id = self.find[1]
        changed = self.call("prepare", *self.find, "--report", "revision.json")
        self.assertFalse(changed["approved"])
        session = self.call("status")["review"]["sessions"][0]
        self.assertEqual([finding_id], [item["id"] for item in session["findings"]])
        with self.assertRaisesRegex(ValueError, "Missing explicit approval"):
            self.call("publish", *self.find)
        self.post.assert_not_called()

    def test_manual_link_resolves_approved_draft_without_a_second_delivery(self):
        self.prepare()
        args = self.message(body="My own wording") + self.find + ["--close"]
        self.call("record-comment", *args)
        with self.assertRaises(ValueError):
            self.call("publish", *self.find)
        self.post.assert_not_called()
        self.assertEqual("completed", self.call("complete")["status"]["kind"])

    def test_technical_evidence_and_manual_association_are_checked_on_reload(self):
        self.review()
        item = self.technical(confirmed=True)
        self.call("record-comment", *self.message(), "--finding", item["id"], "--close")
        initial = load_registry(self.ws)
        data = deepcopy(initial)
        data["cases"][0]["review"]["sessions"][0]["slices"][0]["results"][0]["triage"] = {"kind": "no_finding"}
        self.assertTrue(validate_registry(data))
        for field, value in (("session_id", "missing"), ("finding_ids", []), ("finding_ids", ["unrelated"]),
                             ("body_digest", "missing"), ("url", PR[:-1] + "5#issuecomment-7")):
            data = deepcopy(initial)
            data["cases"][0]["review"]["sessions"][0]["comments"][0][field] = value
            self.assertTrue(validate_registry(data), field)
        data = deepcopy(initial)
        record = data["cases"][0]["review"]["sessions"][0]["findings"][0]
        record["evidence"]["verification"]["result"] = "three"
        self.assertTrue(validate_registry(data))
        self.assertFalse(validate_registry(initial))

    def test_tampered_discussion_cannot_be_used_for_registration(self):
        self.review()
        finding = self.technical()
        args = self.message()
        path = self.ws.path(f".review-state/discussions/{args[-1]}.json")
        path.write_text(path.read_text(encoding="utf-8").replace("My observations", "Edited"), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Discussion"):
            self.call("record-comment", *args, "--finding", finding["id"])
        self.assertFalse(any(c["kind"] == "manual" for c in self.call("status")["review"]["sessions"][0]["comments"]))
        self.post.assert_not_called()

    def test_zero_count_survives_finding_and_replay_in_both_directions(self):
        self.review()
        for expected, observed in ((0, 3), (3, 0)):
            with self.subTest(expected=expected):
                report = self.report()
                report["verification"].update(expected=expected, result=observed)
                draft = f"{SNIPPET}\nExpected {expected}, got {observed}."
                report["comment"]["draft"] = draft
                file = f"counts-{expected}.json"
                flags = ("--distinct", "--basis", "Opposite direction of error.") if expected else ()
                finding = self.finding(report, file, flags=flags)
                saved = self.call("status")["review"]["sessions"][0]["findings"][-1]
                self.assertEqual({"expected": expected, "result": observed}, saved["evidence"]["verification"])
                self.assertIs(type(saved["evidence"]["verification"]["expected"]), int)
                result = self.call("prepare", "--finding", finding["id"], "--report", file)
                self.assertEqual(draft + "\n\n*AI-assisted review and testing.*", result["draft"])
        self.post.assert_not_called()

    def test_object_key_order_survives_reconstruction_without_relaxing_types(self):
        self.review()
        report = self.report()
        report["verification"].update(expected={"a": 1, "b": 2}, result=3)
        self.finding(report)
        report["verification"]["expected"] = {"b": 2, "a": 1}
        wrong = ['{"b": 2, "a": true}', '{"b": 2, "a": 4}', '{"b": 2, "a": 4, "a": 1}']
        for i, value in enumerate([*wrong, '{"b": 2, "a": 1}']):
            report["comment"]["draft"] = f"{SNIPPET}\nExpected {value}, got 3."
            name = f"reordered-{i}.json"
            self.ws.create_json(name, report)
            if value in wrong:
                with self.assertRaisesRegex(ValueError, "draft must include"):
                    self.call("prepare", *self.find, "--report", name)
        prepared = self.call("prepare", *self.find, "--report", name)
        self.call("approve", *self.find, "--prepared", prepared["prepared_id"], "--user-event", "Approved")
        self.assertTrue(self.call("preflight", *self.find)["ready"])
        self.post.assert_not_called()

    def test_numeric_evidence_is_not_satisfied_by_unrelated_digits(self):
        from check_review_report import check_public_report
        self.review()
        report = self.report()
        report["verification"].update(expected=0, result=3)
        session = ReviewStore(self.ws).active(PR)
        for text in ("Expected 10, got 3.", "Expected 0, got 30.", "Expected 0, got 3.1."):
            report["comment"]["draft"] = SNIPPET + "\n" + text
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, "draft must include"):
                check_public_report(report, PR, session)
